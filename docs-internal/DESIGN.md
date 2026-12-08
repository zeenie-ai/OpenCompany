# Execution Engine Design Document

<!-- architecture-suite:start -->
## Architecture diagrams

Source baseline: `56f0b397`. [Complete diagram suite](../docs/diagrams/architecture/README.md).

**Workflow execution — Current implementation.**

[![Workflow execution (Current implementation)](../docs/diagrams/architecture/05-workflow-execution-v1.png)](../docs/diagrams/architecture/05-workflow-execution-v1.png)

[Editable Mermaid](../docs/diagrams/architecture/05-workflow-execution.mmd) · [Source evidence and limitations](../docs/diagrams/architecture/05-workflow-execution.brief.md)

<!-- architecture-suite:end -->

## Overview

The OpenCompany execution engine implements a robust workflow orchestration system combining industry-standard patterns from **Netflix Conductor**, **Prefect 3.0**, **Temporal**, and **Redis Streams**. This document details the architectural decisions, design patterns, and standards used.

Related docs:

- [temporal-workflow-control.md](temporal-workflow-control.md) - current generation lifecycle, acknowledged Stop/drain/Resume, messaging, event queues and verification
- [temporal-execution-engine-rfc.md](ARCHIVE/temporal-execution-engine-rfc.md) - archived execution design
- [TEMPORAL_ARCHITECTURE.md](TEMPORAL_ARCHITECTURE.md) - distributed execution via Temporal activities
- [event_waiter_system.md](event_waiter_system.md) - push-based trigger waiters
- [native_llm_sdk.md](native_llm_sdk.md) - LLM provider layer
- [rlm_service.md](rlm_service.md) - Recursive Language Model agent execution
- [proxy_service.md](proxy_service.md) - residential proxy provider management
- [workflow-schema.md](workflow-schema.md) - workflow JSON schema and node catalog
- [frontend_architecture.md](frontend_architecture.md) - current frontend architecture (React 19 + Vite + Tailwind v4 + shadcn/ui + Radix + RHF/zod + TanStack Query + Zustand). Tokens, primitives, state, forms, credentials exemplar.
- [plugin_system.md](plugin_system.md) - Wave 11 class-based plugin architecture (target state for the config-driven research that lived in deleted planning docs)
- [schema_source_of_truth_rfc.md](ARCHIVE/schema_source_of_truth_rfc.md) - backend NodeSpec / icon / palette wire format
- [ui_migration_plan.md](ARCHIVE/ui_migration_plan.md) - antd → shadcn/ui migration plan and completion log

---

## Execution Modes

`WorkflowService` in `server/services/workflow.py` uses the call's `use_temporal`
value, or `TEMPORAL_ENABLED` when that argument is omitted, together with whether
a Temporal executor is wired. Shipped defaults prefer Temporal; eligible
minimal/legacy graph runs can select sequential execution when Temporal is
disabled for that call or the executor is absent. An explicit `use_temporal=False`
can select local execution even when an executor is wired. A failure after Temporal dispatch returns
an error: it does not rerun the graph locally, which could repeat effects.
Managed employee teams and new Pi Coding Agent work require Temporal and do
not use sequential fallback.

```
workflow.execute(workflow_id, workflow_data)
            |
            v
    +---------------------+
    | Temporal requested  |  yes --> _execute_temporal()
    | and executor wired? |             |
    +---------------------+             v
            | no                   TemporalExecutor
            v                      (per-node activities,
    _execute_sequential()           retries, horizontal scaling)
    Sequential fallback
    (simple topological walk)
```

### 1. Temporal Distributed (primary production mode)

When Temporal is requested (`use_temporal=True`, or the enabled settings default)
and a Temporal executor is wired, graph execution is submitted to Temporal. Dispatch includes legacy `execute_node_activity`,
per-type `node.{type}.v{version}`, native-agent `AgentWorkflow` children, and
`PiCodingAgentWorkflow` for newly admitted Coding Agent work. Feature flags
and frozen generation/runtime markers select the compatible path. Nodes have
declared retries, timeouts and task queues; the graph uses continuous
FIRST_COMPLETED scheduling.

