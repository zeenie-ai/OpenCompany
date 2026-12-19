# AI CLI Agent Framework

## Reusable job instances

Generations admitted with `agent_lifecycle_version=1` (also carried as the
compatibility alias `agent_protocol_version=1`) bind provider sessions, workspaces and MCP authority
to a job-scoped agent instance. The template supplies frozen configuration;
the instance owns conversation history, and each serialized execution has its
own `agent_run_id`. Existing generations retain their legacy contracts.

Capabilities are frozen at instance admission by
[`runtime_capabilities`](../server/services/agent_instances/capabilities.py):

| Runtime | Follow-up delivery | Continuation | Stop completion |
|---|---|---|---|
| Native / Pi | Complete model/tool boundary, after all tool results | Canonical instance transcript | Cooperative durable checkpoint |
| Claude Code | Next serialized turn | Exact provider session UUID | Exact process termination and drain |
| Codex CLI | Next serialized turn | Exact provider thread ID | Exact process termination and drain |
| RLM | Next serialized turn | Replay of instance conversation; REPL variables are ephemeral | Revoke provider/tool admission, then drain the execution thread |

Every instance has built-in MessageWire history without a Context connection.
The session owner runs opaque adapters through `agent.instance.execute`,
preserving trusted scope through the node executor. The adapter returns
`agent_transcript` and `agent_admission_state`; a separate checkpoint Activity
commits the transcript revision and consumed inbox receipts together. A failed
turn with no response does not consume its input. Checkpoint retries do not
rerun the provider. Full responses survive the service, plugin Output validator
and node result envelope before reviewed task storage; the legacy 4,000-character
presentation cut does not apply to instance results.

### Provider continuation and startup recovery

Claude pool keys include workflow, template, generation, instance, principal
and job. Its stable checkout is `<workspace>/<node>/<instance>/wt_session`.
Before first launch, the runtime persists the chosen UUID, resolved cwd,
provider, storage owner and an `opening` startup record. Warm turns reuse the
process; eviction or restart uses the persisted UUID with `--resume`. Template
`session_id`, `resume_session_id` and `continue_session` values cannot override
an instance's durable identity. Clearing a legacy Context conversation excludes
instance pool entries.

Codex uses the same stable instance checkout and managed `CODEX_HOME`. It
persists the startup record before launch and the exact thread ID on
`thread.started`. Later turns use `exec resume --json ... -- <thread-id> <prompt>`.
If the worker dies after recording startup but before recording the returned
thread ID, continuation fails instead of launching a fresh thread.

Both adapters reject a changed provider/storage owner, missing or changed cwd,
or absent required continuation identity with `continuation_unavailable`.
They validate the existing checkout before any worktree creation. A native
provider's missing-session error remains a failed turn; there is no fresh-session
fallback. Session files must remain on their owning worker/storage, and instance
checkouts survive normal process cleanup. A native resume sends the new input;
it does not prepend the canonical conversation again.

### Shared tools and bounded correction

[`ToolBinding`](../server/services/plugin/tool.py) carries the public JSON
schema, typed validator and trusted execution traits. `agent_bindings.node_tools`
expands every binding from a connected node for native/Pi, CLI/MCP and RLM.
Lifecycle bindings use the same manifest as the instance service. Required
fields such as `spawn_<teammate>(instructions)` and unknown-field rejection
remain identical across adapters. On a managed hire, Talk's connected Task
Manager exposes `submit_job` and `get_job_status`. The lead's connected
manager exposes assignment and review tools for its specialist team. A CLI
agent instance whose template has no connected manager still receives the
lifecycle tools allowed for its runtime role.

MCP `tools/list` exposes the authenticated batch's schema. Its `call_tool`
boundary validates lifecycle arguments before the SDK binds the tool's signature, so
missing required arguments consume the same correction budget as dispatcher
validation. Scope, operation and template come from the trusted binding, never
the model's arguments. Receipt IDs include the authenticated run, transport
session and request ID: a transport retry deduplicates, while the same provider
ID in another turn is distinct.

The first invalid orchestration request and two correction opportunities are
persisted before returning errors. At three classified argument/operation
failures, the shared admission gate halts further calls and terminates the exact
CLI invocation. Infrastructure failures, revision conflicts and unrelated tool
validation do not consume this budget; successful calls do not reset it. A new
opaque execution restores durable admission state before provider dispatch.
Automatic inbox wakeups cannot reopen a halted instance. See
[agent teams](agent_teams.md) for explicit recovery and reviewed completion.

These are OpenCompany-owned agent lifecycles. Vendor-native helpers inside a
CLI invocation are not automatically registered as OpenCompany teammates.

Multi-instance, multi-provider runtime for AI CLI agents (Claude Code, Codex, Gemini). One workflow node spawns N parallel CLI sessions over a list of tasks, each isolated in its own git worktree, each able to call back into OpenCompany over MCP.

For Codex setup, Auto model selection, log diagnosis and development restarts,
start with the [Codex guide](codex_agent.md) and [node contract](node-logic-flows/specialized_agents/codex_agent.md).

| Provider | Status | Login flow |
|---|---|---|
| Claude Code (`@anthropic-ai/claude-code`) | shipping | Shared-tree install + spawn (`nodes/agent/claude_code_agent/_oauth.py:run_claude_login`) |
| OpenAI Codex (`@openai/codex`) | managed login + `exec --json` subprocess | Pinned shared-tree CLI, isolated `CODEX_HOME`, native browser or device authentication |
| Google Gemini (`@google/gemini-cli`) | v2 stub | factory raises `NotImplementedError` |

Browser automation has its own runtime (the installed Chrome/Edge/Chromium by default, plus a uv-installed browser-use CLI); it is not installed into this bun package tree. See [browser.md](./browser.md) and [browser_workspace.md](./browser_workspace.md) for its lifecycle and live control surface.

## Architecture

```
ClaudeCodeAgentNode (claude_code_agent)        CodexAgentNode (codex_agent)
        │ Params.tasks: list[ClaudeTaskSpec]            list[CodexTaskSpec]
        ▼
AICliService.run_batch(provider, tasks, *, node_id, workflow_id, workspace_dir)
        │ provider = create_cli_provider(name)  ("claude" | "codex" | "gemini"→NotImpl)
        │ allocate per-batch bearer token; register BatchContext in MCP token registry
        │ asyncio.gather under Semaphore(max_parallel, default 5)
        │
        ├──► claude (registered session pool) → ClaudeSessionPool via _run_pooled_turn
        │       run_pooled():   git worktree add --force --detach <workspace>/<node>/wt_session (bound)
        │                       or wt_<run>_<i> per task (ephemeral, removed after the batch); no branch
        │       pool.acquire(): cold spawn over stdio pipes, or warm reuse
        │                       argv: --mcp-config <json> (MCP bearer) ... --ide (no lockfile written)
        │                       env:  the backend's os.environ + CLAUDE_CONFIG_DIR + OPENCOMPANY_PARENT_RUN_ID
        │       pool.send_turn(): stream-json line on stdin, wait for `result` on stdout
        │
        └──► codex (no session pool) → AICliSession (BaseProcessSupervisor + CodexProvider)
                 _do_start():    binary check, then _pre_spawn() (git worktree add; lockfile
                                 only if the provider declares `ide_lockfile`, Codex does not),
                                 then consumes Codex JSONL on stdout through process exit
                 cleanup(): kill_tree for a live child + reap/drain + worktree remove
        │
        │  ◄────  CLI calls back via MCP/HTTP at /mcp/ide/mcp
        │           Authorization: Bearer <batch-token>  (per-batch isolation)
        │           tools: getWorkspaceFiles, listSkills, getSkill, readSkillResource,
        │                  searchSkillResource, getCredential, broadcastLog
        ▼
BatchResult { tasks: [SessionResult, ...], n_succeeded, n_failed, total_cost_usd?, wall_clock_ms }
        │ token deregistered in finally (non-pool path; a pooled session keeps its
        │ spawn-time token until _terminate_locked)
        ▼
Temporal keeps the long run alive with activity heartbeats (the per-type activity's periodic
  heartbeat in BaseNode; the legacy execute_node_activity path heartbeats while waiting in
  NodeExecutionActivities._execute_via_websocket)
Legacy SessionResult.response is truncated to 4000 chars where the result is built.
  Instance runs retain full response and checkpoint metadata instead.
```

