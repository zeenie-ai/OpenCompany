"""Talking to a custom connector's MCP server, with the official ``mcp`` SDK
(version 2, whose HTTP layer is httpx2).

Each connection uses our own httpx2 client with redirects off, so a server
cannot bounce the owner's sign-in to another host (the SDK itself follows a
redirect only to the same host). The sign-in goes as a header, or, for an
OAuth sign-in, through the SDK's ``OAuthClientProvider`` (``auth``; see
``_oauth.py``). The transport is streamable HTTP, or the older SSE transport
for a server that refuses it (the MCP spec's own fallback), and the one that
answered when the connector was added is kept. Over streamable HTTP the
SDK's ``Client`` settles the protocol revision with the server: 2026-07-28
where the server speaks it, else a session opened with ``initialize``.

Every request is checked against ``services/netpolicy.py`` first: its host
is resolved and every address it gives is checked (``check_server``), the
server's and, for an OAuth sign-in, its authorization server's, which the
server names. Cloud metadata and OpenCompany's own ports are never reached.
Plain http is allowed only to this machine or the owner's own network,
because over the internet it would carry the sign-in in clear. The
addresses are checked per request, not pinned for the connection.

A tool as an employee sees it is ``<connector>__<tool>``. A tool whose name
or input description no model could use is kept with the reason, never
renamed (``unusable_reason``).

A ``$ref`` in a server's schemas is followed only inside the schema: given
no registry, jsonschema fetches whatever URL a ``$ref`` names, from this
backend and outside the checks above. So arguments are checked with an
empty registry (``check_arguments``), and a tool whose inputs refer to
another document is kept unusable. A result is not checked against an
output schema (``validate_tool_results=False``): the SDK would ask the
server for its tools again before each call, and fail a call whose result
the schema the server sends at that moment does not describe.

The SDK's streamable transport reports an error status as an MCP error that
names no status, and its SSE transport drops one and lets the call time out.
So each connection keeps the error status the server gave its latest message
(``_Answered``), and a failure is put into words with it (``describe``).
"""

from __future__ import annotations

import asyncio
import ipaddress
import re
import socket
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any, AsyncIterator, Dict, List, Literal, Mapping, Optional, Tuple
from urllib.parse import urlsplit

import httpx2

from services.netpolicy import (
    NetPolicy,
    address_block_reason,
    host_block_reason,
    is_local_network,
    literal_ip,
    local_addresses,
    own_ports_from_env,
)

if TYPE_CHECKING:
    from mcp import Client
    from mcp.types import CallToolResult, Tool

Transport = Literal["streamable_http", "sse"]
TRANSPORTS: Tuple[Transport, ...] = ("streamable_http", "sse")

#: A connect, the opening handshake, or one listing of tools.
TIMEOUT_S = 30.0
#: Reading the server's tools, from connecting to the last page, with every
#: transport tried. The app waits 60 s for a credential probe
#: (CREDENTIAL_PROBE_REQUEST_TIMEOUT in WebSocketContext.tsx), so a slow read
#: is never still saving after the app gave up on it.
DISCOVER_S = 45.0
#: The longest a tool call may take to answer.
CALL_TIMEOUT_S = 300.0
#: The most tools one connector reads.
MAX_TOOLS = 500
#: The most of a tool's description kept.
MAX_DESCRIPTION = 4000
#: How a tool is called (``<connector>__<tool>``): the strictest provider's rule.
TOOL_NAME = re.compile(r"^[A-Za-z0-9_-]{1,64}$")
SEPARATOR = "__"

#: Headers a custom sign-in may not set: the transport's own.
_RESERVED_HEADERS = frozenset(
    {
        "host",
        "content-length",
        "content-type",
        "transfer-encoding",
        "connection",
        "accept",
        "mcp-session-id",
        "mcp-protocol-version",
        "mcp-method",
        "mcp-name",
        "last-event-id",
        "cache-control",
    }
)
#: The transport also sends one header per tool argument a server asks for
#: that way, under this prefix (2026-07-28).
_RESERVED_HEADER_PREFIX = "mcp-param-"
_HEADER_NAME = re.compile(r"^[!#$%&'*+.^_`|~0-9A-Za-z-]{1,64}$")


