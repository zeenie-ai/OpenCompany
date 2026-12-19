"""OpenCompany MCP server (VSCode pattern, no custom IPC).

Hosts an MCP server (the official SDK's ``MCPServer``) as an ASGI sub-app
at ``/mcp/ide``. Claude reaches it through
the ``--mcp-config`` entry the provider puts on its argv (URL + bearer);
the IDE lockfile written by ``lockfile.py`` is used only by the generic
``AICliSession`` path. Each session
gets a per-batch bearer token; the middleware validates it and binds the
matching ``BatchContext`` into a contextvar so tool implementations can
scope to the calling session's workspace_dir / connected_skill_names /
allowed_credentials without explicit plumbing.

It serves the session-based revisions of the protocol only (up to
2025-11-25), although the SDK also speaks 2026-07-28. A tool call's
identity is the connection's ``Mcp-Session-Id`` with the request's id
(``workflow_tools.authenticated_tool_config``): a retried request keeps its
receipt, and a CLI that restarted starts a new session, so its request ids
cannot be taken for the old ones. The 2026-07-28 revision has no session,
so ``server/discover`` answers with the session-based versions (a client
that speaks both then opens a session with ``initialize``), and a tool call
that arrives in that revision anyway is refused with the versions served.
This is the only module here that imports the SDK.

Infrastructure tools (registered in :func:`_build_tools`, mirroring
Claude Code's progressive-disclosure pattern):
  - ``getWorkspaceFiles`` — glob/read inside the batch's workspace_dir
  - ``listSkills`` — metadata for skills connected to the parent agent
  - ``getSkill`` — load a connected skill (instructions + resource manifest)
  - ``readSkillResource`` / ``searchSkillResource`` — page through or
    search a loaded skill's declared resources
  - ``getCredential`` — gated by per-batch allowlist
  - ``broadcastLog`` — write to OpenCompany Terminal tab

The server module exposes:
  - :func:`get_mcp_app` — Starlette/ASGI sub-app for ``app.mount(...)``
  - :func:`register_batch` / :func:`unregister_batch` — `AICliService`
    calls these around `run_batch()` to register/expire tokens
  - :class:`BatchContext` — scoping data attached to each token

Tools deferred to v2: ``getDiagnostics``, ``executeCode``.
"""

from __future__ import annotations

import contextvars
import secrets
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Awaitable, Callable, Dict, List, Optional, Set

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import JSONResponse, Response

from core.logging import get_logger
from services.tool_identity import ensure_unique_tool_names

logger = get_logger(__name__)


# ---------------------------------------------------------------------------
# BatchContext + token registry
# ---------------------------------------------------------------------------


@dataclass
class BatchContext:
    """Scoping data attached to one batch's bearer token.

    Populated at ``AICliService.run_batch()`` entry; deregistered in the
    ``finally`` block. Tools dereference the calling batch via the
    bearer token in `Authorization` header.
    """

    workflow_id: str
    node_id: str
    workspace_dir: Path
    execution_id: Optional[str] = None
    user_id: str = "owner"
    connected_skill_names: Set[str] = field(default_factory=set)
    connected_skill_descriptors: List[Dict[str, Any]] = field(default_factory=list)
    allowed_credentials: Set[str] = field(default_factory=set)
    # Connected ``input-tools`` nodes (entries from
    # ``services.plugin.edge_walker.collect_agent_connections``). Each
    # dict: ``{node_id, node_type, label, parameters, ...}``. Each entry
    # is exposed as its own ``mcp__opencompany__<name>`` tool (see
    # ``workflow_tools``) so the CLI agent sees the same tool surface the
    # AI Agent does.
    connected_tools: List[Dict[str, Any]] = field(default_factory=list)
    # Optional broadcaster for `broadcastLog`. Lazily resolved from the
    # global container if None.
    broadcaster: Optional[Any] = None


# Token -> BatchContext registry. Lives in-memory only; tokens never
# touch disk or the credentials.db.
_active_tokens: Dict[str, BatchContext] = {}
_UNSET = object()


def issue_token() -> str:
    """Mint a new bearer token (32 bytes hex)."""
    return secrets.token_hex(32)


