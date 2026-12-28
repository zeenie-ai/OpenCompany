# Python Executor (`pythonExecutor`)

| Field | Value |
|------|-------|
| **Category** | code_fs_process / code |
| **Backend handler** | [`server/nodes/code/python_executor/__init__.py::PythonExecutorNode.execute_op`](../../../server/nodes/code/python_executor/__init__.py) (dispatched via `BaseNode.execute()` + the `@Operation("execute")` method; base in [`_base.py`](../../../server/nodes/code/_base.py)) |
| **Tests** | [`server/tests/nodes/test_python_executor.py`](../../../server/tests/nodes/test_python_executor.py), [`server/tests/nodes/test_code_fs_process.py`](../../../server/tests/nodes/test_code_fs_process.py), [`server/tests/test_python_node_migration.py`](../../../server/tests/test_python_node_migration.py) |
| **Skill (if any)** | [`server/skills/coding_agent/python-skill/SKILL.md`](../../../server/skills/coding_agent/python-skill/SKILL.md) |
| **Dual-purpose tool** | yes - tool name `python_code` |

## Purpose

Runs Python in a sandbox: Pydantic's Monty interpreter, in a worker process of
its own. Standard-library imports work, the script's time and memory are
capped, and it reaches nothing on the computer except what the call grants.
It is meant for calculations, date work, parsing and data processing, and for
work on the files of the workflow's workspace.

Monty runs a subset of Python. Pip packages do not exist there, only part
of the standard library does (the node's `MODULES` tuple lists the modules
it has checked, and the tool description and the missing-module error give
that list), and some statements are not supported; the error names what is
missing.

The node replaced an in-process `exec()` with a list of allowed built-ins,
and the separate `montyExecutor` node. A saved graph that holds a
`montyExecutor` node is rewritten to this node when it is loaded
(`normalize_legacy_python_nodes` in
[`workflow_migrations.py`](../../../server/services/workflow_migrations.py)).

## Inputs (handles)

| Handle | Connection type | Required | Purpose |
|--------|-----------------|----------|---------|
| `input-main` | main | no | Upstream outputs are the `input_data` dict inside the script |

## Parameters

| Name | Type | Default | Required | displayOptions.show | Description |
|------|------|---------|----------|---------------------|-------------|
| `code` | string (code editor) | (required, `min_length=1`) | yes | - | Python source |
| `timeout` | number | `30` (1 to 600) | no | - | Seconds the script may compute, and may sleep, before it is stopped. `http_get` stops fetching at the same limit |
| `max_memory_mb` | number | `256` (16 to 2048) | no | - | Memory the script may use. Enforced by the sandbox |
| `capabilities` | list | `[]` | no | - | What the script may do besides computing and reading the workspace: `workspace_write`, `http_get` |

## What a script has

| Name | What it is |
|------|------------|
| `input_data` | The connected outputs of upstream nodes, as a copy |
| `workspace_dir` | `/workspace`, where the workflow's workspace folder is mounted. `""` when the run has no workspace; then no file can be opened |
| `output` | Set it to return a result |
| `math`, `json`, `datetime`, `timedelta`, `re`, `random`, `Counter`, `defaultdict` | Usable without an import, as scripts written for the earlier executor expect |
| `http_get(url)` | Only with the `http_get` capability: the text of a public http(s) page. A request waits 15 s at most, and an answer that is not 2xx raises |

The working directory is `/workspace`, so `open('reports/data.json')` reads the
same file the file tools call `reports/data.json`. A script can also import a
`.py` file from the workspace; it runs as sandbox code.

## Outputs (handles)

| Handle | Shape | Description |
|--------|-------|-------------|
| `output-main` | object | Standard envelope payload (`usable_as_tool=True` exposes the same payload as the `python_code` tool result) |

### Output payload

```ts
{
  output: any;              // the `output` variable, or the script's last expression when it sets none
  console_output: string;   // what the script printed
}
```

`output` is plain data. Dates, sets, decimals and tuples come back in their
JSON forms (ISO text, lists, text). An object of a class, bytes that are not
text and a value that contains itself are refused.

On failure the operation raises `NodeUserError`. The message is
`<ExceptionType> at line N: <message>`, followed by `stdout before error:`
and what the script had printed. The line is left out when Monty reports
none, as for a time or memory limit. A missing module adds the list of
modules that do import. A worker that crashed reports its own message, and
one stopped for running over reports a `TimeoutError`. Any other Monty
error is the sandbox failing, not the script, and is not turned into a
`NodeUserError`.