class ConnectorError(Exception):
    """What went wrong, in words to show the owner."""


@dataclass(frozen=True)
class SignIn:
    """How a connector signs in to its server: nothing, a bearer token, one
    header of the owner's choosing, or OAuth on the server's own sign-in
    page. ``oauth`` is what an OAuth sign-in keeps besides its tokens: the
    client it registered and the endpoints it found (``_oauth.py``)."""

    kind: Literal["none", "bearer", "header", "oauth"] = "none"
    token: str = ""
    header: str = ""
    value: str = ""
    oauth: Mapping[str, Any] = field(default_factory=dict)

    @classmethod
    def from_form(cls, raw: Dict[str, Any]) -> "SignIn":
        """From the Add form; refuses what cannot be sent."""
        kind = str(raw.get("kind") or "none")
        if kind == "none":
            return cls()
        if kind == "oauth":
            return cls(kind="oauth")
        if kind == "bearer":
            token = str(raw.get("token") or "").strip()
            if not token or any(c in token for c in "\r\n"):
                raise ConnectorError("Paste the token the server gave you.")
            return cls(kind="bearer", token=token)
        if kind == "header":
            header = str(raw.get("header") or "").strip()
            value = str(raw.get("value") or "").strip()
            if not _HEADER_NAME.match(header):
                raise ConnectorError("Give the header a name of letters, digits and dashes, such as X-API-Key.")
            if header.lower() in _RESERVED_HEADERS or header.lower().startswith(_RESERVED_HEADER_PREFIX):
                raise ConnectorError(f"{header} is set by the connection itself; use another header.")
            if not value or any(c in value for c in "\r\n"):
                raise ConnectorError("Give the header its value.")
            return cls(kind="header", header=header, value=value)
        raise ConnectorError("Choose how the connector signs in.")

    @classmethod
    def load(cls, stored: Dict[str, Any]) -> "SignIn":
        kind = stored.get("kind")
        if kind == "bearer":
            return cls(kind="bearer", token=str(stored.get("token") or ""))
        if kind == "header":
            return cls(kind="header", header=str(stored.get("header") or ""), value=str(stored.get("value") or ""))
        if kind == "oauth":
            oauth = stored.get("oauth")
            return cls(kind="oauth", oauth=dict(oauth) if isinstance(oauth, dict) else {})
        return cls()

    def dump(self) -> Dict[str, Any]:
        kept: Dict[str, Any] = {"kind": self.kind, "token": self.token, "header": self.header, "value": self.value}
        if self.kind == "oauth":
            kept["oauth"] = dict(self.oauth)
        return kept

    def public(self) -> Dict[str, str]:
        """What may be shown or kept in plain text: never the token or value."""
        return {"kind": self.kind, **({"header": self.header} if self.kind == "header" else {})}

    def headers(self) -> Dict[str, str]:
        if self.kind == "bearer":
            return {"Authorization": f"Bearer {self.token}"}
        if self.kind == "header":
            return {self.header: self.value}
        return {}


@dataclass
class Discovery:
    """What a server said about itself, and its tools as read."""

    transport: Transport
    server: Dict[str, Any]
    instructions: Optional[str]
    tools: List["Tool"]


def _policy() -> NetPolicy:
    # A connector may reach the owner's own network (a local MCP server),
    # never OpenCompany's own ports or cloud metadata.
    return NetPolicy(allow_private_network=True, blocked_local_ports=own_ports_from_env(), local_addresses=local_addresses())


