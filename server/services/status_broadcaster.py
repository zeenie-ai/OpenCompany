"""WebSocket Status Broadcaster Service.

Manages WebSocket connections and broadcasts status updates to all connected clients.
Supports all node types, variable updates, and workflow state changes.
"""

import asyncio
from typing import Set, Dict, Any, Optional, List
from fastapi import WebSocket
from pydantic_core import to_json
from starlette.websockets import WebSocketState
from opentelemetry import trace

from core.logging import get_logger

logger = get_logger(__name__)

# Above this, a node output is replaced by a stub in the retained status
# cache. Generous on purpose: the cache exists so a reconnecting client can
# see what the last run produced, and almost every real output fits well
# under it. It is a leak bound, not a display limit.
_CACHED_OUTPUT_MAX_BYTES = 64 * 1024


def _elide_for_cache(output: Any) -> Any:
    """Return ``output``, or a small stub when it is too large to retain.

    ``StatusBroadcaster._status`` is never evicted and is replayed in full to
    every newly connecting client. Without this, one large node output is held
    for the process lifetime *and* re-sent on every page load — the same bytes,
    indefinitely.

    Only the cached copy is elided; the live broadcast is untouched, so the
    user who ran the node still sees the whole thing. A client that reconnects
    later sees the stub and can refetch the real output from ``node_outputs``,
    which is the durable store.
    """
    if output is None:
        return output
    try:
        size = len(to_json(output, inf_nan_mode="null", fallback=str))
    except Exception:
        # Unsizeable means unknown, and unknown is not a reason to discard.
        return output

    if size <= _CACHED_OUTPUT_MAX_BYTES:
        return output

    logger.debug("eliding large node output from the status cache", size_bytes=size)
    return {
        "_elided": True,
        "_size_bytes": size,
        "_note": (
            "Output too large to retain in the live status cache. The full "
            "value is in node_outputs."
        ),
    }
tracer = trace.get_tracer(__name__)


def _socket_open(connection: WebSocket) -> bool:
    """True while both sides of the socket are still CONNECTED."""
    return (
        getattr(connection, "client_state", WebSocketState.CONNECTED) is WebSocketState.CONNECTED
        and getattr(connection, "application_state", WebSocketState.CONNECTED) is WebSocketState.CONNECTED
    )


