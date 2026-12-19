"""The MCP endpoint: the SDK's server carrying the tools, behind the access-key
check.

``get_app()`` builds, on first use, the ASGI app main.py serves at
``MCP_PATH``. This is the only module of the package that imports the MCP SDK.

Every request must carry an access key (``Authorization: Bearer <key>``; one
in the URL is never read). The key names who the request acts as and which
product sends it (``keys.py``), and the tools find that caller through a
context variable set for the request. A key opens nothing once its owner is
no longer someone the app would admit (``_admitted``). A request that a web
page of another origin sends is refused before that, by the rule the app's
own sockets use (``services/authz/ws_session.py``), although such a page
holds no key. A key that opens nothing is logged once in a while per
address, not once per request: anyone can send them.

The server keeps no session. Each request stands alone, in the 2026-07-28
revision of the protocol and in the earlier ones (``stateless_http``), so a
restart never strands a connected product. The SDK's own Host check, which
admits only this machine's names, is off: a reverse proxy names any host,
and the key guards every request.
"""

from __future__ import annotations

import contextvars
from typing import Annotated, Any, Awaitable, Dict, Optional

from pydantic import Field
from starlette.requests import Request
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Receive, Scope, Send

from core.logging import get_logger
from core.rate_limit import SlidingWindowLimiter
from services.mcp_server import MCP_PATH
from services.mcp_server.config import keys_setting
from services.mcp_server.keys import AccessKey, AccessKeyStore
from services.mcp_server.tools import Caller, EmployeeTools, ToolRefused

logger = get_logger(__name__)

#: What a connected product's model is told about this server.
INSTRUCTIONS = (
    "OpenCompany is where the owner's AI employees work. Call list_employees to see who you can talk to, "
    "send_message to give one of them a task or a question, get_reply to wait for an answer that takes longer, "
    "and get_conversation to read what was said before. You speak as the owner, and your messages show in the "
    "owner's chat with that employee. You cannot approve what an employee holds for the owner's approval, start "
    "or stop an employee, or change the team: the owner does that in OpenCompany."
)

_NEEDS_KEY = "This server needs an access key. Make one in OpenCompany's Settings and send it as: Authorization: Bearer <key>"

#: How a tool's ``employee`` argument is described. At module level: the SDK
#: reads a tool's annotations as text and resolves the names in them here.
_EMPLOYEE = Field(description="The employee's id or name, as list_employees gives them.")

# Who the request being handled acts as.
_caller: contextvars.ContextVar[Optional[Caller]] = contextvars.ContextVar("opencompany_mcp_caller", default=None)


def _require_caller() -> Caller:
    caller = _caller.get()
    if caller is None:
        raise RuntimeError("An MCP tool ran without a caller: the access-key check was bypassed.")
    return caller


def _bearer(request: Request) -> Optional[str]:
    """The key a request presents in its Authorization header, if any."""
    scheme, _, value = (request.headers.get("authorization") or "").partition(" ")
    return value.strip() or None if scheme.lower() == "bearer" else None


async def _admitted(owner_id: str) -> bool:
    """Whether the app would admit a key's owner now: with login off, the
    one owner every visitor is; with it on, an account that exists and is
    active. A key made under the other setting, or by an account since
    switched off, opens nothing, because no one who can sign in would see
    it in Settings to remove it."""
    from constants import OWNER_PRINCIPAL_ID
    from core.container import container

    if (getattr(container.settings(), "vite_auth_enabled", None) or "").lower() == "false":
        return owner_id == OWNER_PRINCIPAL_ID
    return await container.user_auth_service().get_active_user(owner_id) is not None


# One log line per address and window for keys that open nothing.
_refusals: Optional[SlidingWindowLimiter] = None


def _log_refused(request: Request, reason: str) -> None:
    global _refusals
    if _refusals is None:
        _refusals = SlidingWindowLimiter(max_events=1, window_seconds=keys_setting("refusal_log_every_s"))
    address = request.client.host if request.client else "unknown"
    if _refusals.hit(address):
        logger.warning("An MCP request presented a key that opens nothing", reason=reason, address=address)


async def _presented_key(request: Request) -> Optional[AccessKey]:
    """The key a request presents, when it is one of ours and its owner is
    still admitted."""
    from core.container import container

    presented = _bearer(request)
    if presented is None:
        return None
    key = await AccessKeyStore(container.database()).verify(presented)
    if key is None:
        _log_refused(request, "unknown_key")
        return None
    if not await _admitted(key.owner_id):
        _log_refused(request, "owner_not_admitted")
        return None
    return key