async def check_server(url: str) -> str:
    """Whether a connector may connect to ``url``; returns its host, or raises
    ``ConnectorError`` saying why not."""
    try:
        parts = urlsplit(url.strip())
        port = parts.port
    except ValueError:
        raise ConnectorError("That isn't a valid URL.") from None
    scheme = (parts.scheme or "").lower()
    host = (parts.hostname or "").lower()
    if scheme not in ("http", "https") or not host:
        raise ConnectorError("Give the server's full URL, starting with https://.")
    if parts.username or parts.password:
        raise ConnectorError("Put the sign-in under Sign-in, not in the URL.")
    port = port or (443 if scheme == "https" else 80)
    policy = _policy()
    reason = host_block_reason(host, policy)
    if reason:
        raise ConnectorError(f"{host} can't be used: {reason}.")
    literal = literal_ip(host)
    addresses = [literal] if literal is not None else await _resolve(host, port)
    for address in addresses:
        reason = address_block_reason(address, port, policy)
        if reason:
            raise ConnectorError(f"{host} can't be used: {reason}.")
    if scheme == "http" and not all(is_local_network(address, policy) for address in addresses):
        raise ConnectorError("Use https:// for a server on the internet: plain http would send its sign-in unencrypted.")
    return host


async def _resolve(host: str, port: int) -> List[Any]:
    try:
        infos = await asyncio.get_running_loop().getaddrinfo(host, port, type=socket.SOCK_STREAM)
    except (socket.gaierror, UnicodeError):
        raise ConnectorError(f"Couldn't find {host}. Check the URL.") from None
    found = []
    for info in infos:
        try:
            found.append(ipaddress.ip_address(str(info[4][0]).split("%", 1)[0]))
        except ValueError:
            continue
    if not found:
        raise ConnectorError(f"Couldn't find {host}. Check the URL.")
    return found


async def _check_request(request: httpx2.Request) -> None:
    await check_server(str(request.url))


class _Answered:
    """The error status the server gave the latest message a connection sent
    it, or None while that message has no answer or a good one.

    Only a POST counts. Messages go as POSTs; the stream a connection also
    opens (GET) and the request that ends its session (DELETE) are refused
    by many servers that work, and a sign-in's own requests to find its
    authorization server are GETs that often find nothing."""

    status: Optional[int] = None

    async def sent(self, request: httpx2.Request) -> None:
        if request.method == "POST":
            self.status = None

    async def note(self, response: httpx2.Response) -> None:
        if response.request.method == "POST" and response.status_code >= 300:
            self.status = response.status_code


def http_client(
    headers: Dict[str, str],
    *,
    transport: Optional[httpx2.AsyncBaseTransport],
    auth: Optional[httpx2.Auth] = None,
    timeout: Any = None,
    answered: Optional[_Answered] = None,
) -> httpx2.AsyncClient:
    """A connector's httpx2 client: redirects off, and every request it
    sends (the OAuth sign-in's included) checked first. ``transport``
    replaces the network (tests); ``answered`` keeps the error status its
    latest message was given."""
    return httpx2.AsyncClient(
        headers=headers,
        timeout=timeout or httpx2.Timeout(TIMEOUT_S, read=CALL_TIMEOUT_S),
        auth=auth,
        follow_redirects=False,
        transport=transport,
        event_hooks={
            "request": [_check_request, *([answered.sent] if answered is not None else [])],
            "response": [answered.note] if answered is not None else [],
        },
    )


@asynccontextmanager
async def open_session(
    url: str,
    sign_in: SignIn,
    transport: Transport,
    *,
    http_transport: Optional[httpx2.AsyncBaseTransport] = None,
    auth: Optional[httpx2.Auth] = None,
) -> AsyncIterator["Client"]:
    """The SDK's client, connected to the server. ``auth`` signs in with
    OAuth; ``http_transport`` replaces the network (tests). A failure, while
    connecting or in what the caller does with the client, is raised as a
    ``ConnectorError`` in words for the owner (``failure``)."""
    from mcp import Client
    from mcp.client.sse import sse_client
    from mcp.client.streamable_http import streamable_http_client
    from mcp.types import Implementation

    from core.approot import app_version

    answered = _Answered()
    options: Dict[str, Any] = {
        "read_timeout_seconds": TIMEOUT_S,
        "client_info": Implementation(name="OpenCompany", version=app_version()),
        # See the module docstring; each call opens its own connection, so
        # there is nothing for the SDK's response cache to serve either.
        "validate_tool_results": False,
        "cache": None,
    }
    try:
        if transport == "streamable_http":
            async with http_client(sign_in.headers(), transport=http_transport, auth=auth, answered=answered) as http:
                async with Client(streamable_http_client(url, http_client=http), **options) as client:
                    yield client
            return

        def factory(headers=None, timeout=None, auth=None) -> httpx2.AsyncClient:
            # The SDK's own factory follows redirects.
            return http_client(headers or {}, transport=http_transport, auth=auth, timeout=timeout, answered=answered)

        stream = sse_client(
            url, headers=sign_in.headers(), timeout=TIMEOUT_S, sse_read_timeout=CALL_TIMEOUT_S, httpx_client_factory=factory, auth=auth
        )
        # The SSE transport belongs to the session-based revisions.
        async with Client(stream, mode="legacy", **options) as client:
            yield client
    except Exception as exc:  # noqa: BLE001 - put into words for the owner
        raise failure(exc, urlsplit(url).hostname or url, answered.status) from None


