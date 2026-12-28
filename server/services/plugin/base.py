"""BaseNode — foundation for Wave 11 plugin-first nodes.

Every ActionNode / TriggerNode / ToolNode inherits from here. Invariants:

- ``__init_subclass__`` collects ``@Operation`` methods into ``_operations``
  and registers the class into the four legacy registries via
  ``services.node_registry.register_node``.
- :meth:`execute` enforces the universal handler signature
  ``(node_id, parameters, context) -> Dict[str, Any]`` and orchestrates:
  parameter validation → credential resolve → operation dispatch
  (with optional declarative routing) → result wrap → usage track.
- :meth:`as_activity` produces a Temporal-compatible callable for 11.F.

Subclasses set class attributes rather than pass constructor args —
the class itself *is* the declaration. This keeps node modules flat
and lets the class object function as the plugin manifest.
"""

from __future__ import annotations

import asyncio
import time
from datetime import datetime, timedelta, timezone
from typing import Any, Awaitable, Callable, ClassVar, Dict, Mapping, Optional, Sequence, Type

from opentelemetry import trace
from pydantic import BaseModel, ValidationError

from core.logging import get_logger, log_context
from services.media.limits import (
    TEMPORAL_PAYLOAD_ERROR_BYTES,
    TEMPORAL_PAYLOAD_WARN_BYTES,
)
from services.plugin.connection import Connection
from services.plugin.context import NodeContext
from services.plugin.credential import Credential
from services.plugin.operation import OperationSpec, collect_operations
from services.plugin.params import format_validation_error
from services.plugin.routing import execute_routing
from services.plugin.scaling import (
    ACTION_START_TO_CLOSE,
    DEFAULT_HEARTBEAT,
    DEFAULT_RETRY,
    RetryPolicy,
    TaskQueue,
)

logger = get_logger(__name__)
tracer = trace.get_tracer(__name__)

#: The most characters of a failure's text that one log line carries. A node's
#: error can hold a whole response body (an HTTP error page, a CLI's output);
#: the node's result, which the agent and the UI read, keeps all of it.
LOG_FAILURE_MAX_CHARS = 500


def log_excerpt(text: Any) -> str:
    """``text`` as one log line carries it: whole when it fits, otherwise its
    first :data:`LOG_FAILURE_MAX_CHARS` characters and its full length."""
    text = str(text)
    if len(text) <= LOG_FAILURE_MAX_CHARS:
        return text
    return f"{text[:LOG_FAILURE_MAX_CHARS]}... ({len(text):,} characters)"


class NodeUserError(Exception):
    """Raised by an operation when the failure is *expected and
    user-correctable* (bad ``old_string`` for an edit, missing required
    field, unknown enum value, ...). The framework converts it to a
    structured ``{success: False, error: ...}`` response and logs at
    WARN level without a stack trace — these are not server bugs, they
    are signals the LLM (or user) should retry with different input.

    Use plain ``RuntimeError`` / ``Exception`` only for genuinely
    unexpected failures that warrant a stacktrace in the operator log.
    """

    def __init__(self, message: str, *, hint: Optional[str] = None, requires_user_action: bool = False):
        super().__init__(message)
        self.hint = hint
        self.requires_user_action = requires_user_action

    def as_dict(self) -> Dict[str, Any]:
        """Public recovery information, shared by nodes and agent tools.

        Ordinary input errors remain correctable by the model. Account or
        configuration blockers explicitly require the owner, so another
        model turn cannot fix them. Callers must supply safe text only.
        """
        return {
            "error": str(self),
            "error_type": "NodeUserError",
            **({"hint": self.hint} if self.hint else {}),
            **({"requires_user_action": True, "retryable": False} if self.requires_user_action else {}),
        }


def locked_tool_fields(node_cls: Any) -> frozenset:
    """Fields a model may never set through tool arguments.

    A plugin lists them in ``server_controlled_fields``: the sending account,
    the browser profile, data mounts and the like. ``execute_as_tool`` strips
    them from the model's arguments, and ``NodeExecutor`` restores the saved
    value on the Temporal path, where the agent workflow has already merged
    the arguments into the node's parameters.
    """
    if node_cls is None:
        return frozenset()
    fields = frozenset(getattr(node_cls, "server_controlled_fields", ()) or ())
    if "runtime_behavior_version" in getattr(getattr(node_cls, "Params", None), "model_fields", {}):
        fields = fields | {"runtime_behavior_version"}
    return fields


def restore_locked_fields(
    node_cls: Any,
    data: Mapping[str, Any],
    tool_args: Optional[Mapping[str, Any]],
    saved: Mapping[str, Any],
) -> Dict[str, Any]:
    """``data`` with each locked field the model set in ``tool_args`` put back
    to the node's saved setting, or left out when none is saved so that the
    field's default applies: the model never chooses a locked field."""
    out = dict(data)
    for name in locked_tool_fields(node_cls) & (tool_args or {}).keys():
        if name in saved:
            out[name] = saved[name]
        else:
            out.pop(name, None)
    return out


async def saved_settings(database: Any, node_id: str, parameter_snapshot: Any = None) -> Dict[str, Any]:
    """A node's own settings: the run's captured copy, else its saved row.
    The captured copy carries no secrets (services/workflow_sanitizer.py),
    so they come back from the saved row."""
    from services.workflow_sanitizer import restore_dropped

    saved = dict(await database.get_node_parameters(node_id) or {})
    if isinstance(parameter_snapshot, dict) and node_id in parameter_snapshot:
        return restore_dropped(dict(parameter_snapshot[node_id] or {}), saved)
    return saved


NODE_WAIT_INTERRUPTED = "NodeWaitInterrupted"


class NodeWaitInterrupted(Exception):
    """Raised by an operation whose wait was cut short by the process, not
    by the work: the worker is shutting down, or the activity was cancelled
    because its heartbeat stopped arriving.

    Nothing failed, so this must not end the run. :meth:`BaseNode._execute_body`
    turns it into an error envelope with ``error_type == NODE_WAIT_INTERRUPTED``,
    and the Temporal activity wrapper (:meth:`BaseNode.as_activity`) re-raises
    that as a *retryable* ``ApplicationError``. The next attempt then
    re-attaches to whatever durable state the wait was keyed on. Returning
    normally instead would record the attempt as completed and fail the run.

    The wrapper raises the same retryable error when a worker shutdown
    cancels a call that is safe to repeat (services/approvals/repeats.py);
    a call that is not answers at once that it may have happened. The next
    attempt of such a call is refused anyway, so a body that raises this
    must be listed as safe to repeat.

    Only raise it from a body that is idempotent across attempts. On the
    in-process path there is no retry, and the run fails as it would for any
    other error.
    """


#: Where the per-type activity wrapper (:meth:`BaseNode.as_activity`) gives
#: the node it runs a place, in ``NodeContext.raw``, to report a transient
#: failure: ``{node_id: {"error_type", "retry_after"}}``. Nothing else sets
#: it, so a call made in process, or by another node, reports nowhere, and
#: no result, envelope or tool payload ever carries the report.
TRANSIENT_FAILURES_KEY = "_transient_failures"


def _transient_failure(node_type: str, exc: BaseException) -> Optional[Dict[str, Any]]:
    """How a failure that clears by itself failed, or None.

    An exception the operation did not classify counts when it came with an
    HTTP status that the shared provider-error classifier
    (``LLMError.from_exception``) marks retryable: a request timeout (408),
    a rate limit (429) or a server error (5xx). A spent quota or bill is
    told apart only from a 402 or from the error body an SDK error carries;
    a 429 from a bare ``response.raise_for_status()`` counts as a rate
    limit. ``retry_after`` is the wait the response asked for, when it gave
    one. A failure without a status (a refused connection, a bug) is not
    one: it may have run, or it fails the same way again.
    """
    from services.llm.protocol import LLMError

    error = LLMError.from_exception(node_type, exc)
    if not error.retryable or error.status_code is None:
        return None
    return {"error_type": type(exc).__name__, "retry_after": error.retry_after}