def _validate_connected_tool_names(connected_tools: List[Dict[str, Any]]) -> None:
    """Reject ambiguous canonical names within one CLI agent surface."""
    from services.cli_agent.workflow_tools import _connected_tool_name

    ensure_unique_tool_names(
        {
            "name": _connected_tool_name(tool),
            "node_id": tool.get("node_id") or "",
            "label": tool.get("label") or tool["node_type"],
        }
        for tool in connected_tools
        if tool.get("node_type")
    )


def register_batch(token: str, ctx: BatchContext) -> None:
    """Register a batch's auth token + expose its connected workflow
    tools on the MCP server. Idempotent on identical context."""
    if token in _active_tokens:
        existing = _active_tokens[token]
        if existing is not ctx:
            raise ValueError("Token collision in MCP server batch registry")
        return
    # Validate before either the bearer-token registry or the MCP server's global
    # tool registry changes.  The MCP handler dispatches by node_type, so two
    # physical nodes of the same effective name would otherwise select the
    # first one silently.
    _validate_connected_tool_names(ctx.connected_tools)
    from services.cli_agent.workflow_tools import _connected_tool_name

    tool_names = [_connected_tool_name(t) for t in ctx.connected_tools]
    logger.info(
        "[CC-Agent MCP register_batch] node=%s wf=%s token=%s... " "skills=%d tools=%d creds=%d %s",
        ctx.node_id,
        ctx.workflow_id,
        token[:8],
        len(ctx.connected_skill_names),
        len(ctx.connected_tools),
        len(ctx.allowed_credentials),
        f"tools={tool_names}" if tool_names else "(no tools wired)",
    )
    # Per-batch workflow-tool exposure lives in workflow_tools.py.
    from services.cli_agent.workflow_tools import expose_workflow_tools

    # Schema compatibility is checked before the bearer token becomes
    # callable. A conflicting global tool name must leave no half-
    # registered batch behind.
    expose_workflow_tools(ctx.connected_tools)
    _active_tokens[token] = ctx


def unregister_batch(token: str) -> None:
    """Drop a batch's token + un-expose its tools when the refcount
    hits zero. Safe to call twice."""
    ctx = _active_tokens.pop(token, None)
    if ctx is None:
        return
    logger.debug("[CC-Agent MCP] unregistered batch token=%s...", token[:8])
    from services.cli_agent.workflow_tools import unexpose_workflow_tools

    unexpose_workflow_tools(ctx.connected_tools)


def lookup_batch(token: str) -> Optional[BatchContext]:
    return _active_tokens.get(token)