class StatusBroadcaster:
    """Manages WebSocket connections and broadcasts status updates."""

    def __init__(self):
        self._connections: Set[WebSocket] = set()
        self._lock = asyncio.Lock()

        # Per-workflow active-run counter. Counts every concurrent
        # execution path (ad-hoc node run, whole-workflow run, deployed
        # trigger spawn, ...). The counter going 0->1 emits a
        # `workflow_status` broadcast with executing=true; 1->0 emits
        # executing=false. Prevents flapping while multiple runs overlap.
        self._workflow_active_runs: Dict[str, int] = {}
        self._workflow_active_lock = asyncio.Lock()

        # Per-workflow status cache for snapshot/resync
        self._workflow_statuses: Dict[str, Dict[str, Any]] = {}
        from services.llm_wait import LLMWaitRegistry
        self._llm_waits = LLMWaitRegistry()

        # Current state for all status types
        self._status: Dict[str, Any] = {
            "android": {
                "connected": False,
                "paired": False,
                "device_id": None,
                "device_name": None,
                "connected_devices": [],
                "connection_type": None,
                "qr_data": None,
                "session_token": None,
            },
            # No "whatsapp" seed: the plugin owns its slot outright
            # (nodes/whatsapp/_events.py writes the full dict) and the FE
            # guards on key presence — absent means disconnected.
            "twitter": {"connected": False, "username": None, "user_id": None, "name": None, "profile_image_url": None},
            "google": {
                "connected": False,
                "email": None,
                "name": None,
            },
            "telegram": {"connected": False, "bot_id": None, "bot_username": None, "bot_name": None},
            "api_keys": {},  # provider -> validation status
            "nodes": {},  # node_id -> node status
            "variables": {},  # variable_name -> value
            "workflow": {"executing": False, "current_node": None},
            "workflow_lock": {"locked": False, "workflow_id": None, "locked_at": None, "reason": None},
            "deployment": {"isRunning": False, "activeRuns": 0, "status": "idle", "workflow_id": None},
        }

    async def connect(self, websocket: WebSocket):
        """Accept a new WebSocket connection.

        Sends the cached status snapshot immediately. Status changes
        flow in via the originating code path (WhatsApp Go-service
        events, Telegram bot connect/disconnect, OAuth callbacks,
        Android relay events) -- the cache is kept fresh by those
        event-driven broadcasts, so the connecting client doesn't need
        a per-connect refresh-all storm.

        Initial cache population (and load-bearing auto-reconnects for
        Telegram + Android relay) happens in a one-time lifespan-startup
        invocation of :meth:`_refresh_all_services` from ``main.py``.
        """
        await websocket.accept()
        async with self._lock:
            self._connections.add(websocket)
        logger.info(f"[StatusBroadcaster] Client connected. Total: {len(self._connections)}")

        try:
            snapshot = dict(self._status)
            if self._llm_waits.records:
                snapshot["llm_waits"] = self._llm_waits.snapshot()
            await websocket.send_json({"type": "initial_status", "data": snapshot})
        except Exception as e:
            logger.error(f"[StatusBroadcaster] Failed to send initial status: {e}")

        # Reconcile snapshot — every fresh client gets the
        # currently-running-deployments truth so a stale FE
        # `deploymentStatus.isRunning=true` (carried forward through a
        # backend restart that wiped DeploymentManager._deployments)
        # gets cleared. CloudEvents-shaped envelope; empty list is
        # meaningful and triggers FE-side reset.
        try:
            await self._send_deployment_snapshot(websocket)
        except Exception as e:
            logger.error(f"[StatusBroadcaster] Failed to send deployment snapshot: {e}")

    async def _send_deployment_snapshot(self, websocket: WebSocket) -> None:
        """Build + send a CloudEvents deployment_snapshot to one client.

        Lazy container resolution because the broadcaster is constructed
        before WorkflowService and we do not want a circular dependency
        at module-load time.
        """
        try:
            from core.container import container
            from services.events import WorkflowEvent

            workflow_service = container.workflow_service()
            dm = workflow_service._get_deployment_manager()
            running_ids = dm.get_deployed_workflows()
            paused_ids = dm.get_paused_workflows()
        except Exception as e:
            # Backend startup race or DI not wired yet -- skip the snapshot
            # rather than fail the connect entirely. The empty-list path
            # would still be safer than crashing here.
            logger.debug(
                f"[StatusBroadcaster] DeploymentManager unavailable for snapshot: {e}",
            )
            return

        event = WorkflowEvent.deployment_snapshot(running_ids, paused_ids)
        await websocket.send_json(
            {
                "type": "deployment_snapshot",
                "data": event.model_dump(mode="json"),
            }
        )

    async def disconnect(self, websocket: WebSocket):
        """Remove a WebSocket connection, then tell the disconnect listeners
        (``register_disconnect_listener``)."""
        async with self._lock:
            self._connections.discard(websocket)
        logger.info(f"[StatusBroadcaster] Client disconnected. Total: {len(self._connections)}")
        for listener in list(_DISCONNECT_LISTENERS):
            try:
                listener(websocket)
            except Exception:
                logger.warning("[StatusBroadcaster] Disconnect listener failed", exc_info=True)

    async def _refresh_all_services(self):
        """Fan out plugin-registered refresh callbacks.

        Uses ``asyncio.TaskGroup`` (Python 3.11+) for structured
        concurrency: every refresh runs as an independent task and
        publishes its own ``<service>_status`` message the moment its
        cache slot is populated. The slowest service no longer gates
        the others -- the credentials/status UI hydrates incrementally.

        Wave 11.I, milestone J: every refresher now lives in its
        plugin folder (``nodes/<plugin>/_refresh.py``) and registers
        via :func:`register_service_refresh`. The broadcaster has zero
        per-plugin knowledge in this dispatch loop. Wave 11.I, V: this
        method runs ONCE at FastAPI lifespan startup (no longer per
        WS-client connect). State changes after that flow through the
        originating code path's event-driven broadcasts.

        Each callback swallows its own exceptions, so TaskGroup never
        sees one. Kept inside try/except* defensively in case a future
        refactor lets one escape.
        """
        with tracer.start_as_current_span("broadcaster.refresh_all_services"):
            try:
                async with asyncio.TaskGroup() as tg:
                    for callback in list(_SERVICE_REFRESH_CALLBACKS):
                        tg.create_task(callback(self))
            except* Exception as eg:
                for exc in eg.exceptions:
                    logger.warning("[StatusBroadcaster] Service refresh task failed: %s", exc)

    async def broadcast(self, message: Dict[str, Any], *, shared: bool = True):
        """Broadcast a message to all connected clients using TaskGroup.

        Uses asyncio.TaskGroup (Python 3.11+) for structured concurrency:
        - All tasks complete or cancel together
        - Proper exception handling via ExceptionGroup
        """
        if message.get("type") == "workflow_control_status":
            data = message.get("data") or {}
            if data.get("state") == "running":
                self._llm_waits.resume_generation(str(message.get("workflow_id") or ""), data.get("generation"))
            if data.get("state") in {"pausing", "paused", "resetting", "ready", "failed", "completed"}:
                await self.close_llm_waits(str(message.get("workflow_id") or ""), scope="generation",
                    root_execution_id=data.get("root_execution_id"), generation=data.get("generation"))
        if shared and message.get("type") in {"browser_updated", "browser_profiles_updated"}:
            from services.distributed_notifications import publish
            await publish(message)
        if not self._connections:
            return

        # Get connections list while holding lock
        async with self._lock:
            connections_list = list(self._connections)

        if not connections_list:
            return

        message_bytes = to_json(message, inf_nan_mode="null").decode()
        disconnected: set[WebSocket] = set()

        async def send_to_client(connection: WebSocket):
            """Send message to a single client."""
            if not _socket_open(connection):
                # The client already sent (or received) a close frame; the
                # endpoint's disconnect() has not run yet. Drop it silently
                # instead of warning once per broadcast in the gap.
                disconnected.add(connection)
                return
            try:
                await connection.send_text(message_bytes)
            except Exception as e:
                if _socket_open(connection):
                    logger.warning(f"[StatusBroadcaster] Send failed: {e}")
                else:
                    logger.debug("[StatusBroadcaster] Send skipped, client closed: %s", e)
                disconnected.add(connection)

        # Execute all sends concurrently with TaskGroup
        try:
            async with asyncio.TaskGroup() as tg:
                for conn in connections_list:
                    tg.create_task(send_to_client(conn))
        except* Exception as eg:
            # TaskGroup aggregates exceptions - log them but continue
            for exc in eg.exceptions:
                logger.warning(f"[StatusBroadcaster] TaskGroup exception: {exc}")

        # Remove failed connections
        if disconnected:
            async with self._lock:
                self._connections -= disconnected

    # =========================================================================
    # API Key Validation Status Updates
    # =========================================================================

    async def update_api_key_status(
        self, provider: str, valid: bool, message: Optional[str] = None, has_key: bool = True, models: Optional[List[str]] = None
    ):
        """Update API key validation status and broadcast."""
        self._status["api_keys"][provider] = {
            "valid": valid,
            "hasKey": has_key,
            "message": message,
            "models": models or [],
            "timestamp": asyncio.get_event_loop().time(),
        }

        await self.broadcast({"type": "api_key_status", "provider": provider, "data": self._status["api_keys"][provider]})

    def get_api_key_status(self, provider: str) -> Optional[Dict[str, Any]]:
        """Get API key validation status for a provider."""
        return self._status["api_keys"].get(provider)

    # =========================================================================
    # Credential Mutation Broadcasts (CloudEvents v1.0)
    # =========================================================================
    #
    # Every backend handler that mutates credential state (store / remove API
    # keys, OAuth login / logout) MUST emit a credential event via this helper
    # so the frontend `useCatalogueQuery` cache stays coherent across all
    # connected clients. Wire-format key stays `credential_catalogue_updated`
    # for FE back-compat; the body is the CloudEvents-shaped `WorkflowEvent`
    # so future EventBridge / Knative interop is a JSON-schema swap.
    #
    # Pytest invariant `test_credential_broadcasts.py` locks the contract.

    async def broadcast_credential_event(
        self,
        event_type: str,
        *,
        provider: str,
        customer_id: Optional[str] = None,
        workflow_id: Optional[str] = None,
        **data_extra: Any,
    ) -> None:
        """Emit a CloudEvents-typed credential broadcast.

        Args:
            event_type: CloudEvents `type` field. Convention:
                ``"credential.api_key.saved"`` / ``".deleted"`` /
                ``".runtime_failed"``, ``"credential.oauth.connected"`` /
                ``".disconnected"`` / ``".runtime_failed"``.
            provider: Provider id (e.g. ``"openai"``, ``"twitter"``).
            customer_id: For multi-tenant OAuth flows. Default omitted.
            workflow_id: Optional legacy extension-shaped workflow scope.
                New event contracts put this field inside ``data`` because
                underscores are not valid CloudEvents attribute names.
            **data_extra: Additional fields merged into the envelope's
                ``data`` block (e.g. ``reason``, ``node_id``, ``error``
                for runtime failure events).
        """
        # Local import keeps the broadcaster module independent of the
        # event framework's load order during startup.
        from services.events import WorkflowEvent

        event = WorkflowEvent(
            source="opencompany://services/credentials",
            type=event_type,
            subject=provider,
            workflow_id=workflow_id,
            data={
                "provider": provider,
                **({"customer_id": customer_id} if customer_id else {}),
                **data_extra,
            },
        )

        await self.broadcast(
            {
                "type": "credential_catalogue_updated",
                "data": event.model_dump(mode="json"),
            }
        )

    async def broadcast_workflow_lifecycle(
        self,
        stage: str,
        *,
        workflow_id: str,
        **data_extra: Any,
    ) -> None:
        """Emit a CloudEvents-typed workflow.{stage} broadcast.

        Wraps :meth:`WorkflowEvent.workflow_lifecycle` so callers don't
        hand-build envelopes. ``stage`` matches the factory's Literal
        (``imported`` / ``deployment.started`` / etc.). Wire-format key
        is ``workflow_lifecycle`` — the frontend's ``WebSocketContext``
        routes on this key and invalidates the workflows query so the
        sidebar refreshes across all connected clients.
        """
        from services.events import WorkflowEvent

        event = WorkflowEvent.workflow_lifecycle(
            stage=stage,  # type: ignore[arg-type]
            workflow_id=workflow_id,
            data=data_extra or None,
        )
        await self.broadcast(
            {
                "type": "workflow_lifecycle",
                "data": event.model_dump(mode="json"),
            }
        )

    async def broadcast_node_parameters_updated(
        self,
        node_id: str,
        *,
        parameters: Dict[str, Any],
        workflow_id: Optional[str] = None,
        version: int = 1,
        source_hint: str = "user",
    ) -> None:
        """Emit a CloudEvents-typed ``node.parameters.updated`` event.

        Replaces three legacy raw-dict broadcast sites with one typed
        envelope (RFC §6.4 CloudEvents discipline). Wire-format key
        ``node_parameters_updated`` stays the same for FE back-compat;
        only the inner payload becomes the typed envelope.

        Callers:
          - ``routers/websocket.py:handle_save_node_parameters`` (user
            edited the parameter panel — ``source_hint="user"``).
          - ``services/cli_agent/service.py:_persist_memory`` (Claude
            Code CLI memory bridge appended a turn —
            ``source_hint="cli"``).
          - ``services/temporal/agent_activities.py:persist_agent_turn``
            (F4.B AgentWorkflow per-turn memory append —
            ``source_hint="agent"``).
        """
        from services.events import WorkflowEvent

        event = WorkflowEvent.node_parameters_updated(
            node_id,
            parameters=parameters,
            workflow_id=workflow_id,
            version=version,
            source_hint=source_hint,
        )
        await self.broadcast(
            {
                "type": "node_parameters_updated",
                "data": event.model_dump(mode="json"),
            }
        )

    async def broadcast_agent_progress(
        self,
        node_id: str,
        *,
        workflow_id: Optional[str],
        iteration: int,
        max_iterations: int,
        phase: Optional[str] = None,
    ) -> None:
        """Emit a CloudEvents-typed agent-progress event.

        Wire key ``agent_progress`` is a parallel channel to
        ``node_status``: same per-node scope, but the inner payload is a
        full CloudEvents envelope instead of a raw dict. The FE routes
        envelope.data into ``nodeStatusStore`` so the existing
        ``useNodeStatus`` consumers see ``iteration`` /
        ``max_iterations`` without a separate store.
        """
        from services.events import WorkflowEvent

        event = WorkflowEvent.agent_progress(
            node_id,
            workflow_id=workflow_id,
            iteration=iteration,
            max_iterations=max_iterations,
            phase=phase,
        )

        await self.broadcast(
            {
                "type": "agent_progress",
                "data": event.model_dump(mode="json"),
            }
        )

    async def broadcast_employee_work_progress(self, data: Dict[str, Any]) -> None:
        """Forward one bounded live milestone from a managed agent turn.

        This is an ephemeral observer event. The employee progress query
        remains the reconnect and parked-turn source of truth.
        """
        await self.broadcast({"type": "employee_work_progress", "data": data})

    async def broadcast_agent_capability(
        self,
        agent_node_id: str,
        *,
        capability_kind: str,
        capability_name: str,
        state: str,
        workflow_id: Optional[str] = None,
        execution_id: Optional[str] = None,
        root_execution_id: Optional[str] = None,
        target_node_id: Optional[str] = None,
        action: Optional[str] = None,
        provider: Optional[str] = None,
        invocation_source: Optional[str] = None,
        tool_call_id: Optional[str] = None,
        duration_ms: Optional[int] = None,
        returned_characters: Optional[int] = None,
        token_estimate: Optional[int] = None,
        content_hash: Optional[str] = None,
        error_code: Optional[str] = None,
        event_id: Optional[str] = None,
    ):
        """Emit the canonical CloudEvents capability lifecycle envelope.

        Capability ticks are high-frequency UI/observability telemetry, so
        they are broadcast directly like ``agent_progress``. They must not go
        through ``events.dispatch.emit``: that path performs Temporal
        Visibility queries and Signals workflow controllers for trigger input.
        """
        from services.events import WorkflowEvent

        event = WorkflowEvent.agent_capability(
            agent_node_id,
            capability_kind=capability_kind,
            capability_name=capability_name,
            state=state,
            workflow_id=workflow_id,
            execution_id=execution_id,
            root_execution_id=root_execution_id,
            target_node_id=target_node_id,
            action=action,
            provider=provider,
            invocation_source=invocation_source,
            tool_call_id=tool_call_id,
            duration_ms=duration_ms,
            returned_characters=returned_characters,
            token_estimate=token_estimate,
            content_hash=content_hash,
            error_code=error_code,
            event_id=event_id,
        )
        await self.broadcast(
            {
                "type": "agent_capability",
                "data": event.model_dump(mode="json", exclude_none=True),
            }
        )
        return event

    async def broadcast_claude_session_spawned(
        self,
        memory_node_id: str,
        *,
        session_uuid: str,
        pid: int,
        workflow_id: Optional[str] = None,
    ) -> None:
        """Emit ``claude.session.spawned`` when a pooled claude is
        cold-started. Single wire key for all four session-lifecycle
        events; FE discriminates on envelope.type.
        """
        from services.events import WorkflowEvent

        event = WorkflowEvent.claude_session_spawned(
            memory_node_id,
            session_uuid=session_uuid,
            pid=pid,
            workflow_id=workflow_id,
        )
        await self.broadcast(
            {
                "type": "claude_session_event",
                "data": event.model_dump(mode="json"),
            }
        )

    async def broadcast_claude_session_cleared(
        self,
        memory_node_id: str,
        *,
        old_session_uuid: str,
        new_session_uuid: str,
        workflow_id: Optional[str] = None,
    ) -> None:
        """Emit ``claude.session.cleared`` after ``/clear`` minted a new
        session UUID. Carries both old + new so the FE can update
        any session-uuid display + warn if there are open references."""
        from services.events import WorkflowEvent

        event = WorkflowEvent.claude_session_cleared(
            memory_node_id,
            old_session_uuid=old_session_uuid,
            new_session_uuid=new_session_uuid,
            workflow_id=workflow_id,
        )
        await self.broadcast(
            {
                "type": "claude_session_event",
                "data": event.model_dump(mode="json"),
            }
        )

    async def broadcast_claude_session_terminated(
        self,
        memory_node_id: str,
        *,
        reason: str,
        session_uuid: Optional[str] = None,
        workflow_id: Optional[str] = None,
    ) -> None:
        """Emit ``claude.session.terminated`` when a pooled session
        ends. ``reason`` is one of ``idle / crashed / evicted /
        shutdown / explicit`` (typed enum in
        :class:`WorkflowEvent.claude_session_terminated`)."""
        from services.events import WorkflowEvent

        event = WorkflowEvent.claude_session_terminated(
            memory_node_id,
            reason=reason,  # type: ignore[arg-type]
            session_uuid=session_uuid,
            workflow_id=workflow_id,
        )
        await self.broadcast(
            {
                "type": "claude_session_event",
                "data": event.model_dump(mode="json"),
            }
        )

    async def broadcast_claude_session_usage(
        self,
        memory_node_id: str,
        *,
        session_uuid: str,
        total_cost_usd: Optional[float] = None,
        input_tokens: int = 0,
        output_tokens: int = 0,
        cache_read_input_tokens: int = 0,
        cache_creation_input_tokens: int = 0,
        duration_ms: Optional[int] = None,
        num_turns: Optional[int] = None,
        workflow_id: Optional[str] = None,
    ) -> None:
        """Emit ``claude.session.usage`` after each turn's ``result``
        event. Replaces the (unparseable) ``/usage`` TUI scrape with
        structured data straight from the JSONL ``result.usage`` block.
        FE renders a usage panel on simpleMemory by subscribing here."""
        from services.events import WorkflowEvent

        event = WorkflowEvent.claude_session_usage(
            memory_node_id,
            session_uuid=session_uuid,
            total_cost_usd=total_cost_usd,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            cache_read_input_tokens=cache_read_input_tokens,
            cache_creation_input_tokens=cache_creation_input_tokens,
            duration_ms=duration_ms,
            num_turns=num_turns,
            workflow_id=workflow_id,
        )
        await self.broadcast(
            {
                "type": "claude_session_usage",
                "data": event.model_dump(mode="json"),
            }
        )

    # =========================================================================
    # Android Status Updates
    # =========================================================================

    # Wave 12 B1-B3: all three ``update_<plugin>_status`` methods MOVED
    # to per-plugin ``_events.py:broadcast_<plugin>_status`` wrappers
    # (android / whatsapp / telegram). Each plugin owns its broadcast
    # shape + the dual-emit (legacy raw + typed CloudEvents sibling).
    # The shared ``_emit_connection_typed`` helper retired with B3
    # because no remaining caller uses it — plugin-specific typed
    # factories (e.g. ``android_connection_status``) replace the
    # cross-plugin parametrised helper per RFC §6.4. Status cache
    # slots in ``self._status[<plugin>]`` stay so ``get_status()`` +
    # WS-connect initial snapshot keep working.

    # =========================================================================
    # Status updates -- per-service refresh bodies live in their plugin
    # folders (Wave 11.I, milestone J): nodes/<plugin>/_refresh.py.
    # The plugin's __init__.py self-registers via
    # services.status_broadcaster.register_service_refresh; the central
    # _refresh_all_services fans out to every registered callback with
    # zero per-plugin knowledge.
    # =========================================================================

    # Wave 12 B2: ``update_whatsapp_status`` MOVED to
    # ``nodes/whatsapp/_events.py:broadcast_whatsapp_status``. Plus the
    # 7 send_custom_event callsites (message_sent/received, 4 newsletter
    # events, history_sync_complete) all moved to the plugin's
    # ``_events.py`` typed wrappers. Status cache slot stays here.

    # =========================================================================
    # Telegram Status Updates
    # =========================================================================

    # Wave 12 B3: ``update_telegram_status`` MOVED to
    # ``nodes/telegram/_events.py:broadcast_telegram_status``.

    # =========================================================================
    # Node Status Updates
    # =========================================================================

    async def publish_llm_wait(self, delta, *, from_relay=False):
        from services.chat.relay import active_relay
        from services.llm_wait import validate_wait
        validated = validate_wait(delta)
        if validated is None:
            return False
        relay = active_relay() if not from_relay else None
        if relay is not None:
            relay.offer_llm_wait(validated)
            return True
        accepted = self._llm_waits.apply(validated)
        if accepted is None:
            return False
        await self.broadcast({"type": "node_status", "workflow_id": accepted["workflow_id"], "node_id": accepted["node_id"],
            "data": {"llm_wait": accepted}})
        return True

    async def close_llm_waits(self, workflow_id, **scope):
        for delta in self._llm_waits.close(workflow_id, **scope):
            await self.broadcast({"type": "node_status", "workflow_id": workflow_id, "node_id": delta["node_id"],
                "data": {"llm_wait": delta}})

    async def update_node_status(
        self,
        node_id: str,
        status: str,  # "idle", "executing", "waiting", "success", "error"
        data: Optional[Dict[str, Any]] = None,
        workflow_id: Optional[str] = None,
    ):
        """Update a specific node's status and broadcast.

        Args:
            node_id: The node ID
            status: Status string
            data: Optional status data
            workflow_id: Optional workflow ID to scope the status update (n8n pattern)
        """
        logger.debug(
            f"[BROADCAST] update_node_status: node={node_id}, status={status}, workflow={workflow_id}, connections={len(self._connections)}"
        )
        incoming_data = dict(data or {})
        if status in {"success", "error", "idle", "cancelled"} and (incoming_data.get("execution_id") or incoming_data.get("execution_key")):
            await self.close_llm_waits(str(workflow_id or ""), node_id=node_id,
                execution_id=incoming_data.get("execution_id"), execution_key=incoming_data.get("execution_key"))
        previous = self._status["nodes"].get(node_id) or {}
        # The cache is historically keyed by node id.  Never inherit sticky
        # capability fields from a different workflow that happens to reuse
        # that id; the browser store is workflow-scoped and the server must
        # uphold the same boundary.  A future cache-key migration can make
        # this structural, but this guard keeps compatibility snapshots safe.
        same_workflow = previous.get("workflow_id") == workflow_id
        previous_data = (previous.get("data") or {}) if same_workflow else {}
        # Skill activity belongs to the whole agent turn, while ordinary
        # phase broadcasts belong to one loop step. Preserve the former when
        # a later invoking_llm/tool_completed update does not mention it.
        # Callers clear it explicitly with active_skills=[] at turn end.
        if "active_skills" not in incoming_data and previous_data.get("active_skills"):
            incoming_data["active_skills"] = previous_data["active_skills"]
        # Turn cleanup converts active skill calls into a safe last_skills
        # summary before the outer plugin/Temporal wrapper emits its terminal
        # success payload. Preserve that summary across the wrapper broadcast;
        # otherwise short normal-agent runs lose their usage text while slower
        # team-lead runs appear to work. A new turn explicitly sends [] and
        # therefore clears it.
        if "last_skills" not in incoming_data and previous_data.get("last_skills"):
            incoming_data["last_skills"] = previous_data["last_skills"]
        # Tool calls are often faster than a paint frame. Retain only the safe
        # LLM-visible tool name so every agent card can show the most recent
        # capability after the phase advances back to invoking_llm/completed.
        tool_name = incoming_data.get("tool_name")
        if tool_name and tool_name != "Skill":
            incoming_data["last_tool_name"] = tool_name
            incoming_data["last_capability"] = {
                "kind": "tool",
                "name": tool_name,
                "state": "failed" if incoming_data.get("error") or incoming_data.get("tool_failed") else "used",
            }
        elif "last_tool_name" not in incoming_data and previous_data.get("last_tool_name"):
            incoming_data["last_tool_name"] = previous_data["last_tool_name"]
        if "last_capability" not in incoming_data and previous_data.get("last_capability"):
            incoming_data["last_capability"] = previous_data["last_capability"]
        self._status["nodes"][node_id] = {
            "status": status,
            "data": incoming_data,
            "timestamp": asyncio.get_event_loop().time(),
            "workflow_id": workflow_id,
        }

        await self.broadcast(
            {"type": "node_status", "node_id": node_id, "workflow_id": workflow_id, "data": self._status["nodes"][node_id]}
        )

    async def update_node_output(self, node_id: str, output: Any, workflow_id: Optional[str] = None):
        """Update a node's output data and broadcast.

        The **broadcast carries the full output** — the user who just ran the
        node sees exactly what it produced. What gets *cached* may be elided:
        ``self._status`` is never evicted and is replayed in full to every
        newly connecting client, so a large output otherwise costs memory for
        the process lifetime and is re-sent on every page load, forever.

        Eliding only the cache keeps the live view intact while bounding both.
        """
        if node_id not in self._status["nodes"]:
            self._status["nodes"][node_id] = {"status": "idle", "data": {}}

        self._status["nodes"][node_id]["output"] = _elide_for_cache(output)
        if workflow_id:
            self._status["nodes"][node_id]["workflow_id"] = workflow_id

        await self.broadcast({"type": "node_output", "node_id": node_id, "workflow_id": workflow_id, "output": output})

    # =========================================================================
    # Variable Updates
    # =========================================================================

    async def update_variable(self, name: str, value: Any):
        """Update a workflow variable and broadcast."""
        self._status["variables"][name] = value

        await self.broadcast({"type": "variable_update", "name": name, "value": value})

    async def update_variables(self, variables: Dict[str, Any]):
        """Update multiple variables at once and broadcast."""
        self._status["variables"].update(variables)

        await self.broadcast({"type": "variables_update", "variables": variables})

    # =========================================================================
    # Workflow Status Updates
    # =========================================================================

    async def update_workflow_status(
        self,
        executing: bool,
        current_node: Optional[str] = None,
        progress: Optional[float] = None,
        workflow_id: Optional[str] = None,
    ):
        """Update workflow execution status and broadcast.

        When `workflow_id` is provided the broadcast is scoped per-workflow
        so the frontend can drive its per-workflow Start/Stop button. The
        legacy global slot is kept up to date for backward compatibility.
        """
        payload = {
            "executing": executing,
            "current_node": current_node,
            "progress": progress,
            "workflow_id": workflow_id,
        }
        # Update legacy global slot
        self._status["workflow"] = {
            "executing": executing,
            "current_node": current_node,
            "progress": progress,
        }
        # Update per-workflow cache for snapshot/resync
        if workflow_id:
            self._workflow_statuses[workflow_id] = {
                "executing": executing,
                "current_node": current_node,
                "progress": progress,
            }

        await self.broadcast(
            {
                "type": "workflow_status",
                "workflow_id": workflow_id,
                "data": payload,
            }
        )

    async def workflow_run_started(self, workflow_id: Optional[str]) -> bool:
        """Mark a new active run for `workflow_id`.

        Returns True if this transition broadcast `executing=True` (i.e.
        the counter went 0->1). Subsequent overlapping runs return False
        but still increment the counter so the matching `workflow_run_ended`
        decrements properly.
        """
        if not workflow_id:
            return False
        async with self._workflow_active_lock:
            prev = self._workflow_active_runs.get(workflow_id, 0)
            self._workflow_active_runs[workflow_id] = prev + 1
            went_active = prev == 0
        if went_active:
            await self.update_workflow_status(
                executing=True,
                workflow_id=workflow_id,
            )
        return went_active

    async def workflow_run_ended(
        self,
        workflow_id: Optional[str],
        clear_stuck_nodes: bool = True,
    ) -> bool:
        """Mark an active run finished for `workflow_id`.

        Returns True if this transition broadcast `executing=False` (i.e.
        the counter went 1->0). When the counter reaches zero and
        `clear_stuck_nodes` is set, any node currently marked
        `executing` for this workflow is reset to `idle` -- protects the
        UI from glow leaks on crash paths.

        Crucially does NOT clear `waiting` nodes -- in deployed workflows
        with multiple triggers, every non-firing trigger sits in
        `waiting` for the lifetime of the deployment (its collector loop
        is still registered with event_waiter). Sweeping `waiting` on
        every run completion would visually de-indicate those listeners
        even though they're still alive. Explicit user cancels go through
        `_clear_stuck_node_statuses(include_waiting=True)` instead.
        """
        if not workflow_id:
            return False
        async with self._workflow_active_lock:
            prev = self._workflow_active_runs.get(workflow_id, 0)
            new_count = max(0, prev - 1)
            if new_count == 0:
                self._workflow_active_runs.pop(workflow_id, None)
            else:
                self._workflow_active_runs[workflow_id] = new_count
            went_idle = prev > 0 and new_count == 0
        if went_idle:
            await self.update_workflow_status(
                executing=False,
                workflow_id=workflow_id,
            )
            if clear_stuck_nodes:
                # include_waiting=False (default) -- don't touch deployment
                # trigger listeners, only sweep genuinely stuck `executing`
                # nodes from a crashed run.
                await self._clear_stuck_node_statuses(workflow_id)
        return went_idle

    async def _clear_stuck_node_statuses(
        self,
        workflow_id: str,
        include_waiting: bool = False,
    ) -> int:
        """Reset stuck nodes for a workflow.

        Default: only `executing` nodes are cleared. This is the right
        behavior at run-completion boundaries because deployed trigger
        nodes legitimately sit in `waiting` for the entire deployment
        lifecycle and must not be wiped between runs.

        Set `include_waiting=True` for explicit user cancels (toolbar
        Stop, cancel_execution) where the user wants every indicator to
        go quiet.

        Also skips children with an in-flight fire-and-forget delegation:
        the parent's workflow run completes the instant the
        ``delegate_to_<x>`` tool returns, but the child agent's
        background ``asyncio.Task`` keeps running for tens of seconds.
        Without this guard the cleanup wipes the child's glow even
        though it's legitimately still working. ``handlers.tools``
        owns the registry; lazy-imported to avoid a circular import.
        """
        # Lazy import — handlers.tools imports this module via
        # ``execute_tool`` -> status_broadcaster, so a top-level import
        # here would form a cycle.
        from services.handlers.tools import is_node_in_active_delegation

        statuses = ("executing", "waiting") if include_waiting else ("executing",)
        stuck = [
            (nid, info)
            for nid, info in self._status["nodes"].items()
            if info.get("workflow_id") == workflow_id and info.get("status") in statuses and not is_node_in_active_delegation(nid)
        ]
        for node_id, _info in stuck:
            try:
                await self.clear_node_status(node_id)
            except Exception as e:
                logger.warning(
                    "[StatusBroadcaster] Failed to clear stuck node %s: %s",
                    node_id,
                    e,
                )
        return len(stuck)

    def get_workflow_status(self, workflow_id: str) -> Dict[str, Any]:
        """Return cached per-workflow execution status (for resync)."""
        cached = self._workflow_statuses.get(workflow_id)
        if cached:
            return {**cached, "workflow_id": workflow_id}
        return {
            "executing": False,
            "current_node": None,
            "progress": None,
            "workflow_id": workflow_id,
        }

    async def update_deployment_status(
        self,
        is_running: bool,
        status: str = "idle",
        active_runs: int = 0,
        workflow_id: Optional[str] = None,
        data: Optional[Dict[str, Any]] = None,
        error: Optional[str] = None,
    ):
        """Update deployment status and broadcast.

        Follows n8n/Conductor pattern where deployment state is tracked centrally.
        See DESIGN.md for architecture details.

        Args:
            is_running: Whether deployment is active
            status: Current status (idle, starting, running, stopped, cancelled, error)
            active_runs: Number of concurrent execution runs
            workflow_id: The deployed workflow ID
            data: Optional additional data (e.g., run_id, trigger info)
            error: Optional error message if status is 'error'
        """
        self._status["deployment"] = {"isRunning": is_running, "activeRuns": active_runs, "status": status, "workflow_id": workflow_id}

        # Broadcast deployment_status message (matches frontend handler)
        await self.broadcast({"type": "deployment_status", "status": status, "workflow_id": workflow_id, "data": data, "error": error})

    # =========================================================================
    # Workflow Lock Management (Per-Workflow Locks - n8n pattern)
    # =========================================================================

    async def lock_workflow(self, workflow_id: str, reason: str = "deployment") -> bool:
        """Lock a specific workflow to prevent concurrent modifications.

        Per-workflow locking (n8n pattern): Each workflow has its own independent lock.
        Multiple workflows can be locked simultaneously.

        Args:
            workflow_id: The workflow ID to lock
            reason: Reason for locking (e.g., "deployment", "execution")

        Returns:
            True if lock acquired, False if THIS workflow is already locked
        """
        import time

        # Initialize workflow_locks if not present
        if "workflow_locks" not in self._status:
            self._status["workflow_locks"] = {}

        # Check if THIS workflow is already locked
        if workflow_id in self._status["workflow_locks"]:
            existing_lock = self._status["workflow_locks"][workflow_id]
            if existing_lock.get("locked"):
                logger.warning(f"[WorkflowLock] Workflow {workflow_id} is already locked " f"for {existing_lock.get('reason')}")
                return False

        # Lock this specific workflow
        lock_info = {"locked": True, "workflow_id": workflow_id, "locked_at": time.time(), "reason": reason}
        self._status["workflow_locks"][workflow_id] = lock_info

        # Also update legacy single lock for backward compatibility
        self._status["workflow_lock"] = lock_info.copy()

        await self.broadcast({"type": "workflow_lock", "workflow_id": workflow_id, "data": lock_info})

        logger.info(f"[WorkflowLock] Locked workflow {workflow_id} for {reason}")
        return True

    async def unlock_workflow(self, workflow_id: str) -> bool:
        """Unlock a specific workflow after deployment/execution completes.

        Args:
            workflow_id: The workflow ID to unlock

        Returns:
            True if unlocked successfully
        """
        # Initialize workflow_locks if not present
        if "workflow_locks" not in self._status:
            self._status["workflow_locks"] = {}

        # Check if this workflow is locked
        if workflow_id not in self._status["workflow_locks"]:
            logger.debug(f"[WorkflowLock] Workflow {workflow_id} not locked")
            return True  # Already unlocked

        existing_lock = self._status["workflow_locks"].get(workflow_id, {})
        if not existing_lock.get("locked"):
            logger.debug(f"[WorkflowLock] Workflow {workflow_id} not locked")
            return True

        # Remove lock for this workflow
        del self._status["workflow_locks"][workflow_id]

        # Update legacy single lock if it was for this workflow
        if self._status["workflow_lock"].get("workflow_id") == workflow_id:
            self._status["workflow_lock"] = {"locked": False, "workflow_id": None, "locked_at": None, "reason": None}

        await self.broadcast(
            {
                "type": "workflow_lock",
                "workflow_id": workflow_id,
                "data": {"locked": False, "workflow_id": workflow_id, "locked_at": None, "reason": None},
            }
        )

        logger.info(f"[WorkflowLock] Unlocked workflow {workflow_id}")
        return True

    def is_workflow_locked(self, workflow_id: Optional[str] = None) -> bool:
        """Check if a specific workflow is locked.

        Args:
            workflow_id: Workflow ID to check. If None, checks if any workflow is locked.

        Returns:
            True if the specified workflow is locked (or any if workflow_id is None)
        """
        # Initialize workflow_locks if not present
        if "workflow_locks" not in self._status:
            self._status["workflow_locks"] = {}

        if workflow_id is None:
            # Check if ANY workflow is locked
            return any(lock.get("locked", False) for lock in self._status["workflow_locks"].values())

        # Check specific workflow
        lock = self._status["workflow_locks"].get(workflow_id, {})
        return lock.get("locked", False)

    def get_workflow_lock(self, workflow_id: Optional[str] = None) -> Dict[str, Any]:
        """Get workflow lock status.

        Args:
            workflow_id: Specific workflow to check. If None, returns legacy single lock.

        Returns:
            Lock info for the specified workflow or legacy lock
        """
        if workflow_id:
            # Initialize workflow_locks if not present
            if "workflow_locks" not in self._status:
                self._status["workflow_locks"] = {}

            lock = self._status["workflow_locks"].get(workflow_id, {})
            return {
                "locked": lock.get("locked", False),
                "workflow_id": workflow_id,
                "locked_at": lock.get("locked_at"),
                "reason": lock.get("reason"),
            }

        # Return legacy single lock for backward compatibility
        return self._status["workflow_lock"].copy()

    def get_all_workflow_locks(self) -> Dict[str, Dict[str, Any]]:
        """Get all active workflow locks."""
        if "workflow_locks" not in self._status:
            return {}
        return {wid: lock.copy() for wid, lock in self._status["workflow_locks"].items() if lock.get("locked")}

    # =========================================================================
    # Console Log Updates
    # =========================================================================

    async def broadcast_console_log(self, log_data: Dict[str, Any]):
        """Broadcast a console log entry to all connected clients.

        Used by Console nodes to send debug output to the frontend console panel.

        Args:
            log_data: Dict containing:
                - node_id: The console node ID
                - label: User-defined label or default
                - timestamp: ISO timestamp
                - data: The logged data (any type)
                - formatted: Pre-formatted string representation
                - format: Format type (json, json_compact, text, table)
                - workflow_id: Optional workflow ID for scoping
        """
        # Initialize console logs if not present
        if "console_logs" not in self._status:
            self._status["console_logs"] = []

        # Add to console log history (keep last 100 entries)
        self._status["console_logs"].append(log_data)
        if len(self._status["console_logs"]) > 100:
            self._status["console_logs"] = self._status["console_logs"][-100:]

        # Save to database for persistence
        try:
            from core.container import container

            database = container.database()
            await database.add_console_log(log_data)
        except Exception as e:
            logger.warning(f"[StatusBroadcaster] Failed to persist console log: {e}")

        # Broadcast to all clients
        await self.broadcast({"type": "console_log", "data": log_data})

        logger.debug(f"[StatusBroadcaster] Console log broadcast: label={log_data.get('label')}")

    def get_console_logs(self, workflow_id: Optional[str] = None) -> List[Dict[str, Any]]:
        """Get console log history, optionally filtered by workflow_id."""
        if "console_logs" not in self._status:
            return []

        if workflow_id:
            return [log for log in self._status["console_logs"] if log.get("workflow_id") == workflow_id]
        return list(self._status["console_logs"])

    async def clear_console_logs(self, workflow_id: Optional[str] = None):
        """Clear console log history."""
        if "console_logs" not in self._status:
            self._status["console_logs"] = []
            return

        if workflow_id:
            self._status["console_logs"] = [log for log in self._status["console_logs"] if log.get("workflow_id") != workflow_id]
        else:
            self._status["console_logs"] = []

        await self.broadcast({"type": "console_logs_cleared", "workflow_id": workflow_id})

    # =========================================================================
    # Terminal Log Updates
    # =========================================================================

    async def broadcast_terminal_log(self, log_data: Dict[str, Any]):
        """Broadcast a terminal log entry to all connected clients.

        Used by the WebSocket logging handler to stream server logs to the frontend.

        Args:
            log_data: Dict containing:
                - timestamp: ISO timestamp
                - level: Log level (debug, info, warning, error)
                - message: The log message
                - source: Logger name/module (e.g., 'workflow', 'ai', 'android')
                - details: Optional additional context
        """
        # Initialize terminal logs if not present
        if "terminal_logs" not in self._status:
            self._status["terminal_logs"] = []

        # Add to terminal log history (keep last 200 entries)
        self._status["terminal_logs"].append(log_data)
        if len(self._status["terminal_logs"]) > 200:
            self._status["terminal_logs"] = self._status["terminal_logs"][-200:]

        # Broadcast to all clients
        await self.broadcast({"type": "terminal_log", "data": log_data})

    def get_terminal_logs(self) -> List[Dict[str, Any]]:
        """Get terminal log history."""
        if "terminal_logs" not in self._status:
            return []
        return list(self._status["terminal_logs"])

    async def clear_terminal_logs(self):
        """Clear terminal log history."""
        self._status["terminal_logs"] = []
        await self.broadcast({"type": "terminal_logs_cleared"})

    # =========================================================================
    # Agent Team Updates
    # =========================================================================

    async def broadcast_team_event(self, team_id: str, event_type: str, data: Dict[str, Any]):
        """Broadcast a team-related event to all connected clients.

        Args:
            team_id: The team ID
            event_type: Event type (team_created, task_added, task_claimed, etc.)
            data: Event data
        """
        await self.broadcast({"type": "team_event", "team_id": team_id, "event_type": event_type, "data": data})

    # =========================================================================
    # Generic Updates
    # =========================================================================

    async def send_custom_event(self, event_type: str, data: Any):
        """Send a custom event to all connected clients AND dispatch to event waiters.

        ``event_waiter.dispatch`` resolves in-memory asyncio.Future
        waiters synchronously (the Redis-Streams async path was retired
        in Wave 15.3).
        """
        # Broadcast to all WebSocket clients
        await self.broadcast({"type": event_type, "data": data})

        # Dispatch to event waiters (for trigger nodes)
        try:
            from services import event_waiter

            event_data = data if isinstance(data, dict) else {"data": data}
            resolved_count = event_waiter.dispatch(event_type, event_data)
            if resolved_count > 0:
                logger.info(f"[StatusBroadcaster] Event {event_type} resolved {resolved_count} waiters")
        except Exception as e:
            logger.error(f"[StatusBroadcaster] Failed to dispatch to event waiters: {e}")

    # =========================================================================
    # Getters
    # =========================================================================

    def get_status(self) -> Dict[str, Any]:
        """Get the full current status."""
        snapshot = self._status.copy()
        if self._llm_waits.records:
            snapshot["llm_waits"] = self._llm_waits.snapshot()
        return snapshot

    def get_android_status(self) -> Dict[str, Any]:
        """Get Android connection status."""
        return self._status["android"].copy()

    def get_node_status(self, node_id: str) -> Optional[Dict[str, Any]]:
        """Get a specific node's status."""
        return self._status["nodes"].get(node_id)

    async def clear_node_status(self, node_id: str) -> bool:
        """Reset a node's status to idle.

        Intentionally does NOT delete the dict entry. The previous behavior
        deleted the slot, which created a race window: an in-flight
        execution's subsequent `success` broadcast would re-create the
        entry, leaving the UI stuck on a stale "completed" indicator on a
        node the user just cancelled. Resetting to idle preserves entry
        identity (so subsequent broadcasts update it normally) while
        clearing the visible state.
        """
        had_status = node_id in self._status["nodes"]
        previous_workflow = self._status["nodes"][node_id].get("workflow_id") if had_status else None
        self._status["nodes"][node_id] = {
            "status": "idle",
            "data": {},
            "timestamp": asyncio.get_event_loop().time(),
            "workflow_id": previous_workflow,
            "cleared": True,
        }
        logger.info(f"[StatusBroadcaster] Reset node status to idle: {node_id}")
        await self.broadcast(
            {
                "type": "node_status_cleared",
                "node_id": node_id,
                "workflow_id": previous_workflow,
            }
        )
        return had_status

    def get_variable(self, name: str) -> Any:
        """Get a variable value."""
        return self._status["variables"].get(name)

    @property
    def connection_count(self) -> int:
        """Get the number of active WebSocket connections."""
        return len(self._connections)


