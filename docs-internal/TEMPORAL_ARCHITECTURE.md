# Temporal Distributed Node Execution Architecture

> **Current control contract:** [Temporal workflow control](temporal-workflow-control.md)
> defines generation ownership, acknowledged Stop/Resume, Reset, and recovery.
> This document describes execution, Activity dispatch, worker routing, and
> continuation. The [original execution-engine RFC](ARCHIVE/temporal-execution-engine-rfc.md)
> is historical design context; use the current docs and implementation for behavior.
> [Temporal production practices](temporal_production_practices.md) compares this
> implementation with Pydantic AI's Temporal guide and lists the queued fixes.

<!-- architecture-suite:start -->
## Architecture diagrams

Source baseline: `56f0b397`. [Complete diagram suite](../docs/diagrams/architecture/README.md).

**Distributed deployment — Current implementation.**

[![Distributed deployment (Current implementation)](../docs/diagrams/architecture/03-distributed-deployment-v1.png)](../docs/diagrams/architecture/03-distributed-deployment-v1.png)

[Editable Mermaid](../docs/diagrams/architecture/03-distributed-deployment.mmd) · [Source evidence and limitations](../docs/diagrams/architecture/03-distributed-deployment.brief.md)

Related views: [Local runtime](../docs/diagrams/architecture/02-local-runtime.brief.md) · [Workflow execution](../docs/diagrams/architecture/05-workflow-execution.brief.md) · [Deployment and events](../docs/diagrams/architecture/10-deployment-events.brief.md) · [Persistence and secrets](../docs/diagrams/architecture/12-persistence-secrets.brief.md).

<!-- architecture-suite:end -->

## Overview

Executable workflow nodes run as **Temporal Activities** or, for supported agents,
child Workflows. Each receives its own execution context, enabling distributed
workers to run independent steps. The orchestrator dispatches in one of four
ways depending on the run's recorded runtime and frozen settings flags:

| Dispatch | Trigger | Use case |
|---|---|---|
| **Pi Coding Agent child** (`PiCodingAgentWorkflow`) | Recorded `pi_harness_version=1` for `coding_agent` | New Coding executions use the pinned Pi SDK through a private maintenance driver. Model/tool effects remain native leaf Activities. This dispatch takes precedence over the general agent/per-type flags; absent markers retain native execution. |
| **Legacy single activity** (`execute_node_activity`) | `TEMPORAL_PER_TYPE_DISPATCH=false` | Every node routed through one dispatcher activity. WebSocket round-trip back to the FastAPI server. Stable since Wave 11; kept as the fallback path. |
| **Per-type activity** (`node.{type}.v{version}`) | `TEMPORAL_PER_TYPE_DISPATCH=true` (production default) | Each plugin gets its own Activity definition. Graph dispatch applies plugin retry and, with the frozen worker-pool flag on, `cls.task_queue`. Ordinary graph timeout/heartbeat remain 24 h / 2 min; Workspace-task patches use plugin values. Version 1 agent-tool dispatch records and uses all declared Activity policies. |
| **Agent-as-child-workflow** (`AgentWorkflow`) | `TEMPORAL_AGENT_WORKFLOW_ENABLED=true` | Agent types in `AGENT_WORKFLOW_TYPES` in `services/temporal/workflow.py` run as child Workflows. Each LLM turn and ordinary tool call is a regular Activity; direct delegations can start attached agent children and Task Manager assignments start detached runners. |

