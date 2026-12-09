# HTTP Request (`httpRequest`)

| Field | Value |
|------|-------|
| **Category** | utility / tool (dual-purpose) |
| **Backend handler** | [`server/nodes/utility/http_request/__init__.py`](../../../server/nodes/utility/http_request/__init__.py) — `HttpRequestNode.request` (dispatched via `BaseNode.execute()` + `@Operation("request")`; the legacy `handlers/http.py` was deleted in Wave 11.D.3) |
| **Tests** | [`server/tests/nodes/test_http_proxy.py`](../../../server/tests/nodes/test_http_proxy.py), [`server/tests/nodes/test_http_request_errors.py`](../../../server/tests/nodes/test_http_request_errors.py) |
| **Skill (if any)** | [`server/skills/web_agent/http-request-skill/SKILL.md`](../../../server/skills/web_agent/http-request-skill/SKILL.md) |
| **Dual-purpose tool** | yes - tool name `http_request` (`usable_as_tool = True`) |

## Purpose

General-purpose outbound HTTP client used in workflows to call third-party
REST APIs. Supports all common methods, custom headers, JSON/text bodies,
and a transparent `useProxy` flag that routes the request through the
configured residential proxy provider via `ProxyService`.

## Inputs (handles)

| Handle | Connection type | Required | Purpose |
|--------|-----------------|----------|---------|
| `input-main` | main | no | Upstream trigger; parameters template-resolved before the handler runs |

## Parameters

| Name | Type | Default | Required | displayOptions.show | Description |
|------|------|---------|----------|---------------------|-------------|
| `method` | options | `GET` | no | - | One of `GET` / `POST` / `PUT` / `DELETE` / `PATCH` |
| `url` | string | `""` | **yes** | - | Target URL; empty value raises `NodeUserError('URL is required')` |
| `headers` | object (`Dict[str,str]`) | `{}` | no | - | Request headers passed straight to httpx |
| `body` | `Optional[Any]` | `null` | no | `method in [POST, PUT, PATCH]` | JSON object or raw string; ignored for GET/DELETE. String parsed as JSON when possible, else sent as raw content |
| `timeout` | number | `30` | no | - | Seconds (1-600); coerced via `float(...)` |
| `use_proxy` | boolean | `false` | no | - | Route through `ProxyService.get_proxy_url` |
| `proxy_provider` | string | `auto` | no | `use_proxy=true` | Specific provider name (`auto` selects by health score) |
| `proxy_country` | string | `""` | no | `use_proxy=true` | ISO country code for geo-targeting |
| `session_type` | options | `rotating` | no | `use_proxy=true` | `rotating` or `sticky` |
| `sticky_duration` | number | `600` | no | `use_proxy=true` and `session_type=sticky` | Sticky session duration in seconds |

## Outputs (handles)

| Handle | Shape | Description |
|--------|-------|-------------|
| `output-main` | object | Response envelope (see below) |

### Output payload

```ts
{
  status: number;              // HTTP status code
  data: any;                   // Parsed JSON body if possible, else text string
  headers: Record<string, string>;
  url: string;                 // Response URL; redirects are not followed by default
  method: string;              // Echo of request method
  proxied: boolean;            // true iff a proxy URL was applied
}
```

The `request` op returns this dict directly; `BaseNode.execute()` wraps it in the standard success envelope. An error status (4xx or 5xx) raises instead of returning, so it lands in the error envelope as `HTTP {status}: {body!r}` (see Error paths). The declared `HttpRequestOutput` model only pins `status` / `headers` / `body` (`extra="allow"`), so the extra `data` / `url` / `method` / `proxied` keys pass through unvalidated.

## Logic Flow

```mermaid
flowchart TD
  A[HttpRequestNode.request] --> B[Read params method/url/headers/body/timeout]
  B --> C{url truthy?}
  C -- no --> Eerr[raise RuntimeError<br/>URL is required]
  C -- yes --> D[_resolve_proxy_url use_proxy params]
  D -- use_proxy false --> G[httpx.AsyncClient timeout=timeout]
  D -- returns url --> G2[httpx.AsyncClient proxy=proxy_url timeout=timeout]
  D -- service off / raises --> G3[Log warning, proceed without proxy -> G]
  G --> H{method in POST/PUT/PATCH<br/>and body is not None?}
  G2 --> H
  G3 --> H
  H -- yes str JSON parseable --> I[kwargs.json = parsed]
  H -- yes str non-JSON --> I2[kwargs.content = body]
  H -- yes non-str --> I4[kwargs.json = body]
  H -- no --> I3[no body]
  I --> J[await client.request]
  I2 --> J
  I3 --> J
  I4 --> J
  J --> K[response.json fallback text]
  K --> L{error status?}
  L -- 408 / 429 / 5xx --> M[raise httpx.HTTPStatusError<br/>with the response]
  L -- other 4xx --> M2[raise NodeUserError]
  L -- no --> N[return dict status/data/headers/url/method/proxied]
```

