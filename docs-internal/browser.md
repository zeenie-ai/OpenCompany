# Native browser runtime

The `browser` node launches installed Chrome, Edge or Chromium in an
OpenCompany-owned profile. By default it runs headless and is displayed inside
the workspace, without a separate desktop window. It does not attach to or copy
your personal browser profile. Agents use the
browser-use CLI for ordinary browser operations; people watch and control the
same Chrome through the [Browser workspace](./browser_workspace.md). The old
agent-browser driver and separate `browserHarness` node are retired.

<!-- architecture-suite:start -->
## Architecture diagrams

Source baseline: `56f0b397`. [Complete diagram suite](../docs/diagrams/architecture/README.md).

**Distributed deployment — Current implementation.**

[![Distributed deployment (Current implementation)](../docs/diagrams/architecture/03-distributed-deployment-v1.png)](../docs/diagrams/architecture/03-distributed-deployment-v1.png)

[Editable Mermaid](../docs/diagrams/architecture/03-distributed-deployment.mmd) · [Source evidence and limitations](../docs/diagrams/architecture/03-distributed-deployment.brief.md)

<!-- architecture-suite:end -->

## Execution paths

| Path | Implementation | Lifetime |
| --- | --- | --- |
| Agent and workflow operations | `nodes/browser/browser/__init__.py` → `_scripts.py` / `_cli.py` → browser-use → Chrome CDP | A CLI subprocess per operation; Chrome and the profile's CLI daemon persist |
| WebMCP tools | `_webmcp.py` through the runtime's CDP connection | Tracked per page/frame, subject to saved node policy |
| Live picture | `_stream.py` → `Page.startScreencast` → binary `/ws/browser` frames | One capture hub per running profile, bounded queues per viewer |
| Human input | `_live_control.py` → dedicated page CDP session | One ordered command worker per hub; independent of CLI and capture resizing |
| Session and profile requests | `_handlers.py` over the application's authenticated request socket | Resolve ownership and saved node settings before opening sessions |
| Configured website login | `_credentials.py` through a pinned private CDP page session | CLI daemon and observations are suspended before secrets are resolved |

The native viewer is a streamed Chrome surface. Canvas URL items continue to
use sandboxed iframe previews. Neither displaying a Canvas URL nor attaching a
viewer silently starts a browser; **Start browser** explicitly opens an idle
session. Normal and Dev modes use the same viewer component.

## Browser AI Agent

`browser_agent` uses `SpecializedAgentBase`, the existing provider-neutral AI
runtime and the installed `browser-use==0.13.10` CLI. It is available on the
workflow canvas, through employee delegation, and beside the live browser.
Existing `browser` nodes and `web_agent` graphs keep their contracts.

Creation uses one atomic graph recipe: the agent, a private Browser tool,
Master Skill with the shipped browser skill, private Context and the existing
`visionAnalyze` tool. The default legacy creation policy can reuse a selected
saved Browser tool. New agents admitted to runtime behavior v1 require a
separate private Browser tool/profile, as described below.
Intentionally deleted companion nodes are not recreated. The viewer stays
attached to the Browser tool; only that tool has `isBrowserPanel`.