The reusable-agent protocol adds an ownership layer over these execution paths.
New job leads and spawned teammates run through `AgentInstanceSessionWorkflow`;
its native/Pi turns use the existing agent Workflows, and its opaque turns use
the direct `agent.instance.execute` Activity. See [Reusable agent sessions](#reusable-agent-sessions-protocol-1).

`rlm_agent`, `claude_code_agent`, and `codex_agent` are excluded from AgentWorkflow.
Their internal completion or CLI loops remain opaque to Temporal. Outside an
instance session they retain the ordinary whole-node Activity routing selected
by the recorded flags. Inside a session, Claude resumes its persisted session
UUID, Codex explicitly resumes its persisted thread ID, and RLM replays the
instance conversation into a fresh completion; RLM's REPL variables are ephemeral.
Missing CLI continuation state blocks continuation rather than silently opening
a fresh session. The authoritative native type list is `AGENT_WORKFLOW_TYPES` in
`services/temporal/workflow.py`.

**CLI-agent parameter validation.** `MachinaWorkflow` takes the node's `node_data` from `parameter_snapshot[node_id]` when a snapshot is present. Both the legacy WebSocket dispatcher and `BaseNode.as_activity()` pass those supplied values to the shared executor. `NodeExecutor` merges saved settings with supplied fields taking precedence, then validates the plugin's Params; the plugin validates again before its operation runs. Claude Code and Codex both convert saved `tasks=null` and `allowed_credentials=null` into empty lists at this boundary. Existing saved settings and captured Activity payloads therefore work without rewriting deployment history. See the [Codex node contract](node-logic-flows/specialized_agents/codex_agent.md) for its prompt fallback and validation tests. This is the node's own parameter boundary: the CLI per-type wrapper does not automatically forward the complete parameter snapshot for connected-node reads, so it does not establish full snapshot isolation for those settings.

**Routing snapshot (`_temporal_routing_v1`).** The three dispatch flags — `TEMPORAL_PER_TYPE_DISPATCH`, `TEMPORAL_AGENT_WORKFLOW_ENABLED` and `TEMPORAL_WORKER_POOL_ENABLED` (which picks the task queue) — are read once by whoever starts the run and frozen into the workflow input under `_temporal_routing_v1` (`services/temporal/executor.py::capture_temporal_routing_input`). `TemporalExecutor.execute_workflow` captures them per run; `DeploymentManager` captures them when it registers a push/poll listener or creates a cron Schedule, and the listener hands the same snapshot to every run it spawns. `MachinaWorkflow.run` dispatches only from that snapshot (`_frozen_routing_from_input`) and never re-reads `Settings`, so changing a flag affects runs started, and triggers registered, afterwards — never a run already in flight. An input without a snapshot (or with an unknown version) gets `_SAFE_FROZEN_ROUTING`: agent workflow and per-type dispatch on, worker pool off. Locked by `tests/temporal/test_frozen_routing.py`.

**Coding runtime admission.** New generations and invocations also freeze the
internal Pi marker before preparation. Restored native generations retain their
absence of that marker through Temporal retries and in-process fallback paths.
Pi requires Temporal and never silently falls back after a failure. Its mandatory
`coding-pi-driver` worker has independent capacity even when
`TEMPORAL_WORKER_POOL_ENABLED=false` routes other activities to the manager
worker; parents park their SDK driver while nested children or durable task
waits are pending. Standalone workers initialize the shared native compactor
before polling. See [Pi Coding Agent](pi_coding_agent.md) for protocol, checkpoint,
distribution and validation details.

**Pi instance message wire (`pi-instance-message-wire-v1`).** Before each model
step, `PiCodingAgentWorkflow` evaluates this marker when the transcript holds a
compact text message (only `role`, `content` and an optional `ts`, as an agent
instance's inbox and chat text are stored). With the marker, those messages are
expanded in place to the MessageWire form, keeping the Context timestamp; a
history without it keeps them compact, so recorded Pi updates and checkpoints
replay against their original digest. A step with no compact message does not
evaluate the marker. It is not in `DORMANT_PATCHES`, so it records at once.

**Pi cancellation (`pi-sticky-workflow-cancellation-v1`).** An activity
cancelled with `WAIT_CANCELLATION_COMPLETED` can still return a normal result,
so a Pi run checks for a cancellation request itself
(`services/temporal/pi_control.py::raise_if_pi_cancelled`): around each
activity that goes through `execute_pi_activity` (the model step in
`PiCodingAgentWorkflow`, and the plugin tool activities that
`AgentWorkflow._execute_plugin_tool_activity` runs for a Pi run), in
`PiDescendantExecutionControl.wait_until_running`, after the driver stops or
parks, and before a Continue-As-New. Once the workflow has a cancellation
request, the check raises `CancelledError`. The marker is evaluated only after
such a request, and a history without it does not raise, so it replays as
recorded; the activities themselves (types, arguments, ids) are unchanged. It
is not in `DORMANT_PATCHES`, so it records at once. Its identity entry is in
`tests/temporal/fixtures/workflow_identities.json`.

**Pi assistant validation (`pi-ready-awaits-model-receipt-v1`).** A driver's
`assistant_ready` Update can reach `PiCodingAgentWorkflow` in the same workflow
task as the model step's result. The SDK starts Update handlers before it
resolves Activities, so the handler compared the host's validations with calls
the step had not recorded yet and rejected them (`PiProtocolConflict`), which
ended the run ([errors.md](errors.md) #51). When the request belongs to the
current turn and driver and the turn's model operation is still pending, the
handler now waits for the receipt, a fence or a cancellation request before it
compares. The marker is evaluated only in that case, and a history without it
rejects as recorded. It is not in `DORMANT_PATCHES`, so it records at once. Its
identity entry is in `tests/temporal/fixtures/workflow_identities.json`.

**Browser tools on browser agents only (`browser-agent-only-tools-v1`).** Only
a Browser AI Agent may hold the Browser tool
(`services/agent_bindings.agent_can_bind_tool`). `AgentWorkflow` drops a
Browser tool from any other agent's prepared, refreshed or carried tool list
(`_admitted_tools`), and on a Continue-As-New resume such an agent releases the
browser leases it inherited for the carried task (`_release_browser_task`,
the `browser_tasks.release` activity). Both happen only behind this marker,
which is evaluated only when a tool would be dropped or such a lease exists; a
history without it keeps the tools and leases as recorded. It is not in
`DORMANT_PATCHES`, so it records at once. Its identity entry is in
`tests/temporal/fixtures/workflow_identities.json`.

**Browser owner routing (`browser_routing_version: 1`).** Distributed starts
also capture server-resolved `browser_bindings`, including profile, principal,
owner, runtime epoch and physical queue. The Browser queue overrides the
general pool switch, including when `TEMPORAL_WORKER_POOL_ENABLED=false`.
Only the registered backend owner consumes it; generic orchestration workers
exclude Browser Activities. Ordinary Browser nodes and native Browser Agent
tools share this path. Preparation can associate a new profile with an already
registered configured backend, but cannot register an orchestration worker as
a browser owner. Missing registrations fail admission; unavailable existing
owners keep their assignment. [Deployment and recovery](browser_agent_deployment.md)
defines the PostgreSQL, shared storage and external Temporal prerequisites.

## Execution Routing & Running

`WorkflowService.execute_workflow` routes each run (`server/services/workflow.py`):

1. If `TEMPORAL_ENABLED=true` and Temporal is configured → `_execute_temporal()` (the distributed path documented in this file).
2. Else → `_execute_sequential()` (single-threaded fallback).

(The Redis-backed `_execute_parallel()` branch still exists in the facade but is unreachable in all shipped configs — no shipped configuration enables Redis — so the effective routing is Temporal → sequential.)

**Running with Temporal** — the Temporal server and the embedded worker start automatically with every launch script:

```bash
company start            # Starts the app; the backend lifespan starts the Temporal dev server when TEMPORAL_ENABLED
company dev              # Starts Temporal server + all services (dev mode)
company stop             # Stops all services including Temporal
```

(`bun run start` / `bun run dev` / `bun run stop` are thin wrappers over the same `company` verbs.)

The embedded Temporal worker runs **inside the Python backend**, not as a separate process. `main.py` only schedules `run_temporal_lifecycle` (task `temporal-init`); [services/temporal/lifecycle.py](../server/services/temporal/lifecycle.py) `_start_execution_engine` creates the `TemporalWorkerManager` and then the `TemporalWorkerPool`.

**Standalone worker** (distributed mode only, for horizontal scaling — add more pollers against the same task queue):

```bash
cd server
DISTRIBUTED_MODE=true python -m services.temporal.worker
```

This invokes `run_standalone_worker()` from `services/temporal/worker.py`, which polls the backend's own
`TEMPORAL_TASK_QUEUE` in its `TEMPORAL_NAMESPACE`. It also starts the chat relay
(`services/chat/relay.py`): the worker has no sockets of its own, so the chat run events and the `chat.updated` /
`approval_lifecycle` broadcasts its activities make go to the backend over `/ws/internal`
([Chat Protocol → Standalone workers](./chat_protocol.md#standalone-workers)). Other broadcasts from its activities
(node status, agent progress) still reach only its own process. Run as a module, it configures logging like the
backend (`configure_logging`), including the filters on the SDK's loggers: a failed workflow task, which the SDK logs
at WARNING, is raised to ERROR (`core/logging.WorkflowTaskFailureFilter`), because it fails again on every retry
until the code changes (see "A bug in workflow code fails the task" under the months-long durability contract below).

## System Architecture

```
                TEMPORAL SERVER (port TEMPORAL_FRONTEND_GRPC_PORT)
                                  |
              Task Queue: machina-tasks  (workflows + framework activities)
  +---------------------------------------------------------------+
  |  Workflow: MachinaWorkflow (orchestrator only)                |
  |  - Parses graph structure from React Flow                     |
  |  - Filters config nodes (tools, memory, services)             |
  |  - Resolves activity per node (legacy / per-type / agent-wf)  |
  |  - Per-type activities carry task_queue=cls.task_queue        |
  |    (Wave 16; TEMPORAL_WORKER_POOL_ENABLED, default on)        |
  |  - Schedules activities (FIRST_COMPLETED pattern)             |
  |  - Collects results and routes outputs to dependent nodes     |
  +---------------------------------------------------------------+
                                  |
          Activity / child-workflow scheduling (routed by queue)
                                  |
   machina-tasks        specialised queues (TemporalWorkerPool)
        |            ai-heavy   code-exec   browser   rest-api  ...
  +-----------+     +--------+  +--------+  +-------+  +-------+
  | Manager   |     | Pool   |  | Pool   |  | Pool  |  | Pool  |
  | worker    |     | worker |  | worker |  | worker|  | worker|
  | (wf tasks |     | aiAgent|  | python |  |browser|  | gmail |
  | + legacy  |     | chatA  |  | js/ts  |  |       |  | brave |
  | dispatch  |     | deepA  |  |        |  |       |  | ...   |
  | + AgentWf)|     +--------+  +--------+  +-------+  +-------+
  +-----------+          |           |          |          |
        +----------------+-----------+----------+----------+
                           |
                           v
                   In-process call (F4.A) OR
                   WebSocket round-trip (legacy)
                   +----------------+
                   | OpenCompany      |
                   | workflow_svc   |
                   +----------------+
```

## Key Architecture Principles

### 1. External Work = Independent Activity

Ordinary nodes and the external steps of agent child Workflows run as Activities with:
- **Own context** - No shared mutable state between nodes
- **Own retry policy** - Plugin declarations take precedence over ordinary defaults. Agent LLM steps use unlimited transient retries; a declared one-attempt tool keeps that policy.
- **Own timeout** - Ordinary graph dispatch uses a 24 h ceiling and 2-minute heartbeat; Workspace-task nodes and agent-tool dispatch consume plugin values. Different Activities can progress independently.
- **Own worker** - Can execute on any available worker in the cluster

### 2. Workflow = Pure Orchestrator

The workflow ONLY orchestrates:
- Parses the graph structure from React Flow nodes/edges
- Filters out config nodes (tools, memory, model configs)
- Determines execution order based on dependencies
- Schedules activities using FIRST_COMPLETED pattern
- Collects results and routes outputs to dependent nodes

Provider requests, tool execution, database access, and external effects happen
in Activities. Workflow code owns deterministic scheduling, admission gates,
result bookkeeping, and durable continuation.

### 3. Context Passing (Immutable)

Each node receives an immutable context snapshot:

```python
context = {
    "node_id": "1:aiAgent:1",
    "node_type": "aiAgent",
    "node_data": {
        "model": "gpt-4",
        "prompt": "{{chattrigger.message}}",
        "systemMessage": "You are a helpful assistant"
    },
    "inputs": {  # Outputs from upstream nodes
        "1:chatTrigger:1": {"message": "Hello", "timestamp": "..."},
    },
    "workflow_id": "1",                              # Backend-allocated application identity
    "workflow_slug": "AI_Assistant_1",                  # Human-readable, used for Temporal child IDs
    "session_id": "session-xyz",
    "execution_id": "1:execution:1",             # Application execution identity; distinct from
                                                  # Temporal Workflow ID and Temporal Run ID
    "nodes": [...],  # Full list for tool/memory detection
    "edges": [...],  # Full list for tool/memory detection
}
```

## Cooperative generation Stop and Resume

New generations record `resource_manifest.execution_control_version=1` and
propagate that protocol in their Workflow input. The version is a generation
contract, independent of routing flags. Existing generations keep their prior
command paths; deployment of new code does not silently give old histories the
stronger acknowledgement guarantee.

Stop means **finish admitted work, retain its result, and wait before the next
action**. For a model response with tools A and B, Stop during A lets A finish
and records its result; B stays pending. Resume admits B from the existing
continuation. The model response and A are not explicitly scheduled again.
Already-admitted parallel work drains concurrently under its original retry
policies. Controller events remain queued while stopped.

`services/temporal/execution_control.py::ExecutionControl` holds the revision,
pause posture, producer hold, active-action count, and pending child-start
count in Workflow state. Owners expose completed `set_control_state` and
`wait_for_checkpoint` Updates and a read-only `execution_control_status` Query.
Initialization binds the input before early handlers can run; pure validators
reject malformed or wrong-generation/chain requests before acceptance. The
helper does not intercept SDK commands: callers use admission gates at their
existing scheduling boundaries.

The boundary accounting is deliberate:

| Work | Admission and acknowledgement |
|---|---|
| Model request, ordinary node/tool, polling fetch, compaction, tool refresh | Gate before scheduling; count admitted work through result consumption and its normal bookkeeping. |
| Child Workflow start | Gate and count until Temporal acknowledges the start, allowing complete native child enumeration afterward. |
| Child result or subagent-permit wait | Excluded from local drain count; the child is controlled separately and a waiting parent must not block Stop. |
| Control enrollment, checkpoint waits, maintenance | Excluded from business-work drain; completed results can still be recorded while stopped. |

The generation controller records only **independent roots**: graph runs,
cron/job roots, and detached `DelegatedTaskWorkflow` runners that can outlive
their parent. Roots enroll through an acknowledged controller Update before
business work; a regular maintenance Activity bridges Workflow code to the
Temporal client because Workflows cannot directly send Updates. Attached
agent children inherit the scope and are discovered from native execution
descriptions. There is no SQL participant registry, recurring participant
heartbeat, or separate checkpoint store.

`services/deployment/execution_control.py::transition_generation` first holds
controller producers and fences every reachable Workflow, then waits for
their checkpoint acknowledgements. Setters acknowledge already-admitted child
starts before the next Describe call. It reconciles new root registrations
until the controller membership epoch is stable. `pausing` means Stop has been
requested; `paused` is published only after admitted business work and
bookkeeping settle throughout that topology. A request timeout leaves
`pausing` for reconciliation and does not cancel the draining Activity.

Resume publishes a newer intent with producers held, releases existing
descendants and independent roots, reconciles membership, and releases the
controller producers last. Local collectors and schedules reopen through the
generation control handler. Revisions prevent delayed enrollment replies or
stale control messages from overriding newer intent. Control uses current
Workflow-ID handles with first-execution-chain checks, so continue-as-new
Run-ID changes remain addressable and reused IDs cannot control another chain.
An unexpectedly lost version 1 controller fails closed; an empty replacement
root map cannot prove a generation is safely resumable.

`rlm_agent`, `claude_code_agent`, and `codex_agent` remain whole-node
Activities. Stop waits for the admitted Activity, including its internal tool
work, to settle. It does not suspend the CLI or REPL between
internal calls. Direct Workspace tasks and separately approved sends have
their own execution ownership; generation Stop does not control those
independent executions.

Heartbeats provide liveness and cancellation/progress information when an
Activity implements that contract. A heartbeat status string cannot checkpoint
an opaque request or process session. We use regular Activities for provider
and tool work, preserving retries, heartbeats, and worker routing. The
[Long-running Activity pattern](https://docs.temporal.io/design-patterns/long-running-activity)
explains those contracts; [Resumable Activity](https://docs.temporal.io/design-patterns/resumable-activity)
addresses retrying a failed Activity after corrective input, which is a
different operation from releasing this suspended continuation. The
[Python messaging guide](https://docs.temporal.io/develop/python/workflows/message-passing)
defines the Signal/Update/Query acknowledgement and handler rules used here.

Stop can remain `pausing` during a persistent provider outage because
`LLM_STEP_RETRY` intentionally has no attempt limit. A worker loss or ambiguous
external effect before Temporal records completion can still trigger an
Activity retry according to the tool's policy; external-effect deduplication
belongs to the tool's idempotency contract. Resume does not promise exactly-once
delivery to external systems.

For API shapes, chat lifecycle, recovery, and verification, see
[Temporal workflow control](temporal-workflow-control.md) and
[Chat protocol](chat_protocol.md).

## Execution Flow

### 1. Workflow Receives Request

```
OpenCompany Server
       |
       v execute_workflow()
TemporalExecutor
       |
       v client.execute_workflow()
Temporal Server
       |
       v schedules workflow task
MachinaWorkflow.run()
```

### 2. Workflow Orchestrates Nodes (FIRST_COMPLETED Pattern)

```python
# 1. Filter config nodes
exec_nodes, exec_edges = self._filter_executable_graph(nodes, edges)

# 2. Build dependency graph
deps, node_map = self._build_dependency_maps(exec_nodes, exec_edges)

# 3. Handle pre-executed triggers
for node in exec_nodes:
    if node.get("_pre_executed"):
        completed.add(node["id"])

# 4. Continuous scheduling loop
while True:
    ready = self._find_ready_nodes(deps, completed, running, node_map)

    for node_id in ready:
        node_type = node_map[node_id].get("type", "unknown")

        # Safety: auto-complete trigger nodes that weren't pre-executed
        if node_type in TRIGGER_NODE_TYPES and not node.get("_pre_executed"):
            completed.add(node_id)
            continue

        # F4.A: resolve to per-type name + queue when the run's frozen
        # routing snapshot has the flag on, else fall back to the legacy
        # single dispatcher. (Simplified: the real loop calls
        # _resolve_dispatch(..., routing_snapshot=frozen_routing), which
        # also picks the AgentWorkflow child path.)
        activity_name, activity_queue = self._resolve_activity(
            node_type,
            per_type_dispatch_enabled=frozen_routing["per_type_dispatch_enabled"],
            worker_pool_enabled=frozen_routing["worker_pool_enabled"],
        )
        start_kwargs = dict(
            args=[context],
            activity_id=node_id,
            # Heartbeat is the liveness mechanism; start_to_close only
            # bounds a single legitimate step (24h; unconditional, no
            # workflow.patched marker).
            start_to_close_timeout=_NODE_ACTIVITY_START_TO_CLOSE,
            heartbeat_timeout=timedelta(minutes=2),
            retry_policy=activity_retry_policy,  # plugin cls.retry_policy wins when declared
        )
        if activity_queue is not None:
            start_kwargs["task_queue"] = activity_queue

        handle = workflow.start_activity(activity_name, **start_kwargs)
        running[node_id] = handle

    if not running:
        break

    done_id, result = await self._wait_any_complete(running)
    if not result.get("success"):
        # The first failure stops the run (see "4. The run result").
        errors.append({"node_id": done_id, "error": result.get("error", "Unknown error")})
        break
    completed.add(done_id)
    outputs[done_id] = result
```

### 3. Activity executes the node

**Legacy path** (`execute_node_activity`): The activity round-trips through the local WebSocket back to FastAPI, which dispatches to the plugin handler. This was the only path before F4.A.

**Per-type path** (`node.{type}.v{version}`, F4.A): The Activity body lives on the plugin class via `BaseNode.as_activity()` and calls `workflow_service.execute_node(...)` **directly** — no WebSocket round-trip. Same DI container (the embedded worker shares the FastAPI process), same broadcasting + parameter-fetch pipeline. Activity options are selected by the caller, not the registration decorator. Graph dispatch uses plugin retry/queue with ordinary 24 h / 2 min timeout/heartbeat defaults, except the Workspace-task patch. Version 1 AgentWorkflow tool bindings record and use the plugin's timeout, heartbeat, retry, and queue declarations during payload preparation or explicit refresh. See `server/services/plugin/base.py:as_activity`, `server/services/temporal/workflow.py`, and `server/services/temporal/agent_workflow.py::_execute_plugin_tool_activity`.

```python
# F4.A per-type activity body (server/services/plugin/base.py)
@activity.defn(name=f"node.{cls.type}.v{cls.version}")
async def _node_activity(context: Dict[str, Any]) -> Dict[str, Any]:
    # ... pre_executed / disabled checks ...
    broadcaster = container.status_broadcaster()
    await broadcaster.update_node_status(node_id, "executing", ..., workflow_id=...)

    workflow_service = container.workflow_service()
    result = await workflow_service.execute_node(
        node_id=node_id, node_type=cls.type,
        parameters=node_data,
        nodes=context.get("nodes", []), edges=context.get("edges", []),
        session_id=context.get("session_id", "default"),
        workflow_id=workflow_id,
        outputs=context.get("inputs", {}),
    )
    # ... broadcast success/error, return result ...
```

**Heartbeat strategy (critical for long-running activities):**

The 2-minute `heartbeat_timeout` would kill browser or claude_code_agent activities that routinely run 5-10 minutes. Both dispatch paths emit `activity.heartbeat()` at progress points — legacy on every non-matching WebSocket message, per-type at the start of each pipeline stage.

In the legacy path the server broadcasts status updates, tool-glow events, and progress messages continuously during execution, so the WS-read-loop heartbeats keep the activity alive for as long as anything is happening. Start/end heartbeats alone are not enough — any operation longer than 2 minutes would trigger `TIMEOUT_TYPE_HEARTBEAT` and Temporal would retry (or fail) the activity.

### 4. The run result

`MachinaWorkflow.run` returns `{success, outputs, execution_trace, errors, total_nodes}`.
- `total_nodes` is the size of the executable graph.
- `execution_trace` lists every node the run completed, skipped or auto-completed.
- `success` is true only when no node failed and every node in the executable graph completed.
- The first node that fails stops the run. `errors` then holds that failure as `{node_id, error}`, plus whichever of `hint`, `requires_user_action` and `retryable` the node supplied. It is `None` when nothing failed.
- Only an empty graph returns a top-level `error` ("No nodes provided") instead.

`TemporalExecutor.execute_workflow` turns that into the Run response, and `WorkflowService._execute_temporal` forwards it:
- `errors` is the workflow's list unchanged, or `[{"error": ...}]` for an empty graph or a failed Temporal call;
- `error` is the first entry's message, or `None`;
- `total_nodes` is the workflow's count, and `completed_nodes` is the length of `execution_trace`.

The in-process paths return the same four fields (`_run_errors` and `_node_failure` in `services/workflow.py`):
- the sequential fallback counts the nodes reachable from the start node, which leaves out tools and other nodes wired into an agent;
- the Redis-only parallel engine counts its node executions, which leave out config nodes and agent sub-nodes.

The editor's Run dialog shows `error` when a run fails ("Workflow failed: …") and `completed_nodes` / `total_nodes` when it succeeds ("N/M nodes completed"). Before these fields were set, a failed Run said "Unknown error" and a successful one said "0/0 nodes completed" ([Known Errors #31](./errors.md)). Locked by `server/tests/temporal/test_run_errors.py` and `server/tests/services/test_workflow_run_result.py`.

## Connection Pooling

Activities use a shared aiohttp.ClientSession for connection pooling:

```python
class NodeExecutionActivities:
    def __init__(self, session: aiohttp.ClientSession):
        self.session = session  # Shared session with connection pool

    @activity.defn
    async def execute_node_activity(self, context: Dict) -> Dict:
        # Each activity gets its own WebSocket from the pool
        async with self.session.ws_connect(self.ws_url) as ws:
            await ws.send_json(message)
            async for msg in ws:
                return msg.data

# Session configuration
connector = aiohttp.TCPConnector(
    limit=100,              # Max connections in pool
    limit_per_host=100,     # Max connections per host
    enable_cleanup_closed=True,
)
session = aiohttp.ClientSession(connector=connector)
```

Benefits:
- **No race conditions** - Each activity has exclusive WebSocket
- **Connection reuse** - TCP connections are pooled and reused
- **Configurable limits** - Control max concurrent connections

## Scaling Patterns

### Horizontal Worker Scaling

```
                 Temporal Server
                       |
       +---------------+---------------+
       v               v               v
  +---------+     +---------+     +---------+
  |Worker 1 |     |Worker 2 |     |Worker 3 |
  | Node A  |     | Node B  |     | Node C  |
  | Node D  |     | Node E  |     | Node F  |
  +---------+     +---------+     +---------+

Add more workers = handle more concurrent nodes
```

### Specialized Worker Pools (Wave 16 — `TEMPORAL_WORKER_POOL_ENABLED`, default on since 16.4)

`TemporalWorkerPool` is started by the Temporal lifecycle task (`services/temporal/lifecycle.py::_start_execution_engine`, right after `TemporalWorkerManager`) and stopped concurrently with the manager by the `main.py` lifespan teardown. The manager drains its Pi, browser, and main workers concurrently as well. One activity-only Worker per plugin-declared queue polls its specialised queue, and `MachinaWorkflow._resolve_activity` returns `(activity_name, cls.task_queue)` when the run's frozen routing snapshot has `worker_pool_enabled` set, so per-type activities land there. Setting `TEMPORAL_WORKER_POOL_ENABLED=false` (then restarting) routes every activity of runs started afterwards to the single manager worker on `machina-tasks`; the pool itself keeps polling — **the flag is the rollback channel** (locked default-on by `test_task_queue_coverage.py::TestWorkerPoolDefaultOn`). It is not retroactive: `_resolve_activity` receives the flag from the run's `_temporal_routing_v1` snapshot rather than reading `Settings`, so a run (or a deployed trigger) that started with the pool on keeps scheduling onto the specialised queues, which is why the pool polls whatever the flag says (1b.34).

```
Queue: rest-api         Queue: ai-heavy         Queue: code-exec
     |                       |                       |
+----+----+             +----+----+             +----+----+
| Worker  |             | Worker  |             | Worker  |
| gmail   |             | aiAgent |             | python  |
| brave   |             | chatA   |             | js exec |
| twitter |             | deepA   |             | ts exec |
+---------+             +---------+             +---------+
```

Pre-flight invariants live in `server/tests/test_task_queue_coverage.py` (every queue populated, every plugin queue declared, `DEFAULT_CONCURRENCY` covers every queue — an off-registry queue would hang activities at schedule-to-start).

### Worker Performance Tuning (Waves 17-18)

All knobs live in `services/temporal/worker.py`; every default is env-overridable. `DEPLOYMENT_MODE` (`local` / `cloud` / `self_hosted`) is the topology hint (`core/config.py`) and also feeds the dev-placeholder-secret startup guard (`dev_secret_offenders()` warns when placeholders survive outside `local`). `company deploy` sets `DEPLOYMENT_MODE=cloud` on deployed VMs (`cli/commands/deploy/_secrets.py::build_app_env`).

| Queue | Concurrency (cloud) | Concurrency (local = halved, floor 1) | Rate limit (act/s) | Slot sizing |
|---|---|---|---|---|
| `machina-default` | 20 | 10 | — | fixed |
| `rest-api` | 50 | 25 | 100 | fixed |
| `ai-heavy` | 4 | 2 | 60 | **resource-based** (80% CPU+mem target) |
| `code-exec` | 10 | 5 | — | fixed |
| `triggers-poll` | 100 | 50 | — | fixed |
| `triggers-event` | 100 | 50 | — | fixed |
| `android` | 10 | 5 | — | fixed |
| `browser` | 4 | 2 | 10 | **resource-based** (80% CPU+mem target) |
| `messaging` | 20 | 10 | 20 | fixed |

Env overrides: `TEMPORAL_<QUEUE>_CONCURRENCY` (int) and `TEMPORAL_<QUEUE>_RATE_LIMIT` (float/sec) always win over the mode-scaled defaults.

- **Worker identity** (Wave 17.4): `machina-<queue>-<deployment_mode>` — readable Workers tab in the Temporal Web UI.
- **Sticky workflow cache** (Wave 18.2, manager worker only): `max_cached_workflows` = local 50 / cloud 500 / self_hosted 100. Cached workflows skip Event-History replay; evictions are a latency cost, not an error.
- **Poller autoscaling** (Wave 18.3): `PollerBehaviorAutoscaling` — manager activity pollers 1-10 (initial 2), workflow pollers 1-20 (initial 2); pool workers 1-5 (initial 1). Invariant per the [worker-performance docs](https://docs.temporal.io/develop/worker-performance): pollers stay below executor slots.
- **Resource-based slot supplier** (Wave 18.4): `ai-heavy` + `browser` (unpredictable workloads) use `ResourceBasedSlotSupplier` targeting 80% host CPU + memory, `minimum_slots=1`, `maximum_slots` = the per-queue concurrency. Requires `temporalio>=1.25.0`; the floor is now 1.34.0 (RFC-0004 D5).
- **SDK tracing interceptor ownership**: `TracingInterceptor` is registered exactly once on the shared `Client.connect(...)`. The Temporal Python SDK automatically prepends compatible client interceptors to every `Worker` built from that client. Worker constructors must not repeat `TracingInterceptor`; doing so creates paired OpenTelemetry spans for one execution.
- **Application observability interceptor** (Wave 17.3, `services/temporal/_interceptors.py`): workers explicitly register `ObservabilityWorkerInterceptor` for `activity_retry` logs — the "worker died and Temporal re-dispatched" signal: WARN at the first retry, at the attempt limit (8 for the LLM step and compaction, 10 otherwise) and every 10th attempt after it, DEBUG otherwise, and always DEBUG for planned waits (a sub-agent permit, the approval gate, the Pi driver) — and replay-guarded `workflow_start` logs. An attempt past its limit touches a `stuck_retry` attention item, which Home shows as one line until a successful attempt resolves it or an hour passes without a sighting (`services/attention.py`). This is separate from SDK tracing and remains worker-owned. It also ends an Activity the server no longer has (a heartbeat answered NotFound, as after a Reset) without a failure: one `activity_end outcome=not_found` INFO line instead of the SDK's failed-activity warning and traceback.
- **Periodic activity heartbeat** (Wave 17.6, `plugin/base.py::as_activity`): 30s background beat during long bodies so a laptop-sleep crash is detected within one `heartbeat_timeout` (2 min) instead of `start_to_close` (24 h).
- **Cron catch-up bound** (Wave 17.1, `services/temporal/schedules.py`): `SchedulePolicy(catchup_window=24h)` + `SKIP` overlap — a laptop offline a week does not replay 168 hourly ticks on wake.
- **LLM-step retry** (Wave 17.2, since reverted): `LLM_STEP_RETRY` on `agent.execute_llm_step` is now **unlimited** (`maximum_attempts=0`, 5 s → 5 min exponential backoff) — see the docstring in `services/temporal/_retry_policies.py`. The one-shot policy Wave 17.2 shipped meant one transient provider error killed a months-long deployment and tripped the circuit breaker; terminal outcomes still fail fast because `_as_temporal_llm_error` marks non-retryable categories (invalid_request, authentication, ...) with `non_retryable=True`, and provider `retry_after` hints ride `ApplicationError.next_retry_delay`. Accepted trade-off: an ambiguous loss can re-bill a prompt. `agent.refresh_tools` keeps the 3-attempt default (idempotent canvas rebuild).

**Metric watchlist** (Temporal Web UI / metrics endpoint): `schedule_to_start_latency` (elevated = raise pollers or slots), `worker_task_slots_available` (0 = raise concurrency or add hosts), `poll_success_rate` (target >= 90%), `sticky_cache_evictions` (persistent growth = raise `max_cached_workflows`).

**Tuning order** (per the worker-performance docs): host provisioning -> executor slots -> poller counts -> rate limits.

### Reusable agent sessions (protocol 1)

Newly admitted generations record `agent_lifecycle_version: 1`, with
`agent_protocol_version: 1` as its compatibility alias. Admission captures these
values in the routing input and generation resource manifest; restored generations
keep their recorded choice. Histories without the marker retain the original
Task Manager/delegation path. This is additive storage and a new runtime path,
not a rewrite of existing histories or node-scoped conversations.

New generations also record `task_review_routing_version: 1`. Only with it does an
employee team's taskTrigger listen as `task-review:<workflow>:<node>` with its owner
binding (`DeploymentManager._start_canary_listener`); a generation admitted before it
keeps its `<slug>-<label>` listener on re-arm, so its controller never holds two
listeners for one node.

**A lead that answers first (`lead_reply_version: 1`).** New generations
record it too (`resource_manifest`, frozen into every firing's input by
`freeze_generation_harness`, listed in `workflow.GENERATION_FLAGS`, copied
into node context and kept in an instance's runtime context). With it an AI
Employee that hands its work to a team lead answers the owner's Talk message
once the work is assigned, and the run its Task Completed trigger starts
returns the reviewed result ([Agent Teams](agent_teams.md#a-lead-that-answers-first)).
It adds no workflow command, no marker and no identity entry:

- `agent.instance.bootstrap` decides per firing whether the lead answers
  first and stores the answer on the lead. For a task event of such a lead it
  returns `{"applicable": true, "instance_id", "delivery_id"}` with the review
  notice's id, where it used to return `review_event`, and `AgentWorkflow.run`
  schedules the `agent.instance.dispatch_wait` it already schedules for an
  applicable admission. A history that recorded `review_event` replays as
  recorded.
- `agent.instance.dispatch_wait` follows that notice as it follows a firing's
  handoff, and answers when the run that read it has ended. For every
  generation it now looks every two seconds while the session runs on, where
  it used to answer only when the whole session had ended.
- The turn's prompt and tool list are activity results (`agent.prepare_payload`).

A generation started before the flag carries none and keeps its lead waiting
in the turn.

| Identity | Owner and lifetime |
|---|---|
| Template node | The connected graph configuration and authorized tools/skills. Spawning copies a frozen template into a new instance. |
| Agent instance | One reusable conversation within a job and team; multiple instances may use the same template independently. |
| Agent run | One execution claimed by the session owner, with a run fence and the exact Temporal workflow/run identity. |
| Task and attempt | Reviewed work and one execution of its snapshotted requirements, feedback, dependencies and configuration. |

Recipe v3 resolves Chat's intake role before generic agent bootstrap. On
`submit_job(instructions)`, the admitted request identifies the job and the
outer board assignment to its Orchestrator. Instance turns use
`agent-instance:<id>` for session and output-store scope. Each task records
its assigning node and logical agent run. Committing a submission or failure
also queues its immediate assigner's review. Managers waiting on children
checkpoint and release their execution slot. The Task Completed event checks
the persisted owner, attempt, job and generation before waking that session.
Chat reviews the Orchestrator's outer submission and authors the final answer.
The existing delivery receipt preserves the captured destination across retries.
Earlier recipes use their admitted topology. [Managed team workflow](employee_teams.md)

**One execution owner.** The deterministic workflow ID is
`agent-instance:<instance_id>`. Signal-with-start wakes that owner; it drains a
busy period serially and exits when idle. The database instance and inbox
outlive the workflow, and a later wake reuses its workflow ID. Claiming an
`AgentRun` happens before waiting for root capacity. Database ownership and
revision checks reject stale transcript writes, task submissions and effect
admissions. The owner continues as new at a settled boundary after 100 claims.
Programming errors fail the Workflow Task for replay; they do not finalize
the task or release its ownership as a business failure.

The plain MessageWire transcript is built in, even without a Context node.
`agent.instance.checkpoint` atomically saves its next revision and advances the
receipts for input answered by that durable response. Native and Pi admit new
mail only at complete model/tool boundaries, after every outstanding call has
a result. Pi also retains its operation receipts and canonical checkpoint
validation. Opaque turns consume queued input on the next turn and return a
checkpoint payload for a separate bookkeeping Activity. A persistence retry
therefore does not rerun the provider call. `consumed` records a durable
response, not understanding, task completion or acceptance.

**Dispatch and cancellation.** Narrow tools come from the shared typed manifest
in `services/agent_instances/tools.py`; trusted execution traits select lifecycle
operations and waits. The model supplies instructions to `spawn_<teammate>`;
scope, template identity, task metadata and authorization stay in runtime
bindings. Native operation IDs include the run, iteration, call position and
original provider call ID. This separates retry identity from the unchanged
call IDs and arguments saved in the transcript.

The opaque `agent.instance.execute` Activity calls `WorkflowService` directly
with the complete trusted context. It does not use the legacy WebSocket
bridge. Cancellation waits for the actual provider coroutine to drain and
keeps heartbeating while it does so. Stopping an instance fences admission and
cancels the current run, including a pending capacity or child-start gate;
a late stop hint rechecks the current run before cancelling it. Task
cancellation fences that attempt while leaving its instance reusable.
Generation Stop preserves queues and continuation; Reset fences old instances
and disposes their pending deliveries without redirecting them.

**Capacity and waits.** Instance execution uses the root concurrency limit
captured at admission. Native/Pi `wait_for_agents` yields the caller's permit;
Pi parks its SDK driver before the wait. The turn reads the teammates' state.
While that is `pending` it waits, outside any admitted action so that Stop
completes, on one durable timer of the call's `timeout_seconds` (0 to 300,
default 30), and then reads the state once more through admission; with 0 it
reads once and does not wait. A `wake` Signal ends the timer early: `wake_instance` sends it to the instance's running
turn (`agent-instance-run:<run id>`) after it wakes the session, so a
teammate's task result or a message to the waiting agent ends the wait at
once. A wake that came before the wait began was already counted when the
wait noted its wake count, so the first read (`agent.instance.tool`) also
asks whether the agent's next inbox read would bring it something; then its
answer carries `timeout_seconds: 0`, and the turn reads once and starts no
timer, as for any wait of zero seconds. That is an activity result, so it
needed no marker. A change that wakes nobody (a teammate turn that had no task,
`stop_agent`, a held delivery) ends it on the timer. Before model execution
resumes, a new version 2 physical lease is acquired: released lease IDs cannot
be reacquired. The native child carries additional lease cleanup across
rollover and releases those leases on exit; the session owns the initial
lease. Opaque adapters that cannot yield their execution lease return
`pending` immediately.

**Wait marker (`agent-instance-wait-signal-v1`).** `AgentWorkflow.run`
evaluates it only where a model calls an agent operation with the
`waits_for_child` trait, before that call's first `agent.instance.tool` read.
Behind it a wait is the one timer above between two reads, the second under
the activity id `<id>-wait-1`. A history without the marker keeps what it
recorded: up to 30 one-second timers, each followed by a read (`<id>-wait-1`
to `<id>-wait-30`) with no second admission. Every one of those reads recorded
the whole tool input again, which is how a single wait wrote 15 MB of history.
The marker is not in `DORMANT_PATCHES`, so it records at once. Its identity
entry is in `tests/temporal/fixtures/workflow_identities.json`.

This explicit wait path remains for older or non-managed bindings. Separately
from `agent_lifecycle_version` and `execution_control_version`, newly admitted
recipe-v3 teams with `delegation_runtime_version=1` omit
`wait_for_agents`: a committed child assignment checkpoints the turn, releases
the manager's permit, and parks its session. A matching child submission,
failure or decision request wakes the manager. If it escalates a blocking
decision, only that decision's matching answer resumes the waiting turn. The
durable inbox and reconciler own wake eligibility; Temporal Signals are wake
hints. Their bounded Workflow Streams milestones are observational, with the
database progress projection as the parked and reconnect view. See the
[managed delegation contract](agent_delegation.md#event-driven-managed-delegation-and-progress).

**Managed delegation markers (`managed-agent-event-driven-delegation-v1`,
`managed-agent-progress-stream-v1`, `managed-agent-progress-stream-detach-v1`).**
`AgentWorkflow.run` evaluates the first
only for a turn whose team plan carries `delegation_runtime_version=1` and
whose context has not turned managed delegation off (a session whose input
lacks the version, or an agent that cannot checkpoint, turns it off). Behind it
a manager's turn parks after its committed assignments; a history without it
keeps the explicit wait path and its wait tools. `AgentInstanceSessionWorkflow`
then runs `agent.instance.park` in place of `agent.instance.complete` for a
parked result. The second marker is evaluated only after the first was taken:
behind it an agent-instance turn starts the `agent.progress.stream_forward`
activity (one attempt, `PROGRESS_FORWARD_RETRY`, cancelled when the turn ends)
and publishes its milestones. A forwarder reads the run that started it and
does not follow a rollover, because the continued run starts its own
([errors.md](errors.md) entry 49). The third is evaluated only on a run that took
the second, and only where it is used: at the history-pressure rollover and
when the run exits. The forwarder always holds one stream poll open, and that
poll is an Update that ends only on a publish or a detach. Behind the marker
the run calls the stream's `detach_pollers()` before it waits for its
handlers, the order Temporal documents. At the rollover it first decides
whether to roll over and checks the continuation size, because a detach
cannot be undone. A history without the marker waited first and replays that
order, including a run that stopped at that wait ([errors.md](errors.md)
entry 39). None of the three is in `DORMANT_PATCHES`, so all record at once.
Their identity entries are in
`tests/temporal/fixtures/workflow_identities.json`.

**Durable recovery.** Embedded and standalone workers run a local recovery
loop. On startup and after each 30-second local wait, the loop tries to acquire a shared,
expiring application-database lease. The lease holder checks for completed
jobs needing retirement, pending permit releases, draining executors and
missed starts or wakeups. The wait creates no Temporal history events. Inbox
records, startup obligations and stop fences survive a worker restart, and
post-commit signals still wake recipients as soon as work is available.
Pending/stopping scans rotate their checked instances. Permit scans use
`last_permit_reconcile_at` and preserve creation timestamps.
Healthy owners therefore cannot permanently occupy the first recovery batch.

`AgentRun.permit_leases` records each physical lease and its root/Temporal owner
**before** capacity acquisition. Release acknowledgements clear
`permits_pending`. This ledger also covers a crash after business completion
but before the workflow's cleanup. Recovery confirms the exact recorded owner
run is terminal or missing, fences an interrupted run, and checks the native
child's current chain before releasing capacity. A still-running child is
cancelled and kept draining. Recorded lease owners must also be terminal;
transport errors or a reused workflow ID are not evidence of termination.
Retirement creates a released tombstone even for an unacquired reservation,
so a late executor cannot recreate it. Conditional release decrements the
root counter once.

On upgrade, the lease holder requests cancellation of the previous
`agent-instances:reconciler:v1` workflow after a successful sweep. Workers
retain its workflow and activity registrations so Temporal can replay existing
runs. Closed runs follow the namespace's history retention policy. See
[recovery operations and history warnings](./temporal_production_practices.md#reconciler-readiness-and-recovery).

Three classified invalid orchestration requests halt the affected turn; ordinary
tool failures and revision conflicts do not consume that budget. Already-valid
child work remains reviewable. A lead halt with assigned work exposes
`review_blocked`; owner-authenticated `retry_employee_review` resumes that same
lead without rerunning accepted tasks. A lead with no assignments instead uses
the existing atomic no-assignment failure gate. Mail wakeups cannot clear a halt.

Implementation: [session workflows and Activities](../server/services/temporal/agent_instance_workflow.py),
[transactional lifecycle](../server/services/agent_instances/service.py),
[wakeup/recovery bridge](../server/services/agent_instances/runtime.py),
and [instance models](../server/models/agent_instances.py).
The [team contract](agent_teams.md) documents task operations and mailbox bounds;
[production practices](temporal_production_practices.md#implemented-reusable-agent-lifecycle)
records operational checks. Deterministic tests and recorded replay validate
protocol behavior; they do not establish comparative model performance.

### Agent-as-child-workflow (F4.B)

The delegation branches below describe the original non-instance path.
Protocol 1 instance turns reuse this native loop and its LLM/tool Activities,
but the session layer above owns their inbox, transcript, task attempt and
completion; `delegate_to_*` and the legacy Task Manager assignment preflight
are not exposed to those instances.

When `TEMPORAL_AGENT_WORKFLOW_ENABLED=true` and the node type is in `AGENT_WORKFLOW_TYPES` (`aiAgent`, `chatAgent`, the specialized agents and the team leads; `rlm_agent`, `claude_code_agent`, and `codex_agent` are excluded), the orchestrator schedules `AgentWorkflow` as a child workflow instead of an activity. Inside the workflow:

```
AgentWorkflow.run(context):
  0. restore the carried prepared_payload on a version 1 continuation;
     otherwise execute_activity("agent.prepare_payload")
       resolves the DB-backed payload from the canvas context — runs
       workflow_service._param_resolver.resolve so {{node.field}}
       templates in prompt / system_message become real values BEFORE
       the LLM sees them. Temporal workflows must be deterministic,
       so DB lookups + edge walking + tool schema build live here.
       _build_tool_from_node produces AgentToolSpec values. Tool entries
       carry the serialized ToolDef declaration plus routing tool_info;
       native LLM steps consume the definition directly.
  emit_phase("starting", status="executing")
  loop until "final" or max_iterations:
    1. emit_phase("llm_step", iteration=N)
    2. execute_activity("agent.execute_llm_step")
         returns {kind, assistant_message, calls?, content?, usage}.
         assistant_message is a MessageWire dict: ordered text and reasoning
         blocks, the turn's tool calls (in tool_calls only; a turn recorded
         before 2026-11-19 also repeats each call as a block, and replays
         as recorded), plus JSON-safe provider continuation state (Gemini
         thought signatures, Anthropic signed/redacted thinking, OpenAI
         response metadata). It is appended verbatim to messages.
         After filter_empty_messages, a list with no user/assistant/tool
         message raises ApplicationError(type="EmptyAgentPrompt",
         non_retryable=True) — providers require >=1 non-system
         message (Gemini pulls system messages into system_instruction
         and rejects empty contents), so the failure surfaces to the
         parent LLM on attempt 1 instead of consuming the retry budget.
    3. if kind == "tool_calls":
         for each call:
           emit_phase("executing_tool", tool_name=...)
           if delegate_to_* AND child type in AGENT_WORKFLOW_TYPES:
             # {task, context} are per-invocation INPUT, not node
             # config — both empty -> tool-error back to the LLM,
             # no child spawn.
             execute_child_workflow("AgentWorkflow", child_context)
               child_context = {**tool_payload,
                                "parent_node_id": <self>,
                                "invocation": {"task": …, "context": …}}
               id = _delegation_child_id(...)
                  # "{agent_workflow_id}-delegate-{tool_node_id}-{iteration+1}-{call_index+1}"
           else:
             execute_activity(f"node.{tool_node_type}.v{version}")
           emit_phase("tool_completed", tool_name=...)
           _serialise_tool_result unwraps F4.A's {success, result, ...}
           envelope so the LLM sees only the handler's return value
           (matches the in-process tool-call serialisation in
           services/agent_runtime.py:run_native_agent_loop), then an
           external tool's text is cut to payload["tool_result_max_chars"]
           (services/tool_output.py; delegations, skill loads and Task
           Manager are never cut).
           A tool activity that fails after its retries becomes an error
           ToolMessage, its text picked by the recorded
           payload["tool_error_version"] (agent_tool_errors.py): version 1
           names the failure under Temporal's wrappers (ActivityError, and
           ChildWorkflowError for a delegated agent), for example
           "TimeoutError: activity StartToClose timeout", cut like a result
           to tool_result_max_chars; no version keeps the wrapper's own
           "ActivityError: Activity task failed". DelegatedTaskWorkflow
           records a teammate's failure for the lead's review the same way.
           agent.skill.invoke returns a refused skill call as
           {success: false, error, error_type} instead of raising, so it is
           never retried.
    4. for each tool result with an ``operations`` field
       (canvas-mutating tools — today only ``agentBuilder``):
         if payload["auto_rebind_tools"] is True:
           execute_activity("agent.refresh_tools", {operations: …})
              translates add_node ops with component_kind=="tool" OR
              usable_as_tool=True (minus chat-model plugins and the
              Skills node, masterSkill, which is tool-kind but feeds
              input-skill) into the same tool_payload shape
              prepare_agent_payload emits.
              Reuses ai_service._build_tool_from_node + get_node_class,
              yielding fresh AgentToolSpec / ToolDef declarations.
           tools.extend(refresh_result["tools"])
           tool_index.update(...)
           # next execute_llm_step sees the new tools.
    5. execute_activity("agent.persist_turn")
         append_to_memory_markdown(content, "human", prompt) +
         (content, "ai", response); trim window; broadcast
         node_parameters_updated CloudEvents (source_hint="agent").
    6. transcript pressure, rules picked by the recorded
       payload["context_pressure_version"] (agent_context_pressure.py):
         version 1: clear earlier turns' tool results past
           payload["transcript_budget_bytes"]; if the next request reaches
           compaction_threshold, or the earlier turns alone keep the
           transcript over budget, execute_activity("agent.compact_context")
           on the earlier turns only and keep the latest turn verbatim;
           then cut the latest turn's external results to fit.
         no version (histories recorded before it): if the running sum of
           every step's tokens >= compaction_threshold, summarize the
           whole transcript.
         A summarizer failure after the activity's retries ends the run
         with error_type="CompactionError".
  execute_activity("agent.store_output")
       wraps workflow_service.store_node_output for output_main /
       output_top / output_0 — same writes NodeExecutor.execute does
       at services/node_executor.py:198-200, so downstream nodes
       can resolve {{aiAgent.response}} via ParameterResolver.
  emit_phase("completed", status="success")
```

The `agent.prepare_payload` result is recorded in history. There is one
engine and one wire standard (`MessageWire`): every turn uses `ChatUnifier`
plus the native provider SDKs, and no `llm_engine` / `message_wire_version`
discriminator is recorded (the cutover-era markers and the
`InvalidAgentLLMEngine` refusal path were purged; `tests/llm/test_single_wire_standard.py`
fails the build if they reappear). Pre-cutover deployments are handled by Reset,
which starts a fresh generation. Changing the environment cannot change an
execution after it starts, and a native run never falls back after a provider
request starts.

`emit_phase(phase, status?)` is a thin helper that schedules `agent.broadcast_progress`. The activity emits `WorkflowEvent.agent_progress` (CloudEvents v1.0, `type="com.opencompany.agent.progress"`) for FE consumers; when `status` is supplied it also drives a raw-dict `update_node_status` for the canvas-glow color (executing / success / error). Same dual-channel pattern F4.A's `_node_activity` uses. When this workflow is itself a delegated child (`context["parent_node_id"]` set), every `emit_phase` call ALSO schedules a second broadcast against the parent's `node_id` with `phase="delegating"` — the parent's canvas badge then advances in real time while the child loops, instead of freezing at "executing" glow until the child completes.

Each LLM step is one Activity and each ordinary tool call is one per-type
Activity. In version 1, gates surround model requests, tool admission, tool
refresh, compaction, and child starts; admitted result and transcript
bookkeeping finish while stopped. Unstarted calls from a recorded response
stay in the current Workflow continuation. Stop preserves the existing
parallel scheduling and never converts child-result waits into drain work.

Team-lead Task Manager assignments persist first, then the lead starts a
deterministic detached `DelegatedTaskWorkflow` with
`ParentClosePolicy.ABANDON` and receives `queued` immediately. The runner owns
the root-wide permit, claim, child `AgentWorkflow`, terminal result/usage
persistence, `taskTrigger`, and permit release, so the assigning lead can
return without polling. A version 1 runner independently enrolls with the
generation controller; its attached agent child needs no separate enrollment.
Direct non-team delegation retains the attached child-workflow path.
Non-agent tools and excluded types (`rlm_agent`, `claude_code_agent`, `codex_agent`)
still use `execute_activity`. Failures surface as
durable task failures and trigger review rather than being lost when the lead
invocation closes.

Which graph a firing runs depends on the deployment kind. Controlled generations (the listener payload carries a `data_scope_id`) execute the graph snapshot carried in their trigger registration on every firing, with no per-firing graph lookup. Legacy uncontrolled deployments (no `data_scope_id`) keep the hot lookup: each push or poll firing in `TriggerListenerWorkflow._spawn_child_run` / `PollingTriggerWorkflow._spawn_child_run` resolves the latest persisted workflow graph through `load_persisted_workflow_graph_activity` before filtering downstream nodes, falling back to the deployment snapshot if the lookup fails; that is what makes tools added after deployment available to `taskTrigger` and other triggered agent runs on those deployments. Edge traversal accepts both canonical `targetHandle` and legacy `target_handle`; tool choice remains entirely with the agent and no trigger-specific tool-use prompt is injected.

**Delegation input contract (input-vs-config separation).** The LLM's `{task, context}` args are per-invocation *input*, not node configuration, and travel as the child workflow input's `invocation` field. `prepare_agent_payload` applies it AFTER its config resolution (`{**node_data, **db_params}` — DB wins for config liveness): `task` → system_message, `context`-or-`task` → prompt — the same semantics as the legacy `handlers.tools._execute_delegated_agent`. Stored node parameters (including the empty default `prompt` the frontend persists on drop) therefore never override the delegated task. A call with both fields empty is rejected at the parent's call boundary (tool-error message to the LLM, no child spawn). Bypass agents dispatched as plain Activities (types outside `AGENT_WORKFLOW_TYPES`, including `rlm_agent`, `claude_code_agent`, and `codex_agent`) instead receive the remap directly in `node_data`. The per-type wrapper passes it to `WorkflowService.execute_node`; `NodeExecutor` still merges saved settings, with the supplied remapped fields taking precedence. It does not run the AgentWorkflow `prepare_agent_payload` path.

**Canvas-aware tools** opt into receiving the parent Workflow's `nodes`/`edges`
with `needs_canvas: ClassVar[bool] = True`. Version 1 records that declaration
with the resolved tool binding; legacy F4.B reads the plugin class at dispatch.
Opted-in tools receive the parent's canvas; others keep the empty-canvas
optimization. `agentBuilder.add_tool` compares the run's canvas with the saved
graph, so a saved tool missing from the generation snapshot returns a bind-only
`add_node` operation. Its calling agent is `invoking_agent_node_id`, else
`parent_node_id`. Operations reload the saved graph for in-run duplicate
detection; see the [agentBuilder card](./node-logic-flows/ai_tools/agentBuilder.md).

Version 1 also records each ordinary tool's timeout, heartbeat, retry, and
queue policy in `tool_info.activity_policy`. Both initial preparation and
explicit refresh produce these bindings; continue-as-new carries the resolved
set. Scheduling uses those recorded declarations, with specialized queue
routing only when the frozen worker-pool flag is on. A plugin update during
Stop or worker restart does not implicitly replace an already-bound policy.
A tool call outside such a generation (a manual Run, or a history from before
version 1) uses the plugin's declared timeout, heartbeat and retry too, read
from the registered class (`agent_workflow._declared_tool_options`; BaseNode's
for a type no plugin registers), with the default cancellation and queue. That
is an options change, so it needs no marker, and those histories keep their
commands; the Workspace-task policy patch still adds its cancellation and
queue.

`collect_agent_activities()` registers the agent activities — read the live set
from that function rather than trusting a count here, which drifts on every
addition. Seven are the core loop activities:

| Activity | Purpose |
|---|---|
| `agent.prepare_payload` | Resolves the DB-backed payload (provider / model / system_message / user_prompt / `AgentToolSpec`-derived tool definitions / memory_node_id / memory_content / memory_window_size / max_iterations / thinking_config / compaction_threshold / tool_result_max_chars / transcript_budget_bytes / context_pressure_version / auto_rebind_tools), and leaves credential resolution at the LLM activity boundary. Reads `UserSettings.agent_recursion_limit`, `auto_rebind_tools_after_canvas_change`, `tool_result_max_chars`, `max_concurrent_subagents` and `max_delegation_depth`. Recording the three transcript-pressure keys here is what lets a history recorded before them replay the original rules. Applies the optional `invocation` field (delegation children) after config resolution — per-invocation input always beats stored parameters. |
| `agent.execute_llm_step` | One LLM turn. The native branch decodes Message Wire V2, rebuilds `ToolDef` values, calls `run_native_llm_step(ChatUnifier, ...)` with SDK retries disabled, heartbeats every 20 s while awaiting the provider (1-minute heartbeat timeout), and returns the exact assistant message + tool calls + normalized usage. Each attempt has a 10-minute `start_to_close_timeout`, or the provider's own when `agent.prepare_payload` recorded `llm_attempt_timeout_seconds` (30 minutes for local and OpenAI-compatible servers, [Native LLM SDK](./native_llm_sdk.md)). Guards against un-invokable payloads: post-filter system-only message lists raise `ApplicationError(type="EmptyAgentPrompt", non_retryable=True)`. |
| `agent.refresh_tools` | Translates `workflow_ops` add_node ops (`component_kind="tool"` OR `usable_as_tool=True`; never a chat model or the Skills node) into fresh `AgentToolSpec`-derived `tool_payload` entries via `_build_tool_from_node`. Workflow extends `tools` + `tool_index` from the result. |
| `agent.persist_turn` | Appends the latest human/assistant exchange to memory markdown, trims the window, broadcasts `node.parameters.updated`. |
| `agent.compact_context` | The shared client-side summarizer, run under transcript pressure (step 6 above), with the LLM step's retry policy, attempt timeout and heartbeat. Not best-effort: a transient provider error waits out the outage, a summary the provider cut at its output limit ends the run at once (the summarizer marks it `retryable: False`), and any other failure (an empty summary among them) ends the run with `CompactionError` at the third attempt, because past that point the transcript could only grow until the provider rejected it. |
| `agent.store_output` | Writes `output_main` / `output_top` / `output_0` so downstream nodes resolve `{{aiAgent.response}}` via `ParameterResolver`. |
| `agent.broadcast_progress` | Emits `WorkflowEvent.agent_progress` (CloudEvents v1.0) + optional raw-dict `update_node_status` for canvas-glow color. Single helper drives every phase emit. |

The other ten support skills and durable delegation (17 `agent.*` activities in total at the time of writing; none carry a `.v1` suffix — only `node.{type}.v{n}` and `poll.*` activities are versioned):

| Activity | Purpose |
|---|---|
| `agent.skill.invoke` | Executes one progressive skill action with a history-recorded, retry-safe result. |
| `agent.skill.clear` | Clears the agent's turn-scoped skill state. |
| `agent.begin_delegation` | Idempotently persists and claims a direct delegation before child startup. |
| `agent.queue_delegation` | Persists a team task before it waits for a root-wide concurrency permit. |
| `agent.cancel_delegation` | Cancels a queued/running delegated task and records the cancellation idempotently. A task with no row answers `absent`. |
| `agent.acquire_subagent_permit` | Heartbeats while polling the durable root coordinator for a subagent permit. |
| `agent.release_subagent_permit` | Idempotently releases a root-wide subagent permit. |
| `agent.register_task_execution` | Persists the runner and child Temporal identities for trace inspection. |
| `agent.finish_delegation` | Idempotently records a delegated child's terminal result and usage. |
| `agent.finalize_team` | Finalizes a team after its required tasks reach accepted or terminal states. |

**Legacy node-scoped Context uses the existing loop activities.** The plain conversation store
(see [agent_context_flow.md](./agent_context_flow.md)) rides the existing
pipeline: `agent.prepare_payload` loads the stored conversation for
`(workflow_id, generation, agent_node_id)` and returns it with the
`conversation_key` (load failures are LOUD — `ConversationLoadFailed`
retryable / `ConversationTooLarge` non-retryable at 1 MB), and
`agent.execute_llm_step` saves `[...sent, assistant]` best-effort after each
provider call. A version 1 continue-as-new rollover carries the live transcript
and prepared state, so it does not reload changed configuration or reconstruct
the continuation from the conversation store. Legacy rollover behavior is
documented in [agent context flow](agent_context_flow.md#message-seeding-what-a-runs-initial-messages-list-is). The
journal-era activities (`agent.prepare_context`,
`agent.reconstruct_context_messages`, `agent.append_context`) are retired;
`agent.compact_context` (the shared client-side summarizer that bounds the
carried transcript) remains.
Tool calls scheduled by the workflow carry the model's unmerged `tool_args`
in the per-type activity payload so ToolNodes validate against their
`ToolInput` via `execute_as_tool` (see `tests/nodes/test_tool_call_dispatch.py`).
This includes each concurrent Task Manager assignment preflight, for native
and Pi agents alike. Saved node parameters remain separate: they cannot fill
missing assignment arguments or turn an invalid call into a durable task.
Validation failures return through the existing tool-result correction loop;
they contain no delegation request and start no task runner.

On the legacy Task Manager path, newly prepared runs receive the locked
Task Manager schema. Existing runs retain their recorded tool definitions;
deployment does not rewrite their history or force a schema refresh. The
validation change adds only activity input data, preserving activity names,
versions, queues and scheduling commands. It needs no database migration or
new replay marker; the previous-release replay and identity gates cover this
compatibility boundary. This schema-only compatibility rule does not describe
the additive storage and generation admission used by protocol 1 instances.

The F4.B compaction threshold is prepared from the model context length and
the ratio configuration, and is absent when the global `COMPACTION_ENABLED`
is off. It does not read `SessionTokenState.custom_threshold` or the
per-session `compaction_enabled`; those stored per-session controls are
therefore not authoritative for this path. The transcript's byte budget and
the tool-result cap apply whether or not compaction is on (see
[agent_context_flow.md → Transcript size](./agent_context_flow.md)).

**Broadcasts inside the loop** wrap `WorkflowEvent` (CloudEvents v1.0) per RFC §6.4: `agent_progress` events (`com.opencompany.agent.progress`) and `node_parameters_updated` events (`com.opencompany.node.parameters.updated`) flow through the `StatusBroadcaster.broadcast_agent_progress` and `StatusBroadcaster.broadcast_node_parameters_updated` wrappers respectively. The latter is reused by the legacy `routers/websocket.py:handle_save_node_parameters` (user-source) and `services/cli_agent/service.py:_persist_memory` (cli-source) — all three emission sites share the same envelope, distinguished by `source_hint` (`"user"` / `"cli"` / `"agent"`).

`rlm_agent`, `claude_code_agent`, and `codex_agent` remain outside
`AGENT_WORKFLOW_TYPES`. Their internal loops stay within a whole-node Activity;
the host does not split CLI turns into AgentWorkflow steps. For protocol 1,
the instance layer supplies the continuation and checkpoint contract described
above. Heartbeats alone report liveness, not a conversation checkpoint.

References: [Temporal AI Cookbook](https://docs.temporal.io/ai-cookbook), [`temporal-community/temporal-ai-agent`](https://github.com/temporal-community/temporal-ai-agent), [`temporalio.contrib.openai_agents`](https://github.com/temporalio/sdk-python/tree/main/temporalio/contrib/openai_agents).

### Agent continuation under history pressure

`AgentWorkflow` rolls over at a clean completed-turn boundary, with no live
delegation handles or Task Manager tasks. Version 1 parks at that boundary
while stopped and waits for all control handlers to finish before
continue-as-new. A managed turn with a progress stream detaches the stream's
pollers before that wait, and again before the handler wait on exit: the
forwarder's long poll is an open Update, and the wait would never end behind
it. The next input carries pause/revision/hold state, application
execution identity, transcript, accumulated thinking, iteration, usage,
context usage and the prepared payload. The prepared payload goes without its
seed `conversation`, `memory_content` and `parameter_snapshot`, which a resumed
run does not read from it, and without the second copy of the settings inside
its shared lifecycle context (`agent_tool_runtime`) while the run's context
holds them (`_carried_payload`). The live tool bindings are carried beside it
only when they differ from the prepared payload's own list, which is after a
tool refresh or a filter; otherwise the resumed run reads that list. Before
2026-12-07 the list and the settings each travelled twice (291 KB and 150 KB
in the measured run, of a 1.25 MB input). A rollover
changes Temporal's Run ID while preserving the application's execution scope.

The converter measures the **complete encoded continuation input**, including
graph, preparation, and bindings, against `_CAN_INPUT_MAX_BYTES` (1,900,000
bytes). It measures before External Storage would replace the input with a
reference (see [Server Management](#server-management)), so the limit is the
same on every install. Existing post-turn result relief and compaction run before this clean
boundary. If the argument still cannot fit, version 1 fails explicitly with
`AgentContinuationTooLarge`; it never returns to the opening prompt. A large
graph or binding set can overflow even when the transcript alone fits.
Legacy histories retain their previous preparation and 1 MB transcript-only
fallback for replay compatibility. The new capacity guarantee is limited to
version 1 generations.

The [Continue-As-New guidance](https://docs.temporal.io/design-patterns/continue-as-new)
motivates bounded histories and explicit carried state. Controller rollover
can still happen while stopped because it carries pending events and root
membership; the agent rule above specifically avoids rolling over a live or
suspended tool/delegation turn.

The focused tests use stubbed business Activities with real Temporal test
Workflows, including tool drain/continuation, worker restart, actual rollover,
and replay: [agent execution control](../server/tests/temporal/test_agent_execution_control_integration.py),
[generation topology](../server/tests/temporal/test_generation_execution_control_integration.py),
and [execution-control replay](../server/tests/temporal/test_execution_control_replay.py).
Plugin options and capacity errors are also covered by
[AgentWorkflow tests](../server/tests/temporal/test_agent_workflow.py).
The [managed progress stream](../server/tests/temporal/test_agent_progress_stream_integration.py)
scenarios run a managed turn with the production forwarder on the pinned dev
server: a rollover, a cancel, a parked exit, a rollover the run keeps, an
oversized continuation, and the replay of a run recorded without the detach
marker.
These checks do not establish external-tool exactly-once effects or eliminate
the ingress and duplicate-trigger naming limits recorded in the
[control guide](temporal-workflow-control.md).

### Direct Workspace tasks

A node class that declares `workspace_task = True` can run a task outside any
graph run. Phone nodes post to `/api/mobile/{workflow_id}/{node_id}/tasks`
(`server/nodes/mobile/_router.py`). The dedicated `browser_agent` task panel
posts to `/api/browser/tasks` (`server/routers/browser_tasks.py`). Both use
`services/node_invocations.py::submit`. Direct tasks are generation zero,
independent of deployed Start/Stop/Resume, and have their own Cancel and Reset
cleanup.

- **Admission.** Each OpenCompany workflow has one long-lived `WorkspaceTaskControllerWorkflow` (`services/temporal/workspace_tasks_workflow.py`, Temporal id from `node_invocations.controller_id`), created on first use through Update-With-Start. Its `submit` Update checks the admission epoch, bounds active tasks, deduplicates the submission UUID and fingerprint, and starts one `NodeInvocationWorkflow` child per task. New Browser payloads carry server-generated `dispatch_version: 1`, `dispatch_kind: native_agent` and `history_version: 1`; their idempotent history admission Activity completes before acceptance is acknowledged. Unversioned payloads retain the original single per-type Activity command path with no retry. The app waits 15 s for the `submit` Update; past that the submission answers "Submitted; still pending", and resubmitting the same UUID is safe.
- **Native Browser execution.** The invocation starts `AgentWorkflow`, using the existing model/tool Activities. Preparation applies the submitted task after saved configuration and templates while preserving system instructions. `native_workspace_version: 1` permits Continue-As-New with generation-zero task identity, frozen tools, policies, owner bindings and transcript, without enrolling direct tasks in generation control or repeating completed turns. The task does not read/write deployed Context or employee chat. Completion is counted once at the invocation parent, including cancellation/error outcomes; agent children and rollover do not add completions.
- **Browser history.** `WorkspaceTaskRecord` is a projection, not the execution authority. Admission and lifecycle writes are idempotent and terminal states cannot regress. Recent tasks contain prompt, timestamps, bounded safe result/error and authorized relative artifact links, excluding tool transcripts and credentials. Pages default to 20 (maximum 100); terminal records expire after 35 days, while active records and history survive Reset. Workflow authorization protects historical records after node deletion. Retained terminal records also prevent resubmission after controller dedup or Temporal history expiration.
- **Reset.** The controller's `reset` Update first fences new submissions by advancing the epoch. It then cancels every admitted child and waits for each to close, and runs the `workspace_tasks.reset_runtime` activity (`services/temporal/workspace_task_activities.py::reset_workspace_task_runtime`). That activity cancels invocations started before the controller existed and calls each Workspace-task node's `reset_execution_state`. The Update returns only after that cleanup. The workflow Reset waits for it up to 240 s (`bounded_update`); past that it answers `workflow_control_transition_pending` and its row stays `resetting`. If cleanup fails, the fence stays in place, and retrying Reset resumes the same request. The workflow toolbar's Reset reaches the controller through `services/deployment/handlers.py::_reset_workspace_tasks`, even for a workflow that was never started; see [temporal-workflow-control.md](./temporal-workflow-control.md#workspace-tasks).
- **Registration and rollover.** Both workflow classes are in `worker.py::_framework_workflows`, and every framework worker registers `reset_workspace_task_runtime`. The controller continues-as-new under history pressure, carrying its epoch and its bounded submission and reset records.
- **Inside graph and agent runs.** Two patch markers give Workspace-task nodes their own activity options. `workspace-node-cancellation-v1` (`MachinaWorkflow`) uses the node class's `start_to_close_timeout` and `heartbeat_timeout`, and makes cancellation wait until the activity has finished cleaning up. `workspace-task-activity-policy-v1` (tool calls in `AgentWorkflow`, which already run with the class's declared timeout, heartbeat and `retry_policy`) makes cancellation wait the same way and, with the worker pool on, uses its `task_queue`.

Browser tasks hold the profile claim during reasoning, tools and human help.
Finalization waits for matching-token owner cleanup; stale cancellation cannot
release a newer task. Queued work has no schedule-to-start or schedule-to-close
deadline, so an owner outage consumes neither retry attempts nor model turns.
Start-to-close and heartbeat timeouts apply after pickup. Cancel/Reset can stay
pending until that owner recovers. Later mutating attempts are refused when the
prior effect is uncertain; recovery requires fresh observation and confirmation,
not profile transfer or a reset attempt identity. The active workflow/tool
association restores viewer access to the frozen profile across edits/restarts.

`tests/temporal/test_browser_workspace_replay.py` uses a native Temporal test
server with separate orchestration and two owner workers. Its model/browser
Activities are controlled fixtures. Set `TEMPORAL_TEST_CLI` to a provisioned
native Temporal executable to run the owner-routing, Continue-As-New,
cancellation/cleanup and SDK replay gate. Old replay fixtures remain required.

CI's `backend-tests` job sets `TEMPORAL_TEST_CLI` to the pinned CLI on Linux,
Windows and macOS. To run these tests locally against that same binary, install it into a
scratch data directory, never your own:
`DATA_DIR=<scratch> uv run python -m services.temporal._install`. Then run pytest with
`TEMPORAL_TEST_CLI=<the printed path>` and the same `DATA_DIR`, because the
tests' child processes write under it.

### The replay safety net (RFC-0005 Phase 1)

Every change to workflow code must replay the previous release's histories and
keep that release's command identities:
- **Recorder.** `server/tests/temporal/record_fixtures.py` drives the
  production workflow types through its scenarios on a throwaway dev server
  running the pinned CLI, with fake activities under the production names.
  Three types have no scenario yet: `ApprovalWorkflow`,
  `AgentInstanceSessionWorkflow` and `AgentInstanceReconcilerWorkflow`. It
  writes `server/tests/temporal/fixtures/<package.json version>/`: one JSON
  file per scenario plus `manifest.json`, which names the origin commit, the
  SDK and the CLI. It loads the app from a git archive of `--source-commit`,
  never from the working tree, sets its own `DATA_DIR`, replays each history
  once before writing it, and refuses to overwrite a set. It runs when a
  release is cut ([ci_cd.md -> Cutting a release](./ci_cd.md#cutting-a-release)).
- **Supplementary sets.** A scenario added after a release goes into a folder
  beside that release's. It is recorded with `--scenario` from the release's
  commit, on the SDK and CLI that release locked. For example,
  `fixtures/0.3.1-cancel/` holds the six cancel-path scenarios of RFC-0006
  1b.11, recorded on temporalio 1.30.0. No folder is rewritten, and a
  supplementary folder is retired together with its release's.
- **Replay gate.** `server/tests/temporal/test_replay_corpus.py` replays every
  set, supplementary sets included, in a child process with `workflow_registry.replay_workflows()`: the
  framework list the workers register (`workflow_registry.framework_workflows`,
  imported by `worker.py` as `_framework_workflows`) plus the plugin workflows
  from the same plugin registry. It checks each workflow module's source hash
  against the set's origin commit, and fails when a production type has no
  history, unless the golden names it as new since the release (below).
- **Golden identities.** `server/tests/temporal/fixtures/workflow_identities.json`
  holds the release's:
  - workflow types;
  - activity, child-workflow and patch commands with their ids
    (`workflow_identities.identity_snapshot`);
  - Signal, Update and Query handler names (`handler_snapshot`);
  - plugin activity names;
  - plugin task queues.

  `test_workflow_identity_golden.py` fails when:
  - commands change without a reviewed patch entry: one in `patch_entries`
    whose `before` and `after` digests match, with a `reason`, naming the
    live `patch` marker that guards the change, or the `new_types` it adds
    (a new type has no recorded history to break), or the generation
    `flags` (`workflow.GENERATION_FLAGS`) that gate it for new generations
    only. The comparison and the digests (`workflow_identities.digest`) use
    each snippet's parsed AST, not its `ast.unparse` text, because 3.12 patch
    releases quote nested f-strings differently and CI runs a newer one than
    a local checkout may;
  - a patched marker vanishes before a release has shipped it as
    `deprecate_patch` (RFC-0005 §24.3);
  - a handler is renamed or removed;
  - a plugin activity name changes;
  - a plugin moves to another task queue, since an open agent run's frozen
    tool policy names the old one and would wait on it forever.

  New handlers and node types are fine.
  `record_fixtures --golden-only --source-commit <commit>` refreshes the file
  at a release whose recorded sets hold a history of every production
  workflow type (v0.3.2 and v0.3.3 kept the 0.3.1 baseline: `ApprovalWorkflow`,
  `AgentInstanceSessionWorkflow` and `AgentInstanceReconcilerWorkflow` have no
  scenario yet); it starts no server, so it needs no `TEMPORAL_TEST_CLI`.
- **Dormant patches** (RFC-0006 §18.9 recommendation 2). A new
  `workflow.patched` id ships dormant for one release: it is listed in
  `DORMANT_PATCHES` in `server/services/temporal/patches.py`, and every worker
  that runs workflows (the manager's, the standalone worker and
  `create_worker`) passes `patch_activation_callback=activate_patch`. The SDK
  asks the callback about a patch id once per run, at the id's first
  `patched()` call outside replay when history holds no marker for it, so that
  release's runs take the old branch and record no marker, while replay still
  follows the markers in history. The next release removes the id from the set
  and runs start taking the new branch; a rollback to the release before then
  still replays, because that release has the branch. A fix for sends, money or
  approvals may activate at once instead. `test_workflow_identity_golden.py`
  fails when a dormant id names no `workflow.patched` marker in the code.
  `controller-spawn-backoff-v1` is the first dormant id. Since 2026-11-23 the
  owner has ruled out rollbacks, so a marker added after that date ships
  active (it is not listed in `DORMANT_PATCHES`), and its identity entry says
  so.
- **Release check.** `test_the_current_version_has_its_replay_histories` in
  `cli/tests/test_release_pipeline_config.py` fails a version that has no
  `fixtures/<version>/`. It also fails a set recorded on another CLI than the
  one pinned when it was recorded. It reads only `fixtures/<version>/`;
  supplementary sets are replayed but not checked here.
- **CI.** `backend-tests` runs the gate as its own step, in the job that runs
  `tests/temporal` on each OS, before that job's tests.
  That step first checks that `TEMPORAL_TEST_CLI` reports the pinned version
  (`_install.binary_versions`). The job sets `TEMPORAL_REQUIRE_NATIVE_REPLAY=1`,
  so a missing CLI fails the gate instead of skipping it.

What the user sees is documented in [Mobile workspace](../docs/mobile-workspace.md#resetting-phone-tasks)
and [Browser workspace](browser_workspace.md#direct-browser-tasks).

### Approved sends

A tool call that sends, made while the workflow asks first, is held as a draft (`services/approvals/tool_calls.py`)
instead of running. When the owner presses Send, `decide_approval` starts `ApprovedToolCallWorkflow`
(`services/temporal/approved_tool_call_workflow.py`, id `approval-send-<approval id>-r<revision>`, `payload_version` 1,
unsandboxed like the other framework workflows):

- it sleeps until the draft's Undo window closes (`grace_until`);
- `approvals.claim_send` moves the row from approved to sending, only at the revision the workflow was started for,
  with a claim token derived from the workflow run; an Undo, a newer Send or a cancel moved the row, and the
  workflow ends with nothing sent. A retried claim by the same run finds its own claim;
- it runs the node's own `node.<type>.v<n>` activity once (`maximum_attempts=1`), with the call's arguments over the
  node's settings; the activity runs only under that claim (`approval_execution` in its input);
- `approvals.record_outcome` records `sent`, `not_sent` (the node said it did not go) or `unknown` (the activity
  broke off, so it may have gone), and leaves the employee an `[update]` note for its next chat turn.

In a generation admitted with `approval_wait_version` 1 (a generation flag: frozen at Start through
`freeze_generation_harness`, kept by `_frozen_routing_from_input`, put on node and agent contexts by MachinaWorkflow and
carried to tool calls by `_INHERITED_SCOPE_KEYS`), the agent answering a chat run marks its tool calls
`approval_wait`, and a held one becomes a row its turn waits on (`runtime: turn`, RFC-0007 §4.6). AgentWorkflow ends
the call's admitted action and waits in `ApprovalWorkflow` (`services/temporal/approval_workflow.py`, id
`approval-<approval id>`, unsandboxed, TERMINATE with its parent): it reads the row (`approvals.read`, which ends it
`expired` past its expiry) and, while it is pending, waits for a `nudge` Signal or the row's expiry, then reads again,
and returns the owner's answer. Allowed, the turn waits for Resume, then claims, runs and records the call itself with
`run_approved_call` (the helper `ApprovedToolCallWorkflow` uses too), under the tool's own activity with one attempt
and ids `approval-claim-<id>`, `approval-send-<id>` and `approval-record-<id>`; the model reads the call's real result.
Declined, expired or cancelled, it reads why nothing ran. Every change to such a row nudges it
(`services/approvals/waiting.py`, an approval listener), and the chat watchdog's round nudges again a decided row its
wait has not read while the generation runs (`reconcile.renudge_turns`). A cancelled wait ends a pending row
`cancelled`; a Reset terminates the waits with their turns and cancels the workflow's open rows
(`reconcile.cancel_for_reset`). It takes no part in generation control, so Stop's tree walk leaves it out
(`execution_control.NON_PARTICIPANTS`). In such a generation the Approval node's activity is no admitted action
either (`workflow.APPROVAL_GATE_TYPE`, RFC-0007 §4.8): Stop completes while it waits for the owner, and the node after
it is admitted after Resume like any other. In older generations it still holds Stop until the owner decides.

A send that broke off midway outside `ApprovedToolCallWorkflow` leaves a card the same way (`outcome: unknown`, see
"Worker crashes mid-execution" below). A graph node's card keeps what the node sent, its templates resolved and its secrets left out;
its Send again runs the node with no graph and no tool arguments (`approvals.execution.node_context`), so nothing
resolves again and the node's saved settings put the secrets back.

The bookkeeping activities retry until they land. Both are in every framework worker's activity list
(`services/approvals/activities.py::APPROVAL_ACTIVITIES`), and the workflow class is in `_framework_workflows`. A
send that never started (the server stopped between the decision and the start) is started again by the approvals
reconcile; one that never reported ends `failed` with an unknown outcome. See
[Chat Protocol, Approvals](./chat_protocol.md#approvals).

## Config Node Filtering

Trigger-run graph construction first preserves the complete configuration
dependency graph through `services/run_graph.py`. After collecting downstream
work, it follows incoming configuration handles to a fixed point, including
each teammate's Context, Skills, model and tools regardless of edge order.
Configuration-only additions do not bring their unrelated outgoing main
branches into the run, and sibling triggers remain independent listeners.
Push, polling and cron runs share this selection with local deployments.
The configuration nodes remain available for capability and conversation
discovery; executable-node filtering below still excludes them from scheduling.

This selection changes child-workflow inputs only, preserving parent command
order and child identities. Existing children keep their recorded graph;
future firings use the corrected selection after the worker is upgraded.

Certain nodes provide configuration rather than executing:

```python
# Config handles - nodes connecting via these are filtered out
# (services/temporal/workflow.py)
CONFIG_HANDLES = {
    "input-context",
    "input-tools",
    "input-memory",  # replay/import compatibility for legacy input-memory graphs only
    "input-model",
    "input-skill",
    "input-task",
    "input-teammates",
}

# Trigger node types - event listeners, never scheduled as blocking activities
# Authoritative list: server/constants.py WORKFLOW_TRIGGER_TYPES (frozenset;
# the copy below can fall behind it). Omitting a trigger there
# is a silent failure: find_trigger_nodes filters on this set, so deploy
# ignores the node.
WORKFLOW_TRIGGER_TYPES = frozenset([
    "start", "cronScheduler",
    "webhookTrigger", "whatsappReceive",
    "whatsappBusinessReceive", "whatsappBusinessStatus",
    "discordReceive", "discordInteraction",
    "workflowTrigger", "chatTrigger", "taskTrigger",
    "twitterReceive", "googleGmailReceive", "telegramReceive",
    "emailReceive", "msMailReceive",
])

# Android service types (connect directly to agent input-tools) -- authoritative list
# in server/constants.py ANDROID_SERVICE_NODE_TYPES.
```

Config nodes are:
- Filtered from the execution graph
- Their configuration is passed to target nodes via node_data
- Not scheduled as activities

Trigger nodes that aren't the firing trigger are:
- Auto-completed with `{not_triggered: True}` output
- Never scheduled as blocking activities (would wait indefinitely for events)
- Marked `_pre_executed` in deployment runs by `_execute_from_trigger()`

## Retry & Fault Tolerance

| Scenario | Behavior |
|----------|----------|
| Ordinary node or agent-support Activity fails transiently | The shared ordinary default is 3 attempts with backoff; declared plugin policies and specialized support policies take precedence. |
| `AgentWorkflow` LLM-step activity fails | `LLM_STEP_RETRY` retries without limit (`maximum_attempts=0`, 5 s → 5 min backoff; `services/temporal/_retry_policies.py`) unless the provider error category is non-retryable (invalid_request, authentication, ...). Provider SDK retries stay disabled so Temporal owns the retry schedule and `retry_after` hints. |
| Worker crashes mid-execution | Workflow state replays from history; an unfinished Activity retries according to its timeout/retry policy on an eligible worker. Completed recorded work is not explicitly rescheduled by Resume. A node or tool call that is not safe to repeat (`services/approvals/repeats.py`) is not run again: its later attempt answers that it may have happened, and the owner gets a card (`tool_calls.redo_refusal` and `record_unknown`); a graph node's answer carries `requires_user_action`, so its employee pauses at once. |
| A Reset (or any terminate) closes a run while its Activity is in flight | Temporal tells a running Activity nothing: it learns at its next heartbeat, which the server answers with NotFound, and the SDK cancels it with `not_found` in its cancellation details. The worker interceptor ends such an attempt without a failure (`activity_end outcome=not_found`, INFO; the same for an attempt the server timed out while its run lives), where the SDK alone logs `Completing activity as failed` with a `CancelledError` traceback; a local timeout also reports NotFound and stays a failure. A node Activity cut this way leaves no "may have happened" card, chat step or error status once its generation has ended (`tool_calls.outlived_generation`): the Reset cleared the conversation the card would show in. In a generation that still lives (an attempt the server timed out, for one) the card is recorded as before. See [errors.md](./errors.md) entry 46. |
| A node/tool Activity times out | Temporal applies the scheduled retry policy. Graph timeout/heartbeat defaults and version 1 agent-tool/plugin options differ as described above. |
| A compensation or failure record fails (a delegation's cancel, a permit release, `coding.inline_delegation_status`, an approved call's bookkeeping, a job's `employee.job.failed`) | `DELEGATION_CLEANUP_RETRY` and `BOOKKEEPING_RETRY` retry without limit (1 s to 30 s). The activities are idempotent, so a row is never left `running` or `sending` by an outage. One that keeps failing shows as a `stuck_retry` attention item on Home after attempt 10, and a Reset terminates it and closes its rows. The no-assignments decision and `agent.finish_delegation` keep 3 attempts: their activities can raise errors a retry never fixes. |
| A graph Activity exhausts its retry policy | The graph receives Activity failure and follows its workflow failure path. |
| An agent tool exhausts retries or returns an error | The agent can receive a tool-error message and continue its loop; ordinary tool failure does not universally terminate the workflow. Non-retryable model/support failures follow their owning workflow's error handling. |

## File Structure

```
server/services/temporal/
├── __init__.py          # Exports TemporalExecutor, TemporalClientWrapper
├── activities.py        # NodeExecutionActivities class (legacy WebSocket round-trip path)
│   ├── execute_node_activity()   # Main activity method
│   └── _execute_via_websocket()  # WebSocket execution
├── plugin_activities.py # collect_plugin_activities() -> per-type node.{type}.v{ver} activities (F4.A)
├── agent_workflow.py    # AgentWorkflow loop + detached DelegatedTaskWorkflow
├── agent_activities.py  # collect_agent_activities() -> the agent.* activities (F4.B)
├── agent_instance_workflow.py # Serialized instance sessions, legacy reconciler replay and agent.instance.* Activities
├── workflow.py          # MachinaWorkflow class
│   ├── run()                     # Main orchestrator
│   ├── _filter_executable_graph() # Config node filtering
│   ├── _build_dependency_maps()   # Graph analysis
│   ├── _find_ready_nodes()        # Dependency resolution
│   └── _wait_any_complete()       # FIRST_COMPLETED wait
├── workflow_control_workflow.py  # WorkflowControlWorkflow (per-generation controller: triggers, signals, polling, pause)
├── execution_control.py         # Revision-ordered business admission and checkpoint accounting
├── execution_control_activities.py # Client-side Update bridge for independent-root enrollment
├── trigger_listener_workflow.py  # TriggerListenerWorkflow (legacy push-trigger listener)
├── polling_trigger_workflow.py   # PollingTriggerWorkflow (legacy polling listener)
├── workspace_tasks_workflow.py   # WorkspaceTaskControllerWorkflow (per-workflow admission + Reset for direct Workspace tasks)
├── node_invocation.py            # NodeInvocationWorkflow (one direct Workspace task)
├── approved_tool_call_workflow.py # ApprovedToolCallWorkflow (sends a held tool call once the owner approved it)
├── approval_workflow.py          # ApprovalWorkflow (a turn waits here for the owner's answer to a held call)
├── workspace_task_activities.py  # reset_workspace_task_runtime (activity workspace_tasks.reset_runtime)
├── schedules.py         # Temporal Schedule creation for cronScheduler
├── search_attributes.py # EVENT_SEARCH_ATTRIBUTES (7 custom SAs, incl. ControlEventTypes)
├── _retry_policies.py   # DEFAULT_ACTIVITY_RETRY / QUICK_ACTIVITY_RETRY / LLM_STEP_RETRY / PERMIT_WAIT_RETRY / DELEGATION_CLEANUP_RETRY / BOOKKEEPING_RETRY / ...
├── _interceptors.py     # ObservabilityWorkerInterceptor (activity_retry log, stuck_retry attention items, quiet end of an activity the server no longer has, workflow_start logs)
├── plugin_registry.py   # Temporal plugin registry
├── worker.py            # TemporalWorkerManager + TemporalWorkerPool
│   ├── start()                   # Start embedded worker
│   ├── stop()                    # Cleanup
│   └── run_standalone_worker()   # For horizontal scaling
├── lifecycle.py         # run_temporal_lifecycle (dev-server supervision, connect loop, wiring, watchdog)
├── payload_store.py     # External Storage on local disk: LocalPayloadStore, temporal_data_converter, sweep_payload_store
├── _runtime.py / _install.py / _handlers.py / _refresh.py  # dev-server supervisor, pooch installer, WS + refresh hooks
├── executor.py          # TemporalExecutor entry point
├── ws_client.py         # WebSocket connection pool for the legacy activity path
└── client.py            # TemporalClientWrapper (runtime heartbeat disabled)
```

Read the live module list from the directory; the tree above is a map, not an inventory.

## Implementation Notes

### Worker Registration (Critical)

For class-based activities, pass the **bound method**:

```python
# WRONG - causes "Activity <unknown> missing attributes"
activities=[self._activities]

# CORRECT - pass the bound method
activities=[self._activities.execute_node_activity]
```

### Activity Invocation (Critical)

When using class-based activities, invoke by **string name**:

```python
# WRONG - works only with standalone function activities
workflow.start_activity(execute_node_activity, args=[context])

# CORRECT - use string name for class-based activities
workflow.start_activity("execute_node_activity", args=[context])
```

### Runtime Configuration

Worker heartbeating is disabled to avoid warnings on older Temporal server versions. Core, the SDK's Rust side, writes its own logs to stderr through `CORE_LOG_FILTER` (`services/temporal/client.py`, also used by `worker.create_runtime`). The filter passes errors, plus the `[TMPRL1104]` warning for a workflow task over 5 s, which blocks every workflow on the worker. SDK 1.34 moved that warning from Python logging into Core, so an ERROR-only filter would hide it (`tests/temporal/test_core_log_filter.py`):

```python
runtime = Runtime(
    telemetry=TelemetryConfig(logging=LoggingConfig(filter=CORE_LOG_FILTER)),
    worker_heartbeat_interval=None,  # Disable runtime heartbeating
)
client = await Client.connect(server_address, namespace=namespace, runtime=runtime,
                              data_converter=temporal_data_converter(Settings()))
```

The data converter is the SDK's default with External Storage added (see [Server Management](#server-management)). Workers take it from the client, so nothing passes one to a `Worker`.

## Server Management

The Temporal binary + persistence are managed in-process by the plugin-folder pattern at [`server/services/temporal/`](../server/services/temporal/). Single supervised process — the official `temporal` CLI's `server start-dev` mode, per [docs.temporal.io/develop/python/set-up-your-local-python](https://docs.temporal.io/develop/python/set-up-your-local-python). The server-management sibling files (`_install.py`, `_runtime.py`, `_handlers.py`, `_refresh.py`, `lifecycle.py`, `client.py`, plus `__init__.py` for registry wiring) match the [Wave 11 plugin-folder pattern](./plugin_system.md#self-contained-plugin-folders) that `server/nodes/whatsapp/` uses for its Go binary; the rest of the package (see the file structure above) is the execution engine itself.

**What runs**: one process — `temporal server start-dev --port $TEMPORAL_FRONTEND_GRPC_PORT --ui-port $TEMPORAL_UI_PORT --db-filename ~/.opencompany/temporal.db --namespace default`, plus the pin's `dynamic_config` as `--dynamic-config-value` flags on every boot, because start-dev reads dynamic config only from its flags: `matching.enableFairness=true` and one task-queue partition (`matching.numTaskqueueReadPartitions=1`, `matching.numTaskqueueWritePartitions=1`; RFC-0006 T17). Both gRPC + Web UI bind to the same process (per docs.temporal.io/cli/server — "all running in a single process"). SQLite-backed durability; history persisted across restarts.

**A new server minor starts from an empty database** (RFC-0005 E16). `temporal.db.server.json` beside the database names the server that created it and its task-queue partition values, and `_install.prepare_database` runs before every spawn. A database with no marker, with one naming another server minor than the pin, or with other partition values than the pin's (partitions can be lowered safely only on a new database), is deleted together with its `-wal` and `-shm` files and the payloads stored beside it (`temporal.db.payloads`, below), and every CLI file that is not the pin's goes with it, so the pinned server starts empty; a patch release of the same minor keeps the database. Nothing is migrated:
- Every generation whose controller lived in the old database fails at boot with `controller_execution_missing`, and its owner resets and starts it, which clears its chat thread and Context.
- In-flight runs, Schedules, queued controller events and Temporal history are gone.
- The first release with the pin does this on every install, because no database before it has a marker. Its release notes must say so: it breaks the N-1 upgrade contract (RFC-0004 Q1) once, by the owner's choice of 2026-10-23.

**Large payloads live beside the database, not in Event History** (External Storage, Temporal's [Claim Check pattern](https://docs.temporal.io/ai/cookbook/claim-check-pattern-python); adopted 2026-12-07, on by default). The client connects with `temporal_data_converter(Settings())` ([`services/temporal/payload_store.py`](../server/services/temporal/payload_store.py)), and workers take their converter from the client. The SDK hands every payload of 256 KiB or more (its own threshold) to a storage driver and records a small reference in its place: activity inputs and results, workflow inputs and results, Signals, Updates, Queries, continue-as-new inputs, memos, failure details and Schedule arguments. Readers get the full value back, so workflow and activity code is unchanged, and replay does not compare how a payload is encoded, so there is no patch marker. A payload over the server's 2 MiB limit for one payload passes as well, because the server only receives the reference (the real-server test sends a 3 MiB activity result).
- **The driver.** The SDK ships only an S3 driver, so `LocalPayloadStore` is OpenCompany's own: one file per payload at `<TEMPORAL_SQLITE_PATH>.payloads/<first two hex characters>/<SHA-256 of the bytes>` (`temporal.db.payloads` by default). Identical payloads share a file. The workflow a payload is stored for is not part of the name, because another workflow often reads it: a child's result is read by its parent, and a Schedule's argument by the run it starts. A read checks that the claim is a hash before it becomes a path, then checks the bytes against it.
- **Who stores.** Only a backend whose Temporal server is its own child, the one it started on this install's database (`_runtime.runs_own_server`), while `TEMPORAL_EXTERNAL_STORAGE_ENABLED` is true. The check is made for each payload. A child counts once it has stayed up for 30 seconds (`TemporalServerRuntime.settled`): `start-dev` exits about 0.2 s after its spawn when it finds the port taken, and for that moment the server that answers on the port is another install's. An install that points at an external server, distributed mode included, keeps every payload inline: its workers share no folder and nothing would sweep it. So does a second install on the same machine that found the Temporal port already served by the first one's server (`ensure_started` leaves a served port alone): the histories on that server are not its own, so it neither stores there nor sweeps its folder against them. The driver is registered either way, so payloads stored earlier stay readable.
- **Cleanup.** Nothing in Temporal deletes a stored payload. The dev-server watchdog runs `sweep_payload_store` at its first healthy probe of a server that is its own (above) and every six hours after, as a task of its own, and the sweep asks once more whether the server is still its own before it deletes. The sweep lists the files last stored more than a day ago and reads the server only when there are any: every Schedule's description, then every running execution's history, then every execution's, then running ones once more for a run started meanwhile. A file is deleted when none of them contains its name. Storing a payload again makes its file new (the modification time is the record), a file younger than a day is always kept (a start, a Signal or an Update can carry a reference that no history holds yet), and a sweep that could not read everything deletes nothing. The rule this rests on is that a reference is stored when it is written. The SDK passes a raw payload through unstored, so code that puts back arguments a Schedule no longer holds, as the rollback in `services/employees/safe_apply.py` does, passes them as values. (An update that keeps the Schedule's current arguments, such as the pause-state restore in the same file, may pass them through: the Schedule names their files the whole time.) The dev server keeps a closed run for 24 hours, so a payload goes about a day after the last history that names it, and a run paused for months keeps everything it can still read. The sweep reads histories and Schedule descriptions only. A reference the server holds anywhere else (a pending activity's heartbeat details, a Schedule's last completion result, an Update it has not accepted yet) is not seen, so nothing of 256 KiB or more may be put there for longer than a day: today heartbeat details are short strings and the cron workflow returns a small dict.
- **Failure.** A missing or damaged file raises `PayloadStoreError`, a plain `RuntimeError`. While a workflow task is decoded that fails the task, not the run: the run shows as stuck (the `stuck_runs` attention item) until the file is back or Reset ends it. An activity whose input cannot be read fails that attempt, which counts against its retry policy, so an activity allowed one attempt fails. A result that cannot be stored (a full disk) fails the attempt the same way, after the activity's work was done.
- **What it does not change.** The continue-as-new size guards measure before storage and still refuse at 1,900,000 bytes (`AgentContinuationTooLarge`, `ControllerContinuationTooLarge`). Payloads under 256 KiB stay in history. The Temporal Web UI shows a reference where a payload was stored, and reading a history offline needs the folder as well as `temporal.db`. A client that connects without this converter cannot read a stored payload (`[TMPRL1105]`), which is why the maintenance command in `services/employees/reconcile_jobs.py` connects with it too.
- Locked by `tests/temporal/test_payload_store.py` and, on the pinned server, `tests/temporal/test_payload_store_integration.py`. External Storage is a preview API in SDK 1.34, so an SDK upgrade must pass both.

**Modern libs doing the heavy lifting** (zero custom infrastructure code):
- **[`pooch`](https://pypi.org/project/pooch/)** — `services/temporal/_install.py` downloads the official `temporal` CLI release pinned in [`server/config/temporal_cli.json`](../server/config/temporal_cli.json): one exact version, its server version, and each platform's archive name and SHA-256 copied from the release's `checksums.txt` (RFC-0004 D1). pooch checks the archive against that hash before extracting it (`known_hash`), so a tampered or truncated download fails and a cached archive that stops matching is fetched again. Cross-platform (Windows zip / macOS+Linux tar.gz), cached at `<DATA_DIR>/packages/temporal/<version>/` via `_cache_dir() = core.paths.package_dir("temporal")` (pooch's `path=` argument). Every other file under `packages/temporal/`, including the unpinned `temporal_cli_latest_*` archives earlier releases fetched, is deleted when the database starts from new (above); a patch bump of the same minor keeps the previous version's folder until then. The retrieve call passes an explicit `downloader=pooch.HTTPDownloader(timeout=300, progressbar=True)`: the timeout is per-socket-read (not total transfer), so arbitrarily slow links can finish the fetch — pooch's 30 s default aborted them — and `progressbar` must live on the downloader because `retrieve()` ignores its own kwarg when `downloader=` is explicit. Failed downloads never poison the cache (pooch writes to a temp file and renames atomically on success). Standalone entry: `python -m services.temporal._install` — invoked **fatally** by `company build` step [6/6] (so first `company start` doesn't pay the download; contract locked by `test_temporal_install_is_fatal_on_failure`) and **non-fatally** by npm postinstall (`scripts/install.js` try/catch — `TemporalServerRuntime._pre_spawn()` re-downloads lazily on first `company start`, so a failed eager fetch never fails `npm install -g`). The binary cache survives `company clean` (`packages` is in `_OPENCOMPANY_KEEP`, `cli/commands/clean.py`). Pre-fix this used `pooch.os_cache("opencompany-temporal")` (`~/.cache/OpenCompany/opencompany-temporal/` etc.) — a separate OS-cache namespace operators reported as "not local"; it now sits under DATA_DIR alongside the Stripe binary and the shared npm tree.
- **`BaseProcessSupervisor` + `BaseSupervisor`** (`server/services/_supervisor/`) — the in-house supervisor base classes that `server/nodes/whatsapp/_runtime.py` also uses. Provides cross-platform signal handling (POSIX `setsid` + Windows Job Objects + `CREATE_NEW_PROCESS_GROUP` for graceful `CTRL_BREAK_EVENT` shutdown), restart policy via tenacity, log draining, status snapshots. We subclass both — zero custom supervisor logic.

**Lifecycle wiring (July 2026)**: backend-owned, and modular — the whole Temporal runtime story lives in [`services/temporal/lifecycle.py`](../server/services/temporal/lifecycle.py) (`run_temporal_lifecycle`); `main.py` only schedules it as one background task. The module owns: (1) dev-server supervision via `TemporalServerRuntime.ensure_started()` before each connect attempt — a TCP probe on the gRPC port skips the spawn when a server (previously spawned or externally managed) is already listening, and non-loopback `TEMPORAL_SERVER_ADDRESS` values are never spawned at; (2) the forever-retrying connect loop; (3) the config-gated startup sweep; (4) executor + worker manager + worker pool wiring; (5) the boot-time workflow-control reconcile (`services.deployment.handlers.reconcile_active_controls_on_boot`); and (6) a **resident dev-server watchdog** — after startup the task stays alive, probing every `TEMPORAL_HEALTH_MONITOR_INTERVAL_SECONDS` and respawning a dev-server child that died (or restarting a supervisor-owned child that wedged: port bound but gRPC not SERVING for 4 consecutive probes). Every 5 minutes, after a healthy probe, it also counts running workflows with `TemporalReportedProblems` set (the server sets it after 5 failed workflow tasks in a row, pinned in `config/temporal_cli.json`: a non-determinism error, an oversized task, a bug in workflow code) and keeps one `stuck_runs` attention item on Home while the count is above 0 (`services/attention.py`). At its first healthy probe of a dev server that has stayed up, and every six hours after, it starts the stored-payload sweep (above) as a task of its own, leaves a sweep that is still running to finish, and cancels it at shutdown. Separately, `main.py` runs `services/loop_watchdog.py` for the whole process: it logs one WARNING when the event loop is blocked (a tick 250 ms or more late) and one INFO line, with the worst lag, once it has been responsive for 5 s; a single gap of 30 s or more logs as a possible sleep. It only logs. The runtime registers with `services._supervisor.register_supervisor` so `shutdown_all_supervisors()` actually stops it at teardown. The CLI no longer supervises Temporal: the `_temporal_specs.py` command helpers and the `_supervised_runtime.py` shim were deleted (the shim was a full second server-venv Python process, ~81 MB resident, plus a ~28 MB resident `uv run` parent — pure supervision overhead).

**Worker crash-restart (months-long durability)**: the SDK `Worker` is single-use — a second `run()` on the same instance raises `RuntimeError("Already started")`. Both restart loops therefore REBUILD a fresh worker per attempt: `TemporalWorkerManager._run_worker` via `_build_worker()`, and every `TemporalWorkerPool` queue worker runs under `_run_queue_worker` (previously a bare `worker.run()` task — one crash silently killed the queue's only worker and its activities pended forever). Backoff knobs: `TEMPORAL_WORKER_RESTART_BACKOFF_SECONDS` / `_MAX_SECONDS`. Locked by `tests/temporal/test_worker_restart.py`.

**WS surface**: `_handlers.py` registers `temporal_status` / `temporal_start` / `temporal_stop` via `services.ws_handler_registry.register_ws_handlers`. `_refresh.py` registers a status-refresh callback via `services.status_broadcaster.register_service_refresh`, which seeds the FE health indicator once at startup (refresh callbacks run once, in a background task, not on each WebSocket connect).

**Months-long durability contract**: running and paused deployments retain their
Temporal histories across backend restarts. New child starts have no Workflow
lifetime cap; individual Activities retain their declared attempt timeouts and
retry limits. History pressure triggers continuation rather than a periodic
restart. Existing executions can still have timers recorded by an older start;
removing a timeout from new start options does not erase those timers. The
poll-interval floor is unconditional, while controller queue and execution
control changes use the version gates below. The strongest Stop/Resume
guarantee applies to version 1 generations with their controller chain intact.

- **No lifetime caps on new child runs.** Trigger/cron-spawned `MachinaWorkflow` runs, agent children, and delegated-task runners previously carried 1-2h `execution_timeout`/`run_timeout` — Temporal's timeout timers keep ticking through a cooperative pause, so any pause longer than the cap silently terminated the run (and a timed-out delegated runner skipped its compensation: leaked permit + stuck task row). New executions start children unbounded (no patch marker was retained for this change). The live `workflow.patched` markers are `machina-conditional-edges-v1`, `machina-run-record-v1`, `machina-chat-run-v1`, `workspace-node-cancellation-v1` and `workflow-node-user-action-error-v1` in `services/temporal/workflow.py`, `machina-trigger-listener-node-filter` in `services/temporal/trigger_listener_workflow.py`, and `workspace-task-activity-policy-v1`, `agent-user-action-error-v1` and `agent-blocked-tool-turn-save-v1` in `services/temporal/agent_workflow.py`; the list grows, so check it with `grep -rn "workflow.patched(" server/services/temporal`. `machina-run-record-v1` gates the `workflow_runs.record_completion` activity that trigger-spawned runs schedule when they finish, for Normal mode's "done today" (see [normal_mode.md](./normal_mode.md#done-today)). `machina-chat-run-v1` gates the `chat_run.start` / `chat_run.finish` activities a run spawned by the owner's chat message schedules to claim and finish its chat run; the run id is read only from an event whose source is `opencompany://services/chat` (see [chat_protocol.md](./chat_protocol.md#runs)). `workflow-node-user-action-error-v1` gates `MachinaWorkflow._node_failure`: when a node's activity or child workflow raises, it follows the error's causes to an `LLMError.*` or `MissingAgentProviderCredential` failure whose details carry `requires_user_action` (a missing or rejected key, billing, quota, permission, an unknown model or a wrong base URL) and returns a `NodeUserError` result with that message, its `hint` and `retryable: false` instead of the bare error text, so `chat_run.finish` records the hint and `workflow_control.pause_on_failure` pauses the deployment on that first failure rather than counting it toward the threshold. `agent-user-action-error-v1` gates the matching stop in `AgentWorkflow`: a tool result (a delegated agent's included) with an `error` and `requires_user_action` ends the run after that tool turn, before another model request or compaction, and the agent clears its active skills, emits `failed` and returns the error as a `NodeUserError`. `agent-blocked-tool-turn-save-v1` gates the `agent.persist_turn` activity that this stop runs first when the agent has a conversation key (a Context node in a started generation): it appends the turn's tool results to the stored conversation (`append_tool_results`), so the conversation does not end on unanswered tool calls. The two `workspace-*` markers are described under [Direct Workspace tasks](#direct-workspace-tasks). Liveness is the activity layer's job: node activities heartbeat every 30s against a 2-minute `heartbeat_timeout`; their `start_to_close` is a generous 24h ceiling, not 10 minutes. The subagent-permit wait uses `PERMIT_WAIT_RETRY` (unlimited attempts) so a queued delegation waits as long as admission takes instead of failing after ~3h.
- **History-pressure continue-as-new everywhere.** Temporal terminates any workflow around ~51,200 history events. `WorkflowControlWorkflow` (which multiplexes all of a deployment's triggers into one history) now rolls over on `is_continue_as_new_suggested()` / a 10K-event soft cap, carrying trigger specs, per-trigger provider `seen_ids` (written back into the spec after every poll cycle), queued push events, the bounded dedup baseline, and the control state — a rollover works mid-pause too, since a paused controller still accretes signal history. `TriggerListenerWorkflow`/`PollingTriggerWorkflow` gained the same pressure check (the old `_processed_count >= 16_000` gate was unreachable: real spawns cost ~15-25 events each, and polling counted only emitted events while a quiet mailbox burned ~11 events/cycle — dead in ~3 days at the 60s default). Poll intervals are clamped to a 30s floor (`_MIN_POLL_INTERVAL_S` in `polling_trigger_workflow.py` and `workflow_control_workflow.py`), with no patch gate. Each poll attempt runs under `min(180 s, 4 x the interval)` (`POLL_ACTIVITY_MAX_S`), because Stop and rollover wait for an admitted poll through all three attempts of its retry policy. Because run ids change on rollover, **controller handles are addressed by workflow id only, never run_id-pinned** (`_controller_handle`, manager `register_trigger`).
- **A bug in workflow code fails the task, not the run.** A plain exception from workflow code (anything but a Temporal `FailureError` or `asyncio.TimeoutError`, as `services/temporal/_exits.is_workflow_bug` decides) leaves the run open while the SDK retries its task, and a release that fixes the code replays it. So exit cleanup records nothing for a bug: the run methods of `MachinaWorkflow`, `EmployeeJobWorkflow`, `AgentWorkflow`, `DelegatedTaskWorkflow`, `PiInlineDelegationWorkflow`, `NodeInvocationWorkflow` and `PiCodingAgentWorkflow`, and AgentWorkflow's delegation-start arms, re-raise it before their cleanup. Cleanup recorded first would make the history unreplayable by the fixed code. The per-event handlers of the controller, the trigger listener and the polling listener re-raise it too, instead of logging it and skipping the event. The run then shows as stuck with failing tasks (the ERROR log above, the Temporal UI, and Home's attention line once five tasks in a row have failed, the `stuck_runs` item) until a fix ships or Reset ends it. A stuck run stays registered with its controller, so a Stop answers `transition_pending` after 10 s and the row stays `pausing`; Reset is the way out. Some arms still swallow a bug and log it: AgentWorkflow's tool, LLM-step and compaction arms, the controller's poll-task arms and the cron workflow (follow-ups). No patch marker: the cleanup changes only on paths that already end in a failed task, and no history recorded before the per-event change survives the fresh-start release that ships it (RFC-0006 §18.2).
- **dispatch.emit controller narrowing.** Controllers advertise their push event types via the `ControlEventTypes` keyword-list Search Attribute (upserted as triggers register); `dispatch.emit` skips controllers with no matching trigger instead of signalling every running controller with every platform event (each unmatched signal was ~4 immutable history events — one busy deployment burned every other controller's rollover budget). Controllers without the attribute (pre-upgrade histories) keep match-all behaviour.
- **Boot-time reconcile** (`reconcile_active_controls_on_boot`, called from the lifecycle module after workers start): first runs once more, inline, a Reset a crash left `resetting` (a failure leaves the row `resetting`; a slow one delays the rows after it and the dev-server watchdog), runs the lazy `_reconcile_control` over every other active control row, converges `starting` rows a crash left behind (controller alive with triggers registered → `running`; alive-but-empty for a graph that declares triggers → `failed` + controller closed; vanished → `failed`), and re-arms the process-local half of running/paused generations from the persisted graph snapshot — DeploymentManager state, in-process collectors for non-canary trigger types, cron pause posture. Idempotent by construction (controller `register_trigger` keyed by listener id, legacy starts use `USE_EXISTING`, cron creation preserves server-owned pause state).

**Controller event accumulation.** `controller-durable-queue-v2` preserves FIFO across carried events and the existing durable spillway. New execution-control version 1 histories also record `controller-event-accumulator-v1`: pending IDs remain protected beyond the recent-ID window, rollover includes Signals received during spill Activities, and a duplicate deterministic child start cannot block subsequent events. Legacy and pre-marker histories retain their recorded paths. Trigger processing stays immediate; no inactivity batching is added. The queue-paging activities (`controller.queue.read`, `controller.queue.spill`) retry without limit (`QUEUE_PAGING_RETRY`): both are idempotent, so a database outage cannot fail a controller that a version 1 generation could not rebuild, and paging that keeps failing shows as an attention item. See [event accumulation during Stop and rollover](./temporal-workflow-control.md#event-accumulation-during-stop-and-rollover) for scope and delivery limits.

**Controller spawn backoff.** On the durable-queue path, a spawn that fails (anything but a duplicate start with the accumulator) evaluates `controller-spawn-backoff-v1` (RFC-0006 §11.6 rec 2, §7.4 A1). With the marker, the failure is counted on the event itself (`_spawn_attempts`, with the retry time in `_spawn_retry_at`, so both ride continue-as-new and spills), and the event waits behind the rest of the queue for 5 s, 30 s, 2 min and then 10 min while later events start; the main loop's wait gets a timer, at the earliest retry time, only when nothing else can run and such an event waits, so a run with no failed spawn issues the same commands as before. When every event read back from the overflow store waits (a continue-as-new carried or spilled them), the loop reads the next page at once rather than at the retry time, checking history pressure between those reads, so a rollover the history asks for comes first. The fifth failure writes the event, with the exception's type in `_dead_reason`, to the dead rows: `controller.queue.spill` under `<controller id>:dead` (`controller_queue.dead_letter_id`), which `controller.queue.read` never reads back. The queue moves on, and with the accumulator the event is finished like a started one. The child run never sees the two fields. Without the marker, the event goes back to the head and is tried every 5 s, blocking every event behind it, which is what every history before the marker recorded. Reset deletes the generation's dead rows, with the chunk rows of a large one whose spill stopped part way (`controller_queue.clear_dead_letters`), and deleting the workflow deletes them with its other controller rows (`employees.store.delete_for_workflow`). The marker ships dormant (see [dormant patches](#the-replay-safety-net-rfc-0005-phase-1)), in 0.3.2 and still in 0.3.3, so no run takes the backoff yet; removing it from `DORMANT_PATCHES` activates it.

**Controller Update traffic.** Fresh version 1 histories record `controller-messaging-v1` so successful Updates can request history-pressure rollover even without event Signals or pollers. The same gate prevents producer-only Safe Apply compatibility messages from reopening a stopped generation. Pure Update validators reject malformed control requests before acceptance; the main loop waits for handlers before rollover. See [workflow messaging review](./temporal-workflow-control.md#workflow-messaging-review).

**Startup sweep (debug-only escape hatch)**: [`TemporalClientWrapper.terminate_running_workflows`](../server/services/temporal/client.py) — gated on `TEMPORAL_TERMINATE_RUNNING_ON_STARTUP` (default **`false`**; keep it false — setting `true` converts every boot into a namespace-wide terminate sweep). Even when enabled, any control row in an active state (the shared `WORKFLOW_CONTROL_ACTIVE_STATES`, which includes `resetting`) vetoes the sweep. History is preserved (UI shows workflows as `Terminated`, not deleted); only active execution stops.

**Port management**: Temporal owns `TEMPORAL_FRONTEND_GRPC_PORT` (gRPC) + `TEMPORAL_UI_PORT` (Web UI). Both bound by the same `temporal.exe` process; both listed in `cli.config.Config.all_ports` so `company stop`'s port-freeing pre-flight covers them. The same process also serves an HTTP API that takes workflow commands without authentication, and a Prometheus `/metrics` endpoint; `_runtime.py` pins them to `TEMPORAL_HTTP_PORT` and `TEMPORAL_METRICS_PORT` (read from `.env.template` with `env_int`, no Settings field). Unpinned, each would take a random free port that the network policy (`services/netpolicy.py`) could not refuse to the HTTP request node.

**Direct CLI access**: the pooch-installed `temporal` binary lives under `<DATA_DIR>/packages/temporal/<version>/` (= `~/.opencompany/packages/temporal/<version>/` by default, on every OS), where `<version>` is the pin in `server/config/temporal_cli.json`. Run `temporal --version`, `temporal workflow list`, etc. directly from there.

**Cluster tunables** — all sourced from `.env.template` (canonical defaults; no Python-side fallbacks). Settings fields with `Field(env="...")` require the env var to be present, surfaced via `cli.config.load_config()`'s `.env.template` → `.env` → `os.environ` merge.

| Setting | Env var | `.env.template` default | Purpose |
|---|---|---|---|
| `temporal_enabled` | `TEMPORAL_ENABLED` | `true` | Default for `WorkflowService.use_temporal` when the call omits it. False selects eligible local execution; managed teams and newly admitted Pi Coding Agent work still require Temporal. |
| `temporal_server_address` | `TEMPORAL_SERVER_ADDRESS` | `localhost:<TEMPORAL_FRONTEND_GRPC_PORT>` | Address the Python SDK client connects to. |
| `temporal_namespace` | `TEMPORAL_NAMESPACE` | `default` | Bootstrapped at server start. |
| `temporal_task_queue` | `TEMPORAL_TASK_QUEUE` | `machina-tasks` | Default task queue for the embedded worker. |
| `temporal_per_type_dispatch` | `TEMPORAL_PER_TYPE_DISPATCH` | `true` | F4.A flag — per-type activity dispatch. |
| `temporal_agent_workflow_enabled` | `TEMPORAL_AGENT_WORKFLOW_ENABLED` | `true` | F4.B flag — agent-as-child-workflow. |
| `temporal_frontend_grpc_port` | `TEMPORAL_FRONTEND_GRPC_PORT` | see `.env.template` | gRPC port (`--port`). Drives the readiness probe. |
| `temporal_ui_port` | `TEMPORAL_UI_PORT` | see `.env.template` | Web UI port (`--ui-port`). CLI default is `--port + 1000`; pinned into the serial block that starts at `PYTHON_BACKEND_PORT` instead. |
| `temporal_sqlite_path` | `TEMPORAL_SQLITE_PATH` | `temporal.db` | SQLite file (`--db-filename`). Resolved relative to `DATA_DIR` (= `~/.opencompany/`) unless absolute — flat under `~/.opencompany/` like `credentials.db` / `workflow.db`. |
| `temporal_external_storage_enabled` | `TEMPORAL_EXTERNAL_STORAGE_ENABLED` | `true` | External Storage: payloads of 256 KiB or more are stored in the folder beside the SQLite file (`temporal.db.payloads`) and Event History holds a reference. Applies only while the Temporal server is this backend's own child. False, after a restart, stops new payloads being stored; stored ones stay readable. Carries a matching Python default, locked on by `tests/temporal/test_payload_store.py`. |
| `temporal_graceful_shutdown_seconds` | `TEMPORAL_GRACEFUL_SHUTDOWN_SECONDS` | `30` | `CTRL_BREAK_EVENT` (Windows) / `SIGTERM` (POSIX) → tree-kill grace window. Shared with the embedded worker shutdown. |
| `temporal_terminate_running_on_startup` | `TEMPORAL_TERMINATE_RUNNING_ON_STARTUP` | `false` | Debug-only startup sweep (see the durability contract above). Keep false so running and paused deployments survive restarts. |
| `temporal_health_monitor_interval_seconds` | `TEMPORAL_HEALTH_MONITOR_INTERVAL_SECONDS` | `15` | Resident dev-server watchdog probe cadence (lifecycle module; loopback deployments only). |
| `temporal_health_check_attempts` | `TEMPORAL_HEALTH_CHECK_ATTEMPTS` | `5` | Startup readiness gate: how many times to poll the WorkflowService gRPC health check for SERVING (after the gRPC port binds) before the worker / visibility sweep act. Bounded — the unbounded layer is the lifecycle reconnect loop. Carries a matching Python default so a pre-existing `.env` keeps booting. |
| `temporal_health_check_delay_seconds` | `TEMPORAL_HEALTH_CHECK_DELAY_SECONDS` | `0.5` | Delay between readiness-probe attempts. |
| `temporal_health_check_timeout_seconds` | `TEMPORAL_HEALTH_CHECK_TIMEOUT_SECONDS` | `2.0` | Per-attempt timeout for one gRPC health-check call. |
| `temporal_sweep_attempts` | `TEMPORAL_SWEEP_ATTEMPTS` | `4` | Boot-time terminate-running sweep: retries for the Visibility query that races shard acquisition ("shard status unknown") before giving up for that boot. Only relevant when `TEMPORAL_TERMINATE_RUNNING_ON_STARTUP=true`. |
| `temporal_sweep_backoff_seconds` | `TEMPORAL_SWEEP_BACKOFF_SECONDS` | `0.5` | Linear backoff base for the sweep retries (`attempt x base`). |
| `workflow_control_crash_recovery` | `WORKFLOW_CONTROL_CRASH_RECOVERY` | `pause` | After an UNCLEAN shutdown (kill/crash, dirty-bit marker), boot pauses generations still `running` so the user consciously resumes; `resume` restores them running. Clean restarts always restore as-is. |
| `workflow_control_missing_controller` | `WORKFLOW_CONTROL_MISSING_CONTROLLER` | `pause` | Legacy generations can converge to `paused` and rebuild on Resume; `fail` keeps Reset-only recovery. Version 1 fails closed when its controller is lost because an empty replacement cannot recover authoritative root membership. |
| `workflow_control_pause_on_failure` | `WORKFLOW_CONTROL_PAUSE_ON_FAILURE` | `true` | Circuit breaker: repeatedly-failing trigger-spawned runs pause their deployment (fix + Resume) instead of firing into the same error indefinitely. Evaluated activity-side; never touches recorded commands. |
| `workflow_control_pause_on_failure_threshold` | `WORKFLOW_CONTROL_PAUSE_ON_FAILURE_THRESHOLD` | `3` | Failed runs that trip the breaker, each within the window of the one before — one node hiccup never pauses a deployment. `1` = pause on the first failure. A success does not reset the streak; Resume and a trip clear it. |
| `workflow_control_pause_on_failure_window_seconds` | `WORKFLOW_CONTROL_PAUSE_ON_FAILURE_WINDOW_SECONDS` | `600` | The longest gap between two failed runs that still continues a streak; a longer gap starts a new one (streak state lives in the cache table with a matching TTL). |

Full recovery-policy semantics: [temporal-workflow-control.md → Recovery policies](./temporal-workflow-control.md#recovery-policies).

The legacy `TEMPORAL_SERVER_READY_TIMEOUT_SECONDS` knob (CLI-supervised-era readiness wait) was removed — it had no consumer since the backend-owned cutover. The temporary agent-engine cutover variable that was read directly rather than through `Settings` is gone too, and nothing replaced it: there is one engine, and no engine selector is recorded per execution (see the `agent.prepare_payload` note above).

## Debugging

The Web UI is at `http://localhost:<TEMPORAL_UI_PORT>`; the UI's HTTP API rides the gRPC port + 1000.

### Reading Temporal tracing output

The compact OpenTelemetry formatter intentionally places one completed span on
one line. Several lines for a single node are normal because they describe
different layers of the same execution:

| Span or log | Layer and interpretation |
|---|---|
| `StartActivity:<activity>` | Workflow-side scheduling span; propagates trace context but does not execute the node body |
| `RunActivity:<activity>` | Worker-side invocation span covering the activity attempt |
| `node.<type>.execute` | OpenCompany application span around the plugin's `execute()` body |
| `CompleteWorkflow:AgentWorkflow` | Agent child workflow reached a terminal state |
| `CompleteWorkflow:MachinaWorkflow` | Parent graph workflow reached a terminal state |

`CompleteWorkflow ... 0ms` is expected. Temporal creates the completion span at
one replay-safe workflow timestamp, so its duration is not the workflow's
wall-clock runtime. An `AgentWorkflow` completion and a `MachinaWorkflow`
completion are also separate parent/child lifecycle events.

Exact adjacent pairs are not expected. If `StartActivity`, `RunActivity`, or
`CompleteWorkflow` appears twice with the same operation name,
`temporalWorkflowID`, `temporalRunID`, and (when present)
`temporalActivityID`, inspect interceptor ownership before investigating task
retries. The shared client already carries `TracingInterceptor`, and the SDK
prepends it to workers; adding a second instance to `Worker(...,
interceptors=...)` creates two nested spans with the same Temporal attributes.
The compact formatter does not print OpenTelemetry span IDs, which makes those
distinct spans look byte-for-byte identical.

Verification checklist:

1. `Client.connect(...)` contains one `TracingInterceptor`.
2. Manager, pool, standalone, and test worker constructors do not add another;
   their explicit list contains `ObservabilityWorkerInterceptor` and any
   distinct plugin interceptors only.
3. Temporal Event History contains one activity attempt unless a real retry
   occurred.
4. The application log contains one `node.<type>.execute` span for one node-body
   invocation.

After correcting duplicate instrumentation, one `StartActivity`, one
`RunActivity`, and one application node span may still appear for the same
activity. Those are expected scheduling, worker, and application layers—not
duplicate execution.

```bash
# Temporal Web UI
open http://localhost:$TEMPORAL_UI_PORT

# List workflows via the local CLI binary (under <DATA_DIR>/packages/temporal/<version>/)
~/.opencompany/packages/temporal/<version>/.../temporal.exe workflow list --address localhost:$TEMPORAL_FRONTEND_GRPC_PORT

# Re-fetch the binary at any time
uv run python -m services.temporal._install
```