## Decision Logic

- **Validation**: `url` empty -> raises `NodeUserError('URL is required')` (surfaced via the error envelope by `BaseNode.execute()`).
- **Network policy**: before the proxy choice, `resolved_url_block_reason(url, fetch_policy())` (`services/netpolicy.py`) checks the URL and every address its host resolves to. OpenCompany's own ports on this machine (the `*_PORT` settings, and the Browser's and Android's live ports), cloud metadata and non-http(s) schemes raise `NodeUserError("Cannot request <url>: <reason>.")`. The owner's own network and other loopback ports stay reachable.
- **Branches**:
  - `use_proxy=true` -> `_resolve_proxy_url` attempts a lookup; proxy errors are swallowed and the request falls back to a direct call.
  - Body handling depends on `method` and the type / JSON-parseability of `body` (str-JSON -> `json`, str-non-JSON -> `content`, non-str -> `json`).
- **Fallbacks**:
  - Proxy service disabled / not enabled / `get_proxy_url` raises -> proceed without proxy (returns `None`).
  - Non-JSON response body -> plain `text` string in `data`.
- **Error paths** (the plugin contract in [Plugin System](../../plugin_system.md): a refusal that clears by itself escapes with its status, a user-correctable one is a `NodeUserError`):
  - Status 408, 429 or 5xx -> `raise httpx.HTTPStatusError(f"HTTP {status}: {body!r}", request=..., response=...)`. The exception carries the response, so `BaseNode.execute()` reports it as a failure that clears by itself (RFC-0004 Q9): one WARN line, no traceback. Run as a Temporal activity, a `GET`, `PUT` or `DELETE` (safe to repeat, `services/approvals/repeats.py`) runs again under the node's retry policy, after the wait a `Retry-After` header asks for when the policy allows it; a `POST` or `PATCH` answers at once.
  - Any other 4xx -> `raise NodeUserError(f"HTTP {status}: {body!r}")`: the server refused the request as it was made (wrong URL, missing auth, bad parameters), so it is one WARN line and never runs again.
  - `httpx.ConnectError` and `httpx.TimeoutException` become actionable `NodeUserError` failures naming the URL/timeout. Unexpected failures use the generic logged error path; traceback data is not part of the public envelope.

## Side Effects

- **Database writes**: none.
- **Broadcasts**: none (only `logger.info` / `logger.error`).
- **External API calls**: `client.request(method, url, ...)` to whatever URL the user supplied; optionally routed through a proxy URL provided by `ProxyService`.
- **File I/O**: none.
- **Subprocess**: none.

## External Dependencies

- **Credentials**: none directly; `ProxyService` may load proxy credentials via the auth service when `useProxy=true`.
- **Services**: `ProxyService` (optional, only when `useProxy=true`).
- **Python packages**: `httpx`.
- **Environment variables**: none (timeout comes from node params).

## Edge cases & known limits

- Proxy lookup errors are **swallowed** (`_resolve_proxy_url` logs a warning and returns `None`); the request then proceeds directly, silently losing the proxy. Downstream nodes can detect this by checking `result.proxied`.
- A `4xx`/`5xx` response raises rather than returning the body, so the error envelope carries the status and the body; `3xx` are returned without automatic redirect following because this client does not set `follow_redirects=True`.
- No caching and no retry of its own. The only retry is the framework's, for a 408, 429 or 5xx of a `GET`, `PUT` or `DELETE` run as a Temporal activity; proxy failover is only implemented in `proxyRequest`.
- `response.url` (final URL) is stringified; for non-proxied requests with redirects disabled this equals the request URL.

## Related

- **Skills using this as a tool**: [`http-request-skill/SKILL.md`](../../../server/skills/web_agent/http-request-skill/SKILL.md)
- **Companion nodes**: [`proxyRequest`](./proxyRequest.md), [`proxyConfig`](./proxyConfig.md), [`proxyStatus`](./proxyStatus.md)
- **Architecture docs**: [Proxy Service](../../proxy_service.md)
