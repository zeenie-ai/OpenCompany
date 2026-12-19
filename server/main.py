"""
Modern FastAPI backend for React Flow workflow automation platform.

Refactored with dependency injection, modular services, and clean architecture.
"""


def _startup_log(msg):
    """Pre-logger boot-progress marker.

    Emits via ``print()`` so the global CLI wrapper's
    ``[HH:MM:SS.ffffff]`` prefix supplies the timestamp — we don't add
    a second one here. Used during the import phase (before
    ``configure_logging`` runs) and inside the lifespan startup hook
    for milestones; after that, regular ``logger.info`` is preferred.
    """
    print(f"  {msg}", flush=True)


# Performance: Install uvloop if available (Linux/macOS only)
try:
    import uvloop

    uvloop.install()
except ImportError:
    pass  # Windows - uvloop not available, use default asyncio

import asyncio
from datetime import datetime
from contextlib import asynccontextmanager
from pathlib import Path

# Note: We don't register custom signal handlers.
# uvicorn already handles SIGINT (Ctrl+C) and SIGTERM (docker stop) gracefully.
# Adding custom handlers that raise KeyboardInterrupt causes cascading errors
# during async operations (WebSocket handlers, logging, etc.).

_startup_log("Importing FastAPI...")
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

# Configure logging FIRST — before any imports that may trigger
# ``logger.debug(...)`` calls (DI container, routers, plugin
# self-registration). Otherwise structlog's *default* processor chain
# wins on first use, which includes ``TimeStamper`` and produces
# double-time output (``[10:51:08.157] server | 2026-05-15 10:51:08
# [debug] ...``) because the supervisor already prepends
# ``[HH:MM:SS.fff]`` to every aggregated line.
_startup_log("Importing settings + logging...")
# Layer ``.env.template`` < ``.env`` into the process environment BEFORE
# ``Settings()`` so every ``os.environ.get`` in a plugin sees the canonical
# defaults, whether we were launched by the CLI (which does the same
# layering itself) or directly by the desktop shell / a bare uvicorn.
from core.env_defaults import apply_file_defaults_to_environ

apply_file_defaults_to_environ()

from core.approot import (
    app_version as _app_version,
    client_dist as _client_dist,
    is_spa_route as _is_spa_route,
    resolve_static_asset as _resolve_static_asset,
)
from core.config import Settings, cookie_posture_warnings, dev_secret_offenders
from core.logging import configure_logging, get_logger, setup_websocket_logging, shutdown_websocket_logging
from core.tracing import init_tracing

settings = Settings()
configure_logging(settings)
init_tracing(console_spans=settings.tracing_console_spans_enabled)
logger = get_logger(__name__)

# Windows: a connection Windows has already dropped still closes, and the
# server stops waiting for it (core/windows_sockets.py). No-op elsewhere.
from core.windows_sockets import install_shutdown_guard

install_shutdown_guard()

_startup_log("Importing DI container + all services...")
from core.container import container

_startup_log("Importing routers...")
from routers import workflow, database, websocket, webhook, auth, credentials, schemas, workspace, browser_agents, browser_tasks, agents

_startup_log("All imports complete")

# Suppress noisy loggers
import logging