def rebind_batch(
    token: str,
    *,
    workflow_id: Optional[str] = None,
    node_id: Optional[str] = None,
    execution_id: Any = _UNSET,
    broadcaster: Any = _UNSET,
    connected_tools: Optional[List[Dict[str, Any]]] = None,
    connected_skill_names: Optional[Set[str]] = None,
    connected_skill_descriptors: Optional[List[Dict[str, Any]]] = None,
    allowed_credentials: Optional[Set[str]] = None,
    workspace_dir: Optional[Path] = None,
) -> Optional[BatchContext]:
    """In-place rebind of an existing batch's surface.

    Used by :class:`ClaudeSessionPool` on warm-subprocess reuse:
    claude bakes the bearer token into its argv at spawn time (via
    ``--mcp-config``), so a warm subprocess keeps hitting the SAME
    token across batches. If the operator disconnects a tool between
    batches, the bearer-token's :class:`BatchContext` must be updated
    in place — otherwise the per-handler scope check in
    ``workflow_tools._build_handler`` still sees the stale
    ``connected_tools`` and lets disconnected tools fire.

    For ``connected_tools``: refcount diff is applied to the MCP server — any
    node_type that's in the OLD list but not the new gets one
    :func:`unexpose_workflow_tools` decrement (may remove the tool
    from the server when its refcount hits zero); any node_type that's
    new gets one :func:`expose_workflow_tools` increment. Tools that
    survive in both lists are left alone but their ``parameters`` /
    ``label`` fields are refreshed via the in-place list assignment.

    Returns the rebound context, or ``None`` if the token is unknown.
    """
    ctx = _active_tokens.get(token)
    if ctx is None:
        return None
    # Rebinding is transactional from the caller's perspective: an invalid
    # tool surface must not partially refresh identity, credentials, or MCP
    # refcounts on the warm process's persistent context.
    if connected_tools is not None:
        _validate_connected_tool_names(connected_tools)
    if workflow_id is not None:
        ctx.workflow_id = workflow_id
    if node_id is not None:
        ctx.node_id = node_id
    if execution_id is not _UNSET:
        ctx.execution_id = execution_id
    if broadcaster is not _UNSET:
        ctx.broadcaster = broadcaster
    if connected_tools is not None:
        from services.cli_agent.workflow_tools import (
            _connected_tool_name,
            expose_workflow_tools,
            unexpose_workflow_tools,
        )

        old_by_name = {
            _connected_tool_name(t): t
            for t in ctx.connected_tools
            if _connected_tool_name(t)
        }
        new_by_name = {
            _connected_tool_name(t): t
            for t in connected_tools
            if _connected_tool_name(t)
        }
        added = [v for k, v in new_by_name.items() if k not in old_by_name]
        removed = [v for k, v in old_by_name.items() if k not in new_by_name]
        if removed:
            unexpose_workflow_tools(removed)
        if added:
            expose_workflow_tools(added)
        ctx.connected_tools = list(connected_tools)
        logger.info(
            "[CC-Agent MCP rebind_batch] node=%s wf=%s token=%s... " "+%d -%d kept=%d (now %d tools)",
            ctx.node_id,
            ctx.workflow_id,
            token[:8],
            len(added),
            len(removed),
            len(old_by_name.keys() & new_by_name.keys()),
            len(ctx.connected_tools),
        )
    if connected_skill_names is not None:
        ctx.connected_skill_names = set(connected_skill_names)
    if connected_skill_descriptors is not None:
        ctx.connected_skill_descriptors = list(connected_skill_descriptors)
    if allowed_credentials is not None:
        ctx.allowed_credentials = set(allowed_credentials)
    if workspace_dir is not None:
        ctx.workspace_dir = Path(workspace_dir).resolve()
    return ctx


def active_batch_count() -> int:
    return len(_active_tokens)


# ---------------------------------------------------------------------------
# ContextVar — thread/task-local handle to the current batch
# ---------------------------------------------------------------------------

_current_batch: contextvars.ContextVar[Optional[BatchContext]] = contextvars.ContextVar("opencompany_current_batch", default=None)


def _require_batch() -> BatchContext:
    ctx = _current_batch.get()
    if ctx is None:
        raise RuntimeError("MCP tool called without an active batch context. " "This indicates the auth middleware was bypassed.")
    return ctx


# The SDK's context of the tool call being handled (its request, the
# request's id and headers). The SDK hands it to ``call_tool``; the server's
# ``get_context()`` gives it to ``workflow_tools`` for the call's identity.
_current_call: contextvars.ContextVar[Optional[Any]] = contextvars.ContextVar("opencompany_current_mcp_call", default=None)


# Per-batch workflow-tool exposure happens in `_expose_workflow_tools`
# (above). Each connected node lands as its own
# `mcp__opencompany__<node_type>` entry; the SDK infers the inputSchema
# from the typed `params` annotation. The legacy generic wrapper has
# been removed.


# ---------------------------------------------------------------------------
# Auth middleware
# ---------------------------------------------------------------------------


class _BearerAuthMiddleware(BaseHTTPMiddleware):
    """Validate `Authorization: Bearer <token>` against the registry.

    On success: bind the matching `BatchContext` into the contextvar.
    On failure: 401.

    The MCP spec uses MCP-Protocol-Version + Authorization headers; we
    care only about the Bearer here. Health checks under `/healthz`
    bypass auth (they're for dev sanity).
    """

    async def dispatch(  # type: ignore[override]
        self,
        request: Request,
        call_next: Callable[[Request], Awaitable[Response]],
    ) -> Response:
        path = request.url.path
        method = request.method
        if path.endswith("/healthz"):
            return await call_next(request)

        auth = request.headers.get("authorization") or request.headers.get("Authorization")
        token: Optional[str] = None
        if auth and auth.lower().startswith("bearer "):
            token = auth[7:].strip() or None

        if not token:
            ua = request.headers.get("user-agent", "")
            logger.warning(
                "[CC-Agent MCP auth] %s %s -> 401 (no Bearer token; "
                "auth_header=%r ua=%r) — the CLI sent no bearer from its "
                "--mcp-config entry, or is hitting the wrong URL.",
                method,
                path,
                auth,
                ua,
            )
            return JSONResponse(
                {"error": "missing or malformed Authorization header"},
                status_code=401,
            )

        ctx = lookup_batch(token)
        if ctx is None:
            logger.warning(
                "[CC-Agent MCP auth] %s %s -> 401 (token=%s... not in " "active registry — batch may have ended)",
                method,
                path,
                token[:8],
            )
            return JSONResponse(
                {"error": "invalid or expired token"},
                status_code=401,
            )

        logger.info(
            "[CC-Agent MCP auth] %s %s -> OK (node=%s wf=%s token=%s...)",
            method,
            path,
            ctx.node_id,
            ctx.workflow_id,
            token[:8],
        )

        reset_token = _current_batch.set(ctx)
        try:
            return await call_next(request)
        finally:
            _current_batch.reset(reset_token)