# ---------------------------------------------------------------------------
# Plugin-registered service-refresh callbacks.
#
# The legacy ``_refresh_*`` instance methods (whatsapp/twitter/google/
# android) hardcode service-specific lookups inside the broadcaster.
# New plugin packages instead register an ``async def refresh(broadcaster)``
# callback here -- the broadcaster has zero per-plugin knowledge.
# ---------------------------------------------------------------------------

import typing as _typing  # local alias to avoid shadowing module-level name

_ServiceRefreshCallback = _typing.Callable[["StatusBroadcaster"], _typing.Awaitable[None]]
_SERVICE_REFRESH_CALLBACKS: _typing.List[_ServiceRefreshCallback] = []

from services.plugin.registry import IdempotentList as _IdempotentList  # noqa: E402

# Backed by the module-level _SERVICE_REFRESH_CALLBACKS list so the
# existing iterator at line 153 (``for callback in list(_SERVICE_REFRESH_CALLBACKS)``)
# keeps working unchanged.
_SERVICE_REFRESH_FANOUT: _IdempotentList[_ServiceRefreshCallback] = _IdempotentList("service_refresh", items=_SERVICE_REFRESH_CALLBACKS)


def register_service_refresh(callback: _ServiceRefreshCallback) -> None:
    """Register a per-service refresh callback.

    Idempotent on re-import (same callable is a no-op). Each registered
    callback runs once per ``_refresh_all_services()`` cycle, and the only
    cycle is the background task the ``main.py`` lifespan schedules at
    startup; client connects do not trigger one (see :meth:`connect`).
    """
    _SERVICE_REFRESH_FANOUT.register(callback)


_DisconnectListener = _typing.Callable[[WebSocket], None]
_DISCONNECT_LISTENERS: _typing.List[_DisconnectListener] = []
_DISCONNECT_FANOUT: _IdempotentList[_DisconnectListener] = _IdempotentList("disconnect", items=_DISCONNECT_LISTENERS)


def register_disconnect_listener(listener: _DisconnectListener) -> None:
    """Call ``listener(websocket)`` after a status socket disconnects, so a
    service that keeps per-socket state (chat's run subscriptions) can drop
    it. Synchronous and must not block. Idempotent on re-import."""
    _DISCONNECT_FANOUT.register(listener)


# Global singleton instance
_broadcaster: Optional[StatusBroadcaster] = None


def get_status_broadcaster() -> StatusBroadcaster:
    """Get or create the global StatusBroadcaster instance."""
    global _broadcaster
    if _broadcaster is None:
        _broadcaster = StatusBroadcaster()
    return _broadcaster