The Browser tool is not for looking things up or fetching data from public web
pages; search and HTTP tools do that. The tool's description and the browser
skill say so, and the agent's System Message is left alone. See
[what the browser is for](node-logic-flows/web_automation/browser.md#what-the-browser-is-for).

Direct tasks use the existing Workspace controller and native agent workflow.
They have independent conversation/history, submission UUIDs and cancellation,
and do not deploy their prompt into saved Context or employee chat. See
[Browser workspace](browser_workspace.md#direct-browser-tasks) and
[deployment and recovery](browser_agent_deployment.md).

## Creation-only runtime rollout

`NEW_AGENT_RUNTIME_V1_ENABLED=false` is the shipped release default. When
enabled, authorized fresh creation paths stamp `runtime_behavior_version: 1`
on the new agent. Ordinary edits and imported/existing agents preserve their
saved identity; missing metadata means legacy behavior. Disabling the release
switch later does not downgrade already admitted v1 agents. One v1 rule
applies to every agent regardless of the switch: Process Manager resolves a
relative `cwd` against the workflow workspace, because the legacy rule only
ever produced a refusal.

V1 agents receive a private Browser tool/profile reservation. That profile's
binding cannot be shared with or transferred to another agent, and selecting
an existing Browser tool during new v1 creation is refused with "Create
separate Browser tool/profile" guidance. Shared-profile reuse described below
applies to eligible legacy/shared sessions, not these private reservations.

The implementation is in
[`agent_runtime_policy.py`](../server/services/agent_runtime_policy.py),
[`browser_resources.py`](../server/services/browser_resources.py) and
[`browser_agents.py`](../server/routers/browser_agents.py); isolation and
binding rules are covered by
[`test_private_resources.py`](../server/tests/nodes/browser/test_private_resources.py).
The `SKILL.v1.md` Browser and Process Manager files are active opt-in built-in
defaults, selected by `services/skill_defaults.py` for eligible v1 creation or
an explicit owner reset. They are not historical snapshots. Existing saved
instructions and project/user overrides remain authoritative.

This is implemented behind a disabled creation switch, not an enabled default
or an unimplemented design proposal.

## Installation and configuration

The defaults `BROWSER_RUNTIME=system` and `BROWSER_FAMILY=chrome` discover
installed Chrome without storing its executable path in `.env`. Windows discovery
reads per-user and machine App Paths registrations (both registry views), then
PATH and standard installation locations. macOS checks PATH and application
folders; Linux checks PATH. Discovery runs again at profile startup, so a moved
installation is not cached indefinitely.

`BROWSER_FAMILY=edge` or `chromium` chooses another installed browser by name.
`auto` explicitly allows Chrome → Edge → Chromium fallback when checking profile
version compatibility. Selecting `chrome` never silently switches to Edge.
`BROWSER_CHROME_PATH` remains an optional exclusive executable override for
special deployments; normally leave it empty. If no compatible browser
is available, startup fails with setup guidance: there is no automatic Chrome
for Testing download or fallback. System mode preserves the browser's native
user agent. An installed browser is not a guarantee that a website will accept
automation or permit a login; Take over remains available for human steps.

`BROWSER_RUNTIME=testing` explicitly selects pinned Chrome for Testing. Its
version, platform checksums and the browser-use CLI pin live in
[`server/config/browser_runtime.json`](../server/config/browser_runtime.json).
Only testing mode installs Chrome under `<DATA_DIR>/packages/chrome-for-testing/`.
Both modes install the pinned browser-use CLI through an isolated uv tool
installation under `<DATA_DIR>/packages/browser-use/{tools,bin}`, outside the
shared Bun package tree. When both `UV_TOOL_DIR` and `UV_TOOL_BIN_DIR` are set
(the desktop app sets them beside its bundled Python), the tool installs there
instead. `opencompany-browser-use.json` in the tool directory records the
installed pin; a different pin reinstalls. `uv` must be on PATH or selected by
`OPENCOMPANY_UV_BIN`. Installation can outlive the open request; the workspace
reports progress.

Runtime settings are declared in
[`server/core/config.py`](../server/core/config.py); stream diagnostics reads
its opt-in flag directly from the process environment:

| Setting | Default | Purpose |
| --- | --- | --- |
| `BROWSER_RUNTIME` | `system` | Installed browser discovery; `testing` explicitly enables pinned Chrome for Testing |
| `BROWSER_FAMILY` | `chrome` | Discover `chrome`, `edge`, or `chromium`; `auto` allows cross-browser fallback |
| `BROWSER_HEADLESS` | `true` | Render in the workspace without a desktop window; `false` additionally opens a separate window |
| `BROWSER_CHROME_PATH` | Empty | Explicit Chrome/Edge/Chromium executable override |
| `BROWSER_MAX_INSTANCES` | `3` | Bound simultaneously running browser profiles |
| `BROWSER_IDLE_TIMEOUT_MS` | `600000` | Reap idle profiles; attached viewers and pending user work count as busy |
| `BROWSER_INSTALL_TIMEOUT_SECONDS` | `900` | Bound installer work |
| `BROWSER_SANDBOX` | `auto` | Select `auto`, `on` or `off`; auto accounts for Linux root and restricted user namespaces |
| `OPENCOMPANY_BROWSER_DIAGNOSTICS` | Unset | Set to `1` for bounded, payload-free live-stream timing summaries |

`AGENT_BROWSER_EXECUTABLE_PATH` is a legacy driver setting and is not read by
the native installer. See [Docker](./docker.md) for the current image's browser
extra and explicit system-Chromium configuration. CDP stays internal to the
runtime; deploy the authenticated application socket, not an exposed Chrome
debugging endpoint.

## Profiles, ownership and control

Agent traffic limits, challenge pauses, uncertain-action handling and the
comparison of established browser products are documented in
[Browser controls](browser-controls.md). These controls do not make
automation undetectable; system Chrome still uses the selected launch mode.

OpenCompany reuses the user's installed browser executable and its normal
update mechanism. It launches a separate OpenCompany process with a dedicated
data directory, then reuses that running process for agent actions and the
workspace viewer. Opening the same profile again does not launch another browser;
concurrent opens share one startup task. Cookies and local storage persist across
restarts of that profile and remain separate from other profiles and personal
browsing. Eligible legacy/shared sessions intentionally assigned the same
saved profile share its logins; runtime-v1 private reservations prohibit such
sharing and identity transfer.

This is installed-browser reuse, not attachment to the user's everyday running
browser. Chrome's CDP debugging switches require a non-default data directory
since Chrome 136 ([Chrome documentation](https://developer.chrome.com/blog/remote-debugging-port)).
Using the existing executable with separate persistent profiles retains the
workspace live view without an extension or personal-profile migration.

Profile metadata is stored in the `browser_profiles` table. Chrome state is
under `<DATA_DIR>/browser/profiles/<profile-id>/user-data/`, with generated
directory IDs rather than user-supplied names. A saved `profile_id` selects an
owner-scoped profile; eligible legacy nodes with an empty value create/reuse
the workflow's profile. Runtime-v1 agents instead use their reserved private
profile and cannot edit that identity into a shared binding.
The CLI receives its own per-profile home, runtime and temporary directories.

The node's profile dropdown (`browserProfiles` option loader) lists the
caller's own profiles. It reads the caller from
`services.ws_handler_registry.current_load_options_principal()`, which the
load-options handlers set from the authenticated socket or HTTP request; a
`user_id` in the request parameters is never trusted. The **Web browser**
entry in Credentials and Normal-mode Connectors (panel kind
`browserProfiles`, `components/credentials/panels/BrowserProfilesPanel.tsx`)
lists the caller's profiles with their sites as domains and cookie counts,
adds and deletes shared profiles, and imports logins from a session file:
Playwright storage state, Cookie-Editor JSON or `cookies.txt`, uploaded to
`POST /api/browser/profiles/{id}/session-file` and applied with
`browser_import_commit`. To sign in by hand, use Take over in the
workspace.

The profile version guard checks the browser executable actually selected, not
the testing pin. A browser older than the version that last wrote the profile
is skipped during automatic discovery, or rejected with actionable guidance
when explicitly selected or no compatible browser is installed. OpenCompany neither deletes that profile
nor silently creates a replacement; select a compatible browser or explicitly
choose a different profile. This protects saved sessions during runtime changes.

The server derives identity from the authenticated caller and the saved
workflow. Browser discovery uses the plugin's `isBrowserPanel` hint, not a
second frontend list of browser type names. The node's profile, read-only mode,
WebMCP permissions, domain restrictions and private-network permission come
from saved operator settings, not model-supplied tool arguments.

`ProfileController` coordinates the profile lease and agent operation lock.
Browser AI Agent tasks also hold a stable, task-lifetime profile claim through
model reasoning, browser calls and human assistance. Competing tasks receive
`BrowserBusy` before browser effects. Cleanup checks the same task token, settles
admitted work and confirms daemon suspension before releasing the claim; a late
cancellation cannot release a newer task. The human-control lease remains
separate. Assigned tasks and protected-login gates prevent idle reaping.
**Take over** waits for or interrupts an agent step before granting user
ownership. Human commands carry viewer and page generations and are checked
again immediately before CDP dispatch. **Hand back**, hiding, blur and
disconnect stop admission, discard stale queued work, settle dispatched work
and release held keys/buttons before the agent can resume. If a timed-out CDP
command has an unknown outcome, safe hand-back retires the managed Chrome; if
that fails, control remains held rather than resuming the agent prematurely.

The policy proxy in `_egress.py` enforces allowed destinations for browser
traffic. Localhost and loopback addresses (`127.0.0.1`, `::1`) are allowed by
default for local apps. Private LAN addresses still require
`allow_private_network`. Domain allowlists apply to local apps too, and neither
setting permits OpenCompany's protected ports or cloud metadata endpoints.
This network enforcement is separate from the control lease and from agent
read-only behavior.

## Normal mode

Hire attaches a browser through the **Web browser** app (`web` in
[`config/employee_apps.json`](../server/config/employee_apps.json)). Its
catalogue entry, `browser`, has nothing to connect (`connected_check:
builtin`), so it never blocks Start; a missing installed browser shows up at
the first browser step instead. The tool is attached whole
(`interaction: full`); while "Ask me before sending anything" is on, each call
runs with `interaction: read_only`, set by the plugin's approval spec
(`restrict_while_asking`, applied per call by `services/approvals/tool_calls.py`):
the agent reads pages and hands any change to the owner through
`request_user`. The employee's instructions say when to call it.

The trusted per-call restriction is combined with saved policy monotonically:
either source can require read-only, and model arguments cannot relax it. This
applies to both the in-process and Temporal adapters. Versioned native tasks use
their prepared configuration/profile bindings; a subsequently saved read-only
policy can still tighten a prepared full-access policy.

While the agent waits in `request_user`, the plugin's node-state source
(`services/employees/node_signals.py`) reports `awaiting_user`, and the
employee summary carries `browser_request` (`{node_id, reason, since}`, never
the agent's message). See [Normal mode](./normal_mode.md) and
[Browser workspace](./browser_workspace.md#when-the-agent-asks-for-help).

## Node contract and compatibility

The tool schema exposes navigation, snapshots, element interaction, screenshots,
tabs, page reading, waits, WebMCP, user assistance and diagnostics. Workflow-only
`evaluate`, `run_python` and `close` are excluded from the model's tool schema.
See the [browser node flow](./node-logic-flows/web_automation/browser.md) for
operation and output details.

Snapshots return compact `[eN]` references; their backend node-ID mappings stay
on the server. Screenshot output is a workspace `FileRef`, never inline image
bytes or an unservable absolute host path. The screenshot helper copies the
CLI's contained temporary PNG into the workflow workspace and removes the
temporary file; persistence failure produces a notice.

[`services/workflow_migrations.py`](../server/services/workflow_migrations.py)
contains the legacy browser-node migration. `BrowserParams` also normalizes
legacy parameters from saved deployment snapshots. Use the current `browser`
node for new graphs; the [retired harness reference](./browser_harness.md)
exists to direct older links to the current implementation.

## Configured 1Password login

Enroll an approved website binding in Credentials as described in
[1Password credentials](onepassword_credentials.md). `credential_bindings`
lists permitted opaque IDs, labels, login origins and field names; it never
lists vault contents or secret references. `credential_fill` accepts that ID
and fresh username, password and separate submit references. The owner checks
principal, saved profile/workflow/employee scope, policy, exact top-frame
origin and current targets before retrieving values. Under Ask first/read-only,
the agent requests human login instead.

Automatic login supports a configured single username/password form with
saved success origin/path and optional selector cues. Before private resolution, the
runtime persists a nonsecret sensitive-login latch, confirms the browser-use
daemon has stopped, drains and stops live capture, and blocks page text,
snapshots, screenshots, vision, WebMCP and page/tab/dialog metadata. Credentials
are passed only to the existing private CDP transport. Assigned values are
checked exactly; a browser-normalized value is not submitted.

Only the separately selected submit action is allowed during this phase.
Completion requires the saved cues and absence of password fields before
ordinary operations resume, with a fresh observation required. Uncertain
suspension, target changes, unsuccessful confirmation or cancellation retain
the gate. **Close browser for manual login** confirms Chrome is stopped before
clearing it; reopen and use human takeover. MFA, passkeys and multi-step forms
use that handoff. This flow does not pass passwords through model input,
Temporal payloads, browser-use scripts, task results or viewer frames.

## Distributed ownership

Distributed mode stores permanent profile ownership, runtime epochs, task
claims and nonsecret assistance state in the shared application database.
Each configured backend replica runs one browser owner process and consumes
its own Browser Activity queue; orchestration workers do not consume those
queues. All Browser operations, saved profiles, uploaded session files,
open/stop requests and binary live streams are routed to the registered owner
through authenticated application endpoints. Signed forwarding binds the
principal, method, path, body and expiry, and the owner rechecks saved-resource
authorization. CDP addresses and owner URLs never come from client arguments.

Deleting a workflow routes employee-profile cleanup to that owner. An active
task, unavailable owner or unconfirmed Chrome shutdown leaves its profile
metadata/files intact for authorized cleanup after recovery; another replica
does not remove files underneath a running browser.

Ownership is not transferred on heartbeat expiry. The UI reports **Browser
unavailable — waiting for its owner.** Queued Activities remain on that owner's
queue. Recovery requires the same machine identity and an exclusive process
lock, advances the epoch explicitly and requires fresh observation. Chrome
tabs and element references are not recovered from Temporal. Sensitive-login
and nonsecret assistance state survive backend restart. Mutating Activity
attempts greater than one retain the refusal to replay an uncertain action.

The active task also persists its workflow/Browser-tool association. Viewer
routing uses that frozen profile after current saved-resource authorization,
even if profile parameters change mid-task or the local/backend owner restarts.
Matching release clears the association; an ambiguous active association
fails closed. A recovered runtime
restores the durable task token before later browser or profile effects.

Profile files have one writer. CLI homes, temporary files and PID state are
local to the owning machine/runtime, while artifacts use shared relative
FileRefs. Local SQLite remains supported; multi-machine deployment requires
PostgreSQL, shared storage and external Temporal. See the
[deployment guide](browser_agent_deployment.md) for setup and recovery.

## Troubleshooting and validation

- **No Browser node listed:** save the workflow and browser node first. Normal
  mode discovers nodes from the employee summary; Dev mode observes hydrated
  node-schema hints.
- **First launch is slow:** inspect `browser_runtime_status` for installer
  progress and use `diagnose` for runtime/host details. Cold installation and
  warm live-view latency are separate measurements.
- **Chrome did not start:** the error says what happened ("Chrome exited
  while starting (exit code 21)", or "Chrome did not open its debugging port
  within 25 s"), quotes the last line Chrome wrote to stderr when it wrote
  one, and names the browser that has the profile open ("The profile is open
  in chrome.exe (pid 1234)"). That browser is found by its `--user-data-dir`
  argument (`profile_holder` in `nodes/browser/_chrome.py`); Chrome's own
  helper processes and the Chrome just started are never named. A second
  Chrome on a profile that is already open exits at once with code 21 and
  writes nothing (measured on Windows, 2026-11-20), so the named process is
  the one to close. When no holder is found and Chrome exited within 3 s, the
  error still says another Chrome may have the profile. The backend log
  carries one warning with Chrome's last 20 stderr lines. During a protected
  login no stderr line is kept or logged.
- **Frames stop or the view disconnects:** use Reconnect. Screencast attachment
  retries at 1, 2 and 4 seconds; authentication and target failures require
  explicit correction. Details and diagnostics are in
  [Browser workspace](./browser_workspace.md#live-view-latency-and-diagnostics).
- **Agent steps are slow but manual input is responsive:** each ordinary agent
  operation still starts a CLI process and can wait for page readiness. The
  stream changes do not replace that path or prove its latency improved.

Backend regression tests live in `server/tests/nodes/browser/`; viewer and
workspace tests live beside their client components. The
[local benchmark](./browser_workspace.md#reproducible-local-benchmark) exercises
real Chrome/CDP and production stream code with an isolated reference canvas.
Its recorded Chrome 153 results describe the prior benchmark configuration,
not a full React test or validation of the current default runtime selection.