# ---------------------------------------------------------------------------
# Tool registration helper — defers the SDK import so module import is cheap
# ---------------------------------------------------------------------------


def _build_tools(mcp: Any) -> None:  # an MCPServer
    """Register the infrastructure tools on the MCP server."""

    @mcp.tool(
        name="getWorkspaceFiles",
        description=(
            "List or read files inside the calling session's per-task git "
            "worktree. Use `read=False` for metadata-only listings; "
            "`read=True` to fetch file contents (capped at 1MB per file)."
        ),
    )
    def get_workspace_files(
        path: str = ".",
        pattern: str = "*",
        read: bool = False,
        max_bytes: int = 1_000_000,
    ) -> Dict[str, Any]:
        ctx = _require_batch()
        try:
            base = ctx.workspace_dir.resolve()
            target = (base / path).resolve()
            # Path-traversal guard
            try:
                target.relative_to(base)
            except ValueError:
                return {
                    "error": "path escapes workspace_dir",
                    "path": str(path),
                }

            if not target.exists():
                return {"files": [], "path": str(path)}

            entries: List[Dict[str, Any]] = []
            if target.is_file():
                files_iter = [target]
            else:
                files_iter = sorted(target.rglob(pattern))

            for p in files_iter:
                if not p.is_file():
                    continue
                try:
                    rel = str(p.relative_to(base))
                    info: Dict[str, Any] = {
                        "path": rel,
                        "size": p.stat().st_size,
                        "mtime": p.stat().st_mtime,
                    }
                    if read and p.stat().st_size <= max_bytes:
                        try:
                            info["content"] = p.read_text(encoding="utf-8", errors="replace")
                        except OSError as exc:
                            info["read_error"] = str(exc)
                    entries.append(info)
                except OSError:
                    continue

                if len(entries) >= 1000:
                    break

            return {"files": entries, "path": str(path)}
        except Exception as exc:  # pragma: no cover — defensive
            logger.exception("[CC-Agent MCP] getWorkspaceFiles failed")
            return {"error": str(exc), "path": str(path)}

    @mcp.tool(
        name="listSkills",
        description=(
            "List skills connected to the parent agent node. Returns "
            "metadata only (~100 tokens per skill). Call `getSkill(name)` "
            "to fetch the full instructions."
        ),
    )
    async def list_skills() -> Dict[str, Any]:
        ctx = _require_batch()
        try:
            from services.skill_loader import get_skill_loader_async

            loader = await get_skill_loader_async()
            registry = loader.get_registry()
            results = []
            for name in sorted(ctx.connected_skill_names):
                meta = registry.get(name)
                if meta is None:
                    continue
                results.append(
                    {
                        "name": meta.name,
                        "description": meta.description,
                        "allowed_tools": list(meta.allowed_tools),
                        "category": (meta.metadata.get("category") if isinstance(meta.metadata, dict) else None),
                    }
                )
            return {"skills": results}
        except Exception as exc:  # pragma: no cover
            logger.exception("[CC-Agent MCP] listSkills failed")
            return {"error": str(exc), "skills": []}

    @mcp.tool(
        name="getSkill",
        description=(
            "Fetch full content for one skill: instructions (markdown), "
            "scripts (executable code samples), and references (extra "
            "docs). The skill must be connected to the parent agent node."
        ),
    )
    async def get_skill(name: str) -> Dict[str, Any]:
        ctx = _require_batch()
        if name not in ctx.connected_skill_names:
            return {
                "error": f"skill {name!r} is not connected to this agent node",
                "name": name,
            }
        try:
            from services.skill_runtime import execute_skill_tool

            descriptors = ctx.connected_skill_descriptors or [
                {"skill_name": item, "node_id": item, "parameters": {}}
                for item in ctx.connected_skill_names
            ]
            return await execute_skill_tool(
                {"action": "load", "skill_name": name},
                {"parameters": {"skill_descriptors": descriptors, "agent_node_id": ctx.node_id},
                 "workflow_id": ctx.workflow_id, "execution_id": ctx.execution_id, "parent_node_id": ctx.node_id,
                 "skill_invocation_source": "native_mcp"},
            )
        except Exception as exc:  # pragma: no cover
            logger.exception("[CC-Agent MCP] getSkill failed for %r", name)
            return {"error": str(exc), "name": name}

    @mcp.tool(name="readSkillResource", description="Read a bounded page of a declared resource from a loaded connected skill.")
    async def read_skill_resource(name: str, path: str, cursor: int = 0, limit: int = 4000) -> Dict[str, Any]:
        ctx = _require_batch()
        try:
            from services.skill_runtime import execute_skill_tool
            descriptors = ctx.connected_skill_descriptors or [{"skill_name": item, "node_id": item, "parameters": {}} for item in ctx.connected_skill_names]
            return await execute_skill_tool(
                {"action": "read_resource", "skill_name": name, "path": path, "cursor": cursor, "limit": limit},
                {"parameters": {"skill_descriptors": descriptors, "agent_node_id": ctx.node_id}, "workflow_id": ctx.workflow_id,
                 "execution_id": ctx.execution_id, "parent_node_id": ctx.node_id, "skill_invocation_source": "native_mcp"},
            )
        except Exception as exc:
            return {"error": str(exc), "name": name, "path": path}

    @mcp.tool(name="searchSkillResource", description="Search a declared text resource in a loaded connected skill and return line-numbered matches.")
    async def search_skill_resource(name: str, path: str, query: str, cursor: int = 0, limit: int = 20) -> Dict[str, Any]:
        ctx = _require_batch()
        try:
            from services.skill_runtime import execute_skill_tool
            descriptors = ctx.connected_skill_descriptors or [{"skill_name": item, "node_id": item, "parameters": {}} for item in ctx.connected_skill_names]
            return await execute_skill_tool(
                {"action": "search_resource", "skill_name": name, "path": path, "query": query, "cursor": cursor, "limit": limit},
                {"parameters": {"skill_descriptors": descriptors, "agent_node_id": ctx.node_id}, "workflow_id": ctx.workflow_id,
                 "execution_id": ctx.execution_id, "parent_node_id": ctx.node_id, "skill_invocation_source": "native_mcp"},
            )
        except Exception as exc:
            return {"error": str(exc), "name": name, "path": path}

    @mcp.tool(
        name="getCredential",
        description=(
            "Fetch a credential by provider name. Only credentials in the "
            "batch's allowlist are returned; everything else returns 403. "
            "Use sparingly — prefer the CLI's own auth where possible."
        ),
    )
    async def get_credential(name: str) -> Dict[str, Any]:
        ctx = _require_batch()
        from services.gateway.routing import GATEWAY_CREDENTIAL_ID

        if name == GATEWAY_CREDENTIAL_ID:
            # Only OpenCompany's own clients spend the gateway key: in an
            # agent's hands it would spend the allowance outside any run.
            return {
                "error": "the OpenCompany Gateway key is never handed out",
                "name": name,
                "status": 403,
            }
        if name not in ctx.allowed_credentials:
            return {
                "error": f"credential {name!r} not in allowlist for this batch",
                "name": name,
                "status": 403,
            }
        try:
            from core.container import container

            auth = container.auth_service()
            value = await auth.get_api_key(name)
            if not value:
                return {
                    "error": f"credential {name!r} not configured",
                    "name": name,
                    "status": 404,
                }
            return {"name": name, "value": value}
        except Exception as exc:  # pragma: no cover
            logger.exception("[CC-Agent MCP] getCredential failed for %r", name)
            return {"error": str(exc), "name": name, "status": 500}

    # Per-batch workflow tools are exposed dynamically on
    # `register_batch` via `_expose_workflow_tools` — each connected
    # node lands as its own `mcp__opencompany__<node_type>` entry. No
    # generic `listOpenCompanyTools` / `callOpenCompanyTool` wrapper.

    @mcp.tool(
        name="broadcastLog",
        description=(
            "Write a log line to the OpenCompany Terminal tab. Use to "
            "surface intermediate progress that would otherwise be lost "
            "between CLI sessions."
        ),
    )
    async def broadcast_log(
        message: str,
        level: str = "info",
        source: Optional[str] = None,
    ) -> Dict[str, Any]:
        ctx = _require_batch()
        if level not in ("debug", "info", "warning", "error"):
            level = "info"
        try:
            broadcaster = ctx.broadcaster
            if broadcaster is None:
                from services.status_broadcaster import get_status_broadcaster

                broadcaster = get_status_broadcaster()
            payload = {
                "source": source or f"mcp:{ctx.node_id}",
                "level": level,
                "message": message[:5000],
            }
            await broadcaster.broadcast_terminal_log(payload)
            return {"success": True}
        except Exception as exc:  # pragma: no cover
            logger.exception("[CC-Agent MCP] broadcastLog failed")
            return {"error": str(exc)}


