# MCP Server

Other apps that speak MCP (Claude Code, Codex, Cursor, VS Code, Claude's and
ChatGPT's own apps) can connect to OpenCompany and talk to the owner's
employees. OpenCompany is the MCP **server** here, at the path `/mcp` on the
app's own port.

Two other things in this repo use MCP and are separate from this:

- [MCP Connectors](./mcp_connectors.md): OpenCompany as an MCP *client* of
  servers the owner adds, whose tools an employee uses.
- The tool bridge at `/mcp/ide`, which the Claude Code and Codex CLIs that
  OpenCompany runs as agents call back into
  ([CLI Agent Framework](./cli_agent_framework.md)). It has its own tokens
  and serves no outside app.

## What a connected app can do

It talks to employees, and nothing else. Four tools:

| Tool | What it does |
|---|---|
| `list_employees` | The owner's employees whose Talk is on: id, name, role, status, and what each is doing. A note says how many more have Talk off. |
| `send_message` | Sends one employee a message as the owner and waits for the answer. |
| `get_reply` | Waits again for the answer to a message sent earlier, by its `run_id`. |
| `get_conversation` | The latest messages between the owner and one employee, oldest first, each with who wrote it and when. |

An employee is named by its id or by its name (case ignored). Two employees
with one name are refused with their ids.

A connected app cannot approve what an employee holds for the owner, start
or stop an employee, change the team, or call the owner's connected apps
itself. There are no tools for those.

**What a key gives, said plainly.** A message an app sends is the owner's
message. The employee acts on it as it acts on anything the owner types: it
uses its connected apps for it, and it may extend itself where the Hire rule
lets it. The rules the owner set still hold, since the message goes through
the same admission as the app's message box: one message at a time, Ask
first (what the employee wants to send or pay for waits for the owner), and
the spend limit. So a key is for an app the owner trusts to speak for them.
The Settings panel says so.

## Where it lives

| Part | Path |
|---|---|
| The endpoint: the SDK's server behind the key check. The only file that imports the MCP SDK | `server/services/mcp_server/app.py` |
| Access keys and their table | `server/services/mcp_server/keys.py` |
| The four tools as plain functions | `server/services/mcp_server/tools.py` |
| The Settings panel's three commands | `server/services/mcp_server/handlers.py` |
| The path, and what the package registers | `server/services/mcp_server/__init__.py` |
| Limits and waits | `server/config/mcp_server.json`, read by `server/services/mcp_server/config.py` |
| The route and its lifespan | `server/main.py` |
| Sending as the owner | `send_owner_message` in `server/services/chat/handlers.py` |
| The panel, in Home's Settings and Dev's | `client/src/components/ui/McpAccessPanel.tsx`, `client/src/hooks/useMcpAccessKeys.ts` |
| Home's page around it | `client/src/features/home/settings/McpTab.tsx` |

## Connecting an app

The owner opens Settings > MCP server (Home) or the Settings panel (Dev),
copies the server address, and makes a key named after the app. The app is
given the address and the header `Authorization: Bearer <key>`.

- **Apps on the same computer** reach the address as the app shows it. For
  Claude Code:
  `claude mcp add --transport http opencompany <address> --header "Authorization: Bearer <key>"`.
  Codex, Cursor, VS Code, Gemini CLI and Zed take an HTTP MCP server with a
  header in their own settings.
- **Apps that connect from the vendor's cloud** (Claude on the web, desktop
  and phone; ChatGPT) need OpenCompany on a public https address, port 443.
  Claude takes a key as a header. ChatGPT takes OAuth or nothing, so it
  cannot connect yet (see [Not built](#not-built)). With OpenCompany's own
  login off, never put the app on a public address: the rest of the app
  would be open too.
- **Claude Desktop's local settings file** takes servers it starts itself
  (stdio) only. Until a command for that exists, a bridge such as
  `mcp-remote` carries it to the address.

## Access keys

- A key is `ock_` and 32 random bytes in URL-safe text. It is shown once,
  when it is made. Only its SHA-256 is kept (table `mcp_access_keys`, with
  an id `mk_…`, the owner, the name, the first characters to tell keys
  apart, and when it was made and last used), so nothing stored opens
  anything.
- Its name is the app that holds it. The name labels every message that app
  sends: the chat shows "Sent through {name}" above it.
- A key acts as the principal that made it and reaches that owner's
  employees only.
- **A key opens nothing once its owner could no longer sign in**
  (`_admitted`). With login off, only keys of the one owner there is work.
  With login on, only keys of an account that exists and is active
  (`UserAuthService.get_active_user`, the check a session token gets). So a
  key made while login was off stops working when login is turned on:
  nobody who signs in would see it in Settings to remove it. The owner
  makes a new one.
- Removing a key refuses its holder from the next request on.
- One owner holds at most `keys.max_per_owner` keys, with names of at most
  `keys.name_max_chars` characters, no two alike (case ignored). The count
  and the name are checked and the key written in one write
  (`reserved_session`).
- A key's last use is written at most every `keys.last_used_resolution_s`
  seconds.
- A key that opens nothing is logged once per `keys.refusal_log_every_s`
  seconds for each address, since on a public address anyone can send them.
  Such a request is never answered with 429: behind a proxy every client
  shares one address, and a valid key must never be locked out by another's
  wrong ones.

## A request

Each request is checked in this order, before the SDK sees it
(`_AccessKeyMiddleware`):

1. **Origin.** The rule the app's own sockets use (`is_allowed_ws_origin`
   in `server/services/authz/ws_session.py`): a request with no `Origin`
   (every command-line client) passes, as do the app's own origin and the
   origins the operator lists. A page of another origin gets
   `403 {"error": "origin_not_allowed"}`.
2. **The key.** `Authorization: Bearer <key>`, the scheme in any case. A key
   in the URL is never read. Without one that works the answer is `401`
   with `WWW-Authenticate: Bearer realm="OpenCompany"` (and
   `error="invalid_token"` when a key was sent) and a JSON body whose
   `error_description` says where to make a key.

The app's cookie gate lets the path through because the package registers
it with `register_public_ingress_path`: a path that checks each request
itself.

The server keeps no session. Each request stands alone, in the 2026-07-28
revision of the protocol and in the earlier ones (`stateless_http`), so a
restart of OpenCompany never strands a connected app. The SDK's own Host
check, which admits only this machine's names, is off: a reverse proxy
names any host, and the key guards every request.

A client that was refused looks for sign-in metadata under `/.well-known/`.
The app answers 404 there, not its own page (`_NON_SPA_PREFIXES` in
`server/main.py`; in dev, Vite sends the prefix to the backend).

`main.py` adds the endpoint as one exact route, not a mount, since a mount
answers the bare path with a redirect that a client's POST need not follow.
It enters the endpoint's lifespan after the CLI agents' bridge and leaves it
before. If the SDK cannot be imported the route is not added, the app still
starts, and the log has an error line; Settings would still show the address.

## Sending a message

`send_message` calls `send_owner_message(data, principal, via=...,
answers_held_calls=False)`, the function the app's own `send_chat_message`
command calls ([Chat Protocol](./chat_protocol.md)). The message is saved in
the employee's Talk thread as the owner's, with
`meta.via = {"kind": "mcp", "name": <the key's name>}`, and starts a chat
run when the employee's Talk will answer it. The employee is sent the same
words; the label is for the owner's thread.

The tool then waits up to `tools.reply_wait_s` (45 s, under the 60 s after
which Codex gives a tool call up by default), reading the run every
`tools.reply_poll_s`. What it returns, by `status`:

| Status | Meaning | Also returned |
|---|---|---|
| `answered` | The employee answered. | `reply` (cut to `tools.reply_max_chars`, with `cut_short`), `run_id` |
| `working` | The wait ended first. | `run_id` to pass to `get_reply`, the steps done so far |
| `busy` | The employee is still answering an earlier message, so this one was not sent. | That run's `run_id` |
| `queued` | The employee is paused. The message waits and is answered on Resume. | `run_id` |
| `sent` | The message was saved, but the employee is not set up to answer in Talk. | |
| `stopped` | The run was stopped. | What was written so far |
| `failed` | The run ended in an error. | `error`, and a `hint` when there is one |

An employee that is not running, a message that is empty or longer than
`tools.message_max_chars`, and a moment in which messages cannot be
delivered are refusals: the tool's result is an error whose text says why.

- **A held call is never answered.** A message from the app's message box,
  sent while the employee waits for the owner's Allow or Decline, declines
  that call. A message through MCP does not: the thread is busy, the app
  gets `busy`, and nothing is saved.
- **No model choice.** A message through MCP carries no options, so the
  employee's own model answers it, not the one the owner picked in the
  app's model picker.
- **No idempotency key.** While a run is live a second send answers `busy`.
  A send repeated after the run ended is a second message.
- `get_reply` reads only runs of employees the key reaches. For a queued run
  it answers `queued` at once.
- `get_conversation` returns text only (each message cut to
  `tools.conversation_text_max_chars`), `tools.conversation_default`
  messages unless the caller asks for a number, at most
  `tools.conversation_max`. No attachments, generated interfaces, drafts or
  notes.

## Settings commands

Over the app's WebSocket, for the socket's principal. The internal worker
socket reaches none of them.

| Command | Answers |
|---|---|
| `list_mcp_access_keys` | `{keys: [{id, name, shown, created_at, last_used_at}], path}`. Never a key. `path` is the endpoint's path, which the app joins to its own address. |
| `create_mcp_access_key {name}` | `{key, entry}`: the key, readable this once, and its row. Or `{success: false, error: "refused", detail}` in words for the owner. |
| `delete_mcp_access_key {id}` | `{}`, or `error: "not_found"`. |

## The panel

One component, `McpAccessPanel`, in both modes: Home's Settings page "MCP
server" and Dev's Settings panel. It shows the address with what it needs
before an app elsewhere can use it, the keys with when each was made and
last used, and a form that makes one. The new key and the header that
carries it are shown once, whole, and a click selects each, because a page
not served over https cannot copy for the owner; the row says when copying
failed. The list is read again each time the panel opens, since the apps
that hold a key write its last use.

## Not built

- **OAuth sign-in.** ChatGPT takes nothing else, and Claude's apps prefer
  it. It needs the install's public address as a setting.
- **A command that speaks MCP over stdio** (for Claude Desktop's local
  settings).
- **A key for some employees only.** One key reaches every employee with
  Talk on.
- A check against a real client. The tests drive the SDK's own client in
  process.

## Tests

`server/tests/services/mcp_server/`: the keys, the tools on a real database
with the chat handlers, the Settings commands, and the endpoint through the
SDK's client in both protocol revisions (no key, a wrong one, another
origin's page, a key whose owner could no longer sign in, two keys at once,
a message answered over the wire). `server/tests/services/chat/test_handlers.py`
covers `send_owner_message`. Client:
`client/src/components/ui/__tests__/McpAccessPanel.test.tsx`.
