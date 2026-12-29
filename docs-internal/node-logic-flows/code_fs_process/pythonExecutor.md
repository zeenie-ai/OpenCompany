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
its own. Imports from part of the standard library work, the script's time
and memory are capped, and it reaches nothing on the computer except what
the call grants.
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
A workflow that was running across that upgrade with a `montyExecutor` node
needs Reset and then Start ([errors.md](../../errors.md), entry 55).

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
| `input_data` | The connected outputs of upstream nodes, as a copy, keyed by the upstream node's type (`input_data['httpRequest']`). Two upstream nodes of one type share a key and the later one wins; an upstream node with no output has no key. Empty for an agent's tool call unless something is wired into the node's input |
| `workspace_dir` | `/workspace`, where the workflow's workspace folder is mounted. `""` when the run has no workspace; then no file can be opened |
| `output` | Set it to return a result |
| `math`, `json`, `datetime`, `timedelta`, `re`, `random`, `Counter`, `defaultdict` | Usable without an import, as scripts written for the earlier executor expect |
| `http_get(url)` | Only with the `http_get` capability: the text of a public http(s) page. It raises for an answer that is not 2xx, for one over 25 MB (`MEDIA_MAX_READ_BYTES`), for a server that sends nothing for 15 s, and when the script's time is used up |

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
text and data nested too deep are refused. So is a result of more than 2 MB,
and it is counted before it is converted: a script can build a small
structure that names one list many times over, and written out it is every
copy.

On failure the operation raises `NodeUserError`. The message is
`<ExceptionType> at line N: <message>`, followed by `stdout before error:`
and what the script had printed. The line is left out when Monty reports
none, as for a time or memory limit. A missing module adds the list of
modules that do import. An undefined name adds a note (`NAME_NOT_DEFINED`):
the sandbox has only some of Python's built-in functions, a module is loaded
with an `import` statement, and `http_get` needs its capability. The
exception Monty hands back does not carry the missing name, so a built-in
the sandbox lacks cannot be told from a name the script never defined, and
every plain `NameError` gets the note. A worker that crashed reports its own message, and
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
  G --> H[Monty pool, checkout with<br/>time, memory and host-call limits, host UTC offset]
  H --> I[feed PRELUDE]
  I --> J[feed the script:<br/>inputs, http_get if granted, print collector, mount]
  J -- an error the script caused --> K[raise NodeUserError<br/>type, line, message, stdout]
  J -- ok --> L[feed 'output' to read the variable]
  L --> M[count the result, then to_jsonable_python<br/>NodeUserError when it is too large<br/>or not plain data]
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
  the first two. `http_get` is held to the same deadline, counted from the
  start of the call. File operations are not timed; they are counted (next
  item). So a script that fetches, then computes, then sleeps for as long as
  each allows can take about three times `timeout`.
- **Sleeping.** Monty cuts a single sleep to ten seconds and returns as if
  it had slept in full. The node lifts that cap: a sleep lasts as long as
  asked, and one that would pass the limit fails at once with a
  `TimeoutError`.
- **Host calls.** Each file operation in the workspace, each sleep and each
  `http_get` is a round trip to the host, and a script may make
  `MAX_HOST_CALLS` of them (10,000; Monty's own default is 1,000). Past that
  it fails with `RuntimeError: suspension limit 10000 exceeded`. Reading is
  buffered: a whole file, its lines, `json.load` and `csv.reader` cost a few
  round trips. Writing is not: each `write` and `writerow` is one, while
  `writerows`, `json.dump`, `Path.write_text` and one `write` of joined text
  are one for the whole file. A write takes about half a millisecond on
  Windows, so the limit also bounds how long a loop of them runs.
- **`http_get`.** A host function. It fetches with httpx, follows redirects,
  and checks every hop against `services.net.is_public_url`. The answer is
  read in pieces: the deadline is checked before each request and after each
  piece, and the running total stops at `MEDIA_MAX_READ_BYTES`. httpx times
  each socket operation and not the request, so a server that goes silent
  is given up on within 15 s.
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
is `send`. That table is read only in a generation that waits for the owner
(`approval_wait_version` 1, RFC-0007), which Start does not write yet. Until
then Ask first holds no Python call, with or without a capability: the node
declares no `approval` spec, which is what today's Ask first acts on.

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
- **Some built-in functions are missing.** `import` statements work
  anywhere in a script, but the function `__import__` does not exist, nor
  `importlib`, `globals`, `vars`, `dir`, `input`, `compile`, `bytearray` and
  `memoryview`. A script that uses one gets a `NameError` with the note
  above. `eval` and `exec` do exist, inside the sandbox.
- **Saved copies of the Python skill.** A Master Skill node reads its own
  saved copy of a skill's text when it has one. A copy saved while the node
  could not import still tells a model not to; `normalize_legacy_python_nodes`
  empties it, unless its owner edited it, so the skill as it ships is read
  ([errors.md](../../errors.md), entry 56).
- **Text is UTF-8, and only `open()` takes an encoding.** Every text read
  and write in the sandbox is UTF-8. `open(path, encoding='utf-8')` is
  accepted; any other encoding, and the `errors` argument, fail with
  `TypeError: ... is not yet supported`. `Path.read_text()` and
  `Path.write_text(text)` take no encoding argument
  (`TypeError: read_text() takes no keyword arguments`), and
  `read_text(encoding='utf-8')` is what a model writes by habit, so the tool
  description and the skill say which calls work. A file that is not valid
  UTF-8 is read as bytes and decoded:
  `open(path, 'rb').read().decode('utf-8', errors='replace')`.
- **`Path.read_text()` keeps `\r\n`.** `open(path).read()` and a loop over
  the file convert a Windows line ending to `\n` as Python does;
  `Path.read_text()` in Monty does not. A script that reads a file saved on
  Windows and matches `\n` misses.
- **Not an operating-system sandbox.** Monty isolates at the language level.
  The worker has no environment variables, but it runs with the app's file
  permissions.
- **`workspace_write` writes real files.** Other tools can run what a script
  wrote there, under their own approval rules.
- **A stopped run.** Cancelling the node does not stop a script already
  running; it ends when it reaches its limits.
- **Printed output** over 10 MiB fails the script with a `MemoryError`
  (Monty's collector).
- **`http_get` reads the answer** into the backend process, up to 25 MB.
- **`input_data` is a copy.** A script cannot change what other nodes read.
- **As an agent's tool** the call also runs inside the tool activity's own
  ten-minute window, whatever `timeout` says, and it is on the list of calls
  that may run again after an attempt broke off
  ([`repeats.py`](../../../server/services/approvals/repeats.py)), whatever
  its capabilities: a script that appends to a file could then append
  twice.

## Related

- **Skills using this as a tool**: [`python-skill/SKILL.md`](../../../server/skills/coding_agent/python-skill/SKILL.md)
- **Sibling nodes**: [`javascriptExecutor`](./javascriptExecutor.md), [`typescriptExecutor`](./typescriptExecutor.md), [`shell`](./shell.md), [`processManager`](./processManager.md)
- **Architecture docs**: [DESIGN.md](../../DESIGN.md), [Plugin System](../../plugin_system.md)