Full dispatch matrix + activity inventory (legacy + per-type + the F4.B `agent.*` activities — read the live set from `collect_agent_activities()` in `services/temporal/agent_activities.py`) + worker configuration + heartbeat semantics live in [TEMPORAL_ARCHITECTURE.md](TEMPORAL_ARCHITECTURE.md). Tool-call dispatch under F4.A: [tool_building_pipeline.md §9](./tool_building_pipeline.md).

Newly admitted deployment generations record execution control version 1.
Stop closes scheduling gates before model requests, tools, polling, compaction
and child starts. Admitted parallel work finishes under its existing retry
policy, and its results/bookkeeping settle before the generation acknowledges
Stopped. Resume releases the same pending continuation. The generation
controller records independently living roots; native execution descriptions
discover attached descendants after child-start acknowledgement.

Signals retain accepted trigger events, completed Updates acknowledge control
and root membership, and Queries expose status. Event admission stays immediate
when running; no inactivity batching is introduced. Controller and agent
continuation carry explicit state across Continue-As-New. Existing generations
and pre-marker histories keep their recorded command paths. The
[control contract](temporal-workflow-control.md) defines timeout reconciliation,
fail-closed recovery, replay validation and operating limits. These Temporal
guarantees do not extend to the sequential fallback.

### 2. Sequential Fallback

For an eligible graph, Temporal disabled for the call or an absent executor
selects a simple topological walk with no parallelism, no caching and no orchestration
retry. This is a minimal/legacy path, not a failover after a Temporal call
fails. Managed teams and new Pi Coding Agent admissions reject a missing
required runtime instead. See `services/workflow.py`,
`services/employees/team_runtime.py` and `services/coding_agent_runtime.py`.

### Redis-parallel branch (unreachable in shipped configs)

`workflow.py` still contains a `_execute_parallel()` branch that routes to `WorkflowExecutor` in `services/execution/executor.py` when Redis is enabled:

- Conductor's decide pattern in `_workflow_decide()` under distributed Redis SETNX locks
- Continuous scheduling via `asyncio.wait(FIRST_COMPLETED)` (`_execute_with_continuous_scheduling` — the only scheduling implementation; the legacy Fork/Join `_execute_parallel_nodes` helper was removed)
- Prefect-style result caching keyed by `hash_inputs()` (defined in `services/execution/models.py`; the cache read/write lives in `services/execution/cache.py`)
- Crash recovery via `RecoverySweeper` with heartbeats
- Dead Letter Queue for failed nodes (`services/execution/dlq.py`)

No shipped configuration sets `REDIS_ENABLED=true`, so this branch is unreachable in practice; treat Temporal -> sequential as the routing contract.

---

## RLM Agent Execution

`rlm_agent` is the agent type that does not use the shared native tool-calling
loop. Its `RLMAgentNode.execute_op` plugin collects the usual connections and
routes to `RLMService` in `services/rlm/`, which owns the recursive REPL
runtime.

The Recursive Language Model pattern replaces the standard tool-calling loop with a Python REPL (`exec()`) where the agent writes code that can call:

- `llm_query(prompt)` - invoke the small model connected to `input-model`
- `rlm_query(prompt)` - recursively invoke the agent itself
- `FINAL(answer)` - signal completion

This yields 81-98% token savings on tool-heavy workflows because the agent can orchestrate multiple LLM calls in a single code block instead of paying the round-trip cost of tool calling.

See [rlm_service.md](rlm_service.md) for the full design.

---

## Architecture Principles

### 1. Isolated Execution Contexts
Each workflow execution has its own `ExecutionContext` - no shared global state between concurrent runs.

```
┌─────────────────────────────────────────────────────────────┐
│                    WorkflowService                           │
│  ┌──────────────┐  ┌──────────────┐  ┌──────────────┐      │
│  │ Execution    │  │ Execution    │  │ Execution    │      │
│  │ Context A    │  │ Context B    │  │ Context C    │      │
│  │ (workflow 1) │  │ (workflow 2) │  │ (workflow 1) │      │
│  └──────────────┘  └──────────────┘  └──────────────┘      │
└─────────────────────────────────────────────────────────────┘
```