## Logic Flow

```mermaid
flowchart TD
  A[execute_op] --> B{code strip empty?}
  B -- yes --> E[raise NodeUserError:<br/>No code provided]
  B -- no --> C{capabilities known,<br/>workspace_write has a workspace?}
  C -- no --> E2[raise NodeUserError]
  C -- yes --> D[import pydantic_monty<br/>NodeUserError when no wheel]
  D --> F[asyncio.to_thread _run]
  F --> G[MountDir workspace at /workspace<br/>read-only, or read-write with workspace_write]
  G --> H[Monty pool, checkout with<br/>time and memory limits, host UTC offset]
  H --> I[feed PRELUDE]
  I --> J[feed the script:<br/>inputs, http_get if granted, print collector, mount]
  J -- MontyError --> K[raise NodeUserError<br/>type, line, message, stdout]
  J -- ok --> L[feed 'output' to read the variable]
  L --> M[to_jsonable_python<br/>NodeUserError for an object of a class]
  M --> N[Return output, console_output]
```

## Decision Logic

- **One worker per call.** Each call opens its own Monty pool and session and
  closes them. Nothing is shared between calls and nothing persists.
- **Prelude.** The names the earlier executor injected are imported in a feed
  of their own, before the script, so an error's line number is the script's.
- **Result.** The script's last expression is its value; a second feed reads
  `output`. `output` wins when the script set it.
- **Workspace.** Mounted whenever the run has a workspace folder: read-only by
  default, read-write with `workspace_write`. The mount is closed with the
  call, because an open mount keeps the folder from being renamed on Windows.
- **Clock.** The session's time zone is the host's UTC offset at the moment
  of the call, so a naive `datetime.now()` is the machine's local time.
  Monty's default is UTC. It is a fixed offset, so a naive date on the other
  side of a daylight-saving change is an hour off.
- **Time.** Monty counts computing and sleeping apart and does not count
  the time a script waits for the host. `timeout` is the limit of each of
  the first two, and `http_get` gets what is left of it from the start of
  the call, so a script that sleeps can take about twice `timeout`.
- **`http_get`.** A host function. It fetches with httpx, follows redirects,
  and checks every hop against `services.net.is_public_url`.
- **Errors.** Read from the exception object (`exception()`, `traceback()`,
  `display('msg')`), not from message text.

## Side Effects

- **Database writes**: none.
- **Broadcasts**: none (the executor broadcasts status around the node).
- **External API calls**: only `http_get`, when granted, to public addresses.
- **File I/O**: reads inside the workspace folder; writes there only with
  `workspace_write`.
- **Subprocess**: one Monty worker per call, started with a cleared
  environment and ended with the call.
- **Event loop**: not blocked. The call waits in a thread while the worker
  runs.

## Approval class

In [`services/approvals/classes.py`](../../../server/services/approvals/classes.py):
a call with no capability is `read`, `workspace_write` is `write`, `http_get`
is `send`. Under Ask first only a call that takes a capability can be held.

## External Dependencies

- **Credentials**: none.
- **Services**: none.
- **Python packages**: `pydantic-monty`, imported inside the operation. The
  server starts without it, and the node then reports that the sandbox is
  unavailable.
- **Environment variables**: none.

## Edge cases & known limits

- **A subset of Python.** No pip packages. Some standard modules and some
  statements are not supported by the installed Monty; which ones changes
  with its version, and the error names the one that was used.
- **Not an operating-system sandbox.** Monty isolates at the language level.
  The worker has no environment variables, but it runs with the app's file
  permissions.
- **`workspace_write` writes real files.** Other tools can run what a script
  wrote there, under their own approval rules.
- **A stopped run.** Cancelling the node does not stop a script already
  running; it ends when it reaches its limits.
- **Printed output** over 10 MiB fails the script (Monty's collector).
- **`http_get` reads the whole answer** into the backend process, with no
  size limit.
- **`input_data` is a copy.** A script cannot change what other nodes read.

## Related

- **Skills using this as a tool**: [`python-skill/SKILL.md`](../../../server/skills/coding_agent/python-skill/SKILL.md)
- **Sibling nodes**: [`javascriptExecutor`](./javascriptExecutor.md), [`typescriptExecutor`](./typescriptExecutor.md), [`shell`](./shell.md), [`processManager`](./processManager.md)
- **Architecture docs**: [DESIGN.md](../../DESIGN.md), [Plugin System](../../plugin_system.md)