async def list_tools(client: "Client") -> List["Tool"]:
    """Every page of the server's tools, up to ``MAX_TOOLS``."""
    tools: List["Tool"] = []
    cursor: Optional[str] = None
    while len(tools) < MAX_TOOLS:
        page = await client.list_tools(cursor=cursor)
        tools.extend(page.tools)
        cursor = page.next_cursor
        if not cursor:
            break
    return tools[:MAX_TOOLS]


async def read_server(
    url: str,
    sign_in: SignIn,
    transport: Transport,
    *,
    http_transport: Optional[httpx2.AsyncBaseTransport] = None,
    auth: Optional[httpx2.Auth] = None,
) -> Discovery:
    """Connect over ``transport`` and read what the server offers."""
    async with open_session(url, sign_in, transport, http_transport=http_transport, auth=auth) as client:
        tools = await list_tools(client)
        # A server need not say who it is in the 2026-07-28 revision.
        server, instructions = client.server_info, client.instructions
    return Discovery(
        transport=transport,
        server={"name": server.name, "title": server.title, "version": server.version} if server is not None else {},
        instructions=(instructions or None),
        tools=tools,
    )


async def discover(
    url: str, sign_in: SignIn, *, http_transport: Optional[httpx2.AsyncBaseTransport] = None, auth: Optional[httpx2.Auth] = None
) -> Discovery:
    """A new connector's first read: streamable HTTP, else the older SSE
    transport, within ``DISCOVER_S`` in all. Raises ``ConnectorError`` with
    the first transport's failure."""
    host = await check_server(url)
    first: Optional[BaseException] = None
    try:
        async with asyncio.timeout(DISCOVER_S):
            for transport in TRANSPORTS:
                try:
                    return await read_server(url, sign_in, transport, http_transport=http_transport, auth=auth)
                except Exception as exc:  # noqa: BLE001 - described below, in words for the owner
                    first = first or exc
    except TimeoutError as exc:
        first = first or exc
    raise ConnectorError(describe(first, host))


async def read_again(
    url: str,
    sign_in: SignIn,
    transport: Transport,
    *,
    http_transport: Optional[httpx2.AsyncBaseTransport] = None,
    auth: Optional[httpx2.Auth] = None,
) -> Discovery:
    """Read a saved connector's server again (Test, Refresh), within
    ``DISCOVER_S``."""
    host = await check_server(url)
    try:
        async with asyncio.timeout(DISCOVER_S):
            return await read_server(url, sign_in, transport, http_transport=http_transport, auth=auth)
    except Exception as exc:  # noqa: BLE001 - described below, in words for the owner
        raise failure(exc, host) from None


@dataclass
class CallResult:
    """What a tool answered: its text for the model, its structured result
    when it gave one (an object; any JSON value from a server that speaks
    2026-07-28), and whether it says the call failed."""

    text: str
    structured: Any
    is_error: bool