### 2. Separation of Concerns
- **Models** (`models.py`): Pure data structures, no business logic
- **Cache** (`cache.py`): Persistence layer abstraction
- **Executor** (`executor.py`): Orchestration logic
- **Recovery** (`recovery.py`): Fault tolerance

### 3. Dependency Injection
Services receive dependencies via constructor, enabling testing and flexibility:

```python
class WorkflowExecutor:
    def __init__(self, cache: ExecutionCache,
                 node_executor: Callable,
                 status_callback: Callable = None):
        self.cache = cache
        self.node_executor = node_executor
        self.status_callback = status_callback
```

### 4. A node result is small, because it is copied many times

Node results are not stored once. One result is written to `node_outputs`
**3x** per store, broadcast **2x** over the status WebSocket, retained in
`StatusBroadcaster._status` for the process lifetime and replayed to every
newly connecting client, aggregated into the workflow result, copied into
**every downstream activity's input**, and — when the node is
`usable_as_tool` — serialized verbatim into an LLM message.

Temporal caps a blob at **2,097,152 B** for activity results *and inputs*, and
warns at 524,288 B. Exceeding the cap fails the activity as `PayloadsTooLarge`
(the SDK core's failure type since temporalio 1.31). It is in
`NON_RETRYABLE_ERROR_TYPES` (1b.26), so whatever produced the payload runs
once; before, an oversized result cost **three attempts**, re-invoking (and
re-billing) the producer each time. Since 2026-12-07 an install that owns its
local Temporal server stores payloads of 256 KiB or more outside history
(External Storage, see [Temporal Architecture](./TEMPORAL_ARCHITECTURE.md#server-management)),
so there the server never sees a result of that size. `BaseNode._check_result_size`
still refuses a node result at the same 2 MiB, because every other copy
listed above remains.

So: **large data lives on disk in the workflow workspace, and the node returns
a reference.** `services/media/` provides that for binary media (`AudioRef`,
`write_audio`, `coerce_file_param`), with an HTTP route for the frontend to
fetch through. A capped inline opt-in is explicitly rejected as a design: it
makes the tool path *sometimes* catastrophic, which is worse than
always-broken because it passes review.

See [media_transport.md](./media_transport.md) for the measurements and the
API.

### 5. Changes that span systems

A change that touches more than one system (the database, Temporal, a
provider) has no shared transaction, so it follows these rules (RFC-0006
§10.1):

- **One local transaction plus an outbox** where possible: write the change
  and the intent to act in one database transaction, and let a worker carry
  the intent out (a workflow save and its Context archive intents).
- **Irreversible effects go last**, after every step that can still fail.
- **A saga only where several systems change**: each step has a
  compensation, and the compensations run last in, first out, each on its
  own (a failed Start, `services/deployment/handlers._undo_failed_start`).
- **An effect that cannot be compensated** (a sent message, a refund) is
  guarded before it happens by an Undo window and a claim at a revision.
  After it, an unclear outcome is reported as `unknown`, never undone by a
  compensating "unsend" (`services/approvals`).
- **An owner's action writes an intent and answers at once**; a deliverer
  applies it (an approved send, Safe Apply's `recover_applies`).

---

## Design Patterns

### 1. Conductor's Decide Pattern

**Source**: Netflix Conductor OSS

The decide pattern is the core orchestration loop. It evaluates current state, finds ready tasks, executes them, and recurses until completion.

```python
async def _workflow_decide(self, ctx: ExecutionContext):
    """Core orchestration loop - Conductor's decide pattern."""
    async with distributed_lock(f"execution:{ctx.execution_id}:decide"):
        # 1. Find nodes ready to execute (dependencies satisfied)
        ready_nodes = self._find_ready_nodes(ctx)

        if not ready_nodes:
            return  # All done or stuck

        # 2. Execute with continuous scheduling -- newly-ready
        #    dependents start as soon as their dependency completes
        await self._execute_with_continuous_scheduling(ctx, ready_nodes)

        # 3. Checkpoint and persist
        await self.cache.save_execution_state(ctx)
```

**Benefits**:
- Single point of orchestration logic
- Distributed lock prevents race conditions
- Natural support for parallel execution
- Easy to add features (retries, timeouts)

### 2. Continuous Scheduling (Temporal/Conductor Pattern)

**Source**: Temporal + Netflix Conductor

Independent nodes execute in parallel, and each completion immediately unlocks its dependents — no layer barrier. `_execute_with_continuous_scheduling` is the only scheduling implementation (the earlier layer-based Fork/Join helper `_execute_parallel_nodes`, which `asyncio.gather()`-ed a whole batch and waited for all of it, was removed as dead code).

```python
async def _execute_with_continuous_scheduling(self, ctx, initial_nodes):
    """When any node completes, immediately start newly-ready dependents."""
    task_to_node = {
        asyncio.create_task(self._execute_node_with_caching(ctx, n)): n
        for n in initial_nodes
    }

    while task_to_node:
        done, _ = await asyncio.wait(task_to_node, return_when=asyncio.FIRST_COMPLETED)
        for task in done:
            node = task_to_node.pop(task)
            # ... record result, then start any newly-ready dependents
            for ready in self._find_ready_nodes(ctx):
                task_to_node[asyncio.create_task(
                    self._execute_node_with_caching(ctx, ready))] = ready
```

**DAG Layer Computation** (Kahn's Algorithm):

```
Layer 0: [Start]           ← No dependencies
Layer 1: [A, B, C]         ← Depend only on Start (parallel)
Layer 2: [D]               ← Depends on A and B
Layer 3: [E, F]            ← Depend on D (parallel)
Layer 4: [End]             ← Depends on E and F
```

### 3. Prefect-Style Task Caching

**Source**: Prefect 3.0 Task Caching

Results are cached by hashing inputs, enabling idempotent execution.

```python
async def _execute_node_with_caching(self, ctx, node, enable_caching):
    # Generate cache key from inputs
    inputs = self._gather_node_inputs(ctx, node.node_id)

    if enable_caching:
        # Check cache first
        cached = await self.cache.get_cached_result(
            ctx.execution_id, node.node_id, inputs
        )
        if cached:
            node.status = TaskStatus.CACHED
            return cached

    # Execute and cache result
    result = await self.node_executor(...)

    if enable_caching and result.get("success"):
        await self.cache.set_cached_result(
            ctx.execution_id, node.node_id, inputs, result
        )

    return result
```

**Cache Key Generation**:

```python
def hash_inputs(inputs: Dict[str, Any]) -> str:
    """Create deterministic hash of inputs for cache key."""
    # Sort keys for determinism
    sorted_json = json.dumps(inputs, sort_keys=True, default=str)
    return hashlib.sha256(sorted_json.encode()).hexdigest()[:16]

def generate_cache_key(execution_id: str, node_id: str, inputs: Dict) -> str:
    """Generate full cache key."""
    input_hash = hash_inputs(inputs)
    return f"result:{execution_id}:{node_id}:{input_hash}"
```

### 4. State Machine Pattern

**Source**: Standard FSM + Conductor TaskStatus

Tasks and workflows follow explicit state machines:

```
TaskStatus State Machine:
                    ┌─────────────────┐
                    │     PENDING     │
                    └────────┬────────┘
                             │ schedule
                    ┌────────▼────────┐
                    │    SCHEDULED    │
                    └────────┬────────┘
                             │ start
          ┌──────────────────▼──────────────────┐
          │               RUNNING               │
          └──┬──────────┬──────────┬──────────┬─┘
             │          │          │          │
        complete    cache hit    fail      cancel
             │          │          │          │
    ┌────────▼───┐ ┌────▼────┐ ┌──▼───┐ ┌───▼─────┐
    │ COMPLETED  │ │ CACHED  │ │FAILED│ │CANCELLED│
    └────────────┘ └─────────┘ └──────┘ └─────────┘

WorkflowStatus State Machine:
    PENDING → RUNNING → COMPLETED
                ↓           ↓
              PAUSED      FAILED
                ↓           ↓
            CANCELLED ←────┘
```

### 5. Distributed Locking

**Source**: Redis SETNX pattern

Prevents concurrent decide operations on the same execution:

```python
@asynccontextmanager
async def distributed_lock(self, lock_name: str, timeout: int = 60):
    """Acquire distributed lock using Redis SETNX."""
    lock_key = f"lock:{lock_name}"
    lock_token = str(uuid.uuid4())

    # Try to acquire lock
    acquired = await self.cache.redis.set(
        lock_key, lock_token,
        nx=True,  # Only set if not exists
        ex=timeout  # Auto-expire after timeout
    )

    if not acquired:
        raise TimeoutError(f"Could not acquire lock: {lock_name}")

    try:
        yield
    finally:
        # Release lock (only if we own it)
        current = await self.cache.redis.get(lock_key)
        if current == lock_token:
            await self.cache.redis.delete(lock_key)
```

### 6. Event Sourcing (Partial)

**Source**: Event Sourcing pattern + Redis Streams

All state changes are recorded as immutable events:

```python
# Event types
EVENT_TYPES = [
    "workflow_started",
    "node_started",
    "node_completed",
    "node_failed",
    "node_cached",
    "workflow_completed",
    "workflow_failed",
    "workflow_cancelled"
]

# Store event
await cache.add_event(execution_id, "node_completed", {
    "node_id": node.node_id,
    "execution_time": duration,
})

# Events stored in Redis Stream
# Key: execution:{id}:events
# Enables: replay, debugging, audit trail
```

### 7. Heartbeat Pattern

**Source**: Conductor + Distributed Systems

Running nodes send periodic heartbeats for crash detection:

```python
# During execution
await cache.update_heartbeat(execution_id, node_id)

# Recovery sweeper checks
for node_id, node_exec in ctx.node_executions.items():
    if node_exec.status == TaskStatus.RUNNING:
        last_heartbeat = await cache.get_heartbeat(execution_id, node_id)

        if time.time() - last_heartbeat > HEARTBEAT_TIMEOUT:
            # Node is stuck - trigger recovery
            needs_recovery = True
```

### 8. Adapter Pattern

**Source**: Gang of Four

Bridges new executor to existing node handlers without modification:

```python
async def _node_executor_adapter(self, node_id, node_type, parameters, context):
    """Adapter bridges WorkflowExecutor to existing execute_node()."""
    return await self.execute_node(
        node_id=node_id,
        node_type=node_type,
        parameters=parameters,
        nodes=context.get("nodes"),
        edges=context.get("edges"),
        session_id=context.get("session_id"),
        execution_id=context.get("execution_id"),
    )
```

---

## Redis Key Schema

```
# Execution State (HASH)
execution:{id}:state
  - status: WorkflowStatus
  - workflow_id: string
  - session_id: string
  - started_at: timestamp
  - completed_at: timestamp
  - current_layer: int
  - checkpoints: JSON array

# Node States (HASH)
execution:{id}:nodes
  - {node_id}: JSON(NodeExecution)

# Node Outputs (HASH)
execution:{id}:outputs
  - {node_id}: JSON(output data)

# Result Cache (STRING with TTL)
result:{execution_id}:{node_id}:{input_hash}
  - JSON(cached result)
  - TTL: 3600 seconds

# Event History (STREAM)
execution:{id}:events
  - Immutable append-only log
  - Fields: event_type, timestamp, data

# Heartbeats (STRING with TTL)
heartbeat:{execution_id}:{node_id}
  - timestamp
  - TTL: 60 seconds

# Distributed Locks (STRING with TTL)
lock:execution:{id}:decide
  - lock_token (UUID)
  - TTL: 60 seconds

# Active Executions (SET)
executions:active
  - Set of execution_ids currently running
```

---

## Data Models

### ExecutionContext

```python
@dataclass
class ExecutionContext:
    """Isolated state for a single workflow execution."""

    # Identity
    execution_id: str          # Unique ID (auto-generated)
    workflow_id: str           # Workflow definition ID
    session_id: str            # User session

    # State
    status: WorkflowStatus     # Current workflow status
    node_executions: Dict[str, NodeExecution]  # Per-node state
    outputs: Dict[str, Any]    # Node outputs for template resolution

    # Workflow Definition (immutable during execution)
    nodes: List[Dict]          # Node definitions
    edges: List[Dict]          # Edge definitions

    # Execution Progress
    execution_order: List[str] # Topological order (flat list)
    current_layer: int         # Current layer index
    checkpoints: List[str]     # Completed node IDs

    # Timing
    created_at: float
    updated_at: float
    started_at: Optional[float]
    completed_at: Optional[float]

    # Errors
    errors: List[Dict]         # Error records
```

The per-workflow workspace directory (`<DATA_DIR>/workspaces/<workflow_slug>/`, Wave 14 — keyed by the human-readable slug, not the UUID id; see CLAUDE.md "Workflow Naming") is **not** a field on `ExecutionContext`. `WorkflowService` resolves it and injects `workspace_dir` into the execution context dict that node handlers receive (`services/workflow.py`).

### NodeExecution

```python
@dataclass
class NodeExecution:
    """State for a single node within an execution."""

    node_id: str
    node_type: str
    status: TaskStatus

    # Execution details
    input_hash: str            # For cache key
    output: Dict[str, Any]
    error: str

    # Timing
    started_at: float
    completed_at: float

    # Retry tracking (future)
    retry_count: int = 0
```

---

## Execution Flow

```
┌─────────────────────────────────────────────────────────────────────┐
│                         execute_workflow()                           │
└────────────────────────────────┬────────────────────────────────────┘
                                 │
                                 ▼
┌─────────────────────────────────────────────────────────────────────┐
│  1. Create ExecutionContext                                          │
│     - Generate unique execution_id                                   │
│     - Initialize node_executions (all PENDING)                       │
│     - Compute execution layers (DAG analysis)                        │
└────────────────────────────────┬────────────────────────────────────┘
                                 │
                                 ▼
┌─────────────────────────────────────────────────────────────────────┐
│  2. Persist Initial State                                            │
│     - Save to Redis: execution:{id}:state                           │
│     - Add to executions:active set                                   │
│     - Emit workflow_started event                                    │
└────────────────────────────────┬────────────────────────────────────┘
                                 │
                                 ▼
┌─────────────────────────────────────────────────────────────────────┐
│  3. workflow_decide() Loop                                           │
│     ┌─────────────────────────────────────────────────────────────┐ │
│     │  a. Acquire distributed lock                                 │ │
│     │  b. Find ready nodes (deps satisfied)                        │ │
│     │  c. Execute batch (parallel if multiple)                     │ │
│     │  d. Update node states                                       │ │
│     │  e. Checkpoint to Redis                                      │ │
│     │  f. Release lock                                             │ │
│     │  g. Recurse until no ready nodes                             │ │
│     └─────────────────────────────────────────────────────────────┘ │
└────────────────────────────────┬────────────────────────────────────┘
                                 │
                                 ▼
┌─────────────────────────────────────────────────────────────────────┐
│  4. Finalize                                                         │
│     - Set final workflow status                                      │
│     - Remove from executions:active                                  │
│     - Emit workflow_completed/failed event                           │
│     - Return results                                                 │
└─────────────────────────────────────────────────────────────────────┘
```

---

## Recovery Mechanism

### Crash Detection

```
┌─────────────────────────────────────────────────────────────────────┐
│                      RecoverySweeper (Background)                    │
│                                                                      │
│  Every 60 seconds:                                                   │
│  1. Get all execution IDs from executions:active                     │
│  2. For each execution:                                              │
│     a. Load state from Redis                                         │
│     b. Check if already complete → remove from active                │
│     c. Find RUNNING nodes                                            │
│     d. Check heartbeat age                                           │
│        - If > 5 minutes → mark as stuck                              │
│  3. Trigger recovery callback for stuck executions                   │
└─────────────────────────────────────────────────────────────────────┘
```

### Startup Recovery

```python
async def scan_on_startup(self) -> List[str]:
    """Find executions that need recovery on server restart."""
    needs_recovery = []

    for execution_id in await cache.get_active_executions():
        ctx = await cache.load_execution_state(execution_id)

        if ctx.status == WorkflowStatus.RUNNING:
            age = time.time() - ctx.updated_at
            if age > HEARTBEAT_TIMEOUT:
                needs_recovery.append(execution_id)

    return needs_recovery
```

---

## Thread Safety

### Cross-Thread Event Dispatch

Historical pattern (Wave 15 note): APScheduler thread-pool callbacks were
the original motivation; APScheduler was retired in Wave 15.2 and the
Redis-Streams `dispatch_async` sibling in Wave 15.3. `event_waiter`
still captures the main loop at startup (`capture_main_loop()` in
`main.py`) so any future thread-context caller can hop onto it with
`asyncio.run_coroutine_threadsafe(...)`; every production caller today
runs on the main event loop and uses the sync `dispatch()` directly.

---

## Configuration

### Deployment Settings

```python
_deployment_settings = {
    "delay_between_runs": 1.0,      # Seconds between iterations
    "stop_on_error": False,          # Stop on first error
    "max_iterations": 0,             # 0 = unlimited
    "use_parallel_executor": True    # Use new parallel engine
}
```

### Execution Toggle

```python
# services/workflow.py — Temporal first, then the (unreachable) Redis branch, then sequential
if use_temporal and self._temporal_executor is not None:
    return await self._execute_temporal(...)
# use_temporal with no executor logs an ERROR (silent fallthrough looked like success)
if use_parallel and self.settings.redis_enabled:
    return await self._execute_parallel(...)
return await self._execute_sequential(...)
```

All three return the same Run fields, which the editor's Run dialog reads: `errors`, `error` (the first failure's message), `total_nodes` and `completed_nodes`. See [Temporal Architecture → The run result](./TEMPORAL_ARCHITECTURE.md#4-the-run-result).

---

## Comparison: Before vs After

| Aspect | Sequential (Before) | Parallel (After) |
|--------|---------------------|------------------|
| Execution | BFS traversal, one-by-one | DAG layers, concurrent |
| State | In-memory only | Redis-persisted |
| Recovery | None (lost on crash) | Automatic via sweeper |
| Idempotency | None | Input-hashed caching |
| Concurrency | Global flag blocks | Isolated contexts |
| Locking | None | Distributed Redis locks |
| Events | None | Redis Streams |

---

## Implemented Features

### Runtime Conditional Branching (conditions.py)
Edge conditions are evaluated at runtime using Prefect-style dynamic branching:
- 19 operators (the `OPERATORS` table in `conditions.py`): eq, neq, gt, lt, gte, lte, contains, not_contains, exists, not_exists, is_empty, is_not_empty, matches, in, not_in, starts_with, ends_with, is_true, is_false
- Supports nested field access via dot notation (e.g., `result.status`)
- AND/OR condition groups with recursive evaluation

### Dead Letter Queue (dlq.py)
Failed nodes (after all retries exhausted) are stored for inspection and replay:
- `DLQHandler` - Active handler storing failed nodes with full context
- `NullDLQHandler` - No-op handler when DLQ disabled (Null Object pattern)
- WebSocket handlers: `get_dlq_entries`, `get_dlq_entry`, `replay_dlq_entry`, `remove_dlq_entry`, `purge_dlq`, `get_dlq_stats`

### Temporal Distributed Execution (Optional)
When `TEMPORAL_ENABLED=true`, each node executes as an independent Temporal activity:
- Per-node retry (3 attempts by default; plugin `retry_policy` wins) and a 24 h `start_to_close` ceiling (`_NODE_ACTIVITY_START_TO_CLOSE`); liveness is the 30 s heartbeat against a 2 min `heartbeat_timeout`
- Horizontal scaling across worker pool
- FIRST_COMPLETED pattern for dependency resolution
- Connection pooling for WebSocket activity execution

---

## Future Enhancements

### Planned
1. **Sub-Workflows** - Execute workflow as a node
2. **Metrics** - Prometheus integration
3. **Workflow Versioning** - Track definition versions

### Potential
1. **Distributed Workers** - Redis Streams consumer groups
2. **Priority Queues** - Task prioritization

---

## References

- **Netflix Conductor**: [Architecture](https://conductor-oss.github.io/conductor/devguide/architecture/index.html)
- **Prefect 3.0**: [Task Caching](https://docs.prefect.io/v3/develop/task-caching)
- **Redis Streams**: [Consumer Groups](https://redis.io/docs/data-types/streams/)
- **Kahn's Algorithm**: [Topological Sort](https://en.wikipedia.org/wiki/Topological_sorting#Kahn's_algorithm)
- **Event Sourcing**: [Martin Fowler](https://martinfowler.com/eaaDev/EventSourcing.html)
