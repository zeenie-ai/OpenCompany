# Known Errors & Troubleshooting

Documented root causes and fixes for errors encountered in OpenCompany development and production.

## Codex CLI: sign-in, parameter validation and model rejection

These are separate failure stages; a successful login does not establish that a
selected model is available. See the [Codex guide](codex_agent.md) for the
managed paths, native log locations and current execution contract.

| Symptom | Root cause and recovery |
|---|---|
| Historical “Codex login is not yet wired” response | The old handler always failed. The managed browser/device flow replaces it; restart an older running backend to load the implementation. A personal global CLI login is separate from the app's `CODEX_HOME`. |
| `tasks` / `allowed_credentials`: “Input should be a valid list” for saved nulls | The panel can persist absent list defaults as null. Codex now matches Claude's `null -> []` validator through both direct and Temporal execution; other malformed non-list values remain errors. |
| HTTP 400 `model_not_found`, empty response and zero usage | The native service rejected an explicit model before generation. Auto omits `--model`; clear an obsolete saved Model or task override rather than silently selecting another model. ChatGPT and API-key availability can differ. |
| `input=no` while the task contains a prompt | The collection log describes upstream input, not the saved Prompt field. Check the task prompt and native user event. Successful MCP setup followed by provider rejection is not an input-parser failure. |

Nested provider JSON now becomes a readable task error with safe error-code and
status metadata. MCP DELETE during failure cleanup is not necessarily the
cause. New application defaults do not rewrite saved overrides or admitted
Temporal snapshots. In `company dev`, Python does not hot-reload: stop the
existing foreground run and use `bun run dev` once after backend/config edits.

---

## 1. SQLAlchemy Import Hang (Windows)

**Symptom**: Backend hangs at startup with no output after `Importing DI container + all services...`. The process is alive but never binds `$PYTHON_BACKEND_PORT`. `import sqlalchemy` blocks indefinitely.

**Root cause**: Git worktrees nested inside the project root (e.g., `.claude/worktrees/`) cause Windows Defender real-time scanning to fan out across all worktree directories when Python loads `.pyd` (native DLL) files. SQLAlchemy has 5 Cython `.pyd` files (`collections`, `immutabledict`, `processors`, `resultproxy`, `util`) loaded sequentially during import. Defender's scan queue backs up across the worktree copies, blocking `LoadLibrary()` for minutes per file.

**Contributing factors**:
- Each worktree contains its own `.venv/`, `node_modules/`, and source tree (thousands of files)
- Windows Search Indexer and Defender monitor directory trees recursively from the project root
- The package manager's store layout (pnpm's `.pnpm-store` hardlinks at the time; bun's isolated linker now symlinks each worktree's `node_modules/` through its `node_modules/.bun/` store) creates additional file-system contention
- Killing the hung Python process does NOT help -- the next attempt restarts the scan queue from scratch

**Fix**: Move or remove worktrees from inside the project root.

```bash
# Remove worktrees
git worktree remove .claude/worktrees/<name>

# Or move them outside the project root
git worktree move .claude/worktrees/<name> ../opencompany-worktrees/<name>
```

**Prevention**: Keep git worktrees as siblings of the project, not nested inside it. For example:
```
d:/startup/projects/
  OpenCompany/                  # main project
  opencompany-worktrees/        # worktrees outside the project root
    credentials-scaling/
    native-llm-sdk/
```

**Verification**: After removing worktrees, `import sqlalchemy` should complete in <1 second:
```bash
cd server && uv run python -u -c "import time; t=time.time(); import sqlalchemy; print(f'{time.time()-t:.2f}s')"
```

### 1a. SQLAlchemy Hang Persists After Removing Worktrees

**Symptom**: Even after moving worktrees outside the project root and adding the `.venv` to Defender exclusions, `import sqlalchemy` still hangs. Only a system reboot resolves it.

**Root cause**: Defender's minifilter driver (`MpFilter.sys`) caches scan verdicts in a kernel-mode cache keyed by file identity (volume + file reference number + USN). When scans were previously backed up, some entries stay in "pending scan" state indefinitely. Defender exclusions added at runtime do NOT evict existing pending cache entries -- only a Defender service restart or full reboot clears the minifilter's in-memory state.

Contributing factors:
- Killing stuck Python processes via `Stop-Process` can trigger Defender to re-scan the DLL handles those processes had mapped
- SysMain/Superfetch prefetch contention on cold venv imports
- NTFS USN journal backlog from large file-churn operations (pip installs, worktree moves)

**Fix** (without reboot):
```powershell
# Restart Defender service (admin required)
Restart-Service WinDefend

# Or restart SysMain
Restart-Service SysMain
```

**Fix** (if admin is unavailable): **Reboot**. This is what clears the stuck kernel cache reliably.

**Prevention** (`cli/commands/start.py`, `_sqlalchemy_preflight`): a preflight probe times `import sqlalchemy` in the server venv with a 15-second timeout. If the import times out or crashes it fails fast with actionable remediation steps instead of letting uvicorn hang silently; an import that succeeds but takes over 5 seconds only prints a warning.

---

## 2. Temporal `context canceled` / `UpdateTaskQueue` Errors

**Symptom**: Temporal server logs show recurring errors even when no workflows are running:
```
level=ERROR msg="Operation failed with internal error."
error="UpdateTaskQueue failed. Failed to start transaction. Error: context canceled"
component=matching-engine wf-namespace=temporal-system
```

**Root cause**: Temporal's SQLite database runs in DELETE journal mode by default, which allows only one writer at a time. Temporal's internal system workflows (namespace replication, queue metadata maintenance, backlog counters) contend for write access. When multiple internal workflows try to update task queue metadata concurrently, `BeginTx` blocks, the gRPC context deadline elapses, and the transaction is cancelled.

**Status**: benign with the current single-process `temporal server start-dev` setup (the official CLI handles its own SQLite pragmas internally). If you see `persistence_error_with_type` errors in a **user namespace** (e.g. `default` instead of `temporal-system`), it's a real problem — file an issue. Errors in `temporal-system` are auto-retried by Temporal and don't affect workflow execution.

**If you do hit a stuck DB**: delete the db file and let `temporal server start-dev` recreate it on next boot:
```bash
company stop
rm ~/.opencompany/temporal.db          # macOS / Linux
rm "$env:USERPROFILE/.opencompany/temporal.db"   # Windows PowerShell
company start
```
The folder beside it, `temporal.db.payloads/`, holds the large payloads that database's histories referred to. It can be deleted with the database. Left in place, its files are deleted by the payload sweep once they are a day old and no history names them.

---

### 2a. Temporal OpenTelemetry Lines Appear Twice

**Symptom**: SDK spans appear in exact adjacent pairs with the same operation
and Temporal identity fields:

```text
CompleteWorkflow:AgentWorkflow ... temporalWorkflowID=<same> temporalRunID=<same>
CompleteWorkflow:AgentWorkflow ... temporalWorkflowID=<same> temporalRunID=<same>
StartActivity:node.console.v1 ... temporalWorkflowID=<same> temporalRunID=<same>
StartActivity:node.console.v1 ... temporalWorkflowID=<same> temporalRunID=<same>
```

The OpenCompany `node.console.execute` span may appear only once between those
pairs.

**Root cause**: `TracingInterceptor` was attached to the shared Temporal client
and repeated in `Worker(..., interceptors=...)`. The Python SDK automatically
prepends worker-compatible client interceptors, so the activity and workflow
pass through two tracing interceptors. The two generated OpenTelemetry spans
have distinct span IDs, but the compact console formatter displays only the
operation and Temporal attributes; they therefore look identical.

This does **not** mean that the node executed twice. `StartActivity` is the
workflow-side scheduling span, `RunActivity` is the worker-side invocation
span, and `node.<type>.execute` surrounds the application body. Separate
`CompleteWorkflow:AgentWorkflow` and `CompleteWorkflow:MachinaWorkflow` lines
represent the child and parent workflow. A `CompleteWorkflow` duration of
`0ms` is normal for Temporal's replay-safe terminal marker.

**Fix**: keep exactly one `TracingInterceptor` on `Client.connect(...)`. Do not
repeat it in worker interceptor lists; workers explicitly register only
`ObservabilityWorkerInterceptor` and distinct plugin-owned interceptors. Apply
the invariant to manager, specialized-pool, standalone, helper, and test worker
construction paths.

**Verification**:

1. Compare operation name, `temporalWorkflowID`, `temporalRunID`, and
   `temporalActivityID`; each identity tuple should occur once per phase.
2. Confirm Temporal Event History contains one activity attempt. A genuine
   retry has another attempt and is reported by the application observability
   interceptor.
3. Confirm one `node.<type>.execute` span for one plugin-body invocation.
4. Keep the expected single `StartActivity`, `RunActivity`, and workflow
   completion entries; they are different lifecycle layers.

---

### 2b. `GetTaskQueue operation failed ... context canceled` After Launch

**Symptom**: some time after launch the aggregated log shows:
```
level=ERROR msg="Operation failed with internal error."
error="GetTaskQueue operation failed. Failed to check if task queue /_sys/code-exec/2 of type Activity existed. Error: context canceled"
error-type=serviceerror.Unavailable operation=GetTaskQueue
```

`/_sys/<queue>/<n>` is Temporal's internal partition naming — `code-exec` here
is one of the worker pool's per-plugin task queues; any low-traffic queue and
partition can appear.