def check_arguments(schema: Dict[str, Any], arguments: Dict[str, Any]) -> None:
    """Refuse arguments the tool's input schema does not accept. Its
    ``$ref``s resolve inside the schema only (an empty registry)."""
    from jsonschema import ValidationError
    from jsonschema.validators import validator_for
    from referencing import Registry
    from referencing.exceptions import Unresolvable

    try:
        validator_for(schema)(schema, registry=Registry()).validate(arguments)
    except ValidationError as exc:
        raise ConnectorError(f"The arguments don't fit the tool: {exc.message}") from None
    except Unresolvable:
        raise ConnectorError("The tool's inputs refer to a schema it doesn't include, so they can't be checked.") from None


def result_text(result: "CallToolResult") -> str:
    """A tool's answer as text for the model: its text parts, and a line
    naming each other part."""
    parts: List[str] = []
    for block in result.content:
        if block.type == "text":
            parts.append(block.text)
        elif block.type == "resource" and getattr(block.resource, "text", None) is not None:
            parts.append(block.resource.text)
        elif block.type == "resource_link":
            parts.append(f"[{block.name}: {block.uri}]")
        else:
            parts.append(f"[{block.type} not shown]")
    return "\n".join(parts)


async def call_tool(
    url: str,
    sign_in: SignIn,
    transport: Transport,
    name: str,
    arguments: Dict[str, Any],
    *,
    http_transport: Optional[httpx2.AsyncBaseTransport] = None,
    auth: Optional[httpx2.Auth] = None,
) -> CallResult:
    """Call one of the server's tools, within ``CALL_TIMEOUT_S``. The result
    is not checked against an output schema (see the module docstring)."""
    host = await check_server(url)
    try:
        async with asyncio.timeout(CALL_TIMEOUT_S):
            async with open_session(url, sign_in, transport, http_transport=http_transport, auth=auth) as client:
                result = await client.call_tool(name, arguments, read_timeout_seconds=CALL_TIMEOUT_S)
    except Exception as exc:  # noqa: BLE001 - described below, in words for the owner
        raise failure(exc, host) from None
    return CallResult(text=result_text(result), structured=result.structured_content, is_error=bool(result.is_error))


def failure(exc: BaseException, host: str, status: Optional[int] = None) -> ConnectorError:
    """The error to raise for a failed connection: one of ours as it was
    raised (a sign-in only the owner can redo stays ``SignInNeeded``), any
    other in words for the owner. ``status``: see ``describe``."""
    while isinstance(exc, BaseExceptionGroup) and exc.exceptions:
        exc = exc.exceptions[0]
    return exc if isinstance(exc, ConnectorError) else ConnectorError(describe(exc, host, status))


#: What the SDK's streamable transport says in place of an answer that was
#: no JSON-RPC message (the POST handler in mcp/client/streamable_http.py):
#: an error status with no JSON-RPC body, a redirect it did not follow, a
#: body of another kind. The status, or the last line of ``describe``, says
#: more to the owner than these do.
_STAND_INS = frozenset({"Not Found", "Session terminated", "Server returned an error response"})
_STAND_IN_STARTS = ("Redirect to ", "Unexpected content type", "Failed to parse JSON response")


def _server_said(exc: Optional[BaseException]) -> Optional[str]:
    """The server's own JSON-RPC error message, or None when ``exc`` is not
    one: a timeout, or the SDK's stand-in for an answer it could not read."""
    from mcp.shared.exceptions import MCPError, RequestTimeoutError

    if not isinstance(exc, MCPError) or isinstance(exc, RequestTimeoutError):
        return None
    message = exc.error.message
    if message in _STAND_INS or message.startswith(_STAND_IN_STARTS):
        return None
    return message