Reuses (do not duplicate):

- `services/_supervisor/{base,process,util}.py` — `BaseProcessSupervisor` (locked start/stop, `kill_tree`, `terminate_then_kill(5s)`, drain tasks, Windows `CTRL_BREAK_EVENT`)
- `services/llm/{protocol,registry,config}.py` — Protocol + lazy `register_provider(ProviderSpec)` registry + JSON config blueprint (the old `llm/factory.py` was removed)
- `services/handlers/tools.py` — `_execute_check_delegated_tasks` applies the same 4000-char cut to delegated-agent results
- `services/status_broadcaster.py` — `update_node_status`, `broadcast_terminal_log`
- `services/skill_loader.py` — `scan_skills` / `load_skill` consumed by MCP `listSkills` / `getSkill`
- `services/auth.py` — `AuthService.get_api_key` consumed by MCP `getCredential`
- `services/credential_registry.py` — deep-merge `extends` for `_cli_base` entry
- `nodes/agent/claude_code_agent/_oauth.py` — Claude `auth login` / `auth status` / `auth logout` wrappers, `bun add` (via `core/js_runtime.add_package`, `trust=True`) into the shared OpenCompany packages tree at `<DATA_DIR>/packages/` (binary resolves to `<DATA_DIR>/packages/node_modules/.bin/claude[.exe]` and runs on bun), `CLAUDE_CONFIG_DIR=<DATA_DIR>/claude/`. The `login` spawn passes `stdin=PIPE` (un-written) so the native CLI's stdin reader blocks instead of EOFing — keeps its localhost OAuth callback server alive until the browser flow completes
- `nodes/stripe/_handlers.py` — pattern reference for marker-token + catalogue broadcast

## Generation Stop and CLI session resume

CLI agent nodes remain whole-node Activities in Temporal, outside
`AGENT_WORKFLOW_TYPES`. New generation control (`execution_control_version=1`)
closes admission before later node/tool Activities and waits for an admitted CLI
Activity, including its subprocess and MCP work, to settle under its scheduled
policy. Result bookkeeping completes normally before the graph/parent agent
waits. Generation Resume releases the existing continuation; it does not create
a replacement CLI task or repeat a recorded completed Activity.

Reusable instances additionally have their session owner and exact run fence.
`stop_agent` cancels that invocation and waits for provider cleanup before the
owner completes the run. Its queues and continuation remain durable; this does
not claim a checkpoint inside the CLI's private model/tool loop.