class _AccessKeyMiddleware:
    """Refuse a request from another origin's page, then one without a key;
    name the caller for the rest."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        from core.container import container
        from services.authz.ws_session import is_allowed_ws_origin

        request = Request(scope)
        allowed = getattr(container.settings(), "cors_origins", None) or ()
        if not is_allowed_ws_origin(request.headers.get("origin"), request.headers.get("host"), allowed):
            await JSONResponse({"error": "origin_not_allowed"}, status_code=403)(scope, receive, send)
            return
        key = await _presented_key(request)
        if key is None:
            challenge = 'Bearer realm="OpenCompany"' + (', error="invalid_token"' if _bearer(request) else "")
            refusal = JSONResponse(
                {"error": "invalid_token", "error_description": _NEEDS_KEY}, status_code=401, headers={"WWW-Authenticate": challenge}
            )
            await refusal(scope, receive, send)
            return
        token = _caller.set(Caller(owner_id=key.owner_id, product=key.name))
        try:
            await self.app(scope, receive, send)
        finally:
            _caller.reset(token)


def _tools() -> EmployeeTools:
    from core.container import container

    return EmployeeTools(container.database(), container.auth_service())


def _build_server() -> Any:
    """The SDK's server with the four tools on it."""
    from mcp.server.mcpserver import MCPServer
    from mcp.server.mcpserver.exceptions import ToolError
    from mcp.types import ToolAnnotations

    from core.approot import app_version

    server = MCPServer(
        name="opencompany",
        title="OpenCompany",
        instructions=INSTRUCTIONS,
        version=app_version(),
        # The app configures logging; the SDK must not.
        log_level=None,
        # The tool list never changes, so there is nothing to subscribe to.
        subscriptions=False,
    )

    async def answer(call: Awaitable[Dict[str, Any]]) -> Dict[str, Any]:
        """A tool's result, or its refusal as the words the product's model reads."""
        try:
            return await call
        except ToolRefused as exc:
            raise ToolError(str(exc)) from None

    reads = ToolAnnotations(read_only_hint=True, destructive_hint=False, idempotent_hint=True, open_world_hint=False)
    # An employee may act on the world for it (send mail, book, post), so the
    # call is open-world; it destroys nothing and is not safe to repeat.
    sends = ToolAnnotations(read_only_hint=False, destructive_hint=False, idempotent_hint=False, open_world_hint=True)

    @server.tool(title="List employees", annotations=reads)
    async def list_employees() -> Dict[str, Any]:
        """The owner's AI employees you can talk to: each one's id, name, role, whether they are working, and what
        they are doing. Call this first to learn an employee's id."""
        return await answer(_tools().list_employees(_require_caller()))

    @server.tool(title="Send a message to an employee", annotations=sends)
    async def send_message(
        employee: Annotated[str, _EMPLOYEE],
        message: Annotated[str, Field(description="What to tell or ask the employee, in plain words.")],
    ) -> Dict[str, Any]:
        """Send one of the owner's AI employees a message, as the owner, and wait for the answer. The result's status
        says how it went: "answered" carries the reply; "working" means the employee needs longer, so pass its run_id
        to get_reply; "busy" means the employee is still answering an earlier message and this one was not sent;
        "queued" means the employee is paused and will answer once the owner resumes them. An employee may hold what
        it wants to send or pay for the owner's approval, which only the owner gives, in OpenCompany."""
        return await answer(_tools().send_message(_require_caller(), employee, message))

    @server.tool(title="Get an employee's reply", annotations=reads)
    async def get_reply(
        run_id: Annotated[str, Field(description="The run_id that send_message returned.")],
    ) -> Dict[str, Any]:
        """Wait for the answer to a message sent earlier with send_message. Returns the reply once it is ready, or
        status "working" again when the employee is still at it."""
        return await answer(_tools().get_reply(_require_caller(), run_id))

    @server.tool(title="Read a conversation", annotations=reads)
    async def get_conversation(
        employee: Annotated[str, _EMPLOYEE],
        limit: Annotated[Optional[int], Field(description="How many of the latest messages to return.", ge=1)] = None,
    ) -> Dict[str, Any]:
        """The latest messages between the owner and one employee, oldest first, each saying who wrote it and when.
        Use it to read what an employee posted after its reply, or what was said before you joined."""
        return await answer(_tools().get_conversation(_require_caller(), employee, limit))

    return server


_app: Optional[Any] = None


def get_app() -> Any:
    """The ASGI app to serve at ``MCP_PATH``; the same one on every call. Its
    lifespan (the SDK's session manager) must be entered by whoever serves it."""
    global _app
    if _app is None:
        from mcp.server.transport_security import TransportSecuritySettings

        app = _build_server().streamable_http_app(
            streamable_http_path=MCP_PATH,
            stateless_http=True,
            transport_security=TransportSecuritySettings(enable_dns_rebinding_protection=False),
        )
        app.add_middleware(_AccessKeyMiddleware)
        _app = app
    return _app


def _reset_for_tests() -> None:  # pragma: no cover
    """Forget the app, so a test builds its own. ONLY use in tests."""
    global _app, _refusals
    _app = None
    _refusals = None


__all__ = ["INSTRUCTIONS", "get_app"]