**Root cause**: the dev server logs ERROR when a poller's long-poll context is
canceled mid-persistence-read — routine events with this topology (~10 workers
long-polling a single-writer SQLite dev server): poller autoscaling settling
after boot, a worker restart, backend shutdown, laptop sleep/wake breaking gRPC
channels, or the server's own idle background jobs. Staff-confirmed benign
upstream ([community.temporal.io/t/18635](https://community.temporal.io/t/temporal-server-errors-with-no-app-running/18635),
[temporalio/cli#633](https://github.com/temporalio/cli/issues/633)): a canceled
poll never loses a task — tasks are persisted, the SDK re-polls immediately,
and the server redelivers.

**Status**: benign noise. `TemporalServerRuntime.stderr_log`
([`services/temporal/_runtime.py`](../server/services/temporal/_runtime.py))
downgrades lines matching both `context canceled` and the internal-error /
`GetTaskQueue` markers to DEBUG; genuine dev-server errors keep surfacing at
ERROR through the supervisor pipe.

**When it is NOT benign**: if activities on that queue actually hang, check
whether the queue's pool worker died (Temporal Web UI → task queue pollers).
Pool workers self-restart with a fresh Worker instance per attempt
(`TemporalWorkerPool._run_queue_worker`); a queue with zero pollers after
repeated restarts indicates a real crash loop — read the
`[Pool] Worker for queue ... crashed` log lines for the underlying error.

---

## 3. Temporal Activity `CancelledError` on Long-Running Nodes

**Symptom**: Nodes that run for more than ~2 minutes (Coding Agent, browser automation, AI multi-tool loops) fail with:
```
asyncio.exceptions.CancelledError
```
in the Temporal activity at `activities.py` line `async for msg in ws:`.

The Temporal UI shows the activity failed with `TIMEOUT_TYPE_HEARTBEAT`.

The same exception right after a Reset, logged as `Completing activity as failed` with `CancelledError: Activity cancelled`, has another cause: see entry 46.

**Root cause**: The activity WebSocket read loop only sent heartbeats when a non-matching WebSocket message arrived. During long-running operations where the backend processes internally without broadcasting any WS messages, no heartbeats fire. Temporal's 2-minute `heartbeat_timeout` expires and cancels the activity.

**Fix** (applied in activities.py): Replace the `async for msg in ws:` iterator with an explicit `asyncio.wait_for(ws.receive(), timeout=30.0)` loop. On timeout (no message in 30s), a heartbeat fires and the loop continues. This guarantees heartbeats every 30 seconds regardless of WebSocket traffic.

```python
# Before (broken for long-running nodes):
async for msg in ws:
    if msg.type == aiohttp.WSMsgType.TEXT:
        response = json.loads(msg.data)
        if response.get("request_id") == request_id:
            return response
        activity.heartbeat(f"Waiting for {node_id}")  # Only fires on messages

# After (heartbeats even when no messages arrive):
while True:
    try:
        msg = await asyncio.wait_for(ws.receive(), timeout=30.0)
    except asyncio.TimeoutError:
        activity.heartbeat(f"Waiting for {node_id}")  # Fires every 30s guaranteed
        continue
    # ... handle msg
```

Also changed `receive_timeout=540` to `receive_timeout=None` on `ws_connect()` -- the old 9-minute aiohttp-level timeout was a second hard cap that could kill activities independently of the heartbeat mechanism. Liveness is now managed entirely by Temporal heartbeats.

**Timeout configuration reference**:

| Parameter | Value | Purpose |
|-----------|-------|---------|
| `start_to_close_timeout` | 24 h | Maximum total time for an activity (`_NODE_ACTIVITY_START_TO_CLOSE`, `services/temporal/workflow.py`) |
| `heartbeat_timeout` | 2 min | Maximum gap between heartbeats before Temporal cancels (workflow.py) |
| `asyncio.wait_for` timeout | 30s | Periodic heartbeat interval in the WS read loop (activities.py) |
| `ws_connect heartbeat` | 30s | WebSocket protocol-level ping/pong keepalive (activities.py) |
| `receive_timeout` | None | No aiohttp-level hard cap (was 540s) |

---

## 4. WhatsApp RPC Timeout

**Symptom**: Backend logs show:
```
WhatsApp RPC timeout - Go service not responding at ws://localhost:${WHATSAPP_RPC_PORT}/ws/rpc
```

WhatsApp service health check (`/health`) returns 200 OK, but the WebSocket RPC connection fails.

**Root cause**: The RPCClient WebSocket connect timeout was set to 2.0 seconds (in the WhatsApp RPC client, today `server/nodes/whatsapp/_service.py`). The Go whatsmeow service's WebSocket handshake can take 2-3 seconds on Windows, especially on cold start or when Defender is scanning the binary. A 2.1s handshake exceeds the 2.0s deadline.

**Fix**: Increased the connect timeout from 2.0s to 5.0s in `RPCClient.connect()`:

```python
self.ws = await asyncio.wait_for(
    websockets.connect(self.url, ping_interval=30, max_size=100*1024*1024),
    timeout=5.0  # Was 2.0 -- too tight for Windows cold start
)
```

**Note**: This was also triggered by upgrading `edgymeow` from 0.0.18 to 0.0.19, where the newer Go binary had a slightly slower WebSocket handshake. Reverted to 0.0.18 pending investigation of the Go-side slowdown. The 5.0s timeout fix is correct regardless of version.

---

## 5. `ERR_CONNECTION_REFUSED` on Frontend Auth Check

**Symptom**: After `bun run dev`, browser console shows repeated errors:
```
GET http://localhost:${PYTHON_BACKEND_PORT}/api/auth/status net::ERR_CONNECTION_REFUSED
Failed to check auth status (attempt 4/6): TypeError: Failed to fetch
```

**Root cause**: An older version of the FastAPI lifespan blocked on Temporal client connection for up to 30 seconds before yielding to uvicorn. During that window, uvicorn was not accepting HTTP connections, so the frontend retry window could exhaust before the backend started serving.

**Status**: fixed. The `main.py` lifespan schedules `run_temporal_lifecycle` ([server/services/temporal/lifecycle.py](../server/services/temporal/lifecycle.py)) as a background `asyncio.create_task()` named `temporal-init`, so the lifespan yields immediately. Until Temporal connects, WorkflowService falls back to sequential execution (the parallel executor runs only with `REDIS_ENABLED=true`).

---

## 6. `temporal` CLI Binary Not Found

**Symptom**: Supervisor logs:
```
FileNotFoundError: temporal binary not found at ...
```
or pooch fails to download during `company start`.

**Root cause**: The official `temporal` CLI release pinned in `server/config/temporal_cli.json` is downloaded by `pooch` to `<DATA_DIR>/packages/temporal/<version>/` (= `~/.opencompany/packages/temporal/<version>/` by default, on every OS — via `core.paths.package_dir("temporal")`) during `company build` step [6/6]. If the build was skipped or interrupted, or if network access to `github.com` was blocked, the binary is missing. A download whose SHA-256 differs from the pin fails rather than extracting.

**Fix**:
```bash
# Re-fetch the binary (idempotent — cache hit if already downloaded)
cd server
uv run python -m services.temporal._install

# Or re-run the build step
company build
```

If pooch keeps failing, check connectivity to the release URL in `server/config/temporal_cli.json` (`https://github.com/temporalio/cli/releases/download/v<version>/...`). Behind a corporate proxy, set `HTTPS_PROXY` in your environment before running.

**Every employee shows Failed after an upgrade** (`controller_execution_missing`). This is expected once, after an upgrade to a release that pins a new Temporal server minor. Before the dev server starts, the backend deletes a `temporal.db` the pinned server did not create, with the payloads stored beside it (`services/temporal/_install.py::prepare_database`; RFC-0005 E16), so no controller survives. Reset and Start each employee. Reset clears its chat thread and Context, and nothing from the old Temporal database can be recovered.

---

## 7. Python Version Mismatch Warning

**Symptom**: Every `uv run` command shows:
```
warning: `VIRTUAL_ENV=C:\Program Files\WindowsApps\PythonSoftwareFoundation.Python.3.13...`
does not match the project environment path `.venv` and will be ignored
```

**Root cause**: A parent process (e.g., Claude Code's harness) leaked a `VIRTUAL_ENV` environment variable pointing to the Windows Store Python 3.13 installation. This is NOT a virtualenv -- it's a system Python install directory incorrectly set as `VIRTUAL_ENV`.

**Impact**: None. uv correctly ignores the leaked env var and uses the project's `.venv` (Python 3.12.8). The warning is cosmetic noise from the parent shell environment.

**Fix**: Unset the variable in your shell:
```bash
unset VIRTUAL_ENV
```

Or start a fresh terminal that doesn't inherit from the Claude Code harness.

---

## 8. `install.js` Python Version Check Accepts 3.13+

**Symptom**: `scripts/install.js` reports `Python: Python 3.13.7` as valid, but `pyproject.toml` requires `>=3.11,<3.13`.

**Root cause**: The version check at `install.js:76` uses `minor >= 12` with no upper bound:
```js
if (major >= 3 && minor >= 12) { return { cmd, version }; }
```

This accepts Python 3.13, 3.14, etc. even though the project constraint is `<3.13`.

**Impact**: Low -- `uv sync` independently enforces `requires-python` from `pyproject.toml` and downloads a compatible Python (3.12.x) regardless of what `install.js` reports. The user sees misleading output but the .venv is built correctly.

**Fix**: Update the check to match `pyproject.toml`:
```js
if (major === 3 && minor >= 11 && minor < 13) { return { cmd, version }; }
```

---

## 9. Claude Code OAuth: Browser Stuck on Raw `localhost/callback` URL

**Symptom**: After clicking **Authorize** on Anthropic's OAuth page, the browser lands on a bare URL like:
```
http://localhost:52985/callback?code=Gq7kw...&state=0nEN...
```
with no "Signed in" page — yet the backend log shows the login succeeded and credentials were written. The Credentials modal still flips to Connected (via the broadcast), only the browser tab is left ugly.

**Root cause**: `@anthropic-ai/claude-code >= 2.1.162` ships a **native binary** (`bin/claude.exe`, ~240 MB via platform-specific `optionalDependencies`) instead of the prior JS shim. The native binary reads stdin while waiting for the browser OAuth callback. Under the FastAPI daemon (no TTY, parent stdin closed) it sees immediate EOF, exits, and kills its localhost callback server *before* the browser redirect arrives — so the redirect hits a dead socket. Credentials were already written before the early exit, which is why the modal still connects.

**Fix** (landed at tag v0.0.88): `services/events/cli.py::run_cli_command()` gained an optional `stdin` parameter (default `None` = inherit, unchanged for every existing caller). `nodes/agent/claude_code_agent/_oauth.py::_run_auth` passes `stdin=asyncio.subprocess.PIPE` **for the `login` subcommand only** so the CLI's stdin read blocks instead of EOFing, keeping the callback server alive until the flow completes naturally. `status` / `logout` stay on inherit-stdin (one-shot, no stdin read).

Note the binary install path also moved this release: the claude CLI now lives in the shared OpenCompany packages tree at `<DATA_DIR>/packages/node_modules/.bin/claude` (was `<DATA_DIR>/claude/npm/...`; the Windows shim was `claude.cmd` under npm at the time and is bun's `claude.exe` + `claude.bunx` since the tree moved to `bun add`). The fresh install triggered by that move is what pulled the 2.1.162 native binary that surfaced this bug — the path change was the trigger, the `stdin=PIPE` is the actual fix.

---

## 10. Stripe Login Falsely Reports Success / `exceeded max attempts`

**Symptom**: Backend log during a Stripe connect:
```
[Stripe] login step 2 CLI failure: exceeded max attempts | stderr='exceeded max attempts'
[Stripe] auth successful — credentials written to ...config.toml
```
The "auth successful" line fires even when you only *initiated* the login and never authorised in the browser.

**Root cause**: `_complete_login` used two signals that each lie in isolation:
1. **CLI exit code** — `stripe login --complete` is known to exit `1` with `stderr='exceeded max attempts'` *even after* successfully writing credentials. Exit code alone can't confirm failure.
2. **`is_logged_in()`** — only checks for `_api_key` presence in `~/.config/stripe/config.toml`, which is `True` for *any* prior login (the Stripe CLI manages that file globally, outside OpenCompany). On-disk presence alone can't confirm *this* attempt wrote anything.

So an incomplete login against a config left over from a previous session was reported as success.

**Fix** (landed at tag v0.0.88): `nodes/stripe/_handlers.py` snapshots `config.toml`'s mtime at step 1 (`pre_mtime`), threads it into `_complete_login(binary, next_step, pre_mtime)`, and requires `post_mtime > pre_mtime AND is_logged_in()` to declare success. The mtime advance is ground truth for "*this* attempt wrote fresh credentials". The `exceeded max attempts` stderr is forgiven only when the mtime actually advanced.

---

## 11. `bun install` Copies Every Package / 2-Minute First Vite Build (Windows)

**Symptom**: After a fresh install, `company build` step `[1/6]` takes ~70 s and step `[2/6]` (Vite) takes ~2 min, while a second Vite build on the same tree takes ~35 s. The same `build.log` shows uv complaining `Failed to hardlink files; falling back to full copy ... different filesystems`. Under pnpm the same cycle was ~15 s + ~16 s.

**Root cause**: installs that *write* files instead of linking them. pnpm keeps its store per drive on the project's drive (`D:\.pnpm-store`) and hardlinks from it, so a fresh install wrote no new bytes and Windows Defender's real-time first-touch scan had nothing new to scan on the next build. bun's cache lives under the user profile on `C:`; with the project on `D:` NTFS cannot hardlink across volumes, and bun 1.4.0 was also observed to copy on Windows even from a same-drive cache unless `--backend=hardlink` is forced. Every install therefore re-writes ~600 MB into `node_modules/.bun/`, and the first build pays the Defender scan on all of it (measured: 626 MB store, one hardlink path per file). uv has the identical cross-drive problem (`%LOCALAPPDATA%\uv\cache` on `C:`).

**Fix**: `company build` passes `--backend=hardlink` on Linux/Windows. That only helps when the cache is on the project's drive, which is a per-machine setting — set user environment variables `BUN_INSTALL_CACHE_DIR` (e.g. `D:\startup\projects\.bun-cache`) and `UV_CACHE_DIR` on the same drive as the checkout. Measured after both: purge → `bun install` 15 s (files show two hardlink paths: cache + store) → first Vite build 41 s. A Defender exclusion for the checkout removes the first-touch tax for whatever still gets written.

---

## 12. processManager Rejects Every `start`: `Working directory must be inside workspace` (Windows)

**Symptom**: A delegated agent's `process_manager` tool call fails on every `start` and the agent loops re-issuing the same call:
```
dispatch op NodeUserError: Working directory must be inside workspace (D:\...\.opencompany\workspaces) or daemons (D:\...\.opencompany\daemons). node_id=2:processManager:4
```
A downstream `httpRequest` probe of the dev server the agent tried to launch then fails with `httpx.ConnectError: All connection attempts failed` and a double full traceback.

**Root cause**: Canvas node ids are colon-namespaced (`2:processManager:4`; fresh seeds use `<uuid>:processManager:4`). `processManager` defaulted its cwd to `os.path.join(workspace_dir, ctx.node_id)`, and `ntpath.join` parses a leading `2:` as a drive letter — discarding `workspace_dir` entirely. `.resolve()` keeps the drive-relative garbage, so the `ProcessService.start` containment guardrail correctly rejected it. `WindowsPath / node_id` has the same drive-reset behaviour (the `cli_agent` one-shot worktree path). Latent since the April 2026 guardrail; surfaced when `4f35db97` made the Task_Completed re-delegation flow actually run tool work. Reproduce on any OS:
```
python -c "import ntpath; print(ntpath.join(r'D:\ws\AI_Employee_1', '2:processManager:4'))"   # -> 2:processManager:4
```

**Fix** (`21fb1a9a`): `core.paths.safe_path_component` sanitizes a wire identifier before it becomes a path component; `processManager` and `cli_agent/session.py` route the node id through it. The guardrail error now names the rejected resolved path and says to omit `cwd` (the designed happy path — the process-manager skill never passes one), and `httpRequest` maps `ConnectError` / `TimeoutException` to `NodeUserError`. Rule: never join a node id, model-supplied name, or any other wire identifier into a path raw — go through `safe_path_component`. Locked by `tests/nodes/test_process_manager_cwd.py`. Follow-up (2026-11-18): omitting `cwd` was not the happy path for serving a folder the agent wrote; the server then ran in the node's own empty folder and returned 404s. A relative `cwd` now resolves against the workflow workspace for every agent (before, only `runtime_behavior_version` 1 agents did, and older agents' relative paths resolved against the backend's folder and were refused), and the guardrail message says to use a workspace-relative `cwd`.

---

## 13. `Exception during reset or similar` / `CancelledError` in aiosqlite rollback on WebSocket disconnect

**Symptom**: Right after `[StatusBroadcaster] Client connected`, the operator log shows one or more SQLAlchemy tracebacks ending in `asyncio.exceptions.CancelledError` from `aiosqlite/core.py ... rollback`, then `[StatusBroadcaster] Send failed: Cannot call "send" once a close message has been sent`, then `Client disconnected`. Typical trigger: a client that disconnects within ~100 ms of connecting (React Strict Mode double mount in `company dev`, a health probe), i.e. while the connect-time init burst (chat / console / terminal history, credential probes) is still running.

**Root cause**: the `/ws/status` endpoint's cleanup cancelled every in-flight handler task the instant the socket closed. A handler cancelled while inside a database call receives `CancelledError` at the aiosqlite await; the session teardown then returns the connection to the pool, whose reset-on-return rollback is itself interrupted by the pending cancellation. SQLAlchemy's `_finalize_fairy` logs the traceback at ERROR, invalidates the connection, and re-raises, so nothing was actually broken (the pool rebuilt the connection) but every reconnect produced a traceback per cancelled handler. The `Send failed` warning came from a broadcast racing the close frame.

**Fix**: `core/session_teardown.py` runs rollback + close under `asyncio.shield` in both `Database.get_session` and `CredentialsDatabase.get_session`, so a cancelled caller cannot interrupt the pool reset; `_drain_handler_tasks` in `routers/websocket.py` gives in-flight handlers a one-second grace to finish before cancelling stragglers; `StatusBroadcaster.broadcast` skips sockets that are no longer `CONNECTED` on either side and prunes them quietly. Locked by `tests/test_ws_disconnect_cancellation.py`.

---

## 14. `claude_code_agent` never completes a plain run: `timeout after 600s`, empty response, or `CLAUDE_CONFIG_DIR is misconfigured` (GitHub #132 / #133 / #134)

**Symptom**: A Claude Code Agent with nothing wired (no Memory / Context) either fails after 5 s with "No session JSONL appeared ... the CLAUDE_CONFIG_DIR is misconfigured", or burns the full `timeout_seconds` and reports an empty response, even though the CLI is installed and logged in. Memory-bound runs silently start a fresh conversation every batch. On a headless server every Login click leaves another `claude auth login` process parked for ten minutes (#129).

**Root cause**, three independent defects: (1) plain runs went through `AICliSession`, which spawned the CLI on a PTY and tailed the on-disk session JSONL, but never wrote the prompt to the process at all, and a PTY stdin makes the CLI reject `--input-format stream-json`; (2) `AICliSession` watched `<CLAUDE_CONFIG_DIR>/projects/<key>/` with a key regex that preserved dots, while the CLI replaces every non-`[a-zA-Z0-9-]` character with `-`, so `.opencompany` paths pointed at a directory the CLI never wrote to; (3) `ClaudeSessionPool._consume_stdout` returned silently on stdout EOF, so a child that died mid-turn never woke `send_turn`. Separately, memory continuity relied on `--continue`, which per the CLI reference skips sessions created non-interactively (`-p` / stream-json), i.e. every session the pool creates.

**Fix**: every Claude run routes through `ClaudeSessionPool` (plain pipes, stream-json, the same invocation the Agent SDK uses); unbound runs get an ephemeral session per task keyed by `<node_id>:<turn_execution_id>:<index>` and terminated after the batch. The project-key regex drops the dot. Stdout EOF sets `result_event` and `send_turn` reports `claude exited (code N) before emitting a result event`. A cold spawn mints `--session-id <uuid4>`, memory-bound runs pass `--resume <last_session_id>` instead of `--continue`. The login handler is single-flight with a strong task reference. The CLI version is pinned through `package_version` in `config/ai_cli_providers.json`. Locked by `tests/services/cli_agent/test_claude_pool_turn.py`, `test_claude_login_handlers.py`, and the updated `test_service.py` / `test_providers.py`. A headless server can now also finish the sign-in: the card opens the page `claude auth login` prints and passes the code that page shows back to the CLI ([CLI Agent Framework](./cli_agent_framework.md), `test_claude_login_relay.py`).

---

## 15. `npm install -g` Fails With `externally-managed-environment` (Ubuntu 24.04+)

**Historical note (bun channel)**: the install channel is now `bun add -g @zeenie-ai/opencompany`, which runs no lifecycle scripts; the same provisioning (`scripts/install.js`) runs on the first `company` command instead, or eagerly from `install.sh` / `install.ps1`, so this failure would surface there rather than in an npm postinstall. The fix below still applies unchanged, and the installer scripts install uv themselves before provisioning.

**Symptom**: `npm install -g @zeenie-ai/opencompany` (the install channel at the time) aborted inside the postinstall with:
```
Installing uv via pip...
error: externally-managed-environment
```
Seen on Ubuntu 24.04 (EC2 `ubuntu-noble` AMI). `python3 -m ensurepip` also fails there with `No module named ensurepip` because Debian ships pip as a separate package.

**Root cause**: `scripts/install.js` installed uv with `python3 -m pip install uv` and had no other path. PEP 668 marks the distro Python as externally managed, so the system pip refuses every install outside a venv.

**Fix** (shipped after 0.1.1): `installUv` tries pip first and, on failure, runs uv's official standalone installer (`curl -LsSf https://astral.sh/uv/install.sh | sh`, `irm https://astral.sh/uv/install.ps1 | iex` on Windows) and prepends `~/.local/bin` to `PATH` for the rest of the install. On a 0.1.1 install, run that installer yourself first; the provisioning step then finds `uv` and continues.

---

## 16. `company start` Says `python: not found` After a `sudo npm install -g`

**Symptom**: The global install completes, but `company start` as the login user prints:
```
> @zeenie-ai/opencompany@0.1.1 start
> python -m cli start
sh: 1: python: not found
```
Seen on Ubuntu 26.04 (system Python 3.14).

**Historical note (bun channel)**: this failure mode belonged to the npm channel. `bun add -g` installs as the login user (shim `~/.bun/bin/company`; the package itself sits wherever bun keeps its global packages, which `company provision` never needs to know) — there is no global prefix to make writable and no reason to reach for `sudo`, so the venvs, the uv-managed Python and `~/.opencompany` belong to the login user by construction. `install.sh` / `install.ps1` run `bun add -g` as the invoking user and, when npm happens to be present, evict a legacy npm install of the scoped package or `machinaos` (the shims would otherwise shadow the bun one). A leftover root install from the npm era is still removed with `sudo npm uninstall -g @zeenie-ai/opencompany && sudo rm -rf /root/.opencompany`.

**Root cause** (npm era): `server/pyproject.toml` pins `requires-python = ">=3.11,<3.13"`. When the system Python falls outside that range, `uv sync` downloads a managed CPython 3.12 into the invoking user's `~/.local/share/uv/python/` and both `server/.venv` and `.cli-venv` symlink into it. With `sudo npm install -g` that user was root, and `/root` is mode 700, so the venv interpreters were unusable by anyone else. `bin/cli.js` then fell back to the script-runner path, which needs a bare `python` on `PATH`; Ubuntu has only `python3`.

**Fix** (npm era): do the global install without `sudo`, using a user-writable npm prefix (Ubuntu 26.04 has no `python3.12` apt package to fall back on):
```bash
npm config set prefix ~/.npm-global      # npm era only; bun add -g is user-owned under ~/.bun
echo 'export PATH=$HOME/.npm-global/bin:$PATH' >> ~/.bashrc && source ~/.bashrc
npm install -g @zeenie-ai/opencompany
company start
```
uv then downloads its 3.12 into `~/.local/share/uv`, the venvs are usable by the login user, and data lands in `~/.opencompany`. Verified on an EC2 t3a.small running Ubuntu 26.04, and end to end on a fresh Ubuntu 24.04 t3.micro through `install.sh`. The bun channel keeps the same rule — install as the login user, never `sudo` — and gets the user-owned layout for free.

---

## 17. Backend OOM-Killed in a Loop on Small VMs (512 MB)

**Symptom**: `company start` comes up and `/health` answers, then within a minute the machine stops responding; `dmesg` shows `Out of memory: Killed process ... (python)` repeatedly. Seen on an EC2 t2.nano (451 MB usable, no swap).

**Root cause**: The idle footprint is roughly 200 MB for the uvicorn backend plus 150 MB for the Temporal dev server it spawns, on top of the OS baseline (about 220 MB on a stock Ubuntu cloud image). The supervisor restarts the killed backend, so the box thrashes until it is rebooted.

**Fix**: Use at least 1 GB of RAM. Measured on a t2.micro (951 MB): backend 197 MB RSS, Temporal 156 MB, about 300 MB still available after two minutes, zero OOM kills.

---

## 18. Claude Code Agent ignores its wired Context node: `context=no` in the log, a fresh session per chat message, zero rows in `agent_conversations`

**Symptom**: A deployed workflow has a Context node wired to `input-context` on a `claude_code_agent` (or `rlm_agent`). Every chat message starts a brand-new claude session, the Context panel never shows a conversation, and the node log prints `[Claude Code] Collected: ... context=no` even though the edge exists. `agent_conversations` stays empty across generations.

**Root cause**: `MachinaWorkflow` stamps `generation`, `graphVersion`, `context_execution_id` and `context_session_id` on each node's activity context, but the per-type activity wrapper in `services/plugin/base.py::as_activity` rebuilds the node context by calling `workflow_service.execute_node` with a fixed argument list and forwards only an allowlist of extra keys. The conversation-scope keys were not on it. The Context descriptor builder (`nodes/context/_descriptor.py`) returns `None` when `generation` is 0, and the edge walker treats `None` as "this edge contributes nothing", so the Context edge was silently dropped before the bridge ever ran. Native agents were unaffected because they run as an `AgentWorkflow` child that reads `generation` from its own payload; the nodes that always take the activity path were the ones affected. The in-process adapter `WorkflowService._execute_node_adapter` dropped the same keys.

**Fix**: both handoffs now forward `generation`, `graphVersion`, `root_execution_id`, `context_execution_id`, `context_session_id` and `data_scope_id` as extras. Locked by `tests/temporal/test_context_scope_forwarding.py`. With the descriptor intact the pool key is `(workflow_id, agent_node_id, generation)`, so chat messages within a deployment reuse one warm claude process and each turn is recorded in the Context store.

---

## 19. JS/TS Executor Fails on a Fresh npm Install: `Cannot find package 'express'`

**Historical note (moot on the bun channel)**: the sidecar is now built with `bun build src/index.ts --target=bun --outfile=dist/index.js`, a self-contained bundle with `express` inlined, and runs as `bun dist/index.js` (`nodes/code/_runtime.py` via `core/js_runtime.py`). There is no runtime dependency left to resolve, so the root `express` dependency this fix added has been removed again. Kept for the record.

**Symptom** (npm era): On a machine set up with `npm install -g @zeenie-ai/opencompany`, the first JavaScript or TypeScript executor node run failed with `Node.js executor did not become ready`, and the sidecar log showed `Error [ERR_MODULE_NOT_FOUND]: Cannot find package 'express' imported from .../server/nodejs/dist/index.js`.

**Root cause** (npm era): The sidecar bundle was built with esbuild's `--packages=external`, so Express stayed a runtime dependency, but it was declared only in `server/nodejs/package.json`. The package excludes every `node_modules`, and `nodes/code/_runtime.py` only checks that `dist/index.js` exists, so nothing ever installed Express on an npm-installed copy. Source checkouts never saw it because `bun install` provisions the workspace.

**Fix** (npm era): `express` was declared in the root `package.json` `dependencies`, so npm installed it beside the package and Node resolved it from `server/nodejs/dist` by walking up to the package root. Superseded by the `--target=bun` bundle above.

## 20. Graceful backend shutdown hangs, then the supervisor tree-kills it (Temporal / node / edgymeow orphaned)

**Historical browser implementation:** the `_service.py` and agent-browser
driver named below have been retired. The current
[native browser runtime](./browser.md) owns managed Chrome, CLI daemons and
live-stream tasks. This incident remains relevant to the rule that shutdown
must never lazily install or start a runtime.

**Symptom**: `company stop`, Ctrl+C, or the desktop app's quit takes the full grace window and ends in a tree-kill. With the lifespan markers (`Lifespan shutdown: ...` in stdout) the log stops after `proxy stopped`, or never prints `Lifespan shutdown begin` at all.

**Root causes** (two, found while building the desktop shell; the CLI's 5 s grace + tree-kill had masked both):

1. `nodes/browser/_service.py::shutdown_browser_service` called `get_browser_service()`, which lazily ran the `agent-browser@latest` install on first call (`npm install` at the time; that retired driver later used `bun add`) — so a process that never used the browser ran a network install *at teardown*, synchronously on the event loop, and every graceful exit wedged there.
2. uvicorn's `timeout_graceful_shutdown` defaults to `None`: it waits forever for open connections and in-flight handler tasks before sending the lifespan shutdown. A browser WebSocket that disappears with a TCP reset (the tab or window closing) can leave its handler task lingering, and the lifespan teardown — the part that reaps the child daemons — is never reached.

**Fix**: the browser hook reads its module singleton and closes only a service that was actually created; every plugin shutdown hook now runs under `HOOK_TIMEOUT_SECONDS` (10 s, `services/plugin/shutdown_hooks.py`) and names the offender at WARNING; `company serve` / `company start` and the desktop shell pass `--timeout-graceful-shutdown 5` (`cli/_common.py::UVICORN_GRACEFUL_SHUTDOWN_SECONDS`). Note that the hook timeout cannot interrupt a hook that blocks the loop synchronously — keep hooks async.

## 21. Electron boots as plain Node: `Cannot read properties of undefined (reading 'isPackaged')` / Playwright `Process failed to launch!`

**Symptom**: Launching the desktop shell (or its Playwright smoke) from a terminal inside VS Code, Claude Code or another Electron-hosted editor crashes immediately with `electron.app` undefined; Playwright only reports `Process failed to launch!`.

**Root cause**: Editor-hosted terminals export `ELECTRON_RUN_AS_NODE=1`. Electron honours it and starts as a bare Node runtime, so `require("electron")` returns the binary path string instead of the API.

**Fix**: `unset ELECTRON_RUN_AS_NODE` before launching Electron by hand; `desktop/tests/e2e/smoke.spec.ts` strips it from the environment it passes to `electron.launch`, and `desktop/src/main/env.ts` strips it from the backend's environment too.

## 22. Desktop runtime extraction fails on Windows: `tar: This does not look like a tar archive` / `Cannot connect to D: resolve failed`

**Symptom**: `bun run stage` / `bun run fetch-runtimes` fails while extracting the uv zip or a Node archive.

**Root cause**: The `tar` first on PATH in a Git Bash shell is Git for Windows' GNU tar, which cannot read `.zip` and parses `D:\...` as `host:path`. The system bsdtar at `%SystemRoot%\System32\tar.exe` handles zip, tar.gz and tar.xz.

**Fix**: `desktop/scripts/_lib.ts::tarBinary()` prefers the System32 tar on Windows and always passes the archive as a path relative to the extraction directory so no argument carries a drive colon.

## 23. `bun add -g` fails with `InvalidNPMLockfile: failed to migrate lockfile: 'package-lock.json'`, or `company` lands in `~/node_modules`

**Symptom**: `bun add -g @zeenie-ai/opencompany` aborts with `InvalidNPMLockfile: failed to migrate lockfile: 'package-lock.json'`; or it succeeds but `bun pm ls -g` reports the root as your home directory and the package sits in `~/node_modules/@zeenie-ai/opencompany`; or `company` is not found in the same shell after the install.

**Root cause**: bun resolves the "project" for a global install by walking up from its global directory (`$BUN_INSTALL/install/global`, default `~/.bun/install/global`) until it meets a `package.json`. On a fresh bun that directory is empty, so the walk continues into `$HOME`. A stray `package.json` or `package-lock.json` there (typically an old `npm init` / `npm install` run in the home directory; the lockfile is an empty `{"name": "<user>", "lockfileVersion": 3, "packages": {}}`) becomes the global project: the package is installed into `~/node_modules`, and when only the npm lockfile is present bun tries to migrate it and fails. Seen on Windows with bun 1.4.0, where the leftover pair had sat in the profile since 2025. The not-found variant is separate: bun's global bin dir (`bun pm bin -g`, `~/.bun/bin`) is not on the PATH of a shell opened before the bun installer ran.

**Fix**: delete the stray `package.json`, `package-lock.json`, `bun.lock` and `node_modules` from your home directory (after checking they are not a real project), then give bun's global directory its own manifest and re-run the install:

```bash
mkdir -p ~/.bun/install/global
[ -f ~/.bun/install/global/package.json ] || echo '{ "private": true }' > ~/.bun/install/global/package.json
bun add -g @zeenie-ai/opencompany
```

`install.sh`, `install.ps1` and the cloud-init templates seed that manifest before `bun add -g`, so the installer path never hits this. For the PATH variant open a new shell, or `export PATH="$HOME/.bun/bin:$PATH"` (`$env:USERPROFILE\.bun\bin` on Windows). Nothing in OpenCompany depends on where the global package lives: `company provision` runs from the shim's own package root, `uninstall.sh` uses `bun remove -g` rather than listing, and the installers address the shim through `bun pm bin -g`.

## 24. GitHub Packages publish fails with `missing authentication` although the job wrote a token for `npm.pkg.github.com`

**Symptom**: The `Publish to GitHub Packages` job of `release.yml` packs the tarball and then aborts with `error: missing authentication (run bunx npm login)`, while `Publish to npm` in the same run succeeds. First seen on v0.2.0, the first release published by bun.

**Root cause**: Two bun 1.4 behaviours. `bun publish` ignores `publishConfig.registry` in package.json, so the `bun -e` rewrite the job used to do was inert and the publish went to the default registry, npmjs, where that job holds no token. And bun keeps an `.npmrc` `//host/:_authToken` line only when `host` is the registry that same file points at (the default `registry=` or a scoped `@scope:registry=`) at parse time; `--registry` on the command line comes too late, so a token for `npm.pkg.github.com` on its own is dropped whichever of `~/.npmrc` or the project `.npmrc` carries it. Verified with `bun publish --dry-run`: with only `publishConfig.registry` it prints `Registry: https://registry.npmjs.org/`; with `--registry https://npm.pkg.github.com/` and the token in either file it still reports `missing authentication`; with `registry=https://npm.pkg.github.com/` or `@zeenie-ai:registry=https://npm.pkg.github.com/` next to the token it prints `Registry: https://npm.pkg.github.com/` and succeeds.

**Fix**: The job writes the scope route and the token into one `~/.npmrc` (`@zeenie-ai:registry=https://npm.pkg.github.com/` plus `//npm.pkg.github.com/:_authToken=<GITHUB_TOKEN>`) and runs a plain `bun publish`; the package.json rewrite is gone. To publish a mirror that failed this way, dispatch the Release workflow with `tag` set to the release and `registries` set to `github-packages`; the job checks out that tag. Locked by `test_github_packages_release_routes_the_scope_through_npmrc` in `cli/tests/test_release_pipeline_config.py`.

## 25. `company start` / `company serve` from a `bun add -g` install stops with `Project not built. Run "company build" first.`

**Status**: fixed after 0.2.1 (2026-10-09); 0.2.0 and 0.2.1 are affected (found 2026-09-12 by running the README steps in a clean Ubuntu 24.04 container). Affects every registry install of those releases, including the installer scripts and the GCP / AWS VM templates, which end in `company serve`. The desktop app is unaffected.

**Symptom**: `bun add -g @zeenie-ai/opencompany` (or `install.sh` / `install.ps1`) provisions the Python side fine, then the first `company start` prints `Error: Project not built. Run "company build" first.` and exits.

**Root cause**: `cli/buildenv.py::validate_build` requires a `node_modules/` directory next to the package for every verb. That is an npm-era layout assumption: `npm install -g` nested a package's dependencies under the package, while bun keeps a global package's dependencies in its own global tree, so the directory never exists. Nothing at runtime needs it: `company start` is uvicorn plus the built SPA, and the JS executor sidecar is a self-contained bundle. Only `company dev` (Vite) genuinely needs `node_modules`.

**Workaround** (0.2.0 and 0.2.1): run `company build` once from the installed package (it runs `bun install` there, which creates the directory), then `company start`. **Fix**: `validate_build` requires `node_modules` only for `dev`; `start` and `serve` check the server venv and the built client. Locked by `cli/tests/test_buildenv.py`.

## 26. JS / TS executor nodes fail on a registry install because the sidecar bundle is not in the tarball

**Status**: fixed after 0.3.1. Open in 0.2.0 through 0.3.1: `tar -tzf` of the published tarball lists `client/dist/` but no `server/nodejs/dist/`; the npm-era 0.1.1 tarball had it.

**Symptom**: `javascriptExecutor` / `typescriptExecutor` return the "JavaScript executor is unavailable" envelope on a `bun add -g` install; the backend log shows the sidecar spawn refusing because `server/nodejs/dist/index.js` does not exist.

**Root cause**: `bun pm pack` honours a nested `.gitignore` even for paths under an explicit root `files` entry. `server/nodejs/.gitignore` lists `dist/`, so the bundle `company build` had just produced is dropped at pack time (npm's packer kept it). Verified with `bun pm pack --dry-run`: adding `server/nodejs/dist/` to `files` alone changes nothing; removing the nested rule includes the file (the root `.gitignore`'s `dist` rule still keeps it untracked).

**Workaround** (0.3.1 and earlier): `company build` from the installed package rebuilds the bundle. **Fix**: `server/nodejs/.gitignore` no longer lists `dist/`. A `bun pm pack --dry-run` then lists `server/nodejs/dist/index.js` and no other new file; the root `files` list needed no change, since `server/` already covers it, and the root `.gitignore`'s `dist` rule still keeps the bundle out of git. `test_sidecar_dist_is_untracked_but_packed` in `cli/tests/test_release_pipeline_config.py` locks both halves.

## 27. OPEN: `install.sh` on a bare box fails at `error: unzip is required to install bun`

**Status**: open in 0.2.1. Seen on a bare Ubuntu 24.04 container; Ubuntu cloud images usually ship `unzip`, minimal images and Debian netinst do not.

**Root cause**: bun's own installer refuses to run without `unzip`, and `install.sh` hands off to it without checking. The script also calls `sudo` unconditionally for apt, which does not exist in containers that run as root.

**Workaround**: `apt-get install -y unzip` (or the distro equivalent) before the one-liner. **Fix, when shipped**: install `unzip` via the detected package manager before calling bun's installer, and run package-manager commands directly when already root.

## 28. Every chat message fails with `ConversationTooLarge` after an agent made a few large tool calls

**Symptom**: A deployed chat workflow whose AI Agent has a Context node answers a few turns, and each `agent.execute_llm_step` logs a Temporal `PayloadSizeWarning: [TMPRL1103] ... Size: 528134 bytes, Limit: 524288 bytes` as the input grows (1.4 MB by the sixth tool call). The next chat message fails in `agent.prepare_payload`, and so does every message after it:

```
ApplicationError: ConversationTooLarge: Stored conversation for agent '1:aiAgent:1' is 1429978 bytes (limit 1000000). Clear the conversation from the Context panel or lower the compaction threshold, then run again.
```

Seen 2026-09-05 with a `tikhubAction` tool whose results were about 400,000 characters each.

**Root cause**: four gaps lined up.
- Nothing bounded a tool result before it entered the transcript. Both agent loops appended the serialized result whole, and every later turn re-sent it.
- Compaction never fired. `AgentWorkflow` compared the running SUM of every step's token usage with 80% of the model's window (838,860 tokens for a 1,048,576-token Gemini model), while the limits actually being hit were in bytes: Temporal's payload sizes and the 1 MB seed cap.
- The LLM step saves `[...sent, assistant]` after each turn with no size check, so the 1.4 MB transcript was stored.
- The seed guard in `agent.prepare_payload` is a hard, non-retryable failure by design, because an agent that silently runs without its memory is worse. So one oversized row broke every later firing.

**Fix**:
- Each external tool result is cut to `TOOL_RESULT_MAX_CHARS` characters (default 100,000; per user under Settings > Tool Result Limit; `0` disables) before it enters the model's conversation, with a note telling the model to call the tool again with narrower parameters. Delegated agents' answers, skill loads and Task Manager results are never cut, and the tool's own result is untouched (`services/tool_output.py`, used by both loops).
- `AgentWorkflow` runs whose prepare-payload result records `context_pressure_version` 1 keep the transcript under a byte budget of three quarters of Temporal's payload warning (`services/temporal/agent_context_pressure.py`):
  - past the budget, results from earlier turns become a short placeholder, oldest first and external tools first;
  - the compaction gate measures the next request instead of a running sum;
  - a summary covers only the earlier turns and keeps the latest one verbatim;
  - a latest turn that alone overflows is cut to fit.

  Runs recorded before the key existed replay the original rules unchanged.
- `ConversationTooLarge` stays a hard failure. Its message now points at the Context panel and the Tool Result Limit, and a save over half the cap logs a WARNING.
- Since 2026-11-12 the `tikhubAction` node no longer returns such payloads at all: a result over 20,000 characters is saved to the workspace and returned as a file reference with a preview ([tikhub_service.md](./tikhub_service.md#large-results)). The cap above cut each result to its first 100,000 characters, which for one page of 12 Instagram reels (about 310,000 characters) was two or three reels, and four such results still cleared every earlier tool result, the loaded skill included (entry 36).

Locked by `server/tests/services/test_tool_output.py`, `server/tests/temporal/test_agent_context_pressure.py`, `server/tests/temporal/test_agent_workflow_pressure.py` and `server/tests/temporal/test_prepare_payload_pressure.py`. Design record: [ARCHIVE/AGENT_COMPACTION_FIX_PLAN.md](./ARCHIVE/AGENT_COMPACTION_FIX_PLAN.md).

**Recovery for a row saved before the fix**: clear the conversation once from the Context panel (or Reset the deployment). New transcripts stay well under the cap.

## 29. `company stop` crashes on Windows with `SystemError: <class 'int'> returned a result with an exception set`

**Symptom**: `company stop` (or `bun run stop`) frees the ports and kills Temporal, then dies while reaping orphaned processes. The traceback ends inside psutil's `Process.wait`:

```
OSError: [WinError 87] The parameter is incorrect

The above exception was the direct cause of the following exception:
...
SystemError: <class 'int'> returned a result with an exception set
```

The `OSError` has no traceback of its own. Orphans the reaper had not reached yet stay alive, and the command exits 1. The CLI supervisor's shutdown and the backend's `terminate_then_kill` sent the event the same way and could fail the same way.

**Root cause**: `kill_pid` sent `CTRL_BREAK_EVENT` with `os.kill`. Windows delivers console events only to processes attached to the caller's console, and the services `company stop` reaps run in another terminal's console, so Windows refuses the event (error 87 in the reported case, error 6 when the caller has no console). Before CPython 3.12.9 and 3.13.2 ([gh-58689](https://github.com/python/cpython/issues/58689)), `os.kill` does not raise on that refusal: it records the error, falls through to `TerminateProcess` (hard-killing the target), and returns success with the error still set. CPython reports that inconsistency only on its generic call path. Once the `os.kill` call site has been specialized after its first run, release builds skip the check, and the stale error surfaces at the next call that does check: the `int()` inside psutil's `Process.wait`. So the `except SystemError` around `os.kill` covered only the first orphan. The CLI and server venvs here run 3.12.8.

**Fix**: nothing sends console events through `os.kill` any more. `cli/tree.py::send_ctrl_break` (through pywin32) and its server copy in `services/_supervisor/util.py` (through `ctypes`, since the server has no pywin32) call `GenerateConsoleCtrlEvent` only for a process attached to the caller's console, and return whether the event went out. `kill_pid` terminates everything else at once. Before, some console hosts accepted an event for another console, delivered nothing, and `kill_pid` waited out its grace period. `_stop_proc` and `terminate_then_kill` treat an event that did not go out as they treated `os.kill`'s `OSError`. Locked by `cli/tests/test_tree.py`, `cli/tests/test_ports.py`, `cli/tests/test_supervisor.py` and `server/tests/services/test_supervisor.py`; their Windows-only tests send real events to processes they start.

To reproduce the old failure on 3.12.8, run `kill_orphaned_opencompany_processes` from a process with no console against sleepers it started itself, with a root their command lines name: it raises the `SystemError`.

## 30. Scheduled runs fire at the wrong times: "every 5 minutes" runs every fifth hour, weekly schedules never run

**Symptom**: A deployed `cronScheduler` fires, but not when its settings say. This includes every Home employee hired to work on a schedule.

| Setting | When it fired |
|---|---|
| every 30 seconds | every 30 minutes |
| every 5 minutes | at minute 0 of every fifth hour |
| hourly | once a day at 00:00 |
| daily at 09:00 | at 00:00 on the 9th of each month |
| weekly | never |
| monthly | the day of the month landed in the month field, so once a year at best |

**Root cause**: `TriggerManager.build_cron_expression` (`services/deployment/triggers.py`) built a six-field string with the second first (`0 */5 * * * *`), and `create_cron_schedule` (`services/temporal/schedules.py`) hands the string to Temporal's `ScheduleSpec.cron_expressions` unchanged. Temporal reads five fields as minute, hour, day of month, month and day of week, and six as those five plus a trailing year. Only with seven fields does it read the second first (`ScheduleSpec.cron_string` in temporalio's `api/schedule/v1`). So every field shifted one place. The schedule tests passed hand-written five-field strings, which is why nothing caught it.

**Fix** (`d4caa64e`): the builder emits five fields, or seven (second first, year `*` last) for the seconds frequency. `TestCronExpression` in `server/tests/test_cron_canary.py` reads each expression the way Temporal documents it. It covers every frequency, the node's defaults and the parameters a Home hire sends.

**Deployments started before the fix**: when the backend starts, it re-arms running and paused deployments. Re-arming calls `create_cron_schedule`, which updates the existing Schedule in place and keeps it paused if it was. Reset followed by Start also rebuilds it.

**Two settings that failed at Start**: until a follow-up, a deployment that used either of these never got a Schedule:
- `once`: the builder returned no expression, and the SDK rejects `None`.
- `month_day` `L`: the "last day of the month" a Home hire can ask for. Temporal's cron values are integers and month or weekday names only.

The follow-up has `services/temporal/schedules.py::cron_schedule_spec` translate both:
- `once` becomes a Schedule with no times that runs once, when it is created, and not again when a restart re-creates it.
- `L` becomes four calendars that land on the last day of each month. Temporal's calendar years end at 2100.

A real Temporal dev server confirmed the matching times for every frequency, and for `once` a single run that re-creating the Schedule does not repeat. See the [cronScheduler card](./node-logic-flows/workflow_triggers/cronScheduler.md).

## 31. A canvas Run says `Workflow failed: Unknown error` when it fails, and `0/0 nodes completed` when it succeeds

**Symptom**: Run a whole workflow.
- When a node fails, the result dialog says `Workflow failed: Unknown error`, whatever the node's actual error was. With Temporal on (the default), the response's `errors` list is empty too.
- When the run succeeds, the dialog says `Workflow executed successfully. 0/0 nodes completed.`

**Root cause**: the dialog shows only `error` for a failure and only `completed_nodes` / `total_nodes` for a success, and no execution path filled them in.
- `MachinaWorkflow.run` stops at the first failed node and returns that failure in `errors`, a list of `{node_id, error, ...}`. Only an empty graph returns a top-level `error`. `TemporalExecutor.execute_workflow` read only the top-level `error`, so it reported no errors, and `WorkflowService._execute_temporal` passed no `error` on at all.
- Without Temporal, the sequential fallback reported failures only in `node_results`, and the Redis-only parallel path only in `errors`. Neither set `error`.
- No path set `total_nodes` or `completed_nodes`, so the WebSocket handler's defaults of 0 reached the dialog.

**Fix**:
- `51774a77`: the Temporal executor keeps the workflow's `errors` and sets `error` to the first message; an empty graph or a failed Temporal call becomes `[{"error": ...}]`. `_execute_temporal` forwards `error`.
- A follow-up gave the sequential and parallel paths the same `errors` and `error`, and made every path report `total_nodes` and `completed_nodes`. `MachinaWorkflow` now returns its `total_nodes`.

Locked by `server/tests/temporal/test_run_errors.py` and `server/tests/services/test_workflow_run_result.py`. The result contract is in [Temporal Architecture → The run result](./TEMPORAL_ARCHITECTURE.md#4-the-run-result).

## 32. Cloudflare: a DNS record delete reports success, but the record is still there

**Symptom**: `dns_record_delete` on the Cloudflare node (or a `custom` delete such as `kv namespaces delete <id>`) returns success, yet the record or resource still exists. The output's `stderr_tail` ends with:
```
? This permanently deletes the resource. Continue?
  (non-interactive; pass --force to confirm)
Aborted.
```

**Root cause**: the `cf` CLI asks before every destructive command. When no terminal is attached, as when the backend runs it, cf prints the question and `Aborted.`, changes nothing, and **exits 0**, so `run_cli_command` reported a successful run. The node never passed `--force`, on cf 0.2.0 or later.

**Fix** (`9a5cd688`): `dns_record_delete` always passes `--force`; choosing the operation is the confirmation. For any other command, `_run` in `nodes/cloudflare/cloudflare_action.py` turns that output into a `NodeUserError` asking for `--force`. Locked by `test_dns_record_delete_forces_and_uses_positional_id` and `test_aborted_confirmation_is_an_error` in `server/tests/test_cloudflare_plugin.py`. Scripts that run cf by hand need `--force` too.

## 33. Cloudflare: `No authentication token found` after the cf 1.0 upgrade, or `More than one account available`

**Symptom**: after updating past `9a5cd688`, the first Cloudflare operation is slow (cf is reinstalled), the Credentials modal shows Cloudflare as not connected, and operations fail with:
```
No authentication token found. Either:
1. Set the CLOUDFLARE_API_TOKEN environment variable
2. Run 'cf auth login' to authenticate via OAuth
```
With a login that can see several Cloudflare accounts, operations fail instead with `More than one account available but unable to select one in non-interactive mode`.

**Root cause**:
- The node moved from cf 0.2.0 to 1.0.0-beta.12. `ensure_cf_cli` reinstalls when the installed version differs from the pin (the first install downloads about 300 MB). cf 1.0 keeps its login in a new place (`<xdg-config>/cloudflare/config/default.json`; `%APPDATA%\xdg.config\cloudflare\...` on Windows) and does not pick up the login 0.2.0 stored, so the upgrade also clears the catalogue's "connected" marker.
- cf has no `--account-id` flag on most commands. It takes the account from `CLOUDFLARE_ACCOUNT_ID`, or uses the only one the login can see, and with no terminal to ask it stops when there are several.

**Fix**: log in again (Credentials → Cloudflare → Login: the modal shows a one-time code to approve on Cloudflare's page, from any browser), or paste an API token there. With several accounts, set the node's `account_id` to the account to use; the `whoami` operation lists them. See [Cloudflare Service](./cloudflare_service.md).

## 34. Anthropic rejects a resumed delegated agent with HTTP 400

**Symptom**: the first LLM step of a new delegated task fails with
`LLMError.invalid_request: Anthropic rejected the model request configuration.`
The same agent completed an earlier task successfully, and its Context is
connected.

**Evidence**: the reported Opus 5.5 failure replayed 21 messages and five tools.
The preceding successful run saved 20 messages, including four assistant
messages with signed thinking. The new delegation replaced the 829-character
system prompt with a 1,498-character prompt; tool definitions were identical,
and all tool results were paired. Temporal retained only the normalized
failure and request ID, so the original provider rejection text is unavailable.

**Likely cause**: these newer Claude models bind thinking to its original
conversation prefix. The delegation contract makes the new mission the system
message, and conversation seeding keeps that current system authoritative
while replaying prior assistant state. This combination can invalidate prior
thinking signatures. Anthropic documents it as a 400
`invalid_request_error`; the generic category alone cannot confirm it.

**Fix**: the Anthropic adapter opts supported model families into the
`thinking-binding-controls-2026-08-01` beta with
`thinking.block_binding.prefix_mismatch_behavior: "drop_block"`. Anthropic can
discard incompatible thinking while the agent keeps its conversation and
tool history. The setting also applies when `thinking_config` is absent,
because Opus 5.5 thinks by default. Model families without this capability
retain their existing request shape. See [Native LLM SDK → Anthropic thinking
after a prefix change](./native_llm_sdk.md#anthropic-thinking-after-a-prefix-change)
and [Anthropic's documented recovery](https://platform.claude.com/docs/en/build-with-claude/preserved-thinking).

Subsequent recognized signature failures include a safe `diagnostic_code` in
logs and Temporal details, distinguishing `thinking_prefix_mismatch` from
`thinking_signature_invalid` without exposing provider response text. Restart
the backend/workers to load the adapter and configuration, then retry the
failed task; terminal failures do not retry themselves.

## 35. Task Manager revisions stay queued after Task Completed already fired

**Symptom**: specialists finish their first tasks, but a lead's `retry_task`
requests remain queued in Temporal. Their detached runners wait in
`agent.acquire_subagent_permit` despite available concurrency capacity.

**Observed history (2 November 2026)**: workflow 2, generation 5 received three
completion events at 18:58:25, 19:00:12, and 19:00:24 IST. Each launched a lead
review. The lead requested revisions because the submissions lacked requested
information. All three new runners then heartbeated `queued` at the permit
Activity. The root's active counter was zero; their computed physical lease
IDs matched released rows from the original runners. The workers were polling
and healthy.

**Root cause**: the lease hash included the durable task ID, Activity ID, and
Activity retry number, but omitted the owning workflow run. A fresh runner
reused those inputs and collided with the previous runner's released lease.
The database intentionally rejects a released lease, so polling could never
admit the revision. A second defect reused `<task_id>:terminal` for every
durable attempt: after fixing admission, the retry's completion could be
discarded by event deduplication.

**Fix**: scope physical leases to the Temporal workflow/run and Activity
attempt, and reconcile retries only within that owner. Keep existing recorded
lease-version inputs compatible. Carry the durable task attempt through the
scheduling/lifecycle boundary, namespace later attempts' assignment/completion
events, and fence lifecycle mutations against stale attempts. Old recorded
runner inputs resolve their attempt through their persisted Temporal identity.

**Recovery**: load the fix in the backend/workers. Already-running permit loops
hold the old implementation in memory and need a worker restart or Activity
retry. Continue the existing attempts; clearing task history or deleting
concurrency counters is unnecessary. Inspect `agent.acquire_subagent_permit`
heartbeats, task-attempt runner identities, and completion events to distinguish
waiting for capacity from reusing a released lease.

## 36. An agent using TikHub answers from two or three items, repeats paid calls, or looks for the API key

**Symptom**: an AI Agent with a `tikhubAction` tool is asked for recent
posts on a topic above some view count. It makes many TikHub calls, repeats
searches it already made, and answers with a few items, one of them "from an
earlier search that I didn't re-verify". The log of such a run (12 November
2026) shows, in this order:

```
call op NodeUserError: TikHub rejected the request to instagram_v2.fetch_hashtag_posts (400): HTTP 400. Response: {"detail": {"code": 400, ...
AgentWorkflow cleared 8 earlier tool result(s) at iteration 5: 570281 -> 512125 bytes (budget 393216)
AgentWorkflow cut 2 tool result(s) of this turn at iteration 5: 512125 -> 393213 bytes (budget 393216)
[Shell] Executing: env | grep -i -E "tikhub" | sed 's/=.*/=<set>/'; ls
Blob data size exceeds the warning limit. ... wf-size=786402 blob-size-violation-operation=ContinueAsNewWorkflowExecution
```

**Root cause**: four gaps in the node and its skill, none in the agent loop.

- **Result size.** One page of 12 Instagram reels is about 310,000
  characters, 28,000 a reel, of which the question needed about 420 a reel.
  The cap of entry 28 kept the first 100,000 characters, which is two or
  three reels, and the note it appends asks for "narrower parameters" that
  the endpoint does not have. Four such results passed the transcript's byte
  budget, so every earlier result became a placeholder, the loaded skill
  among them. The agent then repeated a search to see its result again, and
  looked for the key to call the API itself.
- **A stale SDK.** 271 of the 1,106 routes in `tikhub` 2.1.2 answer 404 on
  TikHub's live API, and 232 live routes were missing from it. The skill
  recommended nine of the dead ones.
- **No documentation to choose by.** The SDK keeps a one-line summary per
  route. The agent guessed `feed_type` and paid for
  `instagram_v3.general_search`, which returns users, hashtags and places.
- **A misleading 400.** TikHub documents 400 as a wrong parameter or a
  failure on its side and sends one generic body for both. The SDK cannot
  read that body's nested `detail` and reports `HTTP 400`. The node called
  the request "rejected" and the skill said to fix the values, so the agent
  changed parameters that were already correct.

**Fix**: a `call` or `fetch_url` payload over 20,000 characters is saved to
`<workspace>/tikhub/` and returned as a file reference with a preview of its
shape. A `describe` operation returns TikHub's own documentation for an
endpoint. Errors carry TikHub's English message, and a 400 says both causes
are possible (402 is the balance, 403 a permission). The SDK pin is 2.2.0,
which matches the live API, and the skill was rewritten against it. See
[tikhub_service.md](./tikhub_service.md).

**Recovery**: run `uv sync` in `server/` (or `company build`) so the
environment has `tikhub` 2.2.0, and restart the backend. A conversation that
already holds cleared and cut results keeps them: clear it from the Context
panel, or Reset the deployment, before judging the fix. Reading fields from
a saved result needs a tool that runs a command in the workspace
(`shell_execute`); without one the agent has only the preview.

Locked by `server/tests/nodes/test_tikhub.py`.

## 37. `Exception in callback _ProactorBasePipeTransport._call_connection_lost(None)` with `OSError: [WinError 10022]` (Windows)

**Symptom**: on Windows, after the computer wakes from sleep or the network
drops, the backend log shows:

```
Exception in callback _ProactorBasePipeTransport._call_connection_lost(None)
handle: <Handle _ProactorBasePipeTransport._call_connection_lost(None)>
Traceback (most recent call last):
  ...
  File "...\Lib\asyncio\proactor_events.py", line 165, in _call_connection_lost
    self._sock.shutdown(socket.SHUT_RDWR)
OSError: [WinError 10022] An invalid argument was supplied
```

usually followed by `[StatusBroadcaster] Client disconnected` and a
reconnect. The next stop of the backend then waits out the whole
`--timeout-graceful-shutdown` (5 s, entry 20) and logs
`Cancel N running task(s), timeout graceful shutdown exceeded`.

**Root cause**: asyncio's Windows transport ends a connection in
`_call_connection_lost`: it tells the protocol, calls
`sock.shutdown(SHUT_RDWR)`, then closes the socket and detaches the
connection from its server. When Windows has already dropped the
connection, `shutdown` raises and the rest never runs. The socket stays open
until garbage collection, and the asyncio server keeps counting the
connection, so uvicorn's `server.wait_closed()`, the last step of its
connection drain, waits until the timeout. CPython 3.12.15 and 3.13.1 still
call `shutdown` unguarded.

**Fix**: `server/core/windows_sockets.py`, installed by `main.py` on Windows
only. The stdlib's own cleanup runs with a socket whose refused shutdown is
logged at DEBUG instead of raised, so the socket closes and the server lets
go of the connection. Locked by
`server/tests/core_config/test_windows_sockets.py`. Its first test checks
that the stdlib still skips that cleanup: when a Python release fixes it,
that test fails and the guard can go.

**Recovery**: restart the backend to load the guard.

## 38. The Temporal Web UI is a blank page in Chrome 158 and later

**Status**: fixed after 0.3.2 (2026-11-26) by pinning Temporal CLI 1.10.1. 0.3.2 and earlier are affected. Chrome 158 reached the stable channel on 2026-11-17.

**Symptom**: `http://localhost:<TEMPORAL_UI_PORT>` opens to an empty page, and the browser console shows:

```
Loading the script 'http://localhost:5680/_app/immutable/entry/start.Bw1_UQ8P.js' violates the following Content Security Policy directive: "script-src 'strict-dynamic' 'sha256-JbX+KzwiaNhpTJ/IexfiVyhBZi+EpZ98mo5XPpvzKeU='". Note that 'script-src-elem' was not explicitly set, so 'script-src' is used as a fallback. The action has been blocked.
Uncaught (in promise) TypeError: Failed to fetch dynamically imported module: http://localhost:5680/_app/immutable/entry/start.Bw1_UQ8P.js
```

**Root cause**: the Web UI inside the dev server (UI 2.54.1 in CLI 1.9.1) sets its policy in a `<meta>` tag: `script-src 'strict-dynamic'` plus the hash of its inline startup script. That script runs, but the modules it loads with `import()` inherit its parser-inserted status, and under `'strict-dynamic'` such a request is allowed only with a nonce, never with a hash. Older Chrome versions loaded the page anyway: the `<link rel="modulepreload">` tags had already put the same modules in the module map, and a module found there was not checked against the policy again. Chromium closed that gap as a CSP bypass (crbug 515948871, first in Chrome 158), so the UI never starts. Temporal changed the policy to `script-src 'self'` (temporalio/ui#4125, #4126) and ships it in CLI 1.10.1, whose UI is 2.56.4.

**Fix**: `server/config/temporal_cli.json` pins CLI 1.10.1 (server 1.32.2). The server moves from 1.32.0 to 1.32.2, a patch release of the same minor, so the next start keeps the Temporal database (RFC-0005 E16); the SQLite schema files are identical in the two releases. The previous CLI's folder (about 200 MB) stays under `packages/temporal/` until a later minor bump resets the database.

**Recovery**: restart OpenCompany after updating. The first start downloads the new CLI (about 40 MB); then reload the UI tab.

**Workaround** (0.3.2 and earlier): the CLI binary under `<DATA_DIR>/packages/temporal/<version>/` still lists and describes workflows, for example `temporal workflow list --address localhost:$TEMPORAL_FRONTEND_GRPC_PORT`.

## 39. A managed employee's turn stops at its first rollover, and a stopped one never ends

**Status**: fixed after 0.3.2 (2026-12-03). The progress stream was added after 0.3.2, so no release is affected; a checkout between 2026-12-01 and the fix is.

**Symptom**: a member of a managed team (`delegation_runtime_version` 1) stops partway through a long turn, typically after 7 to 11 model turns and often right after a compaction or a checkpoint. Nothing fails and nothing is logged. The `AgentWorkflow` or `PiCodingAgentWorkflow` run (`agent-instance-run:<run id>`) stays Running with one pending activity, `agent.progress.stream_forward`. Its history ends with a workflow task that issued no command, and holds one `__temporal_workflow_stream_poll` Update that was accepted and never completed. Stop and Resume are accepted and change nothing. A cancelled turn stays Running instead of Canceled, and a turn that parks for a teammate can stay Running after it released its permit.

**Root cause**: the run hosts a Temporal Workflow Stream for its live progress line, and the forwarder activity always holds one long-poll Update open on it. That poll returns only when an item is published or the stream's pollers are detached. At the history-pressure rollover `AgentWorkflow` waited for all handlers before it called the stream's continue-as-new helper, the only place that detached, so the wait never ended. The exit of `run` waited the same way with no detach. Temporal's documented order is `detach_pollers()`, then the handler wait, then continue-as-new. The rollover comes that early because every turn records the whole transcript, so history reaches the server's 4 MiB suggestion within a few turns.

**Fix**: behind `managed-agent-progress-stream-detach-v1`, `AgentWorkflow` decides whether to roll over and checks the continuation size, then detaches the stream's pollers, then waits for its handlers; on exit it detaches right before the handler wait (`server/services/temporal/agent_workflow.py`). The forwarder also returns, instead of failing with a traceback, when Temporal reports that its run has closed (`server/services/temporal/agent_activities.py`). Locked by `server/tests/temporal/test_agent_progress_stream_integration.py` and `server/tests/temporal/test_progress_stream_forwarder.py`.

**Recovery**: restart the backend to load the fix. A run that has not yet reached a rollover or the end of its turn takes the fixed order by itself. A run that already stopped this way keeps the order it recorded and stays stopped: Reset its deployment, then Start.

## 40. An agent run's history passes 10 MB while it waits on teammates

**Status**: fixed after 0.3.2 (2026-12-07). 0.3.2 and earlier are affected.

**Symptom**: the Temporal dev server logs `history size exceeds warn limit` for a run with the id `agent-instance-run:<run id>` (type `AgentWorkflow` or `PiCodingAgentWorkflow`), and the run's history reaches 17 to 21 MB. Nothing fails at that size, and the run still rolls over at the end of its turn. The server terminates a run at 50 MiB, which four waits in one model reply would pass. It affects an agent that has the `wait_for_agents` tool, in practice the lead, which waits on its teammates: a team built in the editor, an older or converted hire, and the Coding Agent on Pi. A managed hire parks instead of waiting and is not affected.

**Root cause**: three things added up, all measured from the recorded histories.
- `wait_for_agents` was a timer loop in workflow code: one `agent.instance.tool` read, then up to 30 more, one second apart, and each of them recorded the whole tool input again. One wait wrote 15.35 MB.
- That input was 495 KB, because it held the workflow's settings three times (150 KB each, mostly skill text) and the graph twice.
- A run checks for a rollover only at the end of a turn, so a turn with one wait passed the server's 4 MiB suggestion several times over. The rollover input was 1.25 MB, against the 1.9 MB guard that fails the run, because it carried the tool list twice (291 KB each) and the settings twice.

One job of 59 model steps produced 35 runs and about 601 MB of history in 21 minutes, and 32 of those model steps only issued the wait again.

**Fix**:
- Behind `agent-instance-wait-signal-v1` the wait reads the teammates' state once, waits on one durable timer that a `wake` Signal ends early, and reads once more (`server/services/temporal/agent_workflow.py`; `wake_instance` in `server/services/agent_instances/runtime.py` sends the Signal). `timeout_seconds` is honoured, from 0 to 300, default 30. A wait now costs one timer and two reads, about 0.37 MB.
- An agent operation's input carries the settings and the graph once (about 185 KB), and the rollover input carries the tool list and the settings once (`_instance_tool_binding` and `_carried_payload` in the same workflow file).
- Payloads of 256 KiB or more are kept beside the Temporal database, and the history holds a reference to each (External Storage, `server/services/temporal/payload_store.py`; see [TEMPORAL_ARCHITECTURE.md](./TEMPORAL_ARCHITECTURE.md#server-management)).

Locked by `server/tests/temporal/test_agent_instance_wait_integration.py`, `server/tests/temporal/test_agent_tool_payload.py`, `server/tests/temporal/test_payload_store.py` and `server/tests/temporal/test_payload_store_integration.py`.

**Recovery**: restart the backend to load the fix. A run that had already waited before the fix keeps the one-second polls for every wait until its next rollover, because the SDK remembers a marker's answer for the whole run. A run that starts or rolls over afterwards takes the new shape. Nothing needs Reset. Histories written before the fix stay large until the server's retention removes them, a day after each run closes.

## 41. An AI Employee built in the editor answers one chat message, then every message fails with `Agent execution is halted.`

**Status**: fixed (2026-12-08). Affects a generation with reusable agent instances (lifecycle version 1) whose lead has no employee job, on any checkout before the fix.

**Symptom**: a workflow with a trigger wired straight into an `ai_employee` or `orchestrator_agent` that has teammates (the editor's AI Employee example) answers the first chat message after Start. Every later message fails within a few seconds with `Node failed: <lead node> - Agent execution is halted.`, and the chat run ends `run_failed`. Three such failures, each within ten minutes of the one before, pause the deployment with the reason `failures`. Stop, Resume and a backend restart change nothing, and Reset then Start buys one more message. A hire made on Home is not affected, because its Chat Employee hands each job to a lead of its own.

**Root cause**: a run a trigger starts carries its generation's `execution_id`. A lead with no employee job takes that id as its job, so a generation has one lead instance. `ensure_lead` returned an existing lead unchanged and queued the message only when it created the row. When the lead's final answer left no open task, `agent.finalize_team` marked the team `completed` and `complete_run` closed the lead and its teammates with `job_delivered`. The next message found that closed row, `wake_instance` refused it, and `agent.instance.dispatch_wait` returned the halt message without starting a session, a run or a model call. Temporal, Stop and Resume were not involved.

**Fix**: `ensure_lead` queues one handoff for each firing of a lead with no employee job, named by the run that asks so that a retried attempt queues nothing, and opens a lead closed with `job_delivered`, and its team, again (`_next_input` in `server/services/agent_instances/service.py`, `_firing_key` in `server/services/temporal/agent_instance_workflow.py`). The lead keeps its transcript, so it remembers the earlier messages. `complete_run` does not retire a lead that still has a handoff queued. The halt message ends with its reason, for example `Agent execution is halted (generation_reset).`

The same change closes a restart race. `agent.instance.dispatch_wait` waits in the run that the trigger started, and it runs again when the worker dies under it. If the lead had finished and been retired by then, that second attempt found a closed lead and failed the run as halted, although the lead had answered. `bootstrap_instance` now returns the id of the firing's own handoff. Each attempt first asks whether the run that read that handoff has ended, and answers from it; so does a wait whose session came back with nothing to read (`input_outcome` in the same service file, `_firing_outcome` beside `dispatch_wait`).

All of it is activity and store code, so it needs no patch marker. See [Agent Teams](./agent_teams.md#identities-and-isolation). Locked by `server/tests/temporal/test_standing_lead_integration.py` (the real workflows on a local Temporal server: three chat messages, a Stop during the lead's turn then Resume, a worker restart while stopped then Resume, and a message that arrives while stopped), `server/tests/services/agent_instances/test_store.py`, `server/tests/services/agent_instances/test_runtime.py` and `server/tests/temporal/test_agent_instance_workflow.py`.

**Recovery**: restart the backend to load the fix. The next message opens the generation's lead again, so nothing needs Reset.

## 42. OPEN: a run stopped before it starts its agent stays paused after Resume

**Status**: open, found and reproduced on 2026-12-08. Affects generations under execution control (version 1), with or without an employee team.

**Symptom**: the owner presses Stop, then Resume, and a run that was in flight never continues. Its `MachinaWorkflow` is Running with no pending activity, the agent's child workflow answers the `execution_control_status` query with `state: paused` and `producers_held: true` at the revision of the Stop, and no model call is made. In an employee team the lead's turn (`agent-instance-run:<run id>`) is the workflow left paused, `agent.instance.dispatch_wait` keeps waiting, the chat run stays `running`, and the session accepts no other message until the run times out (`runs.max_running_s`). Nothing fails and nothing is logged.

**Root cause**: a child workflow learns the control state from its start input and, after that, only from the `set_control_state` Updates that a Stop or a Resume sends down the tree of running workflows (`transition_generation` in `server/services/deployment/execution_control.py`). `MachinaWorkflow` builds a node's input, including `carry()`, before it waits for admission, and starts the child with that input after the wait (`server/services/temporal/workflow.py`, the context built before `_wait_until_resumed` and passed to `start_child_workflow`). When Stop lands while the run has nothing running, the input says paused; the run then waits for Resume and starts the child after the Resume walk has finished, so no Update reaches it, and a child never registers with the controller. In an employee team the lead node's child stores that captured state as the lead's `runtime_context`, and the lead's session starts each turn from the stored state (`turn_context` in `server/services/temporal/agent_instance_workflow.py`) instead of its own.

The window is a run's first steps (it saves the trigger's output and claims its chat run before it starts a node) and any activity node that comes before an agent node: Stop waits for that activity, and the agent after it is started paused.

**Workaround**: press Stop and then Resume once more. The second walk reaches the child and the run continues.

**Fix (not built)**: take the control keys from `carry()` again after the admission wait, in `MachinaWorkflow` and where `AgentWorkflow` starts delegated children, and have `AgentInstanceSessionWorkflow` put its own `carry()` over the turn's context. A child's input is not compared on replay, so this needs no patch marker.

## 43. An HTTP Request that gets a server error logs a `RuntimeError` traceback and is never tried again

**Status**: fixed (2026-12-09). Any earlier checkout is affected.

**Symptom**: an `httpRequest` call, often an agent's `http_request` tool call, gets an error status from the server it calls and fails with a traceback logged at ERROR:

```
[httpRequest] operation request failed node_id=<node> node_type=httpRequest ...
Traceback (most recent call last):
  ...
  File "...\server\nodes\utility\http_request\__init__.py", line ..., in request
    raise RuntimeError(f"HTTP {response.status_code}: {response_data!r}")
RuntimeError: HTTP 502: '<html>\r\n<head><title>502 Bad Gateway</title></head>...'
```

The traceback appears twice (entry 44). A 502, 503 or 429 that would clear within seconds still fails the call at once, and a 4xx caused by the request itself (a wrong URL, a missing key) is logged as if it were a bug in OpenCompany.

**Root cause**: the remote server's own error (here an nginx gateway answering 502) is the trigger; the node's handling of it is the bug. The node turned every status of 400 or more into a bare `RuntimeError`, which carries no status. `BaseNode._execute_body` (`server/services/plugin/base.py`) tells a refusal that clears by itself from a bug by the HTTP status on the exception (`_transient_failure`, which reads `exc.response.status_code` through `LLMError.from_exception`; RFC-0004 Q9). Without a status the 502 counted as an unexpected exception: `logger.exception` with its traceback, and no transient report, so the activity wrapper never planned the retry that its policy allows for a `GET`, `PUT` or `DELETE` (`server/services/approvals/repeats.py`).

**Fix**: the node now follows the plugin contract in `server/nodes/README.md` (`server/nodes/utility/http_request/__init__.py`). A 408, 429 or 5xx escapes as `httpx.HTTPStatusError` carrying the response: one WARN line, and when it runs as a Temporal activity a `GET`, `PUT` or `DELETE` runs again under the node's retry policy, after the wait a `Retry-After` header asks for when the policy allows it. Any other 4xx is a `NodeUserError`: one WARN line, never run again. The error text is unchanged (`HTTP <status>: <body>`), and an empty URL is a `NodeUserError` too. Locked by `server/tests/nodes/test_http_request_errors.py`.

**Recovery**: restart the backend to load the fix. Nothing needs Reset.

## 44. Every logged exception shows its traceback twice, and a JSON log line is followed by plain traceback lines

**Status**: fixed (2026-12-09). Affects any earlier checkout with structlog 24.1 or later installed.

**Symptom**: each `logger.exception(...)` in the server prints its traceback twice in a row, the second copy with no header line. With `LOG_FORMAT=json` the record's JSON line, which already holds the traceback in `exception`, is followed by the same traceback as plain text, so whatever reads the log as JSON lines meets lines that do not parse. The Terminal panel shows it once.

**Root cause**: `configure_logging` (`server/core/logging.py`) renders inside structlog: `format_exc_info` puts the traceback into the message, and the stdlib handler prints the message with `"%(message)s"`. Since structlog 24.1, `structlog.stdlib.BoundLogger.exception()` calls `logging.Logger.exception()` instead of `error()` ([structlog#571](https://github.com/hynek/structlog/issues/571)), so the stdlib record carries `exc_info` as well, and `logging.Formatter` appends the traceback to the message a second time. The Terminal panel's handler reads only `record.getMessage()`, which is why it showed one.

**Fix**: `configure_logging` installs its own wrapper class (`_BoundLogger`), whose `exception()` logs at ERROR with `exc_info=True`, as `error(..., exc_info=True)` already did. Only the processors render the traceback. Records from other libraries (Temporal, uvicorn) keep the stdlib's own rendering. Locked by `server/tests/core_config/test_exception_logging.py`.

**Recovery**: restart the backend to load the fix.

## 45. An employee waits at the browser and nothing moves: `This browser is paused for a site challenge`

**Status**: the usual cause is fixed (2026-12-10). The block itself is unchanged and stays open.

**Symptom**: a Browser AI Agent keeps calling `request_user` and waits, up to eight minutes a call, while every other browser call is refused at once:

```
{"success": false, "error_type": "challenge_required", "error": "This browser is paused for a site challenge. The owner must take control and explicitly hand it back.", "next_action": "request_user", ...}
```

The `url` and `title` in that answer are the profile's active tab, which can be an old tab with nothing to solve. The lead and its Orchestrator wake every five minutes with nothing to do, and Stop takes minutes to complete. A Reset, a new Start and a backend restart change nothing: the next browser task is refused on its first call. Nothing fails in Temporal.

**Root cause**: three things together.

1. Web research was given to the browser. A site answered the automated Chrome with a bot check (a Cloudflare "Just a moment..." page or a Google `/sorry` page), which `_oc_check_challenge` (`server/nodes/browser/_scripts.py`) reports as `challenge_required`.
2. `ProfileController.pause_for_challenge` (`server/nodes/browser/_session.py`) then blocks the whole profile, by design: only the owner taking control and handing it back clears it. The block is kept on the profile's row (`browser_profile_owners.challenge_required`) and restored when the next task claims the profile (`claim_browser_task` in `server/services/browser_owners.py`), so it outlives the task that met the challenge, a Reset, the Chrome process and the backend process.
3. The refusal names the active tab (`_fill_page`), not the page that was challenged, and `request_user` waits up to 480 seconds a call. Stop waits for a call in flight, and that call is the wait.

**Fix (the first cause)**: the Browser tool says what it is for. `BrowserNode.tool_description`, the node's `description` (the line a lead reads in its teammate roster) and the shipped browser skill limit the browser to work that needs one, and send web lookups to search and HTTP tools. No agent's System Message is changed. See [what the browser is for](node-logic-flows/web_automation/browser.md#what-the-browser-is-for). Locked by `server/tests/nodes/browser/test_browser_scope.py`.

**Not fixed**: the block still outlives a Reset and a restart, its message still names the active tab, and Stop still waits for a `request_user` call.

**Recovery**: open the employee's Workspace, go to the Browser tab, press Take over and then Hand back. There may be nothing on the page to solve. Press Resume if the employee was stopped. Restart the backend to load the new tool description. A Browser AI Agent made earlier keeps the copy of the skill body that its Master Skill node saved; Reset to Default in that node takes the new one.

## 46. A Reset during a Claude Code turn takes as long as the turn, then logs `Completing activity as failed` with `CancelledError: Activity cancelled`

**Status**: fixed (2026-12-11). Any earlier checkout is affected. The slow Reset is Windows behaviour (bun's launcher shim); the warning and the card are not, and the warning follows a Reset during any activity.

**Symptom**: the owner presses Reset while a Claude Code agent is working. The Reset takes about as long as the rest of the agent's turn (20 seconds in the report), and the log then shows, within the same second:

```
[CC-Agent MCP] removed mcp__opencompany__vercel
(20 seconds with nothing)
[ClaudeSessionPool] terminated memory_node=('3', '3:claude_code_agent:1', 7) pid=39996 reason=conversation_cleared
A call may have happened approval_id=... kind=effect temporal_activity_id=3:claude_code_agent:1 ...
Completing activity as failed ({'activity_id': '3:claude_code_agent:1', 'activity_type': 'node.claude_code_agent.v1', ...})
Traceback (most recent call last):
  ...
  File "...\server\nodes\agent\claude_code_agent\_pool.py", line ..., in send_turn
    await asyncio.wait_for(
asyncio.exceptions.CancelledError: Activity cancelled
```

A "May have happened: Use Claude Code" card shows for the workflow that was just reset. A Reset during any other activity (an agent's model step, a node call) logs the same warning and traceback up to a minute later, without the pool lines.

**Root cause**: four steps, each read from the run's Temporal history and the code, the second and the last also reproduced.

1. A Reset terminates the generation's runs (`_terminate_generation_workflows` in `server/services/deployment/handlers.py`; the history ends with `WorkflowExecutionTerminated`, reason `workflow_reset`). Temporal tells a running activity nothing about that. The activity learns at its next heartbeat, which the server answers with NotFound, and the SDK cancels its task with `not_found` in the cancellation details.
2. The Reset then runs the nodes' reset hooks. The Context node's hook ends the warm claude process (`ClaudeSessionPool.terminate_conversations`). `_terminate_locked` closed stdin, waited 2 seconds and called `process.kill()`. On Windows the binary is bun's launcher shim (`node_modules/.bin/claude.exe`), so the kill ended the shim and claude itself went on with the turn. In Python 3.12 `process.wait()` returns only when the process has exited and its pipes have closed, and claude held the pipes until its turn was over. The pool's one lock was held all that time, so the Reset and every other Claude agent waited. A stand-in CLI behind a bun shim showed the same: after `process.kill()` the child kept running and `process.wait()` returned 11.5 seconds later, when the child ended.
3. The cancelled activity's own cleanup (`pool.terminate` in `_run_pooled_turn`, `server/services/cli_agent/service.py`) waited for the same lock. That is why the card and the traceback appear in the same instant as `terminated`.
4. `BaseNode.as_activity` (`server/services/plugin/base.py`) took the cancel for an attempt that broke off. A call that is not safe to repeat got a "may have happened" card, an `[update]` note for the employee and an `error` status, although the Reset had already cleared the conversation they belong to. The SDK then logged the cancel as a failed activity with its traceback, because a `not_found` cancel is not a cancel the server asked for. On a scratch Temporal server a terminated workflow's activity was cancelled with `not_found` 1.9 seconds later and the SDK logged this same warning.

**Fix**:

- `_terminate_locked` (`server/nodes/agent/claude_code_agent/_pool.py`) kills the process tree (`kill_tree`, as the plugin's sign-in already did), gives no grace period to a turn that has no result yet, bounds the wait after the kill, and ends a `send_turn` still waiting on the session. The stand-in returned 0.03 seconds after the tree kill.
- An activity cut after its generation ended leaves no card, chat step or error status: `as_activity` asks `tool_calls.outlived_generation`, which applies the rule an approved send already follows (`execution.generation_ended`: no control row, a newer generation, or one that no longer lives). A call cut in a generation that still lives leaves its card as before.
- The worker interceptor (`server/services/temporal/_interceptors.py`) ends an activity the server no longer has (`not_found`, not a local timeout) without a failure, for every activity type: one `activity_end outcome=not_found` line at INFO. On the scratch server the SDK then reported nothing.

None of it is workflow code, so it needs no patch marker. Locked by `server/tests/services/cli_agent/test_claude_pool_turn.py`, `server/tests/services/approvals/test_held_activity.py` and `server/tests/temporal/test_activity_interceptor.py`.

**Not changed**: an activity still learns of a terminate only at its next heartbeat, so a model call in flight at a Reset can run up to a minute longer before it is cancelled. A Clear of the chat or of the Context panel during a turn still ends that turn's task with the error `claude exited (code ...) before emitting a result event`.

**Recovery**: restart the backend to load the fix. Dismiss a card left by an earlier Reset.

## 47. OPEN: New conversation (or Clear) leaves a new hire remembering the conversation

**Status**: open, found on 2026-12-08. Affects an AI Employee or Orchestrator that answers with no employee job: one a trigger is wired straight into, as in the editor's AI Employee example and, since 2026-12-10, in every new Home hire (the summary's `editor_team`).

**Symptom**: the owner presses New conversation on an employee's page in Home, or Clear in the editor's chat pane, and the thread empties. The employee's next answers still draw on the cleared conversation: it refers to earlier requests and follows earlier instructions. Home's dialog says "{name} forgets it too", and the editor's button says it clears "what the agent remembers of it".

**Root cause**: `clear_chat_messages` deletes the thread and tells the chat-cleared listeners (`clear_chat_session` in `server/services/chat_thread.py`). One listener is registered, the Context plugin's (`on_chat_cleared` in `server/nodes/context/_handlers.py`), and it deletes the workflow's conversations in the Context store (`agent_conversations`). This lead's conversation is not kept there. It is the lead's instance transcript (`agent_instance_conversations`), which the lead keeps for its whole generation ([Agent Teams](./agent_teams.md#identities-and-isolation)), and nothing clears it. An agent whose conversation is in the Context store does forget, as the dialog says: a plain AI Agent with a Context node, or an older hire's talk agent.

**Workaround**: Reset, then Start. The lead of the next Start is a new instance with an empty transcript. A Reset deletes more than the conversation (entry 48), and Home offers no Reset for an employee that is running or paused, so open the employee in Dev mode and use the toolbar's Reset.

**Fix (not built)**: a second chat-cleared listener, for the workflow's lead with no employee job in the live generation: empty its transcript under the transcript's revision check, and end a provider session (Claude Code, Codex) that still holds the conversation.

## 48. OPEN: Reset deletes the chat and the agents' memory, and nothing says so

**Status**: open, found on 2026-12-08. Reset works as designed; the missing warning is the defect.

**Symptom**: the owner presses Reset in the editor's toolbar, or runs "Reset Workflow Execution" from the command palette, to get a stuck or failing employee going again. After the next Start the chat is empty and the employee remembers nothing of the earlier conversation. The toolbar's dialog says that active work stops, phone tasks are cancelled and the generation is archived, and that "Task history remains available". The palette's command asks nothing.

**Root cause**: a Reset ends the generation and what is kept with it ([Normal Mode](./normal_mode.md#turn-on-talk-and-apply)): the chat thread (`reset_execution_state` of `chatTrigger` and `chatReply`), the agents' conversations (the Context node's hook; an agent instance's transcript ends with the instance), a Memory node's items when its Workflow Reset setting is `clear`, messages queued while paused and drafts waiting for approval. An employee's own usage figures start over as well. The dialog in `client/src/components/ui/TopToolbar.tsx` names none of these, and the palette's command (`buildWorkflowLifecycleCommands` in `client/src/components/ui/CommandPaletteHost.tsx`) calls the same handler without a dialog.

**What to do instead**: to pause an employee and go on later, press Stop and then Resume. Both keep the chat and the agents' memory, also across a backend restart. One case can leave a run paused after Resume (entry 42), and nothing is lost there either. Apply and Turn on Talk keep them too. Reset is for starting over.

**Fix (not built)**: name the chat and the agents' memory in the dialog, and send the palette's command through the same dialog.

## 49. A managed employee's progress forwarder never ends after a rollover, and the worker cannot shut down

**Status**: fixed (2026-12-11). The progress stream was added after 0.3.2, so no release is affected; a checkout between 2026-12-01 and the fix is.

**Symptom**: after a managed employee's turn has rolled over (continue-as-new) and ended, the `agent.progress.stream_forward` activity of an earlier run keeps running. It calls the Temporal server in a loop with no pause (an Update answered `workflow execution already completed`, then a describe), and the worker's shutdown waits for it. In CI it showed on macOS only, twice in a row on 2026-12-11, as `test_managed_progress_stream_on_the_real_server[rollover]` (`server/tests/temporal/test_agent_progress_stream_integration.py`): the scenario finished within about two seconds, `Worker.shutdown()` then waited until the scenario's 100 second limit, and the output showed `gRPC call respond_activity_task_failed retried 5 times` (up to 9) and `Network error while completing activity` before the `TimeoutError`. Both times the forwarders of the second and third run had ended and the first run's had not.

**Root cause**: three steps, each read in the SDK's code (temporalio 1.34.0); the second and third were reproduced on the pinned dev server.

1. Every run of a managed turn starts its own forwarder, and the forwarder built its stream client with `WorkflowStreamClient.from_within_activity()`. A stream client that holds the Temporal client follows continue-as-new: its polls go to the workflow's latest run. So the forwarder of an earlier run went on reading the runs after its own.
2. `subscribe()` remembers the run its last poll reached. When a poll is answered NotFound it describes that run, and if the run continued as new it polls again at once. A follower whose remembered run continued as new, and whose next poll arrives after the chain's last run has closed, repeats this without end and without a pause: the poll fails, and the remembered run still says it continued as new.
3. The client turns a task cancellation that lands inside a poll call into `WorkflowUpdateRPCTimeoutOrCancelledError`, and `subscribe()` answers that error with the same continued-as-new check. In the loop of step 2 the check says yes, so the cancellation is lost and the loop goes on. The forwarder's `finally` waits for that task, so the activity never returns, and `Worker.shutdown()` waits for every running activity.

Holding one forwarder's poll until the chain had ended reproduced steps 2 and 3 with the test's own scenario: the loop ran 50 to 280 times a second, and the worker's shutdown hung in 5 of 7 runs. In the other 2 the cancellation landed in the describe call, which lets it through. Not established: what made the first run's forwarder that late on the macOS runner. With the test's stub activities a run lasts about half a second on the Windows machine that reproduced it, and a follower pauses 100 ms between polls. A production run lasts at least one model call, so the loop is rare there. temporalio 1.38.0 changes both behaviours of `subscribe()` (it raises the cancellation again and tracks the run of each poll attempt) and reads a closed run's remaining items with a Query; the lock stays at 1.34.0.

**Fix**: the forwarder builds its stream client from a handle to the run that started it, without the Temporal client (`forward_employee_progress_stream` in `server/services/temporal/agent_activities.py`). Without the client the SDK's stream client does not follow. After a rollover the forwarder's next poll is answered `workflow execution already completed`; the stream client raises that, the forwarder takes it as the end of an observer, and the activity returns. A cancellation inside a poll now ends the stream. The forwarder of an earlier run no longer sends the later runs' milestones a second time. One case changed with it: a run that closes before its own forwarder's first poll is accepted shows no live milestones, where an earlier run's follower could have delivered them. The database progress view is not affected. This is activity code, so it needs no patch marker. With the fix the same reproduction shut down cleanly in 8 of 8 runs. Locked by `server/tests/temporal/test_progress_stream_forwarder.py` (the client is built from the activity's own run) and by the rollover scenario of `server/tests/temporal/test_agent_progress_stream_integration.py` (every forwarder ends before the worker stops, and a run takes polls from its own forwarder only).

**Recovery**: restart the backend to load the fix. A forwarder already caught in the loop can hold the worker's shutdown until the supervisor's, the desktop shell's or the container's stop deadline ends the process.

## 50. OPEN: Run on a Browser, Canvas or Android node reports a failure although the node did its work

**Status**: open, found on 2026-12-11 while testing the Docker image of 0.3.3. Seen at the server (the command's answer and the node's status); not looked at in the editor.

**Symptom**: the owner opens a Browser node in Dev mode and presses Run. The browser opens the page, and the run is reported as failed with no error text: the answer to `execute_node` is `success: false`, `result: null`, `error: null`, and the node's status becomes `error` with an empty error. Measured in a container: `navigate` loaded the page and `screenshot` wrote its file into the workspace, and both answered that way. A Calculator run over the same command answers `'float' object has no attribute 'get'`.

**Root cause**: `handle_execute_node` (`server/routers/websocket.py`) reads what the node returned as the `{success, result, error}` envelope. A `ToolNode` returns its payload flat, with no `success` key (`ToolNode._wrap_success` in `server/services/plugin/tool.py`), and says so through `ToolNode.interpret_result`, which the Temporal activity wrapper calls (`BaseNode.as_activity`) and this handler does not. So `result.get("success")` is missing, the handler broadcasts `error` and answers a failure. Its debug line then reads `result.get("result")` as a dict, which raises when a flat payload has a key named `result` holding a number, as the Calculator's does.

Most tool nodes hide the Run button (`ui_hints` `hideRunButton`), which is why this went unseen. Three tool nodes show it: `browser`, `canvas` and `android_tool`. A tool call by an agent and a workflow run on Temporal are not affected: both go through `interpret_result`.

**Workaround**: none is needed for agents or deployed workflows. For a manual check of a Browser node, look at the Browser tab of the Workspace, not at the Run result.

**Fix (not built)**: have `handle_execute_node` take success, payload and error from the node class's `interpret_result`, as the activity wrapper does, and build its log line from the payload without assuming a dict.

## 51. A Coding Agent turn fails with `PiProtocolConflict: Pi coordinator rejected an operation`

**Status**: fixed (2026-12-14). Every release with the Pi harness is affected. It needs the timing below, so it is rare.

**Symptom**: a Coding Agent run (Pi harness) ends with `Pi could not safely complete the Coding Agent turn` (`error_type: PiProtocolConflict`), and the driver activity (`coding.pi_drive_turn`) fails with `PiProtocolConflict: Pi coordinator rejected an operation`. Seen on the Windows Temporal leg of CI on 2026-12-14 (run 49292753600) as `test_stop_resume_and_nested_pi_with_one_driver_slot_replay` failing with `Replay must include the delegated child's checkpoint history`, after the worker's warning `There were leftover buffered tasks when evicting run` and the server's `Slow gRPC call ... UpdateWorkflowExecution duration=10.02s`.

**Root cause**: after the host has read the model's receipt, the driver sends the `assistant_ready` Update, which says which of the model's calls the host accepts. That Update can reach the workflow in the same workflow task as the model step's result. Within one workflow task the Python SDK starts Update handlers before it resolves Activities (temporalio 1.34.0), so `assistant_ready` ran before `_execute_model_step` had recorded the calls, found none and rejected the request. The driver treats a rejected Update as final, so the turn failed. Reproduced on the pinned dev server by holding the workflow worker while the model step completed and the Update was admitted. In the CI run the two most likely met because the worker dropped a buffered workflow task (the 1.34.0 core's eviction behaviour, changed upstream in sdk-core b16e8088) and the server retried it after its 10 s timeout. Not established: how the driver read the receipt before a workflow task had handled the step.

**Fix**: when the request belongs to the current turn and driver and the turn's model operation is still pending, `assistant_ready` waits until the receipt is recorded, then compares (`server/services/temporal/pi_workflow.py`, behind the patch marker `pi-ready-awaits-model-receipt-v1`; a history without it rejects as recorded). Locked by `server/tests/temporal/test_pi_assistant_ready.py` and the `ready-race` scenario of `server/tests/temporal/test_pi_workflow_integration.py`, which fails without the fix.

**Recovery**: restart the backend to load the fix, then run the task again.

## 52. The AI Employee does not answer a Talk message until its team has finished

**Status**: fixed (2026-12-19) for generations started from then on. Every hire built as the editor builds a team (builder version 11) and the editor's AI Employee example were affected, for each Talk message that needed work.

**Symptom**: the owner writes to an AI Employee in Talk. No reply shows and Send stays disabled, because the chat run stays `running`, for as long as the Orchestrator and its specialists work: two to ten minutes a message on a hire measured on 2026-12-14. No second message can be sent meanwhile. The Task Completed trigger wired into the AI Employee never fired for work the AI Employee had assigned, and a run of it answered `review_queued` with no text for Reply in Chat to post.

**Root cause**: four things kept the path the canvas draws (Task Completed, AI Employee, Reply in Chat) from carrying a result.

1. The AI Employee was told to wait. `employee_handoff_prompt` (`server/services/agent_role.py`) had it call `wait_for_agents` in the turn that read the message, "so this reply carries the result".
2. No event was published for its own task. `complete_run` (`server/services/agent_instances/service.py`) recorded the task event only for a task a manager's run had assigned (`assigning_run_id`). A lead with no employee job assigns its tasks itself, so that field is empty.
3. A task event's run had nothing to say. `route_instance_task_event` (`server/services/temporal/agent_instance_workflow.py`) woke the lead and answered `review_queued`.
4. `agent.instance.dispatch_wait` answered a firing when the lead's whole session had ended, so a reply was also held back by any later turn the session went on to.

**Fix**: Start writes `lead_reply_version: 1` into the generation's manifest, and it is frozen into every firing's input. For each firing the bootstrap decides, on the whole graph the generation admitted, whether the AI Employee answers first (`protocol.decide_reply_first`: a team lead on its Team input, exactly one Task Completed trigger wired into it with no filter, that trigger stopping whatever Talk's trigger stops, and Reply in Chat not stopped), and keeps the answer on the lead. For such a lead:

- the turn that reads a Talk message is told to assign the work, say so and end the turn, and holds no `wait_for_agents`. A turn that reads an app event or a schedule tick still waits;
- the store publishes the task event for a task the lead assigned itself;
- the run of the Task Completed trigger is handed the review notice of that submission, and `dispatch_wait` follows it to the turn that reads it. That turn's answer is the second message. The run answers `NO_REPLY` when the firing's own answer carried the result, when the work went back for another attempt, or when nothing will read the notice;
- a review notice is read by the turn that assigned the work while it still waits for it, otherwise in a turn of its own, never beside another request's input;
- an app or schedule hire's Task Completed trigger stops its gate as Talk's trigger does (builder version 12, and `upgrade.py` for older hires).

`dispatch_wait` now answers when its own turn has ended, for every generation. See [Agent Teams](./agent_teams.md#a-lead-that-answers-first). Locked by `server/tests/temporal/test_standing_lead_integration.py` (a real Temporal server: the reply returns while the team lead works, the next message is answered meanwhile, the Task Completed run returns the result, a round sent back returns `NO_REPLY`), `server/tests/services/agent_instances/test_store.py`, `server/tests/temporal/test_task_trigger_graph.py` and `server/tests/temporal/test_employee_handoff_prompt.py`.

**Recovery**: restart the backend to load the fix, then Reset and Start the employee. A generation that is running carries no flag and keeps waiting in the turn. Reset clears its chat and what its agents remember. A result is reported in Talk only: an app's sender gets what the app's own run answered. An AI Employee with no Task Completed trigger, with two of them, or with a filter on it keeps waiting in the turn.

## 53. `wait_for_agents` waits its whole time although the report is already in the inbox

**Status**: fixed (2026-12-19). Any agent that holds `wait_for_agents` was affected: a lead with no employee job, an Orchestrator, a member AI Employee. It needs the timing below.

**Symptom**: a lead calls `wait_for_agents` with a long `timeout_seconds` (the AI Employee's instructions ask for 300). A teammate's report, or a message for the lead, had arrived a moment earlier. The wait returns only when its timer ends, up to five minutes later, and the next model step then reads the report that was waiting all along.

**Root cause**: the wait notes the turn's wake count, reads the teammates' state and sleeps until a later `wake` Signal or its timer (`AgentWorkflow`, behind the marker `agent-instance-wait-signal-v1`). A turn reads its inbox once before each model step. A report that arrived after that read and before the wait began had already sent its wake, so the count the wait noted included it and no later wake came. The read looks only at the teammates, and another waited-on teammate that was still working kept its answer at `pending`.

**Fix**: the read behind `wait_for_agents` also asks whether the caller's next inbox read would bring it something (`_input_waiting` in `server/services/agent_instances/service.py`). It runs the inbox read's own rule and preconditions (`_admit_deliveries`, as `drain_messages` does) in a transaction that is rolled back, so nothing is admitted. When something waits, the tool's answer carries `timeout_seconds: 0` and a note saying a message or a task result has arrived, and the agent workflow goes on at once: for an answer with no time it reads once and starts no timer. Only an activity's result changed, so there is no workflow command, marker or identity entry, and recorded runs replay as recorded. Locked by `test_a_wait_does_not_sleep_through_what_already_waits_for_the_caller` in `server/tests/services/agent_instances/test_store.py`, `server/tests/services/test_agent_lifecycle_tools.py` and the `inbox` scenario of `server/tests/temporal/test_agent_instance_wait_integration.py`.

**Recovery**: restart the backend to load the fix. A wait that is already sleeping ends on its timer.

## 54. Home shows Connect {App} instead of the message box, though the work never needs the app

**Status**: fixed (2026-12-28).

**Symptom**: "AI Employee isn't running, so they can't read messages right now." with a Connect Telegram button. Nothing but connecting the app gives the employee a message box. Starting the same workflow in Dev mode works.

**Root cause**: `start_employee`, `hire_employee` and the held-start loop (`activation.py`) refused while any app in the employee's graph was unconnected (`missing_apps`), and the message box only shows while the employee runs. Nothing in the engine needs that check: triggers arm without their app, and only a tool that is called needs one. It also hid four faults that a start with an unconnected app would have met: a mail trigger took the unread backlog for new mail when its first check failed, a Discord token saved after Start opened no gateway, a failed call dropped which connection it needed on its way to the agent, and an expired Twitter sign-in could never be renewed.

**Fix**: only a missing AI model holds a start. A call that fails for lack of a connection, or because the app refused the saved sign-in, puts a Connect card in the owner's chat (`server/services/approvals/connections.py`), and the four faults are fixed. See [Apps that are not connected](./normal_mode.md#apps-that-are-not-connected).

**Recovery**: restart the backend. An employee held for an app starts within about ten seconds; one never started shows Start.

## 55. The Python Executor fails on every `import`, and on `strftime`, `open`, `isinstance` and `except ValueError`

**Status**: fixed (2026-12-28). Any script that imported, or used `strftime`, `open`, `isinstance` or an exception name, was affected, on the Python Executor node and its `python_code` tool, in Dev-mode workflows (the node is not on the hire allowlist).

**Symptom**: `Python sandbox does not allow import statements`, then on the retry without the import `KeyError at line N: '__import__'` (from `strftime`, which imports internally) or `NameError: name 'open' is not defined`. In one recorded day 10 of 11 runs failed, and the agent moved to the shell tool to run its script on the host.

**Root cause**: the node ran code with `exec()` and a short dictionary of built-ins with no `__import__`, `open`, `isinstance`, exception classes or `__build_class__`. That dictionary was no sandbox either: the modules it injected expose the shell and files (`random._os`, `json.codecs.open`), the code ran inside the backend process on its event loop, and the node's `timeout` was never read. An import allowlist on that `exec` could not be made safe, so widening it was not an option.

**Fix**: the node runs each script in a worker process of Pydantic's Monty interpreter, with the time and memory limits enforced (`server/nodes/code/python_executor/__init__.py`). Imports from part of the standard library work, the workflow's workspace folder is readable, and `capabilities` adds `workspace_write` and `http_get`. Scripts written for the old executor keep working: its eight names need no import and the result is still the `output` variable. The separate Monty Executor node, which ran an older Monty inside the backend process, was merged into it, and a saved graph that holds one is rewritten when it is loaded. The approvals table classes a call by its capabilities (none is a read, `workspace_write` a write, `http_get` a send), but that table is read only in a generation that waits for the owner, which Start does not write yet: today Ask first holds no Python call, with or without a capability. For a script written before, three things differ: `input_data` is a copy, `workspace_dir` is `/workspace`, and the result must be plain data. See the [Python Executor card](./node-logic-flows/code_fs_process/pythonExecutor.md).

**Still limited**: Monty is a subset of Python. Pip packages (`requests`, `pandas`) do not exist there, and some standard modules and statements are missing in the installed version; the error names what was used. Of the seven recorded failing scripts, three run as written, three call `datetime.utcfromtimestamp` (use `fromtimestamp(ts, datetime.timezone.utc)`) and one imports `glob` (use `os.listdir` or `pathlib`).

**Recovery**: restart the backend to load the fix. A workflow that was running or paused across the upgrade and holds a Monty Executor node needs Reset and then Start, because the graph its generation recorded still names that node type, which no longer exists. Until then:

- A run that an event starts (a chat message, a webhook, an app, a poll) still gets the recorded node and fails on it: `Node type 'montyExecutor' is not installed`, or a tool call that fails after its retries.
- A scheduled run gets the rewritten node. It works when the workflow has been opened, saved or started since the upgrade; otherwise the node finds none of its saved settings.
- A run that was open across the upgrade and had already run the node as a graph node stalls, since replay now picks another activity name for it. A run that had only called it as an agent's tool replays.
- An employee whose graph holds the node answers Apply and Turn on Talk with `invalid_changes` until the workflow has been opened once in the editor, which saves the rewritten graph.

A Master Skill's saved copy of the Python skill from before the fix tells a model not to import. Entry 56 says what is done with it.

## 56. A Python Executor script fails with `NameError: name '__import__' is not defined`

**Status**: fixed (2026-12-28) as far as the node can: the error now says what to write instead. The interpreter still has no `__import__`.

**Symptom**: `NameError at line N: name '__import__' is not defined` from the `python_code` tool, on a line such as `__import__('re').findall(...)`. The agent does not try again in Python and goes on with other tools. It looks like imports failing, but `import` statements work: on the day this was recorded, 13 of the agent's 16 Python calls used one and none failed on it.

**Root cause**: the script called Python's built-in function `__import__`, and Monty does not have it (its documentation lists the name as undefined). About twenty built-in functions are missing there, `globals`, `vars`, `dir`, `input`, `compile`, `bytearray` and `memoryview` among them, and each ends in the same bare `NameError`; so does `http_get` in a call that did not ask for it. The error gave a model nothing to act on, because the node added a hint only to a missing module.

**Fix**: a plain `NameError` now carries a note (`NAME_NOT_DEFINED` in `server/nodes/code/python_executor/__init__.py`): the sandbox has only some of Python's built-in functions, a module is loaded with an `import` statement, and `http_get` exists only when the call asks for it. The exception Monty hands back does not carry the missing name, so the note goes on every plain `NameError`, a script's own misspelt name included.

**Found with it**: a Master Skill node reads its own saved copy of a skill's text whenever that copy is not empty, whether or not it was customized. Enabling a skill in the panel saves a copy, and nothing refreshes it. So a workflow that had the Python skill on before entry 55's fix, and the two example workflows, still told a model "Do not use `import` statements". `normalize_legacy_python_nodes` now empties such a copy, which makes the node read the skill as it ships; a copy its owner edited is left alone, and the example workflows ship with an empty one. This is done for the Python skill only. Any other shipped skill that is rewritten leaves its earlier copies as they were.

**Still limited**: `Path.read_text()` in Monty keeps a Windows line ending (`\r\n`), while `open(path).read()` turns it into `\n` as Python does. A script that read a file saved on Windows with `read_text()` and matched `\n` failed its own check that day.

**Also limited (2026-12-29)**: `Path.read_text()` and `Path.write_text(text)` take no encoding argument in Monty, so `Path(p).read_text(encoding='utf-8')`, which a model writes by habit, fails with `TypeError: read_text() takes no keyword arguments`. Text is UTF-8 on every path there, and `open(path, encoding='utf-8')` works for reading and for writing; `open()` takes no other encoding and no `errors` argument. The tool description and the Python skill now say which calls work.

**Recovery**: restart the backend. A workflow reads the current Python skill once it has been opened in the editor, saved or started. A running workflow keeps the copy its Start recorded until its next Start or Apply (entry 57).

## 57. A model changed in Dev mode is saved, and the started workflow keeps calling the old one

**Status**: fixed (2026-12-29).

**Symptom**: Set Global Model shows the new model, Apply All has written it to every agent, and the provider's log still shows the previous model for the workflow's next messages. On 2026-12-28 the AI Employee example made 102 calls on `deepseek/deepseek-v4.1-flash` after all eight of its agents were saved as `moonshotai/kimi-k3.2-flash`, and the AI Assistant example kept `moonshotai/kimi-k3.1-pro` the same way. A message sent from Home's chat with the model picker did use the new model, for the agent that answers only.

**Root cause**: a started generation runs each node's settings as Start captured them (`graph_snapshot["parameters"]`): `prepare_agent_payload` and `saved_settings` read that copy before the saved row. Only Start and Safe Apply take a new copy, and Dev mode never asked for one. Apply All saved the rows and stopped there, the parameter panel's Save is locked while a workflow runs, and Resume continued on the captured copy, so an edit made while paused was not picked up either. Home did not show its Apply notice, because `pending_changes` compared nodes and edges only. Two comments and one doc line still said node parameters are read live.

**Fix**: `pending_changes` is also true while a captured node's saved settings differ from the captured copy (`unapplied_settings` in `server/services/deployment/restart.py`), so Home shows its notice for a settings change. Dev mode applies on its own through the existing Safe Apply: Apply All on a running workflow sends `apply_employee_changes` with `if_changed`, and the editor's Resume sends `resume_workflow` with `apply_saved`, which resumes and then applies what was saved while paused. A toast says how it went.

**Follow-up (same day)**: Start runs the canvas without saving it, and nothing saves it on a timer, so a workflow started with unsaved changes has a saved graph older than the one it runs. The apply takes the saved graph, so the editor's Resume or Apply All would have put that older graph into the run and dropped the unsaved nodes from it. The editor now saves an unsaved canvas before either (`saveBeforeApply` in `client/src/app/unsavedWork.ts`); when it cannot, or auto-save is off, it applies nothing and says so. Home's Apply still takes the saved graph as it is.

**Still limited**: work in flight, and work held or queued from before a Resume, ends on the settings it started with; the new ones apply to what comes after. Set Global Model by itself changes only the default for new nodes, new hires on Auto and Auto in Home's chat; Apply All is what writes it to a workflow's agents. Reading Safe Apply's code points to a case this change avoids and does not fix, and which has not been reproduced: an apply requested while a workflow is paused with work held is recorded as not resuming afterwards (`resume_after`), so if the owner resumes before that work has finished, the apply that follows would leave admissions and cron Schedules paused under a workflow shown as running. Home's Apply notice can still request an apply while paused.

**Recovery**: restart the backend. A workflow that was changed before the fix shows the Apply notice on Home, and in Dev mode pressing Apply All again applies the saved settings.

## 58. A run fails with `Compaction failed: empty summary` on a model that thinks (Kimi K3.2 Flash)

**Status**: fixed (2026-12-29). The early compaction that led to it is open, see below.

**Symptom**: `[Compaction] Failed: empty summary`, three times about 30 seconds apart, then `AgentWorkflow compaction failed terminally` and the run ends. Each attempt is a paid call. On 2026-12-29 the three summarizer calls for one AI Assistant run on `moonshotai/kimi-k3.2-flash` each returned 4,096 output tokens, 4,093 of them thinking.

**Root cause**: the summarizer was the one model call that sent its own output limit, `min(4096, the model's max output)`. A model that thinks first spends output tokens on thinking, so the limit was used up before the summary began, and the three attempts repeated the same request with the same result. An agent step sends the model's own limit, and none at all on OpenRouter (`omit_default_max_tokens`), which is why the same model answered its steps. The limit also cut summaries that were not empty, and those were kept: on 2026-12-28 four of six summaries on `moonshotai/kimi-k3.1-pro` ended at exactly 4,096 output tokens with 2,394 to 3,825 of them thinking, so the conversation was replaced by a summary without its last sections.

**Fix**: the summarizer gets the output limit an agent step gets (`resolve_max_tokens` in `server/services/compaction.py`). A summary the provider cut at its output limit (`LLMResponse.truncated`, the rule the setup writer already used, now defined once in `server/services/llm/protocol.py`) fails, replaces nothing and is not tried again, with the output and thinking token counts in the log line.

**Still open**: why compaction ran at all. The request was about 46,800 tokens against a threshold of 838,860; what tripped was the transcript's size in bytes (415,000 against a budget of 393,216). In that transcript the tool results were 37 KB. The assistant messages were 344 KB. The model's thinking, about 73 KB of text, is kept three times in each of them: in `blocks`, and twice in `provider_state` (`payload.reasoning` and `payload.reasoning_details`), about 222 KB together. The two copies in `provider_state` are how OpenRouter answers: its reply carries the thinking both as a `reasoning` string and as `reasoning_details`, and its documentation says to send the assistant message back unmodified ([reasoning tokens](https://openrouter.ai/docs/guides/best-practices/reasoning-tokens), read 2026-12-29). It does not say the string may be left out when the details are sent, so `OpenAIProvider._normalize` keeps both and the request stays what the vendor documents. The tool call arguments, mostly files the agent wrote, were another 111 KB. Clearing under pressure removes only earlier tool results (it freed 3.5 KB here), so with a model that thinks, compaction runs every few minutes at about a twentieth of the context window. Each one is a paid summarizer call, and the six on Kimi K3.1 Pro that day cost $0.49. Neither the LiteLLM gateway nor the gateway router is involved: OpenRouter has no gateway route, and the router and `ChatUnifier` pass a provider's response through untouched. Storing each thing once is a change to the message format (`MessageWire` keeps text and tool call arguments twice by design), and it changes what a recorded history replays, so it needs a recorded version.

**Recovery**: restart the backend. Nothing saved needs changing.