# ---------------------------------------------------------------------------
# ASGI sub-app factory (mounted in main.py lifespan)
# ---------------------------------------------------------------------------

_app_singleton: Optional[Any] = None  # Starlette app
_mcp_singleton: Optional[Any] = None  # the MCPServer — used by per-batch
# dynamic tool (un)registration.


def get_mcp_app() -> Any:
    """Return the Starlette/ASGI app to mount under `/mcp/ide`.

    Idempotent — multiple calls return the same instance, so the FastAPI
    lifespan can wire it without worrying about duplicate registration.
    """
    global _app_singleton, _mcp_singleton
    if _app_singleton is not None:
        return _app_singleton

    import json

    from mcp.server.mcpserver import MCPServer
    from mcp.server.mcpserver.exceptions import ToolError, UnexpectedToolError
    from mcp.shared.exceptions import MCPError
    from mcp.types import (
        UNSUPPORTED_PROTOCOL_VERSION,
        CallToolResult,
        DiscoverResult,
        RequestParams,
        TextContent,
        UnsupportedProtocolVersionErrorData,
    )
    from mcp.types.version import HANDSHAKE_PROTOCOL_VERSIONS, LATEST_HANDSHAKE_VERSION, MODERN_PROTOCOL_VERSIONS

    from core.approot import app_version

    def _told(name: str, cause: BaseException, words: str) -> ToolError:
        """A failed call as the CLI is told it: with the reason, so the agent
        can correct itself. The SDK keeps the words of a ``ToolError`` and,
        for any other exception, tells the caller only the tool's name. A
        failure nobody anticipated is logged here with its traceback."""
        from services.agent_instances.admission import AdmissionHalted
        from services.plugin.base import NodeUserError

        if not isinstance(cause, (AdmissionHalted, NodeUserError)):
            logger.error("[CC-Agent MCP] tool %s failed unexpectedly", name, exc_info=cause)
        error = ToolError(words)
        error.__cause__ = cause
        return error

    class ScopedMCPServer(MCPServer):
        """The SDK's server, scoped to the calling batch: the tools it lists
        and each tool's schema are that batch's own."""

        def get_context(self) -> Any:
            """The SDK's context of the tool call being handled."""
            context = _current_call.get()
            if context is None:
                raise ValueError("No MCP tool call is being handled")
            return context

        async def list_tools(self):
            tools = await super().list_tools()
            ctx = _current_batch.get()
            if ctx is None:
                return tools  # Internal diagnostics; HTTP requests always authenticate.
            from services.cli_agent.workflow_tools import _connected_tool_name, _entry_input_model
            connected = {_connected_tool_name(entry): entry for entry in ctx.connected_tools}
            visible = []
            for tool in tools:
                entry = connected.get(tool.name)
                if entry is not None:
                    model = _entry_input_model(entry)
                    schema = entry.get("_agent_tool_schema") or (model.model_json_schema() if model else tool.input_schema)
                    visible.append(tool.model_copy(update={"input_schema": schema}))
                elif tool.name in self._infrastructure_tool_names:
                    visible.append(tool)
            return visible

        async def call_tool(self, name: str, arguments: dict[str, Any], context: Any = None):
            version = getattr(context, "protocol_version", None)
            if version in MODERN_PROTOCOL_VERSIONS:
                # No session to tell a retried call from a new one (see the
                # module docstring): say which revisions are served.
                served = list(HANDSHAKE_PROTOCOL_VERSIONS)
                raise MCPError(
                    code=UNSUPPORTED_PROTOCOL_VERSION,
                    message=f"This server speaks MCP {served[0]} to {served[-1]}. Open a session with initialize.",
                    data=UnsupportedProtocolVersionErrorData(supported=served, requested=version).model_dump(mode="json"),
                )
            # The SDK validates its generated signature before invoking the
            # handler. Intercept here so absent required orchestration fields
            # still consume the durable correction budget for this auth scope.
            from services.cli_agent.workflow_tools import prevalidate_agent_request

            token = _current_call.set(context)
            try:
                error = await prevalidate_agent_request(self, name, arguments)
                if error is not None:
                    return CallToolResult(
                        is_error=True,
                        structured_content=error,
                        content=[TextContent(type="text", text=json.dumps(error, default=str))],
                    )
                return await super().call_tool(name, arguments, context)
            except MCPError:
                raise
            except UnexpectedToolError as exc:
                # The tool raised; the SDK's message names only the tool.
                cause = exc.__cause__
                raise _told(name, cause or exc, f"{exc}: {cause}" if cause is not None else str(exc))
            except ToolError:
                raise
            except Exception as exc:
                # Refused before the tool ran (a halted run, say).
                raise _told(name, exc, str(exc))
            finally:
                _current_call.reset(token)

    mcp = ScopedMCPServer(
        name="opencompany-cli-agent",
        instructions=(
            "OpenCompany IDE MCP server. Exposes workspace files, connected "
            "skills, scoped credentials, and a Terminal-tab log channel "
            "to the calling CLI session."
        ),
        version=app_version(),
        # The app configures logging; the SDK must not.
        log_level=None,
        # subscriptions/listen belongs to the 2026-07-28 revision.
        subscriptions=False,
    )
    _build_tools(mcp)
    mcp._infrastructure_tool_names = frozenset(tool.name for tool in mcp._tool_manager.list_tools())
    _mcp_singleton = mcp

    async def _discover(ctx: Any, params: Any) -> DiscoverResult:
        """``server/discover``: the session-based versions only, which a
        client that also speaks 2026-07-28 reads as "open a session". The
        capabilities are those a session gets. Only a tool call is refused
        in 2026-07-28 (``call_tool`` above); a client that skipped this
        question can still list its tools there, and is told the versions
        when it calls one."""
        lowlevel = mcp._lowlevel_server
        return DiscoverResult(
            supported_versions=list(HANDSHAKE_PROTOCOL_VERSIONS),
            capabilities=lowlevel.get_capabilities(protocol_version=LATEST_HANDSHAKE_VERSION),
            instructions=lowlevel.instructions,
        )

    mcp._lowlevel_server.add_request_handler("server/discover", RequestParams, _discover)

    # The SDK's HTTP path (``/mcp``) and its loopback-only Host and Origin
    # checks are what this server wants; the whole app is mounted under
    # /mcp/ide externally.
    asgi_app = mcp.streamable_http_app()
    asgi_app.add_middleware(_BearerAuthMiddleware)

    _app_singleton = asgi_app
    return _app_singleton


# ---------------------------------------------------------------------------
# Test/diagnostic helpers (used by tests + verification step #11/#12)
# ---------------------------------------------------------------------------


def _reset_for_tests() -> None:  # pragma: no cover
    """Wipe the token registry + per-batch workflow-tool refcounts.
    ONLY use in tests."""
    global _app_singleton, _mcp_singleton
    _active_tokens.clear()
    _app_singleton = None
    _mcp_singleton = None
    from services.cli_agent.workflow_tools import _reset_for_tests as _wt_reset

    _wt_reset()