Claude's native `--resume <session_id>`, warm session reuse, and pool crash
recovery are separate provider/session mechanisms described below. Generation
Stop does not pause between CLI-internal tools, and heartbeat strings cannot
serialize the subprocess or JSONL session. External effects before recorded
completion remain governed by retry/idempotency. Legacy generations retain
their earlier control behavior. See [Temporal workflow control](temporal-workflow-control.md),
[Temporal architecture](TEMPORAL_ARCHITECTURE.md#cooperative-generation-stop-and-resume),
and the [Claude Code node card](node-logic-flows/specialized_agents/claude_code_agent.md#temporal-stopresume-boundary).

## Provider abstraction (mirrors `services/llm/`)

```python
# server/services/cli_agent/protocol.py
@runtime_checkable
class AICliProvider(Protocol):
    name: str
    package_name: str
    binary_name: str
    ide_lock_env_var: Optional[str]   # CLAUDE_IDE_LOCK | GEMINI_IDE_LOCK | None
    ide_lockfile_dir: Optional[Path]  # <DATA_DIR>/claude/ide | <tmpdir>/gemini/ide

    def binary_path(self) -> Path: ...
    def interactive_argv(self, task, *, defaults) -> list[str]: ...
    def login_argv(self) -> list[str]: ...                      # CLI's own login command
    def auth_status_argv(self) -> Optional[list[str]]: ...      # cheap probe
    def detect_auth_error(self, stderr, exit_code) -> bool: ...
    def parse_event(self, line: str) -> Optional[dict]: ...
    def is_final_event(self, event: dict) -> bool: ...
    def event_to_session_result(self, events, stderr, exit_code) -> dict: ...
        # Returns: {...shared, "provider_data": {<vendor-specific>}}
        # provider_data carries Anthropic reasoning_details, Codex thread_id/error metadata,
        # Gemini extra_content — pattern from Hermes agent/transports/types.py.
    def canonical_usage(self, events) -> CanonicalUsage: ...
        # Normalises vendor token-counting; feeds services/pricing.py.
    def supports(self, feature: str) -> bool: ...
        # max_budget | max_turns | session_id | resume | mcp_runtime
        # | json_cost | ide_lockfile | sandbox
```

### Claude argv (`AnthropicClaudeProvider.interactive_argv`)

Spawned per task — the binary path comes from
`nodes.agent.claude_code_agent._oauth.claude_binary_path()` (the same
project-local install the credentials Login button uses) and `CLAUDE_CONFIG_DIR` is
injected on the spawn env so the agent shares one credential store with
the auth surface.

The pooled path (`ClaudeSessionPool`) spawns claude as a plain
subprocess with stdio pipes — no PTY — and drives it over the
VSCode-extension protocol: prompts written as stream-json to
`proc.stdin`, events read as stream-json off `proc.stdout`. `-p` /
`--print` is never emitted. The expectation that this keeps usage in
the interactive billing bucket (entrypoint `claude-vscode`, not
`sdk-cli`) is unverified.

```
~/.opencompany/packages/node_modules/.bin/claude[.exe]   # bun's bin shim; runs on bun
  --output-format stream-json     # events on stdout
  --input-format stream-json      # user turns to stdin as JSON
  --verbose                       # required with stream-json for full event detail
  --ide                           # matches the VSCode extension; no lockfile is written, MCP rides --mcp-config
  --model <model>
  [--resume <UUID> | --continue | --session-id <UUID>]   # mutually exclusive, in that precedence
  --allowedTools <csv>
  --permission-mode <mode>
  [--append-system-prompt <text>]
  [--effort <low|medium|high|xhigh|max>]
  [--add-dir <path>]*  [--disallowedTools <csv>]  [--agent <name>]
  [--mcp-config <json>]  [--strict-mcp-config]
```

**Dropped from the pool path** (vs. the previous headless/`-p` shape):
`-p`, `--print`, `--include-partial-messages`, `--include-hook-events`,
`--max-turns`, `--max-budget-usd`, `--fallback-model`. The positional
`-- "<prompt>"` is also never emitted — prompts arrive as JSON on
stdin (`{"type":"user","message":{"role":"user","content":"..."}}\n`).
`ClaudeTaskSpec` keeps the corresponding Pydantic fields for
back-compat; they're silently dropped in `interactive_argv`.

All flags documented at
[code.claude.com/docs/en/cli-reference](https://code.claude.com/docs/en/cli-reference).
Skill materialisation and the bearer-token MCP server are wired in
`nodes/agent/claude_code_agent/_pool.py:_spawn`. **Every Claude run
routes through the pool** (`AICliService.run_batch`): memory- or
Context-bound legacy runs get one warm session keyed by the conversation;
instance runs use the full scoped `AgentPoolKey` described above;
unbound runs get one ephemeral session per task keyed by
`<node_id>:<turn_execution_id>:<index>` and terminated once the batch
settles. `AICliSession` (PTY + on-disk JSONL watcher) is no longer used
for Claude — a PTY stdin makes the CLI reject stream-json input, and
that path never wrote the prompt (GitHub issues #133 / #134).

Session identity follows the CLI reference: a cold spawn mints
`--session-id <uuid4>` so the UUID is known before the first event;
memory-bound runs pass `--resume <last_session_id>` (persisted on the
memory node by `_persist_memory`). The node's continuity logic never
uses `--continue`, because the CLI skips non-interactively created
sessions when resolving it; it is still emitted if a task in the node's
`tasks` list sets `continue_session: true`. A child
that exits without a `result` event wakes `send_turn` on stdout EOF and
reports the exit code instead of burning the turn timeout.

Factory — a registry lookup, not a hardcoded branch per provider. Each plugin
calls `register_provider(name, factory)` on import (claude from
`nodes/agent/claude_code_agent/__init__.py`, codex from
`services/cli_agent/__init__.py`); re-registering a different factory under an
existing name raises:

```python
# server/services/cli_agent/factory.py (create_cli_provider)
def create_cli_provider(name: str) -> AICliProvider:
    factory = _PROVIDER_REGISTRY.get(name)
    if factory is not None:
        return factory()
    if name == "gemini":   # known-but-deferred, so the dropdown can grey it out
        raise NotImplementedError("gemini provider deferred to v2. Use 'claude' or 'codex' in v1.")
    raise ValueError(f"Unknown CLI provider: {name!r}. Registered: {sorted(_PROVIDER_REGISTRY)}. ...")

is_supported(name)            # name in _PROVIDER_REGISTRY
registered_provider_names()   # frozenset snapshot
```

## Task specs (discriminated union)

```python
# server/services/cli_agent/types.py
class BaseAICliTaskSpec(BaseModel):
    task_id: Optional[str] = None
    prompt: str
    branch: Optional[str] = None
    model: Optional[str] = None
    timeout_seconds: int = Field(600, ge=10, le=3600)
    system_prompt: Optional[str] = None
    # Strict input validation: typo'd task fields raise ValidationError
    # at the spec boundary instead of being silently dropped.
    model_config = ConfigDict(extra="forbid")

class ClaudeTaskSpec(BaseAICliTaskSpec):
    provider: Literal["claude"] = "claude"
    session_id: Optional[str] = None
    resume_session_id: Optional[str] = None
    continue_session: bool = False       # emits --continue; see Session identity
    max_turns: Optional[int] = None
    max_budget_usd: Optional[float] = None
    allowed_tools: Optional[str] = None  # default: "" — see "Strict allowlist"
    permission_mode: Literal["default", "acceptEdits", "plan", "auto",
                             "dontAsk", "bypassPermissions"] = "dontAsk"
    # Optional documented CLI flags
    effort: Optional[Literal["low", "medium", "high", "xhigh", "max"]] = None
    fallback_model: Optional[str] = None
    add_dir: List[str] = Field(default_factory=list)
    disallowed_tools: Optional[str] = None
    agent: Optional[str] = None

class CodexTaskSpec(BaseAICliTaskSpec):
    provider: Literal["codex"] = "codex"
    sandbox: Literal["read-only", "workspace-write", "danger-full-access"] = "workspace-write"
    ask_for_approval: Literal["untrusted", "on-request", "never"] = "never"

class GeminiTaskSpec(BaseAICliTaskSpec):
    provider: Literal["gemini"] = "gemini"
    session_id: Optional[str] = None
    resume: Optional[str] = None
    yolo: bool = False
    sandbox: bool = False

AICliTaskSpec = Annotated[
    Union[ClaudeTaskSpec, CodexTaskSpec, GeminiTaskSpec],
    Field(discriminator="provider"),
]
```

Each plugin's `Params.tasks` is hard-typed to one variant — the LLM tool-schema plugin fast-path in `_get_tool_schema` (`services/ai.py`) produces a clean per-provider schema (no `$defs`/`$ref`).

## Auth model — Stripe-style CLI-managed OAuth

CLI auth is delegated to the CLI's own login flow + a synthetic marker token in OpenCompany's catalogue. Mirrors `nodes/stripe/_handlers.py` (commit `a32f671`).

**Per-provider WS handler names** (Twitter / Google / Stripe convention — frontend dispatches `{}` payload, handler name encodes provider):

| Catalogue id | Browser login | Device login | Code from the sign-in page | Status | Logout |
|---|---|---|---|---|---|
| `claude_code` | `claude_code_login` | — | `claude_code_submit_code` | `claude_code_status` | `claude_code_logout` |
| `codex_cli` | `codex_cli_login` | `codex_cli_device_login` | — | `codex_cli_status` | `codex_cli_logout` |

**Claude flow** (handlers in `server/nodes/agent/claude_code_agent/_handlers.py`, CLI wrappers in `_oauth.py`) uses the documented CLI subcommands from [code.claude.com/docs/en/cli-reference](https://code.claude.com/docs/en/cli-reference):

| Subcommand | Purpose |
|---|---|
| `claude auth login` | Prints the URL of its sign-in page and opens a browser where it can; after the owner signs in, that page shows a code, which the CLI reads from standard input; writes credentials |
| `claude auth status` | Prints JSON; exits 0 when logged in, 1 otherwise |
| `claude auth logout` | Clears credentials |

The CLI does the whole sign-in and OpenCompany only relays it, so it also works from a browser on another computer, such as for a headless server ([#129](https://github.com/zeenie-ai/OpenCompany/issues/129)). This is the flow Anthropic's troubleshooting guide gives for WSL2, SSH and containers ("OAuth login fails in WSL2, SSH, or containers").

Steps:

1. `claude_code_login` runs `claude auth status`. If it exits 0, it writes the marker, broadcasts and answers `connected` (idempotent re-click). A click while a sign-in runs answers with that sign-in: one `claude auth login` at a time.
2. Otherwise it starts `_finalize_claude_login()`, which calls `run_claude_login()`:
   - OpenCompany-managed install of `@anthropic-ai/claude-code` into the shared packages tree at `<DATA_DIR>/packages/` via `core.js_runtime.add_package("<package_name>@<package_version>", trust=True)` — `bun add --cwd <packages_dir> --no-progress --trust <spec>` (same tree as `edgymeow` / `cf` / `vercel`; skipped if already installed; `--trust` because the package's postinstall stages its native launcher, which bun otherwise blocks), run off the event loop. The exact version is pinned in `server/config/ai_cli_providers.json` (`package_version`, the vercel / cloudflare idiom) because the stream-json contract and flag surface are verified against that version only. Binary resolves to `<DATA_DIR>/packages/node_modules/.bin/claude[.exe]` and runs on bun — no Node or npm involved (claude-code 2.1.258 verified on bun with no Node on PATH).
   - `claude auth login` with `CLAUDE_CONFIG_DIR=<DATA_DIR>/claude/` and piped standard streams. The runner reads the output line by line and passes on only an https URL on `claude.ai`, `claude.com` or `anthropic.com` whose path ends in `/oauth/authorize`. Nothing the CLI prints is logged, because the URL carries the sign-in's state. Standard input stays open until the CLI exits: the native binary gives up when its input closes, which would also stop its localhost callback server.
   - Login answers within `LOGIN_RESPONSE_WAIT_SECONDS` (5 s) with `{pending, url, message}`; after that the status poll carries the URL. The card opens the URL and shows a "Code from the sign-in page" box (`ws.submit_code`). Where the CLI could open a browser itself, as in the desktop app, its own window finishes without a code.
3. `claude_code_submit_code` writes the pasted code to the waiting CLI, without any whitespace a copy across wrapped lines adds.
4. The card polls `claude_code_status` while the sign-in waits. When the CLI exits, `claude auth status` decides. Signed in: the synthetic `"cli-managed"` marker is written via `auth_service.store_oauth_tokens("claude_code", ...)` with the account's email and organisation, and `credential.oauth.connected` is broadcast, so the catalogue's `stored` flag flips and `OAuthConnect.tsx` shows Connected. Otherwise the status carries the error, such as a timeout after 600 s or a code the CLI refused, and Refresh clears it.

**Logout**: cancels a sign-in that is still waiting, which stops its CLI (a shutdown hook does the same when the backend stops). Otherwise it runs `claude auth logout`, drops the marker via `auth_service.remove_oauth_tokens()`, and broadcasts.

**Codex login**: `_codex_auth.py` installs the pinned `@openai/codex` package into the shared packages tree. Login, `codex login status`, logout, and task execution all use that binary with `CODEX_HOME=<DATA_DIR>/codex`. This keeps the app's login separate from a personal terminal session without changing `HOME`. The CLI owns credential storage; OpenCompany never parses `auth.json`. A successful status exit stores the catalogue marker. An in-flight login is single-flight, and logout cancels it before clearing native credentials and the marker. The frontend polls `codex_cli_status` while authentication is pending and shows failures instead of remaining indefinitely in Connecting.

[Issue #128](https://github.com/zeenie-ai/OpenCompany/issues/128) is covered by
the managed-session acceptance contract: a native status exit of zero stores
the `codex_cli` marker, emits `credential.oauth.connected`, and makes the
catalogue report Connected without starting another login. Native success text
on stderr is still success. The app explicitly supplies its managed
`CODEX_HOME`, rather than adopting a personal terminal authentication store.

Native browser login returns the CLI's authorization URL to the credentials panel. Device authentication uses `codex login --device-auth` for a remote backend or container whose localhost callback cannot be reached from the user's browser. The account or workspace must allow device authentication. See the official [authentication guide](https://learn.chatgpt.com/docs/auth#login-on-headless-devices), [login command](https://learn.chatgpt.com/docs/developer-commands#codex-login), and [CODEX_HOME configuration](https://learn.chatgpt.com/docs/config-file/environment-variables#core-locations).

**Codex execution**: `codex exec --json -c 'approval_policy="never"' --sandbox <mode> -- <prompt>` runs with pipes and no PTY; the task's approval policy overrides the example's `never`. `thread.started`, `item.completed`, and `turn.completed` provide the thread id, answer, tools, and token usage; `turn.failed`, nonzero exit, and premature stream end fail the task. Completion waits for process exit and both output streams. Timeout and cancellation terminate the process tree before worktree cleanup. The batch's required MCP server is passed using `-c mcp_servers.opencompany.url=...`; its credential uses `bearer_token_env_var` and stays out of argv and persistent configuration. See [JSONL events](https://learn.chatgpt.com/docs/non-interactive-mode#make-output-machine-readable) and [HTTP MCP configuration](https://learn.chatgpt.com/docs/extend/mcp#streamable-http-servers).

**Codex model selection**: the node and provider default to Auto. With no task or node override, OpenCompany omits `--model` so Codex uses its configured or account-recommended model. Explicit choices are preserved; an unsupported model fails with a readable message and the provider error code/status, without retrying another model. Clear an obsolete saved Model value to return that node to Auto. ChatGPT and API-key model availability can differ, so the OpenAI API model catalogue is not used to pick a Codex subscription model. See the official [local model defaults](https://learn.chatgpt.com/docs/models#configure-your-default-local-model) and [`codex exec` model override](https://learn.chatgpt.com/docs/developer-commands#codex-exec).

The login task owns cold installation/update and the initial status check, so
they do not hold the request open indefinitely. Status/Refresh and native logout
only use an existing pinned managed launcher: they never install packages or
wait for the installer lock. A missing or outdated CLI produces status guidance
to click Login for preparation. Browser/device instructions are returned within
five seconds when available, otherwise through pending-status polling.
Explicit Refresh rechecks native status after a terminal error; logout and the
registered shutdown hook cancel pending authentication.
When a failed Refresh preserves an earlier connected marker, the OAuth panel
exposes **Reconnect with Codex CLI** and **Use device code**. These use the normal
login preparation path; pending instructions, code, sign-in link and Cancel
sign-in remain visible while the catalogue still carries the old marker.

Status runs its native probe outside the login lock and checks an authentication
revision before applying the result. Each started probe advances the revision,
so only the latest-started probe can reconcile state. Login, logout and shutdown
also invalidate older probes. A confirmed signed-out status drops the persisted
marker and broadcasts
`credential.oauth.disconnected`, including after a backend restart with no
in-memory connected state. See the [Codex guide](codex_agent.md#existing-login-and-issue-128)
for issue #128 acceptance and the native command bounds.

**Saved list defaults**: both Codex and Claude normalize `tasks=null` and
`allowed_credentials=null` to `[]` before validation. Pydantic list factories
apply to omitted fields, while the parameter panel can save untouched fields as
null. The compatibility validator applies to direct execution and captured
Temporal `node_data`; other malformed non-list values remain errors. Changing
defaults does not rewrite previously admitted snapshots or explicit model pins.

**Frontend**: the generic `OAuthConnect.tsx` handles the fieldless-CLI case (`config.fields = []`, `kind: "oauth"`, `stored` flag drives Connected state). Providers can supply a status handler to poll a pending CLI login.

## VSCode-style IDE MCP server

Claude reaches OpenCompany's MCP server through the `--mcp-config` entry in its argv (URL plus bearer header). No custom IPC.

The VSCode-style lockfile (`lockfile.py`) is written only by `AICliSession._pre_spawn`, and only for a provider that declares `ide_lockfile`. Claude declares it but never runs through `AICliSession`, Codex does not declare it, and Gemini is a stub, so in practice no lockfile is written today. For reference, the path is `<DATA_DIR>/claude/ide/<pid>.lock` (Claude — `AnthropicClaudeProvider.ide_lockfile_dir = OPENCOMPANY_CLAUDE_DIR / "ide"`, so it sits under the isolated `CLAUDE_CONFIG_DIR`, not the user's `~/.claude/`) or `<tmpdir>/gemini/ide/gemini-ide-server-<pid>-<port>.json` (Gemini, v2). Format mirrors VSCode (`write_ide_lockfile` in `lockfile.py`):

```json
{
  "port": <PYTHON_BACKEND_PORT>,
  "url": "http://127.0.0.1:<PYTHON_BACKEND_PORT>/mcp/ide/mcp",
  "authToken": "<32-byte hex>",
  "workspaceFolders": ["<repo_root for memory-bound runs, else the per-task git worktree>"],
  "ideName": "claude",
  "transport": "http",
  "pid": 12345
}
```

Two fields are load-bearing. The `url` MUST end in `/mcp/ide/mcp`: the MCP SDK's `streamable_http_app()` registers the JSON-RPC route at `/mcp` of the sub-app and `main.py` mounts the sub-app at `/mcp/ide`, so the older `/mcp/ide` form silently 404'd before the request reached the bearer-token middleware. `ideName` is the provider name (`AICliSession._pre_spawn` passes `self._provider.name`), not `"opencompany"`. The same `/mcp/ide/mcp` URL is what the Claude pool puts in `--mcp-config` (`AICliService._run_pooled_turn`).

Bearer-token middleware (`mcp_server.py:_BearerAuthMiddleware`) validates each request against an in-memory per-batch `BatchContext` registry. **Non-pool path**: tokens registered at `AICliService.run_batch()` entry, unregistered in `finally` so 401s flip immediately when a batch settles. **Pool path** (`use_pool=True`, see [Claude Code Interactive Mode](./claude_code_interactive_mode.md#mcp-bearer-token-lifecycle) for the full lifecycle): claude bakes the bearer into argv (`--mcp-config`) at spawn time and can't rotate without respawning, so the pool stashes the spawn-time token on `PooledClaudeSession.batch_token` and rebinds the `BatchContext` in place on warm reuse via `rebind_batch(token, connected_tools=..., ...)` — closes the "disconnected tool still works" leak by (a) diffing `connected_tools` and decrementing the MCP server's tool refcounts for tools dropped between batches, and (b) updating the per-handler scope check's data so `workflow_tools._build_handler` returns 403 for stale tools. `_terminate_locked` calls `unregister_batch(session.batch_token)` so refcounts drain on pool eviction / `clear` / `shutdown_all`.

Tools exposed (mirror OpenCompany capabilities; deferred ones marked):

| Tool | Maps to | Returns |
|---|---|---|
| `mcp__opencompany__getWorkspaceFiles` | `Path.rglob` over `workspace_dir` | `{files: [{path, size, mtime, content?}]}` |
| `mcp__opencompany__listSkills` | Reads the loader's cached metadata for `BatchContext.connected_skill_names` | `{skills: [{name, description, allowed_tools, category}]}` (~100 tokens each) |
| `mcp__opencompany__getSkill` | `skill_runtime.execute_skill_tool(action="load")` for a skill in `BatchContext.connected_skill_names` | Skill `load` result: instructions + resource manifest |
| `mcp__opencompany__readSkillResource` | `execute_skill_tool(action="read_resource", path, cursor, limit=4000)` | Bounded page of a declared resource from a loaded skill |
| `mcp__opencompany__searchSkillResource` | `execute_skill_tool(action="search_resource", path, query, cursor, limit=20)` | Line-numbered matches in a declared text resource |
| `mcp__opencompany__getCredential` | `auth_service.get_api_key(name)`, gated by `BatchContext.allowed_credentials` | `{name, value}` or 403 |
| `mcp__opencompany__broadcastLog` | `broadcaster.broadcast_terminal_log()` | `{success}` |

Lifespan: `main.py` enters `mcp_app.router.lifespan_context()` so `StreamableHTTPSessionManager`'s task group is alive (Starlette doesn't auto-propagate `app.mount()` lifespans). Stale-PID lockfile sweep on startup (mirrors VSCode's behaviour).

**Protocol revisions.** The server is the SDK's `MCPServer` (version 2 of the `mcp` package), subclassed as `ScopedMCPServer`. It serves the session-based revisions of the protocol only. A tool call is identified by its session id with its request id (the receipt id above), and the 2026-07-28 revision has no session, so a call there could not be told from a retry of another. `server/discover` therefore lists only the session-based versions, which a client that speaks both reads as "open a session with `initialize`" (the SDK's own client, and per its source the TypeScript and Go clients). A tool call that still arrives in 2026-07-28 is refused with `UNSUPPORTED_PROTOCOL_VERSION` and the versions served. Only the call is refused: a client that skipped `server/discover` can list its tools there. This has not been run against the real Claude Code or Codex CLIs.

**A failed call says why.** The SDK tells a caller only a tool's name unless the tool raised its own `ToolError`, so `call_tool` turns any failure into a `ToolError` that carries the reason (the agent corrects itself from it), and logs a failure nobody anticipated with its traceback. A halted run (`AdmissionHalted`) and a `NodeUserError` are said without a traceback.

**Sessions end after 30 idle minutes.** The SDK closes a session that had no request in flight for 1800 s (`DEFAULT_SESSION_IDLE_TIMEOUT`, the same in 1.30), and keeps at most 10,000 at once. The Claude pool keeps a process warm for the same 30 minutes, counted from the end of its turn, which is later than its last MCP request. A process reused late can therefore find its session gone (HTTP 404) and has to open a new one; whether the Claude CLI does so has not been checked.

The MCP server outside products connect to (`/mcp`, [MCP Server](./mcp_server.md)) is a separate server with its own keys. Nothing here serves it.

## Files (current state)

### Generic framework — `server/services/cli_agent/`

Shared by every CLI provider plugin. Imports nothing from `nodes/`.

| File | Purpose |
|---|---|
| `__init__.py` | Imports `_handlers.py` (codex WS handlers) + registers codex provider; framework-level self-registration only. Claude self-registers from its own plugin folder. |
| `protocol.py` | `AICliProvider` Protocol + `CanonicalUsage` / `SessionResult` / `BatchResult` dataclasses. |
| `types.py` | Pydantic discriminated-union task specs + `BatchResultModel` for serialisation. |
| `config.py` | Loads `server/config/ai_cli_providers.json` (binary, package, defaults, supports flags per provider). |
| `factory.py` | Three registries (`register_provider`, `register_session_pool`, `register_skill_materialiser`) + lookups + `create_cli_provider(name)`. |
| `lockfile.py` | VSCode-style IDE lockfile read/write/sweep. |
| `mcp_server.py` | The SDK's `MCPServer` (subclassed as `ScopedMCPServer`) as a sub-app mounted at `/mcp/ide` (JSON-RPC endpoint `/mcp/ide/mcp`) with bearer-token middleware + the infrastructure tools (`getWorkspaceFiles`, `listSkills`, `getSkill`, `readSkillResource`, `searchSkillResource`, `getCredential`, `broadcastLog`) + `rebind_batch` for warm-reuse context updates. |
| `context_bridge.py` | `SpecializedAgentContextBridge` — RFC-0002 Context continuity for specialized providers (`resolve` / `augment_prompt` / `record_turn`); shared with RLM. |
| `workflow_tools.py` | Per-batch MCP tool exposure (`mcp__opencompany__<node_type>`) + handler scope check + `tools/list_changed` notify. |
| `session.py` | `AICliSession(BaseProcessSupervisor)` — Codex stdout JSONL subprocess lifecycle; retains the legacy Claude PTY path. Claude uses its registered pool. |
| `service.py` | `AICliService.run_batch()` — dispatcher; every claude task goes to the pool via `factory.get_session_pool(provider_name)` (warm keyed session when bound, ephemeral per-task session otherwise). |
| `_cli_auth.py` | CLI-agnostic `mark_logged_in` / `mark_logged_out` / `broadcast_credential_event` + `"cli-managed"` marker token. Shared by claude + codex handlers. |
| `_codex_auth.py` | Managed pinned Codex install, isolated environment, native login/status/logout and login subprocess cleanup. |
| `_handlers.py` | Codex browser/device login, status, logout and shutdown cleanup (`codex_cli_login`, `codex_cli_device_login`, `codex_cli_status`, `codex_cli_logout`). Claude's moved to the plugin folder. |
| `providers/openai_codex.py` | Codex provider — sandbox-first, no session continuity. Will move when codex_agent adopts the per-folder layout. |
| `providers/google_gemini.py` | v2 stub. |
| `jsonl_watcher.py` | Used only by `AICliSession`; no claude caller. |

### Claude plugin — `server/nodes/agent/claude_code_agent/`

Self-contained per the canonical plugin-folder pattern (telegram is
the reference implementation). Four self-registration calls in
`__init__.py` wire it into the framework — zero changes to
`services/cli_agent/` when claude internals change.

| File | Purpose |
|---|---|
| `__init__.py` | `ClaudeCodeAgentNode(ActionNode)` + 4 self-registration calls: `register_provider`, `register_session_pool`, `register_skill_materialiser`, `register_ws_handlers`. |
| `_provider.py` | `AnthropicClaudeProvider` — full claude argv builder + stream-json event parsers + ide_lockfile_dir derivation. |
| `_pool.py` | `ClaudeSessionPool` — subprocess + stream-json warm-reuse pool, MCP rebind on acquire, skill diff on warm reuse. |
| `_skills.py` | `materialise_skills(workspace_dir, names, previous_skill_names)` — per-workflow SKILL.md materialisation + diff-based add/remove. |
| `_oauth.py` | `OPENCOMPANY_CLAUDE_DIR`, `claude_binary_path`, `claude_auth_*` — project-local install + the documented CLI subcommands. |
| `_handlers.py` | `claude_code_login` / `claude_code_submit_code` / `claude_code_status` / `claude_code_logout` WS handlers and the sign-in's shutdown hook (registered from `__init__.py` via `register_ws_handlers` and `register_shutdown_hook`). |

### Other touchpoints

| File | Purpose |
|---|---|
| `server/config/ai_cli_providers.json` | Per-provider config (binary names, npm packages, login/auth_status argvs, supports flags). |
| `server/nodes/agent/codex_agent/__init__.py` | Codex node plugin — `Params.tasks: list[CodexTaskSpec]`. (Provider class still lives in `services/cli_agent/providers/openai_codex.py` until this folder adopts the per-folder layout.) |
| `server/nodes/visuals.json` | `claude_code_agent` + `codex_agent` icon/color entries. |
| `server/config/credential_providers.json` | `_cli_base` abstract + `claude_code` + `codex_cli` entries. |
| `server/services/workflow.py` | `cancel_deployment` calls `get_ai_cli_service().cancel_workflow(workflow_id)`. |
| `server/main.py` | Mounts `/mcp/ide` sub-app, composes its lifespan (and, after it, that of the separate `/mcp` server for outside products), runs stale-lockfile sweep on startup. Side-effect imports `services.cli_agent` so its WS handlers self-register. Claude's plugin folder is discovered separately by the node registry. |
| `server/routers/websocket.py` | No CLI handlers inline — discovered via `services.ws_handler_registry.get_ws_handlers()`. |

## Output contract

`run_batch()` returns a `BatchResult` dataclass with flat aggregate fields.
The shared `BatchResultModel` serialization shown below groups totals under
`summary`; individual node outputs follow their own declared contract. The
[Codex node output](node-logic-flows/specialized_agents/codex_agent.md#output-payload)
publishes its totals at the top level.

```jsonc
{
  "tasks": [{
    "task_id": "t_<8hex>",
    "session_id": "<UUID|null>",
    "provider": "claude|codex|gemini",
    "prompt": "...",
    "branch": "opencompany/t_<8hex>",
    "worktree_path": "<abs path; retained for a reusable instance>",
    "response": "<full instance response; legacy responses capped at 4000 chars>",
    "cost_usd": 0.42,
    "duration_ms": 18234,
    "num_turns": 7,
    "tool_calls": 12,
    "canonical_usage": {
      "input_tokens": 5000, "output_tokens": 1000,
      "cache_read": 500, "cache_write": 0,
      "reasoning_tokens": 0, "request_count": 7
    },
    "provider_data": {
      "reasoning_details": "...",   // Claude only
      "thread_id": "...",           // Codex only
      "error_code": "model_not_found", // Codex provider failure, when supplied
      "status_code": 400,            // Codex provider failure, when supplied
      "extra_content": [...]        // Gemini only (v2)
    },
    "success": true, "error": null
  }],
  "summary": {
    "n_tasks": 3, "n_succeeded": 2, "n_failed": 1,
    "total_cost_usd": 1.23,
    "wall_clock_ms": 19002
  },
  "provider": "claude|codex|gemini",
  "timestamp": "2026-05-04T12:00:00Z"
}
```

`cost_usd` is the provider's reported value when available (Claude). For Codex (no native USD), `service.py:_derive_cost` falls back to `services.pricing.PricingService.calculate_cost()` from `canonical_usage` — single source of truth for LLM cost across OpenCompany. `summary.total_cost_usd` is `null` if any task didn't surface cost.

Codex usage comes from `turn.completed`, with cached input separated from
uncached input. Cost derivation can still be unknown when no priced requested
model is available, including Auto. Reusable instances persist the native thread
ID for explicit resume. Legacy Context-bound node output clears `session_id`;
that path still uses the stored-conversation prompt bridge.

Instance node results also carry `agent_transcript` (messages, expected revision,
delivery IDs and checkpoint request ID) and `agent_admission_state`. These fields
survive Output validation and the `NodeExecutor` result envelope so the durable
session owner can checkpoint them separately from provider execution.

Failed turns remain failures. Nested JSON API errors are decoded into readable
task errors and safe `provider_data.error_code` / `status_code` metadata.
`model_not_found` suggests Auto or an available account model; it does not
trigger model substitution or a retry. A provider rejection before generation
can legitimately have an empty response and zero token usage.

## Memory bridge — `simpleMemory` → `claude_code_agent`

This section describes legacy graph invocations. Reusable instances use their
own provider continuation record and ignore a memory node's native session ID.

> See [memory_lifecycle.md](./ARCHIVE/memory_lifecycle.md) for the shared markdown surface (every agent uses the same `parse_memory_markdown` / `append_to_memory_markdown` / `trim_markdown_window` helpers to maintain `simpleMemory.memory_content`). This section documents what's UNIQUE to `claude_code_agent`: the markdown is the UI mirror, not the resume channel.

Connecting a `simpleMemory` node to a `claude_code_agent` makes the
spawned `claude` subprocess resume its prior session natively across runs.
**No system-prompt injection, no JSONL synthesis, no API fallback.**
Claude maintains its own session JSONL on disk under
`<CLAUDE_CONFIG_DIR>/projects/<project_key>/<session_id>.jsonl`; we
just feed it the right argv and keep the cwd stable so the project
key doesn't drift.

### Why native resume needs a stable cwd

Claude derives `project_key` from cwd via `re.sub(r"[^a-zA-Z0-9-]", "-", str(cwd))`
(`_PROJECT_KEY_RE` in `session.py`) — every `:`, `\`, `/`, `_` and `.`
becomes `-`. An earlier version kept `.` and watched a directory the
CLI never wrote to (GitHub issue #132); the fix was checked against the
on-disk `~/.opencompany/claude/projects/` listing. The pre-bridge per-task
worktree (`<workspace>/<node_id>/wt_t_<random_8hex>`) changed cwd on
every spawn → fresh project_key every run → `--resume <UUID>` looked
under a brand-new directory with zero prior JSONL ("No conversation
found with session ID").

The fix: when memory is wired, spawn in one stable worktree per agent
node (`<workspace>/<node>/wt_session`) instead of a fresh per-task one.
Same cwd every run → same project_key → claude finds its own JSONL.
Pooled sessions never run in the repo root itself: claude reads
CLAUDE.md from cwd upward, and the checkout that contains DATA_DIR
would otherwise ride into every session.

### Argv contract

| Run state | Argv emitted | Why |
|---|---|---|
| First cold spawn, no stored session | `--session-id <uuid4>` | `ClaudeSessionPool._spawn` mints the UUID so it is known before the first event; `_persist_memory` stores it on the memory node as `last_session_id`. |
| Cold spawn under a memory-wired node with a stored session | `--resume <last_session_id>` | Resume by UUID, never `--continue`: per [code.claude.com/docs/en/cli-reference](https://code.claude.com/docs/en/cli-reference) `--continue` skips sessions created non-interactively (`-p` / stream-json), which is every session the pool creates. |
| Subsequent turn, SAME warm subprocess | nothing argv-level — stream-json line on `proc.stdin` | The pool keeps the subprocess alive between turns. Claude maintains the conversation in-process; same `session_id` across turns (verified end-to-end). |
| Crash recovery (subprocess died between batches) | `--resume <captured_uuid>` | `ClaudeSessionPool.acquire` detects `process.returncode is not None`, captures the dead session's `current_session_uuid`, and respawns with `--resume`. Same cwd (the stable `<workspace>/<node>/wt_session` worktree) → same `project_key` → claude finds the same JSONL it was writing before the crash. Mutually exclusive with `--continue`. |
| Idle reap or LRU eviction | `--session-id <new uuid4>`, or `--resume <last_session_id>` when memory-bound | The pool entry and its UUID are dropped. Memory-bound runs resume through the memory node; Context-bound runs start a fresh Claude session and keep only the rendered transcript (see [claude_code_interactive_mode.md → Known gaps](./claude_code_interactive_mode.md#known-gaps)). |

Argv emission lives in
[`nodes/agent/claude_code_agent/_provider.py:interactive_argv`](../server/nodes/agent/claude_code_agent/_provider.py).
The `ClaudeTaskSpec` carries `continue_session: bool` and
`resume_session_id: Optional[str]`. `claude_code_agent.execute_op` sets
`resume_session_id` from the memory node's `last_session_id` and leaves
`continue_session` at its `False` default (`claude_code_agent/__init__.py`); the
pool's crash-recovery path injects `resume_session_id =
session.current_session_uuid` into the spec before respawning.
The pre-cutover UUID5 derivation is gone; the `--session-id` emitted today is
a fresh `uuid4` minted by `ClaudeSessionPool._spawn` on cold start (claude
rejects a UUID already in use).

### Plumbing

```
ClaudeCodeAgentNode.execute_op                      (claude_code_agent/__init__.py)
  ├─ collect_agent_connections() → context_data (first tuple element)
  │    ├─ Context node wired: a Context descriptor (kind == "context") → context_descriptor,
  │    │   handed to AICliService as connected_context and bridged through
  │    │   SpecializedAgentContextBridge; memory_data stays None
  │    └─ legacy input-memory graphs: the recorded Memory descriptor → memory_data
  │        {node_id, session_id, memory_content, window_size,
  │         long_term_enabled, last_session_id (read on every run)}
  ├─ resume_session_id = memory_data.get("last_session_id")
  ├─ ClaudeTaskSpec(..., resume_session_id=resume_session_id)
  │    (a task from params.tasks gets it too, unless it set continue_session
  │     or its own resume_session_id)
  └─ AICliService.run_batch(..., connected_memory=memory_data,
                            broadcaster=...)
       └─ For context/memory-wired single-task runs, route through ClaudeSessionPool
          (run_batch: use_pool = the provider registered a session pool;
           bound_key = context_bridge.pool_key, else connected_memory["node_id"],
           else None. Unbound batches still run pooled, one ephemeral session per task.)
            ├─ pool.acquire(session_key, spec, cwd=<workspace>/<node>/wt_session, env, ...)
            │    session_key = context_bridge.pool_key when a Context node is wired (the
            │    RFC-0002 conversation key, so a Reset's generation bump
            │    fences the warm subprocess), else the legacy
            │    connected_memory["node_id"]
            │    ├─ cold: spawn `claude --output-format stream-json
            │    │         --input-format stream-json --verbose --ide
            │    │         --session-id <uuid> | --resume <uuid> ...` as subprocess with stdio pipes;
            │    │         no PTY. stdout_reader_task parses each event line
            │    │         and dispatches to _handle_stream_event.
            │    └─ warm reuse: return the existing PooledClaudeSession;
            │                   the next prompt rides the same subprocess.
            │    └─ crash recovery: capture current_session_uuid from the
            │                       dead session, splice resume_session_id
            │                       onto the spec, spawn fresh with --resume.
            ├─ pool.send_turn(session, prompt):
            │    ├─ write {"type":"user","message":{...}} + "\n" to proc.stdin
            │    └─ await session.result_event (set by the stdout reader
            │                                   when claude emits `result`)
            ├─ pool.release(session)   ← marks idle for the reaper
            └─ _persist_memory(connected_memory, results, broadcaster):
                 ├─ append_memory_turns_atomic(db, memory_node_id, turns,
                 │      window_size=..., parameter_updates={"last_session_id": ...})
                 │  one write: appends the user/assistant turns to
                 │  params["memory_content"] and stores last_session_id, which the
                 │  next run reads for --resume
                 └─ broadcaster.broadcast_node_parameters_updated(
                        memory_node_id,
                        parameters=params,
                        source_hint="cli",
                    )
                    # Emits a CloudEvents v1.0 envelope (RFC §6.4):
                    #   { type: "node_parameters_updated",
                    #     data: { specversion, id, time,
                    #             source: "opencompany://services/parameters",
                    #             type: "com.opencompany.node.parameters.updated",
                    #             subject: <memory_node_id>,
                    #             workflow_id?,
                    #             data: { node_id, parameters, version, source } } }
                    # The FE handler in `client/src/contexts/WebSocketContext.tsx`
                    # casts ``data`` to ``WorkflowEvent<{node_id, parameters,
                    # version, source}>`` and routes the inner payload to
                    # ``setNodeParameters`` + ``queryClient.setQueryData``,
                    # so the simpleMemory parameter panel auto-refreshes
                    # live (no page reload needed). Snake-case wire keys
                    # preserved (``node_id``, not ``nodeId``).
```

### Parallel-batch guard

Memory continuity requires serial execution — N concurrent `--resume`
spawns against the same session would race claude's transcript
writes. When `memory_data` is wired AND `len(tasks) > 1`,
`claude_code_agent` raises `NodeUserError("Memory-bound batches must
run one task at a time. ...")` at handler entry.

### Markdown mirror

`memory_content` (the markdown surface the simpleMemory UI shows) is
a **display mirror**, not the resume channel. Claude's own JSONL on
disk is what `--resume` loads from; `last_session_id` on the memory
node is the resume handle. `_persist_memory`
appends each successful run's prompt + response to `memory_content`
via `append_memory_turns_atomic` so the UI shows the conversation grow
live. User edits to `memory_content` do NOT influence claude's next
response.

To reset both: click the simpleMemory's clear button or invoke the
`clear_memory` WS handler — backend wipes `memory_content` to the
default placeholder AND clears `last_session_id` in one DB write.
Claude's on-disk JSONL is left alone (orphan, harmless). The next run
has no `last_session_id`, so the pool mints a new `--session-id` and
claude starts a brand-new session.

### Logs to watch

```
[Claude Code memory] memory_node=<id> -> --resume <UUID>
   (or "fresh session (no last_session_id yet)" on the first run)

[CC-Agent run_batch] enter ... memory=<memory_node_id> ...

[ClaudeSessionPool] spawned new session memory_node=<id> pid=<N>
   (cold spawn — argv carries --session-id <UUID> or --resume <UUID>)
[ClaudeSessionPool] warm reuse memory_node=<id> pid=<N> uuid=<UUID>
   (intra-process turn — stream-json on stdin)

[CC-Agent _persist_memory] saved memory_node=<id> last_session_id=<UUID>
   appended_turns=1 archived_blocks=0 content_length=<N>
```

On a crash-recovery path the trace shows:

```
[ClaudeSessionPool] dropping dead session memory_node=<id>
   pid=<dead-pid> exit=<code> — will respawn

[ClaudeSessionPool] spawned new session memory_node=<id> pid=<new-pid>
   (argv: --resume <UUID> taken from the dead session's
    current_session_uuid; same project_key, same JSONL continues)
```

## Status broadcast events

| Phase | When | Payload |
|---|---|---|
| `batch_started` | `run_batch` entry | `{provider, n_tasks, max_parallel, isolation:"worktree"}` |
| `ai_cli_subtask` | per-task partial (NDJSON event); `AICliSession` only | `{task_id, provider, status:"running", message, cost_usd?, num_turns?}` |
| `ai_cli_subtask` | per-task final; `AICliSession` only | `{task_id, provider, status:"succeeded"|"failed", cost_usd?, duration_ms, num_turns?, error?}` |
| `batch_complete` | aggregator finish | `{provider, n_succeeded, n_failed, total_cost_usd?, wall_clock_ms}` |

`AICliSession` also calls `broadcast_terminal_log(source=f"{provider}:{task_id}", level)` on every event line for the Terminal tab. The Claude pool emits neither `ai_cli_subtask` nor terminal-log lines: a Claude run surfaces through `batch_started` / `batch_complete`, the node status the plugin sets, and the `claude.session.*` CloudEvents (see [claude_code_interactive_mode.md](./claude_code_interactive_mode.md#cloudevents-broadcasts)).

## Plugin contract — adding a new CLI provider

To add a fourth provider (e.g. Mistral CLI) post-v1:

1. New plugin folder `server/nodes/agent/<vendor>_agent/` rooted at `__init__.py` (mirror `nodes/agent/claude_code_agent/`; `codex_agent/` is the smaller example whose provider class still lives under `services/cli_agent/providers/`). Put the provider (`_provider.py`, implementing `AICliProvider`), any pool, and the WS handlers (`_handlers.py`, login + logout) in that folder.
2. New entry in `server/config/ai_cli_providers.json`.
3. New `<vendor>TaskSpec` in `types.py` + register in the discriminated union.
4. Call `register_provider("<vendor>", <ProviderClass>)` (and `register_session_pool` / `register_skill_materialiser` if applicable) from the plugin's `__init__.py` — there is no branch to add in `factory.create_cli_provider`; it is a registry lookup.
5. New entry in `server/config/credential_providers.json` (`extends: "_cli_base"`).
6. `register_ws_handlers({...})` from the plugin's `__init__.py` for the login/logout handlers.
7. `meta.json` (+ `icon.svg`) in the plugin folder, or a `server/nodes/visuals.json` entry as the legacy fallback.

No edits to `routers/websocket.py`, `main.py`, `services/cli_agent/`, or any existing handler/service. The plugin auto-registers via `BaseNode.__init_subclass__` (Wave 11) + the `services.ws_handler_registry` self-registration from its own `__init__.py`.

## Verification

Unit tests (in `server/tests/services/cli_agent/`):

- `test_providers.py` — Claude + Codex argv shapes, parse_event fidelity (vendored NDJSON), event_to_session_result reconstruction, auth-error detection, `supports()` flags. Factory raises `NotImplementedError` for `gemini`.
- `test_mcp_server.py` — bearer-token registry register/lookup/unregister, 401 on missing/malformed/unknown/expired tokens, lockfile shape matches VSCode convention, stale-PID sweep.
- `test_service.py` — `not_git_repo` abort path, resolver contract (explicit `repo_root` doesn't fall back to cwd), cancel-when-idle, singleton.
- `test_codex_login.py` — managed installation/status, browser/device instructions, single-flight login, explicit Refresh, cancellation and shutdown.
- `test_codex_login_catalogue.py` — issue #128 status-to-marker/catalogue/broadcast acceptance through the real shared marker helpers.
- `test_codex_auth_probe.py` — non-installing status/logout probes, missing/outdated pinned launcher guidance, installer-lock independence, managed environment and sanitized failures.
- `test_codex_session.py` — chunked JSONL and final lines, drained pipes, failure/timeout/cancel cleanup, Context capture and isolated environment.
- `test_instance_adapters.py` — explicit resume arguments, capability declarations, failed-response receipts, and full response/checkpoint preservation through actual node execution for Claude, Codex and RLM.
- `test_orchestration_boundary.py` — real MCP prevalidation, durable correction counts, RLM callable validation, startup obligations and exact workspace recovery.
- `test_workflow_tool_context.py` — authenticated tool scope and run-scoped request identity across retries and sequential turns.

`tests/nodes/test_codex_parameters.py` compares Codex and Claude nullable-list
handling through saved parameters, frozen snapshots and real Temporal Activity
wrappers. `tests/temporal/test_dispatch.py` keeps both on whole-node Activities.
Provider tests also cover Auto versus explicit models, readable nested errors,
thread ids and completed-turn token usage. The [Codex guide](codex_agent.md#regression-coverage)
records the scoped live Auto smoke result and its limits.

Plugin contract: `tests/test_plugin_contract.py` + `tests/test_node_spec.py` — clean per-provider Params schemas, no `$defs`/`$ref` in the fast-path.

Live verification (needs a real Claude install + auth):

1. Empty `~/.opencompany/claude/` + `~/.opencompany/packages/`. Open Credentials Modal → click "Login with Claude Code CLI". Confirm the `bun add` runs (visible in backend logs), `~/.opencompany/packages/node_modules/.bin/claude[.exe]` appears, browser opens for Anthropic OAuth. Modal flips Connected within ~2s of CLI exit (background `claude auth status` poll detects success). The browser tab should render the CLI's own "Signed in" success page (this needs the `stdin=PIPE` spawn — without it the native binary exits early and the tab is left on the bare `localhost/callback` URL).
2. Refresh the page. Modal stays Connected (`auth_service.get_oauth_tokens("claude_code")` still returns the marker; idempotent re-click also stays Connected).
3. Click Disconnect. Modal flips Disconnected (`claude auth logout` clears CLI creds + marker dropped).
4. Add a `claude_code_agent` node, set `tasks=[{prompt:"echo A"},{prompt:"echo B"},{prompt:"echo C"}]`, run. Three distinct session_ids. Three `wt_<run>_<i>` worktrees created and removed. `summary.wall_clock_ms < sum(duration_ms)` (proves parallelism).
5. With a Claude task running that calls a wired tool, the backend log shows `[CC-Agent MCP auth] POST ... -> OK (node=... wf=... token=...)` for MCP requests carrying the `--mcp-config` bearer, and the task result's `tool_calls` is non-zero. No IDE lockfile is written.
6. `curl -H "Authorization: Bearer <wrong>" http://127.0.0.1:${PYTHON_BACKEND_PORT}/mcp/ide/mcp` → 401.

## Risks / open considerations

- **Codex authentication status is local.** `codex login status` confirms locally stored credentials; a later server-side revocation can still fail a task. Personal terminal logins use a different `CODEX_HOME` and do not connect the app automatically.
- **Gemini deferred.** `factory.create_cli_provider("gemini")` raises `NotImplementedError` (the one name-specific branch left in the factory, kept so the dropdown can grey it out). v2 work: implement the provider, register it from a `nodes/agent/gemini_cli_agent/` plugin folder, and drop that branch. ~430 LoC. No abstraction changes needed.
- **Codex remains one process per turn.** Reusable instances use explicit native resume; legacy Context continuity uses the stored-conversation bridge. Warm pooling, budget caps and turn limits are not exposed by the node.
- **Claude legacy Context gaps.** Legacy Context-bound runs lose Claude's own session after a reap or eviction and re-send the rendered transcript. Reusable instances instead persist their UUID and resume it. Other pool considerations remain in [claude_code_interactive_mode.md → Known gaps](./claude_code_interactive_mode.md#known-gaps).
- **Native-binary stdin sensitivity.** claude-code >= 2.1.162 ships a native binary that reads stdin during `auth login`. We spawn it with `stdin=asyncio.subprocess.PIPE` (never written) so the read blocks and the OAuth callback server stays alive; an inherited/closed stdin EOFs the binary into an early exit that drops the browser callback. If a future CLI version changes its stdin contract this is the spot to revisit.
- **Marker token written without verifying CLI is actually functional** — we trust `claude auth status`'s exit code. If Anthropic invalidates the token server-side and the CLI hasn't re-checked, the modal still shows Connected until the next session attempt's `detect_auth_error` catches it.
- **A major release of the MCP SDK removes what we call.** Pinned at `mcp>=2.4.0,<3`: 2.0 removed `FastMCP`, which this bridge was built on. The bridge's use of the SDK is isolated in `mcp_server.py` and `workflow_tools.py`; the other two users of the SDK are the custom connectors' client (`nodes/mcp/`) and the server for outside products (`services/mcp_server/app.py`).
- **Concurrent install safety.** `_oauth.py:claude_binary_path` doesn't currently use a lock — two simultaneous login clicks within 2s could race the `bun add` into the shared tree. Low-risk in practice (modal debounces clicks); a follow-up could add an `asyncio.Lock`.
- **Worktree leak on hard crash.** Out-of-scope cleanup pass; document.