def _refused_connection(node_cls: Any, exc: BaseException) -> Optional[Dict[str, Any]]:
    """The ``credential`` block of a failure that says which connection it
    needs, or None.

    Either the plugin says so (``provider`` and ``reason`` on the exception,
    see ``connection_error``), or the app refused the node's one declared
    credential: an HTTP 401 on the exception or the one it was raised from,
    read by the classifier :func:`_transient_failure` uses. A status is
    required, since words alone do not tell a refused key from a bad
    argument. A 403 is a permission, which signing in again does not give.
    """
    from services.llm.protocol import LLMError, LLMErrorCategory

    provider, reason = getattr(exc, "provider", None), getattr(exc, "reason", None)
    if not (isinstance(provider, str) and provider and isinstance(reason, str) and reason):
        declared = node_cls.credentials
        if len(declared) != 1:
            return None
        errors = [LLMError.from_exception(node_cls.type, error) for error in (exc, exc.__cause__) if error is not None]
        if not any(error.status_code is not None and error.category is LLMErrorCategory.AUTHENTICATION for error in errors):
            return None
        provider, reason = declared[0].id, "invalid"
    return {"credential": {"provider": provider, "reason": reason, "remediation": "add_key" if reason == "missing" else "reconnect"}}


async def _planned_retry(
    node_cls: Any,
    context: Mapping[str, Any],
    node_data: Mapping[str, Any],
    transient: Mapping[str, Any],
    message: Optional[str],
):
    """The retryable ``ApplicationError`` that has Temporal run a call that
    failed transiently again under the activity's retry policy (RFC-0004
    Q9), or None when its result stands, as on the last attempt.

    The call must be one that may run again
    (``approval_calls.retryable_call``: safe to repeat, and not a send).
    The attempt must also be one Temporal would make: the policy has one
    left, does not list the error type as non-retryable, and the wait the
    provider asked for fits its ``maximum_interval`` and what is left of the
    schedule-to-close budget. That wait is the ``next_retry_delay``;
    without one the policy's backoff applies. A call of a chat run the owner
    is stopping answers at once instead, so the run's next model step ends
    the run rather than waiting through the backoff.
    """
    from temporalio import activity
    from temporalio.exceptions import ApplicationError, ApplicationErrorCategory

    from services.approvals import tool_calls as approval_calls
    from services.chat import steps as chat_steps

    info = activity.info()
    policy = info.retry_policy
    error_type = str(transient.get("error_type") or "Error")
    if policy is None or (policy.maximum_attempts and info.attempt >= policy.maximum_attempts):
        return None
    if error_type in (policy.non_retryable_error_types or ()):
        return None
    wait = transient.get("retry_after")
    delay = timedelta(seconds=wait) if wait else None
    if delay is not None:
        if policy.maximum_interval is None or delay > policy.maximum_interval:
            return None
        budget = info.schedule_to_close_timeout
        if budget and info.scheduled_time + budget - datetime.now(timezone.utc) <= delay:
            return None
    if await chat_steps.run_stopped(context):
        return None
    if not await approval_calls.retryable_call(context, node_cls, node_data):
        return None
    return ApplicationError(
        str(message or error_type),
        {"retry_after": wait},
        type=error_type,
        non_retryable=False,
        next_retry_delay=delay,
        # A planned retry is no failure: the SDK logs it at DEBUG and counts
        # no failure metric, as for the LLM step's own retries.
        category=ApplicationErrorCategory.BENIGN,
    )


# Sentinel used by Params-less nodes so .model_validate({}) works.
class _EmptyParams(BaseModel):
    pass


class _EmptyOutput(BaseModel):
    pass


# Group memberships that mark a node as auxiliary configuration —
# its panel inherits the parent's main inputs instead of showing
# direct inputs. Centralized here so the frontend doesn't need to
# know any group strings.
_CONFIG_NODE_GROUPS = frozenset({"memory", "tool"})


def _derive_auto_ui_hints(group: Sequence[str]) -> Dict[str, Any]:
    """Auto-derived uiHints based on group membership. Plugin-declared
    ``ui_hints`` override these — explicit always wins."""
    hints: Dict[str, Any] = {}
    if any(g in _CONFIG_NODE_GROUPS for g in group):
        hints["isConfigNode"] = True
    return hints


def _icon_fingerprint(path: Any) -> str:
    """Short content hash used to version a plugin icon URL.

    Content-based rather than mtime-based so a fresh checkout of the same
    bytes keeps the same URL (and the same browser cache entry). Truncated
    to 12 hex chars — cache-busting, not integrity. Unreadable files fall
    back to a constant so registration never breaks over an icon.
    """
    import hashlib

    try:
        return hashlib.sha256(path.read_bytes()).hexdigest()[:12]
    except OSError:
        return "0"