logging.getLogger("uvicorn").setLevel(logging.WARNING)
logging.getLogger("uvicorn.access").setLevel(logging.WARNING)
logging.getLogger("uvicorn.error").setLevel(logging.WARNING)
logging.getLogger("watchfiles").setLevel(logging.WARNING)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifespan management."""
    # Startup
    _startup_log("Lifespan startup begin")

    # Desktop shell contract (inert unless OPENCOMPANY_DESKTOP=1): Windows
    # Job Object so children die with us, parent-death watchdogs, and the
    # token-gated shutdown route. Armed FIRST so every daemon spawned below
    # inherits job membership. See core/desktop.py.
    from core.desktop import is_desktop_mode, start_desktop_mode

    if is_desktop_mode():
        _armed = start_desktop_mode(asyncio.get_running_loop())
        _startup_log(f"[Desktop] host mode armed: {_armed}")

    # Non-fatal security posture check: warn loudly when the shipped dev
    # placeholder secrets are still in use outside a local dev posture
    # (auth enabled, or DEPLOYMENT_MODE != local). Never raises — the
    # operator gets a prominent banner instead of a bricked server.
    offenders = dev_secret_offenders(settings)
    if offenders:
        logger.error(
            "SECURITY WARNING: dev placeholder secrets detected in a non-dev posture.\n"
            "The following env vars still carry the publicly known .env.template values:\n"
            "    %s\n"
            "Generate real secrets, e.g.:\n"
            "    python -c \"import secrets; print(secrets.token_hex(24))\"\n"
            "and set them in .env (or the process environment), then restart.",
            ", ".join(offenders),
        )

    # Same posture-warning pattern for the session cookie. Warnings only:
    # `company deploy` intentionally ships JWT_COOKIE_SECURE=false because
    # the VM is reached over plain HTTP on its IP, so raising here would
    # brick every LAN/IP deployment.
    for warning in cookie_posture_warnings(settings):
        logger.warning("SECURITY: %s", warning)

    # Wave 10.C: discover node plugins so their register_node() calls
    # populate the four registries before any router serves NodeSpec.
    # Side-effect import; the package __init__ walks its submodules.
    import nodes  # noqa: F401

    # Side-effect import: services/cli_agent/__init__.py self-registers
    # `cli_login` / `cli_auth_status` into `services.ws_handler_registry`.
    import services.cli_agent  # noqa: F401

    # Wave 13.1: services/skills/__init__.py self-registers the 13 skill
    # WS handlers (get_skill_content / user-skill CRUD / clear_memory /
    # reset_skill / ...) into ws_handler_registry — moved out of
    # routers/websocket.py.
    import services.skills  # noqa: F401

    # Wave 13.3: services/settings/__init__.py self-registers the 9 settings
    # handlers (user_settings + provider_defaults + validated_ai_providers +
    # save_global_model + compaction + provider_usage_summary).
    import services.settings  # noqa: F401

    # Wave 13.4: services/agent_teams/__init__.py self-registers the 10
    # team-lifecycle handlers (create_team / get_team / ... / get_team_messages).
    import services.agent_teams  # noqa: F401

    # Wave 13.5: services/credentials/__init__.py self-registers the 4
    # credential CRUD handlers (validate_api_key / get_stored_api_key /
    # save_api_key / delete_api_key).
    import services.credentials  # noqa: F401

    # services/gateway/__init__.py registers the OpenCompany Gateway's
    # Connectors credential and its gateway_status handler.
    import services.gateway  # noqa: F401

    # Wave 13.7: services/workflow_storage/__init__.py self-registers the
    # 5 workflow-record CRUD handlers (save_workflow / import_workflow /
    # get_workflow / get_all_workflows / delete_workflow).
    import services.workflow_storage  # noqa: F401

    # Normal mode: services/employees/__init__.py self-registers the
    # employee handlers (list_employees / get_employee), the cleanup that
    # runs on workflow delete, and the employee_lifecycle summary builder.
    import services.employees  # noqa: F401

    # services/chat/__init__.py self-registers the chat commands
    # (send_chat_message / get_chat_messages / chat_subscribe / ...) and the
    # disconnect listener that drops a closed socket's run subscriptions.
    import services.chat  # noqa: F401

    # services/approvals/__init__.py self-registers the approval commands
    # (list_approvals / decide_approval / set_ask_first / ...), the
    # approval_lifecycle broadcast and the cleanup on workflow delete.
    import services.approvals  # noqa: F401

    # services/workspace_steps.py self-registers workspace_steps_list (the
    # steps behind the Workspace's status pill) and its cleanup on workflow
    # delete.
    import services.workspace_steps  # noqa: F401

    # services/attention.py self-registers list_attention_items (Home's
    # line for work that keeps retrying).
    import services.attention  # noqa: F401

    # Wave 13.8: services/pricing_handlers.py self-registers the 2
    # pricing handlers (get_pricing_config / save_pricing_config). Flat
    # module (sibling to services/pricing.py) to avoid renaming the
    # existing `services.pricing` import path.
    import services.pricing_handlers  # noqa: F401

    # services/usage/handlers.py self-registers the usage commands
    # (get_provider_usage_summary / get_api_usage_summary).
    import services.usage.handlers  # noqa: F401

    # services/mcp_server/__init__.py self-registers the access-key commands
    # (list_mcp_access_keys / create_mcp_access_key / delete_mcp_access_key),
    # its endpoint's path as one that checks each request itself, and the
    # access-key table, before the database creates its schema below.
    import services.mcp_server  # noqa: F401

    container.wire(
        modules=[
            "routers.workflow",
            "routers.database",
            "routers.websocket",
            "routers.webhook",
            "routers.auth",
            "middleware.auth",
        ]
    )

    # Start services
    await container.database().startup()
    await container.cache().startup()
    from services import distributed_notifications
    from services.status_broadcaster import get_status_broadcaster
    await distributed_notifications.start(container.database(), get_status_broadcaster())
    _startup_log("Database + cache started")

    # Ends chat runs nothing will finish (never picked up, or their run
    # closed without finishing them). Its first sweep runs now.
    from services.chat.watchdog import ChatRunWatchdog

    chat_watchdog = ChatRunWatchdog(container.database())
    chat_watchdog.start()

    # Initialize credentials database (creates tables if not exist)
    credentials_db = container.credentials_database()
    salt = await credentials_db.initialize()
    logger.info("Credentials database initialized")

    # Initialize encryption with server-scoped key (n8n pattern)
    # Key from .env persists across restarts, not tied to user sessions
    encryption = container.encryption_service()
    if not encryption.is_initialized():
        encryption.initialize(settings.api_key_encryption_key, salt)
        logger.info("Encryption service initialized")
    _startup_log("Credentials + encryption initialized")

    # Seed the owner login credential from the environment (container
    # login gate). Idempotent: only creates the owner when no user exists,
    # so restarts and in-app password changes are never clobbered. Reuses
    # the built-in auth (UserAuthService.register -> bcrypt User row) — no
    # new auth code. Set OPENCOMPANY_OWNER_EMAIL +
    # OPENCOMPANY_OWNER_PASSWORD (password >= 8 chars) via Secret Manager.
    # MACHINA_OWNER_* remains a read-only fallback for existing deployments.
    import os as _seed_os

    _owner_email = _seed_os.environ.get("OPENCOMPANY_OWNER_EMAIL", _seed_os.environ.get("MACHINA_OWNER_EMAIL", "")).strip()
    _owner_password = _seed_os.environ.get(
        "OPENCOMPANY_OWNER_PASSWORD",
        _seed_os.environ.get("MACHINA_OWNER_PASSWORD", ""),
    )
    if _owner_email and _owner_password:
        try:
            _user_auth = container.user_auth_service()
            if await _user_auth.get_user_count() == 0:
                _owner_name = _seed_os.environ.get(
                    "OPENCOMPANY_OWNER_NAME",
                    _seed_os.environ.get("MACHINA_OWNER_NAME", "Owner"),
                )
                _seeded, _seed_err = await _user_auth.register(_owner_email, _owner_password, _owner_name)
                if _seeded is not None:
                    logger.info("Seeded owner account from environment", email=_owner_email)
                else:
                    logger.error("Owner account seed failed", reason=_seed_err)
            else:
                logger.debug("Owner seed skipped: a user already exists")
        except Exception as _seed_exc:  # noqa: BLE001 — seeding must never block startup
            logger.error("Owner account seed raised", error=str(_seed_exc))

    # Initialize event waiter with cache service for Redis Streams support
    from services import event_waiter

    event_waiter.capture_main_loop()

    # Initialize execution engine recovery sweeper
    from services.execution import (
        ExecutionCache,
        RecoverySweeper,
        set_recovery_sweeper,
    )

    execution_cache = ExecutionCache(container.cache())
    recovery_sweeper = RecoverySweeper(execution_cache)
    set_recovery_sweeper(recovery_sweeper)

    # Scan for incomplete executions on startup
    if settings.redis_enabled:
        incomplete = await recovery_sweeper.scan_on_startup()
        if incomplete:
            logger.info("Found incomplete executions on startup", count=len(incomplete), execution_ids=incomplete)

        # Start background recovery sweeper
        await recovery_sweeper.start()
        logger.info("Execution recovery sweeper started")

    # Start WebSocket logging handler to broadcast logs to frontend
    loop = asyncio.get_running_loop()
    setup_websocket_logging(loop)
    logger.info("WebSocket logging handler started")

    # Start cleanup service for long-running daemon
    from core.cleanup import CleanupService
    from core.health import set_startup_time

    cleanup_service = None
    if settings.cleanup_enabled:
        cleanup_service = CleanupService(database=container.database(), cache=container.cache(), settings=settings)
        await cleanup_service.start()

    # Initialize compaction service and wire AI service
    compaction_svc = container.compaction_service()  # Trigger singleton initialization
    compaction_svc.set_ai_service(container.ai_service())
    logger.info("Compaction service initialized")
    _startup_log("Compaction service ready")

    # Initialize model registry service
    from services.model_registry import get_model_registry

    model_registry = get_model_registry()
    model_registry.startup()
    logger.info("Model registry initialized")

    # Background refresh if cache is stale
    if model_registry.is_stale():

        async def _refresh_registry():
            try:
                count = await model_registry.refresh()
                logger.info(f"Model registry refreshed: {count} models")
            except Exception as e:
                logger.warning(f"Model registry refresh failed (offline?): {e}")

        asyncio.create_task(_refresh_registry())

    # Initialize agent team service
    from services.agent_team import init_agent_team_service
    from services.status_broadcaster import get_status_broadcaster

    init_agent_team_service(container.database(), get_status_broadcaster())

    # Wire process service to broadcaster for Terminal tab streaming
    from services.process_service import get_process_service

    proc_svc = get_process_service()
    proc_svc.set_broadcaster(get_status_broadcaster())
    # Load max_processes from user settings if configured
    try:
        user_settings = await container.database().get_user_settings("default")
        if user_settings and "max_processes" in user_settings:
            proc_svc.max_processes = int(user_settings["max_processes"])
    except Exception:
        pass
    logger.info("Agent team service initialized")

    # Initialize proxy service (loads providers from DB, reads credentials)
    from services.proxy.service import init_proxy_service

    proxy_svc = init_proxy_service(
        auth_service=container.auth_service(),
        database=container.database(),
        settings=settings,
    )
    await proxy_svc.startup()
    _startup_log("Proxy service initialized")

    # Record startup time for health reporting
    set_startup_time()

    # Initialize Temporal in the background - do NOT block lifespan startup.
    # This lifespan owns the Temporal dev server (the task scheduled below
    # spawns it via TemporalServerRuntime.ensure_started), and on fresh
    # startup it may take several seconds to become reachable. Blocking the
    # lifespan here would delay FastAPI HTTP serving and cascade into frontend
    # ERR_CONNECTION_REFUSED on /api/auth/status. Instead, yield fast and
    # let Temporal init happen in a background task. WorkflowService falls back
    # to sequential execution until Temporal is ready (the parallel executor
    # is used only with REDIS_ENABLED=true).
    app.state.temporal_worker_manager = None
    app.state.temporal_pool = None
    # Coarse readiness phase for /health/ready (the desktop splash reads
    # it): starting -> installing_temporal | starting_temporal -> connecting
    # -> ready. Written by services.temporal.lifecycle.
    app.state.temporal_phase = "starting" if settings.temporal_enabled else "disabled"
    temporal_init_task: asyncio.Task | None = None

    if settings.temporal_enabled:
        # The whole Temporal runtime story (dev-server supervision,
        # connect loop, executor/worker wiring, boot-time control
        # reconcile, resident dev-server watchdog) lives in
        # services.temporal.lifecycle — main.py only schedules it.
        from services.temporal.lifecycle import run_temporal_lifecycle

        logger.info(
            "Scheduling Temporal initialization in background",
            server_address=settings.temporal_server_address,
            namespace=settings.temporal_namespace,
            task_queue=settings.temporal_task_queue,
        )
        _startup_log(f"[Temporal] Init scheduled for {settings.temporal_server_address}")
        temporal_init_task = asyncio.create_task(
            run_temporal_lifecycle(app.state, settings, startup_log=_startup_log),
            name="temporal-init",
        )
    else:
        _startup_log("[Temporal] Disabled")

    # Enter the CLI-agent MCP server's lifespan so its
    # StreamableHTTPSessionManager task group is initialised (Starlette
    # does NOT auto-propagate lifespans across `app.mount`). Stored on
    # `app.state` so shutdown can exit the context cleanly.
    cli_mcp_lifespan_ctx = None
    try:
        from services.cli_agent.mcp_server import get_mcp_app as _get_cli_mcp_app

        _cli_mcp_app = _get_cli_mcp_app()
        cli_mcp_lifespan_ctx = _cli_mcp_app.router.lifespan_context(_cli_mcp_app)
        await cli_mcp_lifespan_ctx.__aenter__()
        app.state.cli_mcp_lifespan_ctx = cli_mcp_lifespan_ctx
        _startup_log("[CLI MCP] StreamableHTTP session manager initialised")
    except Exception as exc:
        logger.warning("[CLI MCP] lifespan init failed: %s", exc)

    # The same for the MCP server outside products connect to
    # (services/mcp_server/app.py): its route below is one more ASGI app
    # whose lifespan Starlette does not enter for us.
    try:
        from services.mcp_server.app import get_app as _get_mcp_app

        _mcp_app = _get_mcp_app()
        mcp_lifespan_ctx = _mcp_app.router.lifespan_context(_mcp_app)
        await mcp_lifespan_ctx.__aenter__()
        app.state.mcp_lifespan_ctx = mcp_lifespan_ctx
        _startup_log("[MCP server] ready")
    except Exception as exc:
        logger.warning("[MCP server] lifespan init failed: %s", exc)

    # One-time status-broadcaster refresh: populates the cache and runs
    # the load-bearing auto-reconnects (Telegram bot via stored token,
    # Android relay via stored pairing). Per-WS-client refresh used to
    # do this on every connect, which produced an M-by-N storm under
    # PartySocket's auto-reconnect on every page nav / network blip --
    # the refresh now runs ONCE at startup, and state changes after
    # that flow through the originating code path's event-driven
    # broadcasts (whatsapp `_handle_event`, telegram `_broadcast_status`,
    # OAuth callbacks, android relay broadcaster).
    #
    # Spawned as a background task so a slow upstream (Telegram getMe,
    # Twitter token validation) doesn't block lifespan startup.
    #
    # It waits for the Temporal client first, with a bound: reconnecting
    # Telegram delivers the messages it held while the backend was down,
    # and event dispatch drops events until the client connects.
    async def _refresh_services() -> None:
        if settings.temporal_enabled and not await container.temporal_client().wait_connected(
            settings.temporal_startup_refresh_wait_seconds
        ):
            logger.warning(
                "Temporal not connected in time; refreshing services anyway",
                wait_seconds=settings.temporal_startup_refresh_wait_seconds,
            )
        await get_status_broadcaster()._refresh_all_services()

    asyncio.create_task(_refresh_services())

    _startup_log("All services initialized")
    from services.employees.activation import recovery_loop
    employee_recovery_task = asyncio.create_task(recovery_loop(container.database()), name="employee-activation-recovery")
    # Logs when the event loop is blocked; started after startup's own work.
    from services.loop_watchdog import watch_loop_lag
    loop_watchdog_task = asyncio.create_task(watch_loop_lag(), name="loop-lag-watchdog")
    _startup_log("Application startup complete")
    yield

    # Shutdown. Progress markers go through ``_startup_log`` (the same
    # pre-/post-logger channel used at boot) so a stalled teardown is
    # diagnosable from the desktop shell's captured stdout.
    _startup_log("Lifespan shutdown begin")
    # First, so teardown's own blocking work is not reported as lag.
    loop_watchdog_task.cancel()
    employee_recovery_task.cancel()
    await asyncio.gather(employee_recovery_task, loop_watchdog_task, return_exceptions=True)
    # Stop WebSocket logging handler
    shutdown_websocket_logging()
    _startup_log("Lifespan shutdown: ws logging stopped")

    # Cancel the Temporal lifecycle task (connect loop while starting;
    # resident dev-server watchdog once the engine is up).
    if temporal_init_task is not None and not temporal_init_task.done():
        temporal_init_task.cancel()
        try:
            await temporal_init_task
        except (asyncio.CancelledError, Exception):
            pass
    _startup_log("Lifespan shutdown: temporal lifecycle task cancelled")

    # Stop the per-queue worker pool and the manager worker together: each
    # drains for up to its grace window, and one after the other the windows
    # added up past the CLI's stop budget.
    stops = [(name, target.stop()) for name, target in (
        ("Temporal worker pool", getattr(app.state, "temporal_pool", None)),
        ("Temporal worker", getattr(app.state, "temporal_worker_manager", None)),
    ) if target is not None]
    results = await asyncio.gather(*(stop for _, stop in stops), return_exceptions=True)
    for (name, _), result in zip(stops, results):
        if isinstance(result, BaseException):
            logger.warning(f"{name} stop raised: {result}")
        else:
            logger.info(f"{name} stopped")

    # Disconnect Temporal client.
    if settings.temporal_enabled:
        try:
            temporal_client_wrapper = container.temporal_client()
            if temporal_client_wrapper is not None:
                await temporal_client_wrapper.disconnect()
        except Exception:
            pass
    _startup_log("Lifespan shutdown: temporal stopped")

    # Shutdown proxy service
    from services.proxy.service import get_proxy_service

    _proxy_svc = get_proxy_service()
    if _proxy_svc:
        await _proxy_svc.shutdown()
    _startup_log("Lifespan shutdown: proxy stopped")

    # Wave 12 C4 sub-piece B: drain every plugin that self-registered
    # a shutdown hook via services.plugin.shutdown_hooks. Today:
    # android relay client (prevents "Unclosed client session" warning),
    # browser service (prevents orphaned processes + EBUSY file locks).
    # New plugins with cleanup needs register a hook from their
    # __init__.py — main.py never edits.
    from services.plugin.shutdown_hooks import run_shutdown_hooks

    await run_shutdown_hooks()
    _startup_log("Lifespan shutdown: plugin shutdown hooks done")

    # Kill all managed processes (process manager node)
    from services.process_service import shutdown_process_service

    await shutdown_process_service()
    _startup_log("Lifespan shutdown: process service stopped")

    # Stop every supervisor that registered itself via
    # services._supervisor.register_supervisor() (WhatsApp runtime,
    # JS executor runtime, Temporal dev server).
    from services._supervisor import shutdown_all_supervisors

    await shutdown_all_supervisors()
    _startup_log("Lifespan shutdown: supervisors stopped")

    # Stop cleanup service
    if cleanup_service is not None:
        await cleanup_service.stop()
    _startup_log("Lifespan shutdown: cleanup service stopped")

    # Stop recovery sweeper first
    if settings.redis_enabled:
        await recovery_sweeper.stop()
        logger.info("Execution recovery sweeper stopped")

    # Exit the MCP server's lifespan, entered after the CLI agents' one
    # below and so left before it.
    mcp_lifespan_ctx = getattr(app.state, "mcp_lifespan_ctx", None)
    if mcp_lifespan_ctx is not None:
        try:
            await mcp_lifespan_ctx.__aexit__(None, None, None)
        except Exception as exc:
            logger.debug("[MCP server] lifespan shutdown: %s", exc)

    # Exit the CLI-agent MCP server's lifespan
    cli_mcp_lifespan_ctx = getattr(app.state, "cli_mcp_lifespan_ctx", None)
    if cli_mcp_lifespan_ctx is not None:
        try:
            await cli_mcp_lifespan_ctx.__aexit__(None, None, None)
        except Exception as exc:
            logger.debug("[CLI MCP] lifespan shutdown: %s", exc)
    _startup_log("Lifespan shutdown: CLI MCP lifespan exited")

    await chat_watchdog.stop()
    _startup_log("Lifespan shutdown: chat run watchdog stopped")

    # Drain cached native SDK clients before credentials/database teardown.
    await container.chat_unifier().aclose()
    _startup_log("Lifespan shutdown: LLM clients closed")
    await container.cache().shutdown()
    await distributed_notifications.stop()
    _startup_log("Lifespan shutdown: cache closed")
    await container.database().shutdown()
    _startup_log("Lifespan shutdown complete")
    logger.info("Services shutdown complete")


# Interactive docs and the raw OpenAPI schema are in the middleware's public
# allowlist, so they were reachable unauthenticated on every deployment. Keep
# them for local development, where they are genuinely useful, and switch them
# off wherever auth is actually enforced.
_docs_settings = Settings()
_expose_docs = (
    (_docs_settings.vite_auth_enabled or "").lower() == "false"
    or _docs_settings.deployment_mode == "local"
)

# Create FastAPI app
app = FastAPI(
    title="OpenCompany API",
    # The OpenAPI document (/docs, /openapi.json) carries the package version.
    version=_app_version(),
    description="OpenCompany workflow automation backend",
    lifespan=lifespan,
    docs_url="/docs" if _expose_docs else None,
    redoc_url="/redoc" if _expose_docs else None,
    openapi_url="/openapi.json" if _expose_docs else None,
)

# Add exception handler middleware BEFORE CORS to catch all errors
from fastapi import Request, status
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware


class CatchAllExceptionsMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        try:
            return await call_next(request)
        except Exception as e:
            # Full traceback goes to the structured log + file handler;
            # the HTTP response body intentionally carries a generic
            # message so an attacker hitting an unhandled-exception code
            # path can't enumerate stack frames, file paths, or library
            # versions. Matches the OWASP ``py/stack-trace-exposure``
            # mitigation pattern.
            logger.error("Unhandled exception", error_type=type(e).__name__, error=str(e), exc_info=True)
            return JSONResponse(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                content={"success": False, "error": "Internal server error", "detail": "Internal server error"},
            )


app.add_middleware(CatchAllExceptionsMiddleware)

# Add Auth middleware (checks JWT cookie for protected routes)
from middleware.auth import AuthMiddleware

app.add_middleware(AuthMiddleware)

# Add CORS middleware (must be AFTER exception middleware)
logger.info("Configuring CORS middleware", origins_count=len(settings.cors_origins), origins=settings.cors_origins)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["*"],
)

# Include framework-level routers (everything that's NOT plugin-specific
# stays here). Plugin-owned routers self-register via
# ``services.ws_handler_registry.register_router`` from their plugin
# folder's ``__init__.py`` and are mounted via the loop below — main.py
# never imports a migrated plugin module by name.
app.include_router(auth.router)  # Auth routes (login, register, logout, status)
app.include_router(workflow.router)
app.include_router(database.router)
app.include_router(websocket.router)
app.include_router(credentials.router)  # Credentials panel - lazy per-tile icon endpoint (n8n pattern)
app.include_router(schemas.router)  # Per-node output schema endpoint (GET /api/schemas/nodes/{type}.json)
app.include_router(workspace.router)  # Per-workflow workspace file serving + uploads
app.include_router(browser_agents.router)
app.include_router(agents.router)
app.include_router(browser_tasks.router)

# Desktop shell control surface — mounted only under OPENCOMPANY_DESKTOP=1
# so the token-gated shutdown route does not exist on server deployments.
from core.desktop import is_desktop_mode as _is_desktop_mode

if _is_desktop_mode():
    from routers import desktop as _desktop_router

    app.include_router(_desktop_router.router)

# Routers awaiting migration into their plugin folders. As each plugin
# moves to the self-contained pattern (nodes/<plugin>/_router.py +
# register_router from __init__.py), the corresponding line below is
# removed. Tracked in the plugin-extraction plan.
app.include_router(webhook.router)
# Twitter, Google, Android, and Maps routers moved (Maps deleted in
# Wave 11.I milestone N -- all four endpoints were dead, the validate-key
# path now flows through CREDENTIAL_REGISTRY's GoogleMapsCredential._probe).

# Plugin-registered routers — populated by `nodes/<plugin>/__init__.py`
# at import time via `register_router(...)`. Plugins are imported during
# the node-discovery walk on app startup; iterating here picks up
# anything that registered.
from services.ws_handler_registry import get_routers as _get_plugin_routers

# services/account/__init__.py registers the OpenCompany account's Connectors
# credential, its three commands and its callback route. Imported here, not
# in the lifespan with the other service packages, because the loop below is
# what mounts the route.
import services.account  # noqa: F401

for _plugin_router in _get_plugin_routers():
    app.include_router(_plugin_router)


# ---------------------------------------------------------------------------
# CLI agent IDE MCP server (VSCode pattern)
# ---------------------------------------------------------------------------
#
# Spawned Claude Code / Codex CLI sessions auto-discover this server via
# a per-batch lockfile (~/.claude/ide/<pid>.lock) and call tools like
# mcp__opencompany__getSkill / getCredential / broadcastLog over MCP-over-HTTP.
# Bearer-token auth scoped per batch (see services/cli_agent/mcp_server.py).
try:
    from services.cli_agent.mcp_server import get_mcp_app as _get_cli_mcp_app

    _cli_mcp_app = _get_cli_mcp_app()
    app.mount("/mcp/ide", _cli_mcp_app)
    logger.info("[main] mounted CLI agent MCP server at /mcp/ide")
except Exception as exc:  # pragma: no cover — defensive; MCP must not block startup
    logger.warning("[main] failed to mount CLI agent MCP server: %s", exc)


# ---------------------------------------------------------------------------
# The MCP server outside products connect to (services/mcp_server/)
# ---------------------------------------------------------------------------
#
# Claude, ChatGPT, Cursor and other MCP clients talk to the owner's employees
# through it. It is one exact route, not a mount: a mount would answer the
# bare path with a redirect to the path plus a slash, which a client's POST
# need not follow. The app behind it checks an access key on every request
# (the cookie gate lets the path through, see services/mcp_server/__init__.py).
try:
    from starlette.routing import Route as _Route

    from services.mcp_server import MCP_PATH as _MCP_PATH
    from services.mcp_server.app import get_app as _get_mcp_app

    app.router.routes.append(_Route(_MCP_PATH, endpoint=_get_mcp_app()))
    logger.info("[main] serving the MCP server at %s", _MCP_PATH)
except Exception as exc:  # pragma: no cover — defensive; MCP must not block startup
    # An error, not a warning: Settings still shows the address, and nothing
    # answers there until this is fixed (the MCP library is missing or old).
    logger.error("[main] the MCP server is not served: %s", exc)


# Stale lockfile sweep on startup — mirrors VSCode's behavior. PIDs in
# leftover lockfiles that are no longer alive get cleaned up.
@app.on_event("startup")
async def _sweep_cli_lockfiles_on_startup() -> None:
    try:
        from services.cli_agent.config import list_provider_names
        from services.cli_agent.factory import create_cli_provider
        from services.cli_agent.lockfile import sweep_stale_lockfiles

        # Ask the provider class for its lockfile dir rather than the
        # raw JSON config — the provider is the source of truth (e.g.
        # the claude provider derives its dir from
        # ``OPENCOMPANY_CLAUDE_DIR/ide`` so it stays in sync with the
        # ``CLAUDE_CONFIG_DIR`` env var we set on spawn). Reading from
        # the config dict would miss provider-class-computed paths.
        for name in list_provider_names():
            try:
                provider = create_cli_provider(name)
            except Exception:
                continue
            if provider.ide_lockfile_dir:
                sweep_stale_lockfiles(provider.ide_lockfile_dir)
    except Exception as exc:
        logger.debug("[main] CLI lockfile sweep failed: %s", exc)



@app.get("/health")
async def health_check():
    """Detailed health check with resource monitoring."""
    from services import event_waiter
    from services.execution import get_recovery_sweeper
    from core.health import get_health_status

    sweeper = get_recovery_sweeper()

    # Get comprehensive health status
    health = await get_health_status(database=container.database(), cache=container.cache(), settings=settings)

    # Check Temporal status
    temporal_status = {
        "enabled": settings.temporal_enabled,
        "connected": False,
    }
    if settings.temporal_enabled:
        try:
            temporal_client_wrapper = container.temporal_client()
            if temporal_client_wrapper is not None:
                temporal_status["connected"] = temporal_client_wrapper.is_connected
                temporal_status["server_address"] = settings.temporal_server_address
                temporal_status["task_queue"] = settings.temporal_task_queue
        except Exception:
            pass

    return {
        "status": health["status"],
        "service": "python",
        "version": _app_version(),
        "environment": "development" if settings.debug else "production",
        "uptime_seconds": health["uptime_seconds"],
        "resources": {
            "memory_mb": health["memory_mb"],
            "disk_percent": health["disk_percent"],
            "cpu_percent": health["cpu_percent"],
        },
        "checks": health["checks"],
        "features": health["features"],
        "redis_enabled": settings.redis_enabled,
        "event_waiter_mode": event_waiter.get_backend_mode(),
        "execution_engine": {
            "enabled": settings.redis_enabled,
            "recovery_sweeper": sweeper is not None and sweeper._running,
        },
        "temporal": temporal_status,
        "timestamp": datetime.now().isoformat(),
    }


@app.get("/health/ready")
async def health_ready():
    """Readiness (not liveness): 200 only once the app can actually run work.

    ``/health`` answers as soon as uvicorn serves HTTP, which is seconds
    before the Temporal client has connected and the workers are polling.
    A desktop shell that navigates on ``/health`` shows a canvas whose
    first Run fails. This endpoint is what it should wait on; ``phase``
    is human-readable progress for the splash ("Downloading Temporal (first
    run)" during the pooch fetch).

    Ready = database reachable AND (Temporal disabled OR the worker
    manager has started). The worker manager is the last thing
    ``services.temporal.lifecycle`` wires, so it is the honest signal.
    """
    from core.health import check_database, readiness_report

    db_ok = await check_database(container.database())
    temporal_enabled = settings.temporal_enabled
    client_connected = False
    if temporal_enabled:
        try:
            wrapper = container.temporal_client()
            client_connected = bool(wrapper is not None and wrapper.is_connected)
        except Exception:
            client_connected = False
    status_code, body = readiness_report(
        db_ok=db_ok,
        temporal_enabled=temporal_enabled,
        phase=getattr(app.state, "temporal_phase", "disabled" if not temporal_enabled else "starting"),
        worker_ready=getattr(app.state, "temporal_worker_manager", None) is not None,
        pool_ready=getattr(app.state, "temporal_pool", None) is not None,
        client_connected=client_connected,
        version=_app_version(),
    )
    return JSONResponse(status_code=status_code, content=body)


# ---------------------------------------------------------------------------
# Single-port SPA serving (container / Cloud Run)
# ---------------------------------------------------------------------------
#
# One uvicorn process fronts the API, the WebSocket, AND the built React
# client. This is the only static-serving path: ``company start`` and the
# containerised deployment both rely on it (``company dev`` uses Vite for
# HMR instead). Gated on the dist existing + SERVE_STATIC_CLIENT (default
# on) so a dist-less dev checkout is unaffected.
#
# Registered LAST so every real API / WS / mounted route above wins; this
# only catches otherwise-unmatched GET paths. A built file is served as is;
# a missing file (a path whose last segment has a dot) is a 404, never the
# shell; anything else gets the SPA shell, which is always revalidated.
# Non-SPA prefixes return 404 so API misses stay JSON.
import os as _spa_os
from pathlib import Path as _SpaPath
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse

# Resolved through core.approot (OPENCOMPANY_CLIENT_DIST / OPENCOMPANY_APP_ROOT
# overrides) so a relocated bundle serves the SPA from wherever it staged it.
_CLIENT_DIST = _SpaPath(_client_dist())
_SERVE_STATIC = _spa_os.environ.get("SERVE_STATIC_CLIENT", "true").lower() in ("1", "true", "yes")
# Path prefixes owned by the backend — never shadowed by the SPA fallback.
# ``.well-known/`` is where an MCP client that was refused at the MCP server
# looks for sign-in metadata: it must read "not here", not the app's page.
_NON_SPA_PREFIXES = ("api/", "ws/", "webhook/", "mcp/", "health", "docs", "redoc", "openapi.json", ".well-known/")

if _SERVE_STATIC and (_CLIENT_DIST / "index.html").is_file():
    # The SPA owns "/" — no other GET "/" route exists (the legacy
    # nodejs-compat router that used to shadow it was removed entirely).
    _assets_dir = _CLIENT_DIST / "assets"
    if _assets_dir.is_dir():
        app.mount("/assets", StaticFiles(directory=str(_assets_dir)), name="assets")

    @app.get("/{full_path:path}", include_in_schema=False)
    async def _serve_spa(full_path: str):
        """Serve a built static asset when it exists, else the SPA shell."""
        if full_path.startswith(_NON_SPA_PREFIXES):
            return JSONResponse(status_code=404, content={"detail": "Not Found"})
        # The request path is user input; core.approot normalises it and
        # refuses anything that does not stay inside the build directory
        # (``..`` traversal, absolute paths, prefix siblings).
        asset = _resolve_static_asset(_CLIENT_DIST, full_path)
        if asset is not None:
            return FileResponse(asset)
        if not _is_spa_route(full_path):
            return JSONResponse(status_code=404, content={"detail": "Not Found"})
        return FileResponse(str(_CLIENT_DIST / "index.html"), headers={"Cache-Control": "no-cache"})

    logger.info("Serving built client from %s", _CLIENT_DIST)


if __name__ == "__main__":
    import uvicorn

    logger.info("Starting React Flow Python Services", host=settings.host, port=settings.port, debug=settings.debug)
    uvicorn.run(
        "main:app",
        host=settings.host,
        port=settings.port,
        reload=settings.debug,
        reload_dirs=["."] if settings.debug else None,
        reload_excludes=["*.pyc", "__pycache__", "*.log", "*.db"] if settings.debug else None,
        workers=1 if settings.debug else settings.workers,
    )