def describe(exc: Optional[BaseException], host: str, status: Optional[int] = None) -> str:
    """A failure to reach or read a server, in words for the owner.
    ``status`` is the error status the server gave the latest message of the
    connection that failed (``_Answered``), when it gave one. A refused
    sign-in is named first; then the server's own words, which it may send
    with an error status; then the status; then what the failure was."""
    from mcp.client.auth import OAuthFlowError
    from mcp.shared.exceptions import RequestTimeoutError

    while isinstance(exc, BaseExceptionGroup) and exc.exceptions:
        exc = exc.exceptions[0]
    if isinstance(exc, ConnectorError):
        return str(exc)
    if isinstance(exc, OAuthFlowError):
        return f"Signing in to {host} failed: {exc}"
    if isinstance(exc, httpx2.HTTPStatusError):
        status = exc.response.status_code
    if status in (401, 403):
        return f"{host} refused the sign-in (HTTP {status}). Check the token or header."
    said = _server_said(exc)
    if said is not None:
        return f"{host} refused the request: {said}"
    if status is not None and status >= 300:
        if status == 404:
            return f"{host} has no MCP server at that address (HTTP 404). Check the URL's path."
        if status < 400:
            return f"{host} sent the connection elsewhere (HTTP {status}). Use the address it points to."
        return f"{host} answered with an error (HTTP {status})."
    if isinstance(exc, (httpx2.TimeoutException, TimeoutError, RequestTimeoutError)):
        return f"{host} didn't answer in time."
    if isinstance(exc, httpx2.ConnectError):
        return f"Couldn't connect to {host}. Check that the server is running."
    return f"{host} didn't answer as an MCP server."


def snapshot(tool: "Tool") -> Dict[str, Any]:
    """A tool as kept: what the server said about it."""
    annotations = tool.annotations
    return {
        "name": tool.name,
        "title": tool.title or (annotations.title if annotations else None),
        "description": (tool.description or "")[:MAX_DESCRIPTION],
        "input_schema": tool.input_schema,
        "read_only": bool(annotations and annotations.read_only_hint is True),
    }


def call_name(slug: str, tool: str) -> str:
    """How an employee calls ``tool`` of the connector ``slug``."""
    return f"{slug}{SEPARATOR}{tool}"


def unusable_reason(slug: str, tool: Dict[str, Any], taken: set) -> Optional[str]:
    """Why no model could call this tool, or None."""
    from jsonschema import SchemaError
    from jsonschema.validators import validator_for

    name = tool.get("name") or ""
    if name in taken:
        return "Another tool on this server has the same name."
    if not TOOL_NAME.match(call_name(slug, name)):
        return "Its name is too long, or has characters a model can't use."
    schema = tool.get("input_schema")
    if not isinstance(schema, dict) or schema.get("type") != "object":
        return "Its inputs aren't described as an object."
    try:
        validator_for(schema).check_schema(schema)
    except SchemaError:
        return "Its inputs aren't valid JSON Schema."
    if _refers_elsewhere(schema):
        return "Its inputs refer to another document."
    return None


def _refers_elsewhere(schema: Any) -> bool:
    """Whether a ``$ref`` in ``schema`` names something outside it."""
    if isinstance(schema, dict):
        ref = schema.get("$ref")
        if isinstance(ref, str) and not ref.startswith("#"):
            return True
        return any(_refers_elsewhere(value) for value in schema.values())
    if isinstance(schema, list):
        return any(_refers_elsewhere(value) for value in schema)
    return False


def snapshots(slug: str, tools: List["Tool"]) -> List[Dict[str, Any]]:
    """The tools as kept, each saying whether it can be used and why not."""
    out: List[Dict[str, Any]] = []
    taken: set = set()
    for tool in tools:
        item = snapshot(tool)
        reason = unusable_reason(slug, item, taken)
        taken.add(item["name"])
        out.append({**item, "usable": reason is None, "reason": reason})
    return out


def changes(before: List[Dict[str, Any]], after: List[Dict[str, Any]]) -> Dict[str, List[str]]:
    """What a refresh found: tools added, removed, or changed in any way."""
    old = {tool["name"]: tool for tool in before}
    new = {tool["name"]: tool for tool in after}
    return {
        "added": [name for name in new if name not in old],
        "removed": [name for name in old if name not in new],
        "changed": [name for name in new if name in old and new[name] != old[name]],
    }


__all__ = [
    "CALL_TIMEOUT_S",
    "CallResult",
    "ConnectorError",
    "Discovery",
    "SEPARATOR",
    "SignIn",
    "Transport",
    "call_name",
    "call_tool",
    "changes",
    "check_arguments",
    "check_server",
    "describe",
    "discover",
    "failure",
    "http_client",
    "open_session",
    "read_again",
    "snapshots",
]