class BaseNode:
    """Abstract plugin node. Do not instantiate directly — subclass
    :class:`ActionNode`, :class:`TriggerNode`, or :class:`ToolNode`.

    ===== Declaration (class attributes) =====

    ``type``              node type string, matches workflow JSON / registry key
    ``version``           integer, bumped for breaking changes
    ``display_name``      shown in palette + parameter panel header
    ``subtitle``          shown under display_name in the node header
    (icon / color)        NOT class attributes: ``_metadata_dict`` resolves
                          them from the plugin folder (``icon_<type>.svg`` /
                          ``icon.svg``, then ``meta.json``) with
                          ``nodes/visuals.json`` as the legacy fallback
    ``group``             palette groupings, e.g. ["search", "tool"]; the
                          palette files the node under the first entry
    ``description``       one-line help
    ``handles``           NodeHandle[] — React Flow topology
    ``visibility``        "all" / "normal" / "dev"
    ``hide_output_handle`` bool — replaces NO_OUTPUT_NODE_TYPES
    ``ui_hints``          dict of flags consumed by parameter panel
    ``annotations``       Pipedream-style: destructive / readonly / open_world

    ``Params``            Pydantic model — user-facing parameters
    ``Output``            Pydantic model — runtime output schema
    ``credentials``       tuple of :class:`Credential` subclasses this node uses

    ``task_queue``        Temporal worker pool (see :class:`TaskQueue`)
    ``retry_policy``      per-node retry knobs
    ``start_to_close_timeout`` / ``heartbeat_timeout``

    ``component_kind``    frontend dispatch key — set by subclass
    ``usable_as_tool``    ActionNode-only — mints a ToolNode adapter

    Operations: methods decorated with ``@Operation("name")``. The
    multi-op dispatcher reads ``parameters.operation``. Single-op nodes
    call the sole operation regardless of the ``operation`` field.
    """

    # Mutable state owned by a node belongs to an execution scope, never to
    # deployment orchestration. Plugins that keep state outside normal node
    # outputs override this hook; stateless nodes inherit the no-op contract.
    @classmethod
    async def reset_execution_state(
        cls,
        *,
        node_id: str,
        workflow_id: str,
        execution_id: str,
        generation: int,
        graph: Dict[str, Any],
        database: Any,
    ) -> Dict[str, Any]:
        return {"reset": False}

    # Wiring and configuration this node needs to run, checked before Start
    # and import (services/workflow_validator.py). ``graph`` holds ``nodes``,
    # ``edges`` and the ``parameters`` the caller supplied by node id (a node
    # may be absent). Returns validator errors, ``{"code", "node_id",
    # "message"}``; none by default.
    @classmethod
    def validate_graph(cls, node_id: str, graph: Dict[str, Any]) -> Sequence[Dict[str, Any]]:
        return ()

    # ---- declaration (override in subclass) -------------------------------
    type: ClassVar[str] = ""
    version: ClassVar[int] = 1
    display_name: ClassVar[str] = ""
    subtitle: ClassVar[str] = ""
    group: ClassVar[Sequence[str]] = ()
    description: ClassVar[str] = ""
    handles: ClassVar[Sequence[Dict[str, Any]]] = ()
    visibility: ClassVar[str] = "all"
    hide_output_handle: ClassVar[bool] = False
    hide_input_handle: ClassVar[bool] = False
    ui_hints: ClassVar[Dict[str, Any]] = {}
    annotations: ClassVar[Dict[str, Any]] = {}

    Params: ClassVar[Type[BaseModel]] = _EmptyParams
    Output: ClassVar[Type[BaseModel]] = _EmptyOutput
    credentials: ClassVar[Sequence[Type[Credential]]] = ()

    task_queue: ClassVar[str] = TaskQueue.DEFAULT
    retry_policy: ClassVar[RetryPolicy] = DEFAULT_RETRY
    start_to_close_timeout = ACTION_START_TO_CLOSE
    heartbeat_timeout = DEFAULT_HEARTBEAT
    max_concurrent: ClassVar[Optional[int]] = None

    component_kind: ClassVar[str] = "generic"
    usable_as_tool: ClassVar[bool] = False
    # Opt-in public error metadata for AI-tool callers, beyond the shared
    # success/error/error_type fields. Plugins select a small explicit
    # set from their validated output rather than forwarding the envelope
    # (which may carry internal execution details or unrelated payloads).
    tool_error_fields: ClassVar[frozenset[str]] = frozenset()
    # Explicit agent capability used by graph validation/migration. Rendering
    # kind and palette group are intentionally not proxies: several
    # non-agents render with componentKind="agent", while Codex-style agents
    # have historically been missing from central type lists.
    requires_context: ClassVar[bool] = False

    # Whether this plugin requires the parent workflow's full canvas
    # (``nodes`` + ``edges`` arrays) in its NodeContext. Default ``False``
    # — most tools execute against their own params alone. Set ``True``
    # on plugins that walk or mutate the canvas (the F4.B AgentWorkflow
    # tool-dispatch path reads this attribute to decide whether to
    # forward the parent workflow's canvas into the per-tool activity
    # context). Currently only :class:`AgentBuilderNode` opts in.
    needs_canvas: ClassVar[bool] = False

    # Server-owned execution scope this plugin reads from ``ctx.raw``, such
    # as the Browser's claim token. Both tool adapters (``as_activity`` and
    # the in-process ``_dispatch_tool``) copy these keys from the run's
    # context; a model's arguments never supply them.
    context_keys: ClassVar[Sequence[str]] = ()

    # Wave 12 D5: LLM-visible name + description for plugins surfaced as
    # AI tools (ToolNode subclasses, ActionNodes marked usable_as_tool=True,
    # SpecializedAgentBase subclasses).
    #
    # ``tool_name`` is genuinely distinct from ``type`` (camelCase → snake;
    # e.g. ``calculatorTool`` → ``calculator``, ``pythonExecutor`` →
    # ``python_code``); plugins declare it when they want an LLM-facing
    # name that differs from the registry key.
    #
    # ``tool_description`` defaults to falling back to ``cls.description``
    # at resolve time — plugins ONLY override when the LLM-facing variant
    # needs to differ materially from the human-facing description
    # (writeTodos' instruction-heavy prompt, pythonExecutor's available-
    # libraries hint, specialized agents' ONE-SHOT pattern, etc.).
    tool_name: ClassVar[str] = ""
    tool_description: ClassVar[str] = ""

    # Chat (docs-internal/chat_protocol.md). ``answers_chat_run``: this node
    # posts the answer to a chat run (Reply in Chat), so the agent whose
    # output it takes streams its text into the chat as it writes.
    # ``chat_step``: how a call of this tool reads as a working step while
    # the employee answers ("Checked Google Calendar"); empty falls back to
    # "Used <display name>". ``chat_step_hidden``: housekeeping (the clock,
    # a checklist) that shows no step. ``chat_sources``: the tool returns
    # web results (``results: [{title, snippet, url}]``) the answer may cite,
    # numbered for the conversation (services/chat/sources.py).
    answers_chat_run: ClassVar[bool] = False
    chat_step: ClassVar[str] = ""
    chat_step_hidden: ClassVar[bool] = False
    chat_sources: ClassVar[bool] = False

    # ``approval``: an ``ApprovalSpec`` (services/plugin/approval.py) for a
    # tool that reaches someone outside: which calls send, and what the
    # owner's card shows. While the workflow asks first, an agent's call
    # that sends is held for the owner instead of running
    # (services/approvals/tool_calls.py).
    approval: ClassVar[Optional[Any]] = None

    # ``app_field``: for a node whose app a parameter names rather than its
    # type (the custom connector node: ``mcp_connector``), that parameter.
    # It holds the id of an app a plugin's source gives
    # (services/employees/apps.py, ``register_app_source``).
    app_field: ClassVar[Optional[str]] = None

    # Set by __init_subclass__: {op_name: OperationSpec}
    _operations: ClassVar[Dict[str, OperationSpec]] = {}
    # Flag so concrete subclasses auto-register; abstract kinds don't.
    _abstract: ClassVar[bool] = True

    # ---- subclass hook ----------------------------------------------------

    def __init_subclass__(cls, abstract: bool = False, **kwargs):
        super().__init_subclass__(**kwargs)
        cls._abstract = abstract
        cls._operations = collect_operations(cls)
        if abstract or not cls.type:
            return
        # Auto-hide default canvas input/output handles for nodes whose
        # primary surface area is the LLM-tool call path. Two cases:
        #   * Pure ToolNodes (component_kind="tool" -- calculator,
        #     duckduckgoSearch, writeTodos, agentBuilder, ...). They
        #     wire through their own output-tool handle; the hardcoded
        #     SquareNode input-main + output-main are visual clutter.
        #   * Dual-purpose ActionNodes with usable_as_tool=True (gmail,
        #     twitter*, brave_search, all 16 android nodes via cascade,
        #     code executors via cascade, ...). Same reasoning: the
        #     LLM-tool path is the dominant use; default handles confuse
        #     the canvas.
        # Subclasses opt out by explicitly setting either flag to False
        # on the class.
        is_tool_oriented = cls.usable_as_tool or cls.component_kind == "tool"
        if is_tool_oriented:
            if "hide_input_handle" not in cls.__dict__:
                cls.hide_input_handle = True
            if "hide_output_handle" not in cls.__dict__:
                cls.hide_output_handle = True
        # Wave 12 D5: auto-derive ``tool_name`` / ``tool_description`` for
        # agents (component_kind=="agent") that don't declare their own.
        # Pattern is parametric — every agent surfaces as
        # ``delegate_to_<type>`` to the parent LLM. Subclasses with a
        # distinct delegation contract (autonomous_agent's Code Mode hint,
        # orchestrator_agent / ai_employee's "Coordinates multiple agents",
        # rlm_agent's REPL note, claude_code_agent's coding note) override
        # ``tool_description`` directly on the class.
        if cls.component_kind == "agent":
            if "tool_name" not in cls.__dict__:
                cls.tool_name = f"delegate_to_{cls.type}"
            if "tool_description" not in cls.__dict__:
                agent_label = cls.display_name or cls.type
                cls.tool_description = (
                    f"ONE-SHOT delegation to {agent_label}. Call ONCE per "
                    f"task, returns task_id immediately. Agent works in "
                    f"background - do NOT re-call."
                )
        # Eager registry write — same four registries as @register_node.
        # ORDER MATTERS: register_node_class MUST precede register_node so
        # that cls._metadata_dict() (evaluated as the metadata argument)
        # can resolve the plugin folder via get_node_class(cls.type) inside
        # get_plugin_icon_path. Without this order the icon falls through
        # to visuals.json — defeating the per-plugin icon.svg endpoint
        # (RFC §6.5 / Phase 6).
        from services.node_registry import register_node, register_node_class

        register_node_class(cls)
        register_node(
            type=cls.type,
            metadata=cls._metadata_dict(),
            input_model=cls.Params if cls.Params is not _EmptyParams else None,
            output_model=cls.Output if cls.Output is not _EmptyOutput else None,
            handler=cls._make_legacy_handler(),
        )

    # ---- metadata projection ---------------------------------------------

    @classmethod
    def _metadata_dict(cls) -> Dict[str, Any]:
        """Project class attributes onto the :data:`NodeMetadata` TypedDict
        expected by the existing node_spec emitter.

        Icon resolution (per RFC §6.5):
        1. Per-plugin ``icon_<type>.svg`` or ``icon.svg`` co-located with
           the plugin folder — emitted as a fingerprinted URL routed through
           ``GET /api/schemas/nodes/<type>/icon``.
        2. The plugin's ``meta.json`` icon reference (``icons[<type>]``, then
           ``icon``), e.g. ``lucide:Send``.
        3. Fallback to ``visuals.json`` (emoji / ``lobehub:<brand>``).

        Color resolution (per RFC §6.6 / F2):
        1. Per-plugin ``meta.json`` ``color`` field, co-located with the
           plugin folder. Mirrors icon co-location.
        2. Fallback to ``visuals.json`` for legacy entries that have
           not been migrated yet.
        """
        from nodes._visuals import (
            get_icon,
            get_color,
            get_plugin_icon_path,
            get_plugin_icon_ref,
            get_plugin_meta,
        )

        # Co-located SVG, then the plugin's own meta.json (library
        # reference), then the central visuals.json. Same shape as the
        # color lookup below: plugin folder first, central registry as the
        # legacy fallback.
        icon_path = get_plugin_icon_path(cls.type)
        if icon_path is not None:
            # Fingerprinted URL — standard asset-cache-busting. The icon
            # route serves `Cache-Control: max-age=86400` on a URL that
            # otherwise never changes, so replacing an SVG left every
            # browser showing the old artwork for up to a day. A content
            # hash in the URL makes the long cache correct instead of
            # harmful: changed bytes mint a new URL, identical bytes keep
            # the cached one. Computed once at registration, like every
            # other field in this dict.
            icon = f"/api/schemas/nodes/{cls.type}/icon?v={_icon_fingerprint(icon_path)}"
        else:
            icon = get_plugin_icon_ref(cls.type) or get_icon(cls.type)
        color = get_plugin_meta(cls.type, "color") or get_color(cls.type)
        meta: Dict[str, Any] = {
            "displayName": cls.display_name or cls.type,
            "icon": icon,
            "group": list(cls.group),
            "description": cls.description,
            "version": cls.version,
            "componentKind": cls.component_kind,
        }
        if cls.subtitle:
            meta["subtitle"] = cls.subtitle
        if color:
            meta["color"] = color
        handles = [dict(handle) for handle in cls.handles]
        is_invokable_tool = cls.usable_as_tool or (
            cls.component_kind == "tool"
            and cls.ui_hints.get("isMasterSkillEditor") is not True
        )
        if is_invokable_tool and not any(
            handle.get("name") == "output-tool"
            and handle.get("kind") == "output"
            for handle in handles
        ):
            # The backend NodeSpec is the topology source of truth. Before
            # generic handle rendering, SquareNode synthesized this endpoint
            # from frontend group membership, which left dual-purpose plugin
            # specs incomplete and made their tool connection disappear.
            handles.append(
                {
                    "name": "output-tool",
                    "kind": "output",
                    "position": "top",
                    "label": "Tool",
                    "role": "tools",
                }
            )
        if handles:
            meta["handles"] = handles
        if cls.credentials:
            meta["credentials"] = [c.id for c in cls.credentials]
        if cls.hide_output_handle:
            meta["hideOutputHandle"] = True
        if cls.hide_input_handle:
            meta["hideInputHandle"] = True
        if cls.visibility != "all":
            meta["visibility"] = cls.visibility
        ui_hints = _derive_auto_ui_hints(cls.group)
        ui_hints.update(cls.ui_hints)
        if "runtime_behavior_version" in getattr(getattr(cls, "Params", None), "model_fields", {}) and cls.component_kind == "agent":
            ui_hints["creationParameters"] = {"runtime_behavior_version": 1}
        if cls.requires_context:
            ui_hints["requiresContext"] = True
        # How long this node may legitimately run, so the client can size its
        # request budget instead of keeping its own list of "slow" node types.
        #
        # This is the ONLY honest signal for it. ``componentKind`` is a
        # rendering key -- socialSend/socialReceive declare "agent" purely to
        # get the multi-handle layout while being plain ActionNodes -- and
        # ``group`` only identifies a palette category. The declared timeout
        # describes how long a node can run without a category heuristic.
        #
        # Rides uiHints deliberately: ``node_spec.get_node_spec`` copies a
        # fixed tuple of top-level keys, so a new top-level field would need a
        # second edit there to reach the wire.
        ui_hints.setdefault(
            "executionTimeoutMs",
            int(cls.start_to_close_timeout.total_seconds() * 1000),
        )
        if ui_hints:
            meta["uiHints"] = ui_hints
        return meta

    # ---- legacy handler adapter ------------------------------------------

    @classmethod
    def _make_legacy_handler(cls) -> Callable[..., Awaitable[Dict[str, Any]]]:
        """Produce a ``(node_id, node_type, parameters, context) -> dict``
        callable for the existing executor registry. Discard node_type
        (redundant — class is already the dispatch target) and route
        through :meth:`execute`.
        """

        async def _legacy(
            node_id: str,
            node_type: str,
            parameters: Dict[str, Any],
            context: Dict[str, Any],
        ) -> Dict[str, Any]:
            instance = cls()
            ctx = NodeContext.from_legacy(
                node_id=node_id,
                node_type=node_type,
                context=context,
                connection_factory=_make_connection_factory(cls, context),
            )
            # An LLM-invoked tool call carries its unmerged model arguments
            # in ``context["tool_args"]`` (Temporal per-type activity path).
            # ToolNodes must take execute_as_tool so a split ToolInput schema
            # validates the model's arguments — plain execute validates
            # against Params, whose extra="ignore" silently drops them (a
            # Simple Memory remember degraded to a no-op list this way).
            # Dual-purpose ActionNodes keep their documented merged-params
            # contract unchanged.
            from services.plugin.tool import ToolNode

            tool_args = context.get("tool_args")
            if isinstance(tool_args, dict) and isinstance(instance, ToolNode):
                return await instance.execute_as_tool(
                    tool_args,
                    parameters,
                    ctx,
                )
            return await instance.execute(node_id, parameters, ctx)

        _legacy.__node_class__ = cls  # type: ignore[attr-defined]
        _legacy.__qualname__ = f"{cls.__qualname__}._legacy_handler"
        return _legacy

    # ---- lifecycle --------------------------------------------------------

    async def execute(
        self,
        node_id: str,
        parameters: Dict[str, Any],
        context: NodeContext,
    ) -> Dict[str, Any]:
        """Universal entry point. Validate params → dispatch op →
        wrap result. Subclasses (TriggerNode, ToolNode) override to
        change the return shape or lifetime.

        The body runs under two ambient contexts:

        - :func:`core.logging.log_context` binds ``node_id`` /
          ``node_type`` / ``workflow_id`` to every log record emitted
          while the operation runs, via ``structlog.contextvars``.
          Survives ``asyncio.gather`` child tasks (stdlib
          ``contextvars`` is task-local).
        - An OpenTelemetry span named ``node.{type}.execute`` so
          per-plugin latency / failures show up in any tracer backend
          without per-plugin instrumentation. Span attributes carry
          the same identifiers as the log context.
        """
        start_time = time.time()
        raw = context.raw if isinstance(context.raw, dict) else {}
        workflow_id_attr: Optional[str] = raw.get("workflow_id")

        from services.chat.stream import chat_run_id_of

        log_fields: Dict[str, Any] = {
            "node_id": node_id,
            "node_type": self.type,
        }
        # Which run this work belongs to. Logs carry them, and so do the LLM
        # gateway's attribution headers (services.gateway.attribution).
        run_fields = {
            "workflow_id": workflow_id_attr,
            "execution_id": getattr(context, "execution_id", None),
            "root_execution_id": raw.get("root_execution_id"),
            "chat_run_id": chat_run_id_of(raw),
            "employee_job_id": raw.get("employee_job_id"),
            "user_id": getattr(context, "user_id", None),
        }
        log_fields.update({key: value for key, value in run_fields.items() if value})

        async with log_context(**log_fields):
            with tracer.start_as_current_span(
                f"node.{self.type}.execute",
                attributes={
                    "node.id": node_id,
                    "node.type": self.type,
                    **({"workflow.id": workflow_id_attr} if workflow_id_attr else {}),
                },
            ):
                return await self._execute_body(
                    node_id=node_id,
                    parameters=parameters,
                    context=context,
                    start_time=start_time,
                )

    async def _execute_body(
        self,
        *,
        node_id: str,
        parameters: Dict[str, Any],
        context: NodeContext,
        start_time: float,
    ) -> Dict[str, Any]:
        """The actual execute pipeline — extracted so :meth:`execute`
        stays a thin shell around the ambient log-context + span. Kept
        method-private; callers should always go through :meth:`execute`."""
        # Stash the raw (pre-validation) parameters dict in context.raw
        # so plugins can recover values the Pydantic extra="ignore" policy
        # would drop — e.g. ``api_key`` injected by node_executor's
        # _inject_api_keys that isn't a declared Params field for AI agent
        # nodes. Plugins that need it: ``ctx.raw["_raw_parameters"]``.
        if isinstance(context.raw, dict):
            context.raw["_raw_parameters"] = parameters

        # Split-schema ToolNodes arrive here only through execute_as_tool,
        # which has already validated model arguments against ToolInput and
        # persisted configuration against Params. Reuse that exact object so
        # the operation cannot accidentally observe a merged payload.
        validated_tool_input = (
            context.raw.get("_validated_tool_input")
            if context.raw.get("_split_tool_schema") is True
            else None
        )
        if isinstance(validated_tool_input, BaseModel):
            params_obj = validated_tool_input
        else:
            try:
                params_obj = self._validate_params(parameters)
            except ValidationError as e:
                return self._wrap_error(
                    start_time=start_time,
                    error=f"Invalid parameters: {format_validation_error(e)}",
                    error_type="ValidationError",
                )

        op_name = self._pick_operation(parameters)
        op_spec = self._operations.get(op_name)
        if op_spec is None:
            return self._wrap_error(
                start_time=start_time,
                error=f"Unknown operation '{op_name}' for node {self.type}",
                error_type="InvalidParametersError",
            )

        try:
            result = await self._run_operation(op_spec, params_obj, context)
        except PermissionError as e:
            # Credential.resolve() raises PermissionError annotated with
            # .provider / .reason / .auth attributes (see
            # services/plugin/credential.py). When .provider is present,
            # emit a CloudEvents-typed broadcast via
            # ``broadcast_credential_event`` — the existing wire used by
            # every credential mutation. The envelope rides as a
            # WorkflowEvent with type ``credential.{auth}.runtime_failed``
            # so frontend consumers can glob-match ``credential.*.*``
            # without inventing a new wire-frame key. Surface a
            # ``credential`` block in the operation response so the user
            # gets a structured error envelope rather than a raw string.
            provider = getattr(e, "provider", None)
            reason = getattr(e, "reason", "denied")
            auth = getattr(e, "auth", "api_key")
            # Normalize "oauth2" -> "oauth" so the event type aligns with
            # the existing CloudEvents naming (``credential.oauth.connected``,
            # ``credential.oauth.disconnected``, ``credential.oauth.validated``).
            auth_kind = "oauth" if auth == "oauth2" else auth
            workflow_id: Optional[str] = None
            if isinstance(context.raw, dict):
                workflow_id = context.raw.get("workflow_id")
            if provider:
                try:
                    from services.status_broadcaster import get_status_broadcaster

                    broadcaster = get_status_broadcaster()
                    await broadcaster.broadcast_credential_event(
                        event_type=f"credential.{auth_kind}.runtime_failed",
                        provider=provider,
                        workflow_id=workflow_id,
                        reason=reason,
                        node_id=node_id,
                        error=str(e),
                    )
                except Exception:
                    # Broadcast failure must never mask the original error.
                    logger.debug(
                        "[%s] failed to broadcast credential runtime failure for %s",
                        self.type,
                        provider,
                        exc_info=True,
                    )
            extra: Optional[Dict[str, Any]] = None
            if provider:
                extra = {
                    "credential": {
                        "provider": provider,
                        "reason": reason,
                        "remediation": "add_key" if reason == "missing" else "reconnect",
                    }
                }
            return self._wrap_error(
                start_time=start_time,
                error=str(e),
                error_type="PermissionDeniedError",
                extra=extra,
            )
        except NodeUserError as e:
            # Expected, user-correctable: log a single WARN line so it
            # shows up in operator logs, but skip the traceback — the
            # LLM gets the message in the structured response and can
            # retry with corrected input. The line carries an excerpt: the
            # message can hold a whole response body.
            logger.warning("[%s] %s op %s: %s", self.type, op_name, type(e).__name__, log_excerpt(e))
            return self._wrap_error(start_time=start_time, error=str(e), extra={**e.as_dict(), **(_refused_connection(type(self), e) or {})})
        except NodeWaitInterrupted as e:
            # Not a failure: the process is going away mid-wait. The activity
            # wrapper turns this envelope into a retryable error.
            logger.info("[%s] %s op wait interrupted: %s", self.type, op_name, e)
            return self._wrap_error(
                start_time=start_time,
                error=str(e) or "Wait interrupted",
                error_type=NODE_WAIT_INTERRUPTED,
            )
        except Exception as e:
            # A refusal that clears by itself (an HTTP 408, 429 or 5xx) is an
            # expected failure: one WARN line, reported to the activity
            # wrapper when it runs this node (TRANSIENT_FAILURES_KEY). The
            # envelope is the same either way. A refused sign-in is the
            # owner's to renew, not a bug. Anything else is one and keeps its
            # traceback.
            transient = _transient_failure(self.type, e)
            refused = _refused_connection(type(self), e)
            if transient is None and refused is None:
                logger.exception("[%s] operation %s failed", self.type, op_name)
            else:
                logger.warning("[%s] %s op %s: %s", self.type, op_name, type(e).__name__, log_excerpt(e))
                reports = context.raw.get(TRANSIENT_FAILURES_KEY) if isinstance(context.raw, dict) else None
                if transient is not None and isinstance(reports, dict):
                    reports[node_id] = transient
            return self._wrap_error(start_time=start_time, error=str(e), error_type=type(e).__name__, extra=refused)

        return self._wrap_success(start_time=start_time, result=result)

    # ---- AI-tool invocation path ------------------------------------------

    async def execute_as_tool(
        self,
        tool_args: Dict[str, Any],
        node_params: Dict[str, Any],
        context: NodeContext,
    ) -> Dict[str, Any]:
        """LLM-invoked tool call with separate input/config validation.

        The AI model supplies ``tool_args`` while ``node_params`` carries
        persisted configuration. ToolNode subclasses may declare a distinct
        ``ToolInput`` model. The two payloads are validated independently and
        made available to the operation as follows:

        * Default/legacy tools (``ToolInput is Params``) receive the combined
          Params object. Model arguments retain their historical precedence,
          except fields explicitly listed in ``server_controlled_fields``.
        * Split-schema tools receive the validated ToolInput object; validated
          configuration is available only through
          ``ctx.raw["_tool_config"]``. It is never copied into model input.

        Trusted workflow/node scope always remains on NodeContext and is never
        sourced from model arguments.

        Unwraps the :meth:`_wrap_success` envelope to a flat dict —
        tool-call responses fed back into an LLM shouldn't include
        execution_time / timestamp chrome. Errors retain ``success: False``
        and their classification so callers can distinguish them from a
        successful flat payload. Plugins may opt into
        additional non-null output fields with ``tool_error_fields``.

        ToolNode overrides :meth:`_wrap_success` to return flat, so this
        method is idempotent there. ActionNode+``usable_as_tool`` classes
        get their ``{success, result}`` envelope unwrapped.
        """
        from services.plugin.tool import ToolNode

        locked = locked_tool_fields(type(self))
        is_tool_node = isinstance(self, ToolNode)
        if not is_tool_node:
            # Dual-purpose ActionNodes retain the established tool contract
            # (model arguments win the merge) except for locked fields, which
            # come from the node's settings only. ToolInput is a ToolNode
            # extension and must not change them.
            model_args = {k: v for k, v in (tool_args or {}).items() if k not in locked}
            envelope = await self.execute(
                context.node_id,
                {**node_params, **model_args},
                context,
            )
            if "success" not in envelope:
                return envelope
            if envelope.get("success") is False:
                return self._tool_error_payload(envelope)
            result = envelope.get("result")
            return result if isinstance(result, dict) else {"result": result}

        input_model = type(self).tool_input_model()

        try:
            validated_input = input_model.model_validate(tool_args)
            # Only arguments the model actually supplied participate in the
            # compatibility merge. Otherwise ToolInput defaults would
            # overwrite an operator's persisted value even though the model
            # never attempted to set that field.
            input_payload = validated_input.model_dump(exclude_unset=True)

            if input_model is self.Params:
                # Validate the persisted subset on its own before combining
                # it with invocation arguments. Required Params fields are
                # often model-supplied on legacy tools, hence the derived
                # partial model rather than treating an omitted argument as a
                # malformed node configuration.
                type(self).partial_config_model().model_validate(node_params)
                # Preserve the legacy contract for existing plugins, while
                # letting a plugin lock specific settings: a locked field
                # comes from the node's settings, or else its default, never
                # from the model.
                effective = {
                    **node_params,
                    **{k: v for k, v in input_payload.items() if k not in locked},
                }
                validated_config = self.Params.model_validate(effective)
                invocation_payload = validated_config.model_dump()
                split_schema = False
            else:
                validated_config = self.Params.model_validate(node_params)
                invocation_payload = input_payload
                split_schema = True
        except ValidationError as e:
            return {
                "success": False,
                "error": f"Invalid tool input/configuration: {format_validation_error(e)}",
                "error_type": "ValidationError",
            }

        # A NodeContext belongs to one invocation, but preserve pre-existing
        # escape-hatch values for tests/adapters that deliberately reuse one.
        marker = object()
        previous_config = context.raw.get("_tool_config", marker)
        previous_input = context.raw.get("_validated_tool_input", marker)
        previous_split = context.raw.get("_split_tool_schema", marker)
        context.raw["_tool_config"] = validated_config
        context.raw["_validated_tool_input"] = validated_input
        context.raw["_split_tool_schema"] = split_schema
        try:
            envelope = await self.execute(context.node_id, invocation_payload, context)
        finally:
            for key, previous in (
                ("_tool_config", previous_config),
                ("_validated_tool_input", previous_input),
                ("_split_tool_schema", previous_split),
            ):
                if previous is marker:
                    context.raw.pop(key, None)
                else:
                    context.raw[key] = previous
        # ToolNode._wrap_success already returns the flat Output payload.
        # A plugin's public payload can itself contain success and result
        # (Task Manager and MCP tools do), so those keys cannot distinguish
        # it from the BaseNode envelope used by ActionNodes above.
        if envelope.get("success") is False:
            return self._tool_error_payload(envelope)
        return envelope

    def _tool_error_payload(self, envelope: Dict[str, Any]) -> Dict[str, Any]:
        """Preserve failure semantics, the connection the call needs, and
        only declared public metadata."""
        result = {"success": False, "error": envelope.get("error", "tool execution failed")}
        for name in self.tool_error_fields | {"error_type", "hint", "requires_user_action", "retryable", "credential"}:
            if name != "error" and name in envelope and envelope[name] is not None:
                result[name] = envelope[name]
        return result

    # ---- internals --------------------------------------------------------

    def _validate_params(self, parameters: Dict[str, Any]) -> BaseModel:
        return self.Params.model_validate(parameters)

    def _pick_operation(self, parameters: Dict[str, Any]) -> str:
        """Multi-op nodes read ``parameters['operation']``. Single-op
        nodes return the one registered name regardless."""
        if not self._operations:
            return ""
        if len(self._operations) == 1:
            return next(iter(self._operations))
        return str(parameters.get("operation", ""))

    async def _run_operation(
        self,
        spec: OperationSpec,
        params_obj: BaseModel,
        ctx: NodeContext,
    ) -> Any:
        """Execute either declarative routing or the method body."""
        if spec.routing is not None:
            # Pure-declarative: routing handles everything, method body
            # is expected to be empty.
            if not self.credentials:
                raise RuntimeError(
                    f"Node {self.type} op {spec.name} has routing but no " "credentials declared — routing needs a Connection."
                )
            cred = self.credentials[0]
            conn = ctx.connection(cred.id)
            try:
                return await execute_routing(
                    spec.routing,
                    params=params_obj.model_dump(),
                    connection=conn,
                )
            finally:
                await conn.aclose()

        # Imperative: invoke the method body (bound via descriptor).
        method = spec.method.__get__(self, type(self))
        return await method(ctx, params_obj)

    @classmethod
    def interpret_result(cls, result: Dict[str, Any]) -> tuple[bool, Any, Optional[str]]:
        """Unify success/error semantics across node base classes.

        Returns ``(success, payload, error_message)``. The F4.A activity
        wrapper calls this so broadcast plumbing stays plugin-agnostic.

        Default contract: the standard ``{success, result, error?, …}``
        envelope produced by :meth:`_wrap_success` / :meth:`_wrap_error`.
        :class:`ToolNode` overrides — its :meth:`_wrap_success` returns
        a flat dict (the LLM-feedable shape).
        """
        if result.get("success"):
            return True, result.get("result", {}), None
        return False, None, result.get("error")

    def _serialize_result(self, result: Any) -> Any:
        """Enforce the declared ``Output`` contract at the serialization
        boundary — the same semantics FastAPI applies to ``response_model``
        (validate, coerce, serialize). ``model_dump(mode="json")`` guarantees
        the payload is JSON-compatible (datetimes → ISO strings, enums →
        values) before it reaches node_outputs persistence and the WS
        broadcast. Dict results from plugins without a declared ``Output``
        pass through untouched.

        Raises ``pydantic.ValidationError`` (or
        ``pydantic_core.PydanticSerializationError``) when the operation
        returned data violating its own declared contract — a plugin bug
        that must fail loudly instead of silently corrupting downstream
        stores (callers convert it to the standard error envelope).
        """
        if isinstance(result, BaseModel):
            payload = result.model_dump(mode="json")
        elif isinstance(result, dict) and self.Output is not _EmptyOutput:
            # ``exclude_unset`` preserves the producer's exact key set —
            # declared-but-absent Optional fields must not materialise as
            # ``None`` keys in the payload (validate + coerce + serialize,
            # without reshaping what the operation chose to return).
            payload = self.Output.model_validate(result).model_dump(
                mode="json", exclude_unset=True
            )
        else:
            payload = result

        self._check_result_size(payload)
        return payload

    def _check_result_size(self, payload: Any) -> None:
        """Warn on a large node result; refuse one Temporal cannot carry.

        A node result is not stored once. It is written to ``node_outputs``
        three times, broadcast twice, retained in the status cache, aggregated
        into the workflow result, copied into **every downstream activity's
        input**, and — when the node is ``usable_as_tool`` — serialized into an
        LLM message.

        Two thresholds, and the difference between them matters:

        * At the **warning** threshold this only logs. Some existing nodes
          legitimately return hundreds of KB (a parsed document, a long
          transcript) and breaking them would be a regression.
        * At the **error** threshold it raises. That is not a new failure: a
          payload over Temporal's limit is rejected by the converter anyway
          (except on an install that stores large payloads outside Event
          History, ``services/temporal/payload_store.py``; there this guard
          is what refuses the result, and it stays because every other copy
          listed above remains).
          What changes is *how* it fails — ``NodeUserError`` is already in
          ``NON_RETRYABLE_ERROR_TYPES``, so instead of three attempts that
          re-run the work (and re-bill whatever produced it) before reporting
          a generic converter error, the run stops immediately with a message
          naming the node and the size.

        This is also why no Temporal-internal error type had to be named: the
        payload never reaches the converter. The installed SDK enforces the
        limit in its Rust core and exposes no Python class to add to a
        non-retryable list, so catching it there was not possible anyway.
        """
        if payload is None:
            return
        try:
            from pydantic_core import to_json

            size = len(to_json(payload, inf_nan_mode="null", fallback=str))
        except Exception:
            # Sizing is diagnostics; never fail a result over it.
            return

        if size >= TEMPORAL_PAYLOAD_ERROR_BYTES:
            raise NodeUserError(
                f"{self.type} returned {size // 1024} KB, over the "
                f"{TEMPORAL_PAYLOAD_ERROR_BYTES // (1024 * 1024)} MB the "
                "workflow engine can carry. Large data belongs in the "
                "workspace: write it to a file and return a reference "
                "(see services/media for the audio case)."
            )
        if size >= TEMPORAL_PAYLOAD_WARN_BYTES:
            logger.warning(
                "large node result",
                node_type=self.type,
                size_bytes=size,
                limit_bytes=TEMPORAL_PAYLOAD_ERROR_BYTES,
            )

    def _wrap_success(self, *, start_time: float, result: Any) -> Dict[str, Any]:
        """95%-universal return shape. Subclasses (ToolNode) override."""
        from pydantic_core import PydanticSerializationError

        try:
            result_data = self._serialize_result(result)
        except (ValidationError, PydanticSerializationError) as e:
            logger.exception(
                "[%s] operation result violates declared Output contract",
                self.type,
            )
            return self._wrap_error(
                start_time=start_time,
                error=f"Output contract violation: {e}",
                error_type="OutputValidationError",
            )
        return {
            "success": True,
            "result": result_data,
            "execution_time": round(time.time() - start_time, 3),
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }

    def _wrap_error(
        self,
        *,
        start_time: float,
        error: str,
        error_type: str = "Error",
        extra: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        envelope: Dict[str, Any] = {
            "success": False,
            "error": error,
            "error_type": error_type,
            "execution_time": round(time.time() - start_time, 3),
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }
        if extra:
            envelope.update(extra)
        return envelope

    # ---- Temporal ---------------------------------------------------------

    @classmethod
    def as_activity(cls):
        """Wrap this node as a ``@activity.defn`` callable for Temporal
        worker registration (F4.A). Stable activity name:
        ``node.{type}.v{version}``.

        Accepts the same ``context`` dict shape as the legacy
        ``execute_node_activity`` so the orchestrator can swap by name
        without reshaping the payload. Delegates to
        ``workflow_service.execute_node(...)`` — same execution pipeline
        the WebSocket path uses — so status broadcasts, parameter
        fetching, NodeContext build, and error handling all match. The
        Temporal worker shares the FastAPI process, so direct DI works.

        Returns the decorated async function; the worker collects these
        into ``activities=[...]``.
        """
        from temporalio import activity
        from temporalio.exceptions import ApplicationError, ApplicationErrorCategory

        activity_name = f"node.{cls.type}.v{cls.version}"

        @activity.defn(name=activity_name)
        async def _node_activity(context: Dict[str, Any]) -> Dict[str, Any]:
            from datetime import datetime
            from core.container import container
            from services.status_broadcaster import get_status_broadcaster

            node_id = context["node_id"]
            workflow_id = context.get("workflow_id")
            execution_id = context.get("execution_id")
            broadcaster = get_status_broadcaster()

            # Pre-executed trigger nodes — return cached output without dispatching.
            if context.get("pre_executed"):
                activity.logger.debug(f"Node {node_id} pre-executed; passthrough")
                result = {
                    "success": True,
                    "node_id": node_id,
                    "node_type": cls.type,
                    "result": context.get("trigger_output", {}),
                    "pre_executed": True,
                    "execution_id": execution_id,
                    "timestamp": datetime.now().isoformat(),
                }
                await broadcaster.update_node_status(
                    node_id,
                    "success",
                    result,
                    workflow_id=workflow_id,
                )
                return result

            # Disabled nodes — skip.
            node_data = context.get("node_data", {})
            if node_data.get("disabled"):
                activity.logger.debug(f"Node {node_id} disabled; skipping")
                result = {
                    "success": True,
                    "node_id": node_id,
                    "node_type": cls.type,
                    "skipped": True,
                    "reason": "disabled",
                    "execution_id": execution_id,
                    "timestamp": datetime.now().isoformat(),
                }
                await broadcaster.update_node_status(
                    node_id,
                    "skipped",
                    {"disabled": True, "execution_id": execution_id},
                    workflow_id=workflow_id,
                )
                return result

            # Chat (services/chat/steps.py): a tool call of a run the owner
            # stopped is answered without running, unless the owner allowed
            # it and it is claimed (it must run or be recorded as not run);
            # a tool call of the agent answering a chat run shows as a
            # working step. A later attempt of a call that is not safe to
            # repeat follows one that broke off and may have run, so it goes on
            # to the redo guard below instead of answering that it did not run.
            from services.approvals import tool_calls as approval_calls
            from services.chat import steps as chat_steps

            later = activity.info().attempt > 1
            if (
                context.get("approval_execution") is None
                and await chat_steps.run_stopped(context)
                and (not later or await approval_calls.repeatable_call(context, cls, node_data))
            ):
                if later:
                    # The step an earlier attempt left open (a planned retry
                    # or an interrupted wait) ends here (the hub drops the
                    # repeated start).
                    await chat_steps.end(chat_steps.begin(context, cls), state="skipped")
                result = {
                    "success": True,
                    "node_id": node_id,
                    "node_type": cls.type,
                    "result": dict(chat_steps.STOPPED_RESULT),
                    "execution_id": execution_id,
                    "timestamp": datetime.now().isoformat(),
                }
                await broadcaster.update_node_status(
                    node_id,
                    "skipped",
                    {"stopped": True, "execution_id": execution_id},
                    workflow_id=workflow_id,
                )
                return result
            chat_step = chat_steps.begin(context, cls)

            # Approvals (services/approvals/tool_calls.py): a tool call that
            # sends waits for the owner while the workflow asks first, and a
            # send the owner approved runs only under its claim.
            checked = await approval_calls.check(context, cls)
            if checked.result is not None:
                result = {
                    "node_id": node_id,
                    "node_type": cls.type,
                    "execution_id": execution_id,
                    "timestamp": datetime.now().isoformat(),
                    **checked.result,
                }
                held = result.get("success") is not False
                await chat_steps.end(chat_step, state="done" if held else "failed", detail="Waiting for your OK" if result.get("approval_id") else None)
                await broadcaster.update_node_status(
                    node_id,
                    "success" if held else "error",
                    {"held": bool(result.get("approval_id")), "execution_id": execution_id}
                    if held
                    else {"error": result.get("error"), "execution_id": execution_id},
                    workflow_id=workflow_id,
                )
                return result
            if checked.node_data is not None:
                node_data = checked.node_data
            if checked.tool_args is not None:
                context = {**context, "tool_args": checked.tool_args}
            # A call runs at most once unless it is safe to repeat: a later
            # attempt (the one before broke off) answers that it may already
            # have happened, and the owner gets a card.
            redo = await approval_calls.redo_refusal(context, cls, node_data)
            if redo is not None:
                result = {
                    "node_id": node_id,
                    "node_type": cls.type,
                    "execution_id": execution_id,
                    "timestamp": datetime.now().isoformat(),
                    **redo,
                }
                await approval_calls.record_unknown(context, cls, node_data, result, checked=checked)
                sent = redo["error_type"] == "SendOutcomeUnknown"
                await chat_steps.end(chat_step, state="failed", detail="It may already have gone out" if sent else "It may already have happened")
                await broadcaster.update_node_status(
                    node_id,
                    "error",
                    {"error": redo["error"], "execution_id": execution_id,
                     **{key: redo[key] for key in ("hint", "requires_user_action", "error_type") if key in redo}},
                    workflow_id=workflow_id,
                )
                return result

            # Broadcast executing — UI cyan-glow.
            await broadcaster.update_node_status(
                node_id,
                "executing",
                {"node_type": cls.type, "execution_id": execution_id},
                workflow_id=workflow_id,
            )

            # Wave 17.6: periodic heartbeat DURING the body. The bracketing
            # beats below only fire at start + completion — a browser /
            # CLI-agent body running 5+ minutes between them exceeds the
            # heartbeat_timeout (2 min default) with no beat, so a laptop
            # sleep mid-body wasn't detected until start_to_close (10 min).
            # A 30s background beat keeps detection within one
            # heartbeat_timeout window. Skipped when the plugin's
            # start_to_close fits inside heartbeat_timeout (nothing to gain).
            beat_task: Optional[asyncio.Task] = None
            if cls.start_to_close_timeout > cls.heartbeat_timeout:

                async def _beat_loop() -> None:
                    while True:
                        await asyncio.sleep(30)
                        activity.heartbeat(f"Still executing {cls.type}: {node_id}")

                beat_task = asyncio.create_task(_beat_loop())

            try:
                # Heartbeat the long-running side of the pipeline.
                activity.heartbeat(f"Executing {cls.type}: {node_id}")

                # Delegate to the same pipeline the WS handler uses. Parameters
                # are read from DB inside execute_node (handler-specific). The
                # legacy execute_node_activity does this via a WS roundtrip;
                # per-type activities skip the loopback because the worker
                # shares the FastAPI process.
                workflow_service = container.workflow_service()
                # Forward any non-standard context keys (e.g.
                # ``auto_rebind_tools`` for agentBuilder) through the
                # ``extras`` channel so they land in NodeContext.raw.
                extras: Dict[str, Any] = {}
                if context.get("pi_harness_version") == 1:
                    from services.temporal.pi_inline_delegation import forward_inline_scope
                    extras.update(forward_inline_scope(context))
                for key in (
                    "auto_rebind_tools",
                    "pi_harness_version",
                    "invoking_agent_node_id",
                    "agent_iteration",
                    "tool_call_index",
                    "tool_call_id",
                    "parent_node_id",
                    "team_lead_node_id",
                    "root_execution_id",
                    "agent_protocol_version", "agent_lifecycle_version",
                    "agent_instance_id", "agent_run_id", "agent_instance_scope", "agent_instance_role",
                    "agent_admission_state", "agent_runtime", "agent_operation", "agent_template",
                    "team_task_id", "task_attempt", "employee_job_id",
                    # The model's unmerged arguments for an LLM-invoked tool
                    # call; routes ToolNodes through execute_as_tool in the
                    # legacy handler so split-schema ToolInput validation
                    # applies on the Temporal path too.
                    "tool_args",
                    # Conversation scope. MachinaWorkflow stamps these on a
                    # deployed run; the Context descriptor builder returns
                    # None without ``generation``, which silently drops the
                    # ``input-context`` edge for every node that runs as a
                    # per-type activity (claude_code_agent, rlm_agent).
                    "generation",
                    "graphVersion",
                    "context_execution_id",
                    "context_session_id",
                    "data_scope_id",
                    # The chat run this run answers (MachinaWorkflow sets it
                    # for a run the owner's chat message started).
                    "run_scope",
                    "runtime_behavior_version",
                    # A tool call of the agent answering a chat run: where
                    # what it shows goes (show_ui, services/chat/parts.py).
                    "chat_stream",
                    "chat_run_id",
                    # The scope this plugin reads itself (context_keys).
                    *cls.context_keys,
                ):
                    if key in context:
                        extras[key] = context[key]
                # Where this node's body reports a transient failure.
                transient_failures: Dict[str, Any] = {}
                extras[TRANSIENT_FAILURES_KEY] = transient_failures
                result = await workflow_service.execute_node(
                    node_id=node_id,
                    node_type=cls.type,
                    parameters=node_data,
                    nodes=context.get("nodes", []),
                    edges=context.get("edges", []),
                    session_id=context.get("session_id", "default"),
                    execution_id=context.get("execution_id"),
                    workflow_id=workflow_id,
                    outputs=context.get("inputs", {}),
                    extras=extras or None,
                    user_id=str(context.get("user_id") or "owner"),
                )

                result["node_id"] = node_id
                result["node_type"] = cls.type
                result.setdefault("execution_id", execution_id)
                result["timestamp"] = datetime.now().isoformat()

                # Polymorphic dispatch — each node base class owns its
                # result contract. ToolNode returns flat dicts; ActionNode
                # / TriggerNode return the {success, result} envelope.
                # cls.interpret_result() normalizes both into (success,
                # payload, error_message).
                step_detail = chat_steps.take_detail(result)
                success, payload, error = cls.interpret_result(result)
                if success:
                    await chat_steps.number_sources(context, cls, result)
                # A call whose body reported a transient failure runs again
                # under the activity's retry policy (RFC-0004 Q9). The report,
                # not the public result, supplies its transient classification
                # and requested wait. Like an interrupted wait below, the attempt
                # ends no step, records nothing and shows no error.
                transient = transient_failures.get(node_id)
                retry = (
                    await _planned_retry(cls, context, node_data, transient, result.get("error"))
                    if transient is not None
                    else None
                )
                if chat_step is not None and retry is None and not (
                    not success and result.get("error_type") == NODE_WAIT_INTERRUPTED
                ):
                    await chat_steps.end(chat_step, state="done" if success else "failed", detail=step_detail)
                if retry is not None:
                    activity.logger.info(
                        f"Node {node_id} failed transiently; the attempt will be retried: {log_excerpt(retry.message)}"
                    )
                    raise retry
                if not success and result.get("error_type") == NODE_WAIT_INTERRUPTED:
                    # The body stopped waiting because this worker is going
                    # away, not because the work failed. Fail the attempt
                    # retryably so Temporal runs another one, which resumes the
                    # same wait. No error status is broadcast: the node is
                    # still waiting as far as the user is concerned.
                    activity.logger.info(f"Node {node_id} wait interrupted; the attempt will be retried")
                    raise ApplicationError(
                        error or "Wait interrupted",
                        type=NODE_WAIT_INTERRUPTED,
                        non_retryable=False,
                    )
                # Recorded once the attempt is over: an interrupted wait
                # (above) runs again and is recorded then.
                if checked.record is not None:
                    await checked.record(result)
                # A call that failed for lack of a connection asks the owner
                # for it (services/approvals/connections.py).
                if not success:
                    from services.approvals import connections

                    result = await connections.ask({**context, "node_data": node_data}, cls, result)
                if success:
                    correlated_payload = (
                        {**payload, "execution_id": execution_id}
                        if isinstance(payload, dict)
                        else {"result": payload, "execution_id": execution_id}
                    )
                    activity.logger.info(f"Node {node_id} succeeded")
                    await broadcaster.update_node_status(
                        node_id,
                        "success",
                        correlated_payload,
                        workflow_id=workflow_id,
                    )
                    await broadcaster.update_node_output(
                        node_id,
                        correlated_payload,
                        workflow_id=workflow_id,
                    )
                else:
                    activity.logger.warning(f"Node {node_id} failed: {log_excerpt(error)}")
                    await broadcaster.update_node_status(
                        node_id,
                        "error",
                        {"error": error, "execution_id": execution_id,
                         **{key: result[key] for key in ("hint", "requires_user_action", "error_type") if key in result}},
                        workflow_id=workflow_id,
                    )

                activity.heartbeat(f"Node {node_id} completed")
                return result

            except asyncio.CancelledError:
                # Cancelled mid-call: the run stopped it, its heartbeat lapsed,
                # or the worker is shutting down. A call that is not safe to
                # repeat may have happened, so the owner gets a card at once.
                # On a worker shutdown a call safe to repeat runs again
                # (retryable); any other answers now, since a later attempt
                # could only refuse it. Anything else stays a cancel.
                # A call whose generation is over (the owner's Reset
                # terminates its runs and clears what they showed) has nobody
                # left to tell: no card, step or status, only the cancel.
                if await approval_calls.outlived_generation(context):
                    raise
                details = activity.cancellation_details()
                shutdown = bool(details is not None and details.worker_shutdown and not details.cancel_requested)
                answer: Optional[Dict[str, Any]] = None
                if context.get("approval_execution") is None and not await approval_calls.repeatable_call(context, cls, node_data):
                    answer = {
                        "node_id": node_id,
                        "node_type": cls.type,
                        "execution_id": execution_id,
                        "timestamp": datetime.now().isoformat(),
                        **approval_calls.unknown_answer(context, cls, node_data),
                    }
                    await approval_calls.record_unknown(context, cls, node_data, answer, checked=checked)
                elif shutdown:
                    activity.logger.info(f"Node {node_id} interrupted by a worker shutdown; failing the attempt retryably")
                    raise ApplicationError("Wait interrupted", type=NODE_WAIT_INTERRUPTED, non_retryable=False)
                maybe = None
                if answer:
                    maybe = "It may already have gone out" if answer["error_type"] == "SendOutcomeUnknown" else "It may already have happened"
                await chat_steps.end(chat_step, state="failed", detail=maybe)
                await broadcaster.update_node_status(
                    node_id,
                    "error",
                    {"error": answer["error"] if answer else "Cancelled", "execution_id": execution_id,
                     **{key: answer[key] for key in ("hint", "requires_user_action", "error_type") if answer and key in answer}},
                    workflow_id=workflow_id,
                )
                if shutdown:
                    return answer
                raise
            except Exception as e:
                if isinstance(e, ApplicationError) and (
                    e.type == NODE_WAIT_INTERRUPTED or e.category == ApplicationErrorCategory.BENIGN
                ):
                    raise
                error_msg = f"{type(e).__name__}: {e}"
                activity.logger.error(f"Node {node_id} crashed: {log_excerpt(error_msg)}")
                await chat_steps.end(chat_step, state="failed")
                await broadcaster.update_node_status(
                    node_id,
                    "error",
                    {"error": error_msg, "execution_id": execution_id},
                    workflow_id=workflow_id,
                )
                raise
            finally:
                if beat_task is not None:
                    beat_task.cancel()

        return _node_activity


# ---------------------------------------------------------------------------
# Connection factory — avoids circular import with NodeContext.


def _make_connection_factory(
    node_cls: Type[BaseNode],
    context: Dict[str, Any],
) -> Callable[[str], Connection]:
    from constants import DEFAULT_CREDENTIAL_CUSTOMER_ID

    # Credentials are scoped by ``credential_customer_id``, NOT by the
    # tenancy principal. Reading ``user_id`` here is what made a real
    # authenticated subject break every OAuth-backed node: tokens are
    # stored under the installation's customer id, not the logged-in user's.
    user_id = context.get(
        "credential_customer_id", DEFAULT_CREDENTIAL_CUSTOMER_ID
    )
    session_id = context.get("session_id", "default")
    node_id = context.get("node_id")
    # Precompute credential lookup once.
    creds_by_id: Dict[str, Type[Credential]] = {c.id: c for c in node_cls.credentials}

    def factory(credential_id: str) -> Connection:
        cred_cls = creds_by_id.get(credential_id)
        if cred_cls is None:
            raise RuntimeError(
                f"Node {node_cls.type} did not declare credential '{credential_id}' "
                f"but tried to use it. Add it to the `credentials` class attribute."
            )
        return Connection(
            cred_cls,
            user_id=user_id,
            session_id=session_id,
            node_id=node_id,
        )

    return factory
