"""F4.B: per-turn agent activities for ``AgentWorkflow``.

The in-process ``execute_agent`` / ``execute_chat_agent`` in
``services/ai.py`` run the entire agent loop inside a single Temporal
activity. F4.B splits that loop across Temporal workflow boundaries so
tool calls can land as separate activities on per-type worker pools (per
RFC §6.3 plus the F4 deferred follow-up). Activities defined here:

- :func:`execute_llm_step` — one ``chat_model.ainvoke()`` turn. Returns
  either ``{"kind": "final", ...}`` (no tool calls) or
  ``{"kind": "tool_calls", "calls": [...], ...}`` for the workflow to
  schedule. **Lives on TaskQueue.AI_HEAVY** when the per-queue pool is
  wired (until then, default queue is fine).
- :func:`persist_agent_turn` — append one human/AI message pair to the
  connected ``simpleMemory`` markdown via the same helpers
  ``services.ai`` uses today. Per user decision (plan §15) memory
  appends per turn, not on completion, so workflow failures don't lose
  progress.
- :func:`compact_context` — summarize the live conversation via
  ``CompactionService`` when token thresholds trip. The workflow swaps
  its ``messages`` for the summary; token accounting stays in the
  workflow state.

Determinism: every activity is a leaf computation (LLM ainvoke, DB
write, summarisation). The workflow that calls them is sandboxed=False
and may read frozen registry dicts deterministically.

References:
- Temporal AI Cookbook -- https://docs.temporal.io/ai-cookbook
- ``temporalio.contrib.openai_agents.activity_as_tool`` mirrors this
  pattern; we re-implement manually because OpenCompany uses native SDK
  (``chat_model.bind_tools`` for schema generation) rather than the
  OpenAI Agents SDK.
"""

from __future__ import annotations

from services.agent_bindings import is_runtime_tool, node_tools, unique_node_bindings, rebind_allowed, ParameterSnapshotDatabase, extend_runtime_graph, compact_temporal_binding

import asyncio
from dataclasses import asdict
from datetime import timedelta
import hashlib
import json
import logging
import re
from typing import Any, Dict, List, Mapping, Optional

from temporalio import activity
from temporalio.exceptions import ApplicationError, ApplicationErrorCategory


logger = logging.getLogger(__name__)

# Byte ceiling for the stored conversation returned by ``prepare_agent_payload``
# as a fresh-run seed; the whole activity result must stay under Temporal's
# 2 MiB payload error limit. Over the cap the load raises the non-retryable
# ``ConversationTooLarge`` so the user clears the conversation from the
# Context panel, rather than the agent silently running without its memory.
# New transcripts stay well below it: each external tool result is capped and
# ``AgentWorkflow`` clears old results past ``transcript_budget_bytes`` (see
# ``agent_context_pressure``). Same value as ``_CAN_TRANSCRIPT_MAX_BYTES`` on
# the rollover path.
_SEED_TRANSCRIPT_MAX_BYTES = 1_000_000


def _tool_activity_policy(cls: Any) -> Dict[str, Any]:
    """Freeze declaration values in history rather than consult code on replay.

    A tool with no plugin class (the Skill tool) keeps the base timeouts and
    retries but records no queue: its ``agent.*`` activity runs on the
    agent's own queue, where it is registered, not on a plugin pool queue.
    """
    from services.plugin.base import BaseNode

    declared = cls or BaseNode
    retry = declared.retry_policy
    heartbeat = declared.heartbeat_timeout
    return {
        "start_to_close_seconds": declared.start_to_close_timeout.total_seconds(),
        "heartbeat_seconds": heartbeat.total_seconds() if heartbeat else None,
        "task_queue": cls.task_queue if cls else None,
        "retry_policy": {
            "initial_interval_seconds": retry.initial_interval.total_seconds(),
            "backoff_coefficient": retry.backoff_coefficient,
            "maximum_interval_seconds": retry.maximum_interval.total_seconds(),
            "maximum_attempts": retry.maximum_attempts,
            "non_retryable_error_types": list(retry.non_retryable_error_types),
        },
    }


async def _freeze_browser_tools(database, tools: list[dict], context: dict, *, browser_agent: bool = False) -> tuple[dict, int]:
    """Record owner destinations and plugin policies at an Activity boundary."""
    from core.config import Settings
    from services.node_registry import get_node_class
    bindings = dict(context.get("browser_bindings") or {})
    enabled = browser_agent or context.get("browser_routing_version") == 1 or context.get("browser_runtime_version") == 1 or getattr(Settings(), "distributed_mode", False) is True
    version = 0
    if enabled:
        from services.browser_owners import routing_for_node
        for tool in tools:
            if tool.get("node_type") != "browser":
                continue
            node_id = tool["tool_node_id"]
            binding = bindings.get(node_id)
            if binding is None:
                binding = await routing_for_node(database, str(context.get("workflow_id") or ""), node_id, str(context.get("user_id") or "owner"))
                bindings[node_id] = binding
            policy = tool.setdefault("activity_policy", _tool_activity_policy(get_node_class("browser")))
            if binding.get("task_queue"):
                policy.update(task_queue=binding["task_queue"], owner_routing=True)
            version = 1
    return bindings, version

# Activity result shapes — keep these in sync with AgentWorkflow's
# expectations. Pydantic was considered but plain dicts keep the
# payload-serialisation cost flat (Temporal serialises via JSON anyway)
# and avoid pulling Pydantic into the workflow sandbox boundary.

# {"kind": "final", "content": str, "thinking": Optional[str], "usage": dict}
# {"kind": "tool_calls", "calls": [{"id": str, "name": str, "args": dict}], "usage": dict}


def _ensure_llm_contents(messages: List[Any]) -> None:
    """Fail fast when the filtered message list has no invokable content.

    Providers require at least one non-system message (Gemini splits
    SystemMessages into ``system_instruction`` and then rejects the empty
    ``contents`` list with an opaque retryable ``ValueError: contents are
    required``). An empty prompt is an invalid-input condition, so raise
    Temporal's ``ApplicationError`` with ``non_retryable=True`` — the
    documented mechanism for business-rule failures (see
    docs.temporal.io/encyclopedia/retry-policies) — instead of burning
    the retry budget on a deterministic failure.
    """
    if any(
        (getattr(m, "role", None) or getattr(m, "type", ""))
        in ("user", "assistant", "human", "ai", "tool")
        for m in messages
    ):
        return
    from temporalio.exceptions import ApplicationError

    raise ApplicationError(
        "Agent has no invokable content: message list contains no user, "
        "assistant, or tool messages. Provide a non-empty Task Manager mission, "
        "set the agent's 'prompt' parameter, or "
        "connect an input trigger.",
        type="EmptyAgentPrompt",
        non_retryable=True,
    )


def _unsaved_endpoint_error(provider: str) -> Optional[ApplicationError]:
    """The failure for a named endpoint with no key row, else ``None``.

    Saving an endpoint always stores a key (the user's or the declared
    placeholder), so a missing one means the endpoint was removed or never
    chosen. Retrying cannot fix that, and ``MissingAgentProviderCredential``
    is a type the AgentWorkflow shows to the user as is. Only the owner can
    fix it, so it is an expected outcome (BENIGN), not a crash.
    """
    from services.llm.endpoints import unconfigured_endpoint_message

    message = unconfigured_endpoint_message(provider)
    if not message:
        return None
    return ApplicationError(
        message,
        {"hint": "Choose and save a provider credential in Settings > Connectors, then resume.",
         "requires_user_action": True, "retryable": False},
        type="MissingAgentProviderCredential", non_retryable=True,
        category=ApplicationErrorCategory.BENIGN,
    )


async def _resolve_activity_api_key(payload: Dict[str, Any]) -> str:
    """Resolve a provider credential inside an activity, never workflow state.

    Pre-cutover histories already contain ``api_key`` and continue to use it.
    New histories carry only provider/node identifiers so credentials are not
    written into Temporal history. The database fallback preserves nodes that
    keep a key in their own configuration instead of the credential service.
    """

    from core.container import container

    recorded = payload.get("api_key")
    provider = str(payload.get("provider") or "")
    auth = container.auth_service()
    if isinstance(recorded, str) and recorded:
        if getattr(auth, "distributed_credentials", False) is True:
            raise ApplicationError("Distributed execution requires a saved 1Password credential", type="NodeUserError", non_retryable=True)
        return recorded
    scope = {"principal": str(payload["user_id"])} if payload.get("user_id") else {}
    if not scope and payload.get("workflow_id"):
        # Histories predating principal fields can still resolve a newly
        # configured binding under their saved workflow owner's authority.
        saved = await container.database().get_workflow(str(payload["workflow_id"]))
        graph = getattr(saved, "data", None) if saved is not None else None
        if graph is None and isinstance(saved, dict):
            graph = saved.get("data", saved)
        scope = {"principal": str((graph or {}).get("owner_id") or "owner")}
    if getattr(auth, "distributed_credentials", False) is True:
        if recorded:
            raise ApplicationError("Distributed execution requires a saved 1Password credential", type="NodeUserError", non_retryable=True)
        api_key = await auth.resolve_api_key(provider, **scope)
        if not api_key:
            api_key = await auth.resolve_api_key(f"{provider}_api_key", **scope)
        if not api_key:
            raise _unsaved_endpoint_error(provider) or ApplicationError("Configure the provider's 1Password credential", type="MissingAgentProviderCredential", non_retryable=True)
        return str(api_key)
    resolve = getattr(auth, "resolve_api_key", auth.get_api_key)
    api_key = await resolve(provider, **scope)
    if not api_key:
        api_key = await resolve(f"{provider}_api_key", **scope)

    if not api_key and payload.get("node_id"):
        database = container.database()
        parameters = (
            await database.get_node_parameters(str(payload["node_id"])) or {}
        )
        options = parameters.get("options") or {}
        candidate = parameters.get("api_key") or options.get("api_key")
        # The node's own key is for the node's own provider: a run on another
        # one (the model the owner picked in the chat) never sends it there.
        if isinstance(candidate, str) and candidate and parameters.get("provider", "openai") == provider:
            api_key = candidate

    from services.gateway.routing import gateway_covers

    if not api_key and await gateway_covers(provider):
        # No own key: ChatUnifier sends the call through the OpenCompany
        # Gateway with the install's gateway key (services/gateway).
        return ""
    if not api_key:
        raise _unsaved_endpoint_error(provider) or ApplicationError(
            f"API key for provider {provider!r} is not configured",
            {"hint": "Connect the provider in Settings > Connectors, then resume.",
             "requires_user_action": True, "retryable": False},
            type="MissingAgentProviderCredential",
            non_retryable=True,
            category=ApplicationErrorCategory.BENIGN,
        )
    return str(api_key)


def _as_temporal_llm_error(error: Any, *, attempt: Optional[int] = None):
    """Translate a structured SDK failure at the Temporal boundary.

    Raw provider messages can contain payload fragments or internal endpoint
    details. The user-facing message is category-based, while safe
    structured diagnostics remain JSON-safe in ``ApplicationError.details``
    and therefore in Temporal history for operators.
    """

    from services.llm.protocol import valid_retry_delay

    category_value = getattr(getattr(error, "category", None), "value", None)
    category = str(category_value or "unknown")
    provider = str(getattr(error, "provider", None) or "LLM provider")
    safe_message = str(
        getattr(error, "user_message", None)
        or "The language model provider request failed."
    )
    retry_after = valid_retry_delay(getattr(error, "retry_after", None))
    provider_delay = None
    if retry_after is not None:
        candidate = timedelta(seconds=retry_after)
        # Positive floats below timedelta's resolution must not turn
        # the provider hint into an immediate retry loop.
        if candidate > timedelta(0):
            provider_delay = candidate
    details = {
        "provider": provider,
        "category": category,
        "retryable": bool(getattr(error, "retryable", False)),
        "status_code": getattr(error, "status_code", None),
        "provider_code": getattr(error, "provider_code", None),
        "request_id": getattr(error, "request_id", None),
        "retry_after": provider_delay.total_seconds() if provider_delay is not None else None,
        "retry_after_raw": getattr(error, "retry_after_raw", None),
        **({"diagnostic_code": error.diagnostic_code} if getattr(error, "diagnostic_code", None) else {}),
        **({"hint": error.hint} if getattr(error, "hint", None) else {}),
        **({"requires_user_action": True} if getattr(error, "requires_user_action", False) else {}),
    }
    # Honor the provider's own pacing: a 429 with Retry-After should wait
    # exactly that long before the next attempt instead of the policy's
    # generic backoff.
    next_retry_delay = provider_delay if details["retryable"] else None
    if details["retryable"] and next_retry_delay is None and attempt is not None:
        from ._retry_policies import LLM_STEP_RETRY

        next_retry_delay = min(
            LLM_STEP_RETRY.maximum_interval,
            LLM_STEP_RETRY.initial_interval
            * LLM_STEP_RETRY.backoff_coefficient ** min(max(attempt - 1, 0), 20),
        )
    return ApplicationError(
        safe_message,
        details,
        type=f"LLMError.{category}",
        non_retryable=not details["retryable"],
        next_retry_delay=next_retry_delay,
        # A planned retry, or a stop only the owner can fix (credits, quota,
        # key, permission, model, base URL), is an expected outcome: the SDK
        # logs it at DEBUG and counts no failure metric for it. Anything else
        # (an invalid request, an unknown failure) can be our own bug and
        # keeps the SDK's WARNING with its traceback.
        category=(
            ApplicationErrorCategory.BENIGN
            if details["retryable"] or details.get("requires_user_action")
            else ApplicationErrorCategory.UNSPECIFIED
        ),
    )


def _llm_activity_attempt() -> int:
    try:
        return activity.info().attempt
    except RuntimeError:  # direct unit invocation, outside a Temporal activity
        return 1


async def _publish_llm_attempt_status(
    payload: Dict[str, Any], *, error: Any = None, delay: Optional[timedelta] = None,
) -> None:
    """Keep the existing node-status projection honest during activity backoff.

    Retry waits happen inside Temporal, so the workflow cannot emit progress
    until the activity completes. This is a best-effort UI projection only;
    failure to broadcast must never repeat an otherwise successful model call.
    """
    conversation_key = payload.get("conversation_key")
    if not isinstance(conversation_key, Mapping):
        conversation_key = {}
    workflow_id = payload.get("workflow_id") or conversation_key.get("workflow_id")
    node_id = payload.get("node_id")
    if not workflow_id or not node_id:
        return
    data = {
        "agent_type": "temporal",
        "phase": "retry_wait" if error else "llm_step",
        **{key: payload[key] for key in ("iteration", "max_iterations") if key in payload},
    }
    if error is not None:
        data.update({
            "retry_message": error.user_message,
            "retry_after": delay.total_seconds() if delay is not None else None,
            "retry_attempt": _llm_activity_attempt() + 1,
        })
    try:
        from services.status_broadcaster import get_status_broadcaster

        await get_status_broadcaster().update_node_status(node_id, "executing", data, workflow_id=str(workflow_id))
    except Exception:  # noqa: BLE001 - optional status delivery never changes LLM execution
        logger.warning("Could not publish LLM attempt status for node %s", node_id, exc_info=True)


def _native_tool_definition(tool: Any) -> Dict[str, Any]:
    """Serialize an AgentToolSpec (or legacy StructuredTool) for history."""

    definition = getattr(tool, "definition", None)
    if definition is not None:
        return {
            "name": str(definition.name),
            "description": str(definition.description or ""),
            "parameters": dict(definition.parameters or {}),
        }

    schema = getattr(tool, "args_schema", None)
    if isinstance(schema, dict):
        parameters = dict(schema)
    elif schema is not None and hasattr(schema, "model_json_schema"):
        parameters = schema.model_json_schema()
    elif schema is not None and hasattr(schema, "schema"):
        parameters = schema.schema()
    else:
        parameters = {"type": "object", "properties": {}}

    from services.plugin.tool import inline_schema_refs

    return {
        "name": str(getattr(tool, "name", "")),
        "description": str(getattr(tool, "description", "") or ""),
        "parameters": inline_schema_refs(parameters),
    }


async def _await_with_llm_heartbeats(
    awaitable: Any,
    *,
    detail: str,
    interval_seconds: float = 20.0,
    provider: Optional[str] = None,
) -> Any:
    """Heartbeat a request, optionally ending it before the activity deadline.

    Native steps opt in with their provider reference. Compaction also uses
    this helper, but includes post-inference persistence and must not retry
    completed inference because a later write was slow. The request's own
    errors remain distinct from both our deadline and the heartbeat interval.
    """

    timeout_seconds = None
    if provider is not None:
        try:
            attempt_timeout = activity.info().start_to_close_timeout
        except RuntimeError:  # direct unit invocation, outside a Temporal activity
            attempt_timeout = None
        timeout_seconds = max(1.0, (attempt_timeout or timedelta(minutes=10)).total_seconds() - 30.0)

    task = asyncio.ensure_future(awaitable)
    deadline = asyncio.timeout(timeout_seconds)
    try:
        async with deadline:
            while True:
                done, _pending = await asyncio.wait({task}, timeout=interval_seconds)
                if done:
                    return task.result()
                activity.heartbeat(detail)
    except TimeoutError:
        if not deadline.expired():
            raise
        from services.llm.protocol import LLMError, LLMErrorCategory

        raise LLMError(
            message="The provider call exceeded its attempt deadline.",
            provider=provider,
            category=LLMErrorCategory.TIMEOUT,
            retryable=True,
        ) from None
    finally:
        if not task.done():
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)


#: ``_until_chat_run_stops`` result when the owner stopped the run.
_STOPPED = object()


async def _chat_run_stopping(run_id: str) -> bool:
    """Whether the owner asked this chat run to stop. A failed read is
    "no": stopping is never worth failing a step over."""
    try:
        from core.container import container
        from services.chat import ledger

        return await ledger.is_stopping(container.database(), run_id)
    except Exception:  # noqa: BLE001
        logger.warning("Could not read whether a chat run is stopping", exc_info=True)
        return False


async def _until_chat_run_stops(call: Any, run_id: Optional[str]) -> Any:
    """Await a model call, or return ``_STOPPED`` as soon as the chat run it
    works for is stopped (polled every ``runs.stop_poll_s``: a heartbeat-
    borne cancel arrives too late to stop a stream mid-sentence)."""
    if not run_id:
        return await call
    from services.chat.config import runs_setting

    poll = max(0.05, runs_setting("stop_poll_s"))

    async def watch() -> None:
        while not await _chat_run_stopping(run_id):
            await asyncio.sleep(poll)

    task = asyncio.ensure_future(call)
    watcher = asyncio.ensure_future(watch())
    try:
        done, _ = await asyncio.wait({task, watcher}, return_when=asyncio.FIRST_COMPLETED)
        if task in done:
            return task.result()
        return _STOPPED
    finally:
        for pending in (task, watcher):
            if not pending.done():
                pending.cancel()
        await asyncio.gather(task, watcher, return_exceptions=True)


async def _stopped_llm_step(
    payload: Dict[str, Any], messages: List[Any], *, partial: str, reason: str = "stopped"
) -> Dict[str, Any]:
    """The step's result when the run ends here without a model call: the
    owner stopped it (``reason`` ``stopped``), or it reached its spend limit
    or its employee's monthly budget (``spend_limit``, with the notice as
    ``partial``). What was written so
    far (possibly nothing) is the final answer. The conversation keeps the
    turn as far as it went: the request (its tool results included, so no
    call is left unanswered) and the partial answer, marked stopped; nothing
    is added when nothing was written."""
    from services.llm.protocol import ContentBlock, Message, Usage, message_to_wire

    sent = [dict(message_to_wire(message)) for message in messages]
    assistant = Message(
        role="assistant",
        content=partial,
        blocks=[ContentBlock(type="text", text=partial, metadata={"stopped": True})] if partial else [],
    )
    assistant_wire = dict(message_to_wire(assistant))
    await _save_conversation(payload, sent=sent, assistant_wire=assistant_wire if partial else None)
    result: Dict[str, Any] = {
        "kind": "final",
        "assistant_message": assistant_wire,
        "content": partial,
        "thinking": None,
        "usage": asdict(Usage()),
        "stopped": True,
    }
    if payload.get("include_finish_reason"):
        result["finish_reason"] = reason
    return result


async def _execute_native_llm_step(payload: Dict[str, Any]) -> Dict[str, Any]:
    """Run one native-SDK model turn and retain the v1 activity envelope."""

    from core.container import container
    from services.agent_runtime import run_native_llm_step
    from services.chat.stream import ChatStreamEmitter, shown_text
    from services.llm.messages import filter_empty_messages
    from services.llm.protocol import (
        LLMError,
        Message,
        StreamEvent,
        ThinkingConfig,
        ToolDef,
        message_to_wire,
        messages_from_wire,
    )

    # A step that cannot be built fails once, before the provider is called:
    # a retry would build it the same way (1b.26).
    try:
        messages = filter_empty_messages(
            messages_from_wire(payload.get("messages") or [])
        )
        _ensure_llm_contents(messages)

        tool_defs: List[ToolDef] = []
        for value in payload.get("tools") or []:
            definition = value.get("definition", value)
            tool_defs.append(
                ToolDef(
                    name=str(definition.get("name") or ""),
                    description=str(definition.get("description") or ""),
                    parameters=dict(
                        definition.get("parameters")
                        or {"type": "object", "properties": {}}
                    ),
                )
            )

        thinking_data = payload.get("thinking_config")
        thinking = (
            ThinkingConfig(**thinking_data)
            if isinstance(thinking_data, dict)
            else None
        )
    except (KeyError, TypeError, ValueError, AttributeError) as exc:
        raise ApplicationError(
            f"The model request could not be built: {type(exc).__name__}: {exc}",
            type="LLMStepFailed",
            non_retryable=True,
        ) from exc
    # A chat run the owner stopped ends at this step, before paying for it.
    chat_run_id = payload.get("chat_run_id")
    if isinstance(chat_run_id, str) and chat_run_id and await _chat_run_stopping(chat_run_id):
        return await _stopped_llm_step(payload, messages, partial="")
    emitter = ChatStreamEmitter.from_payload(payload, attempt=_llm_activity_attempt())
    if emitter is not None:
        emitter.begin()

    # A chat run that reached the owner's spend limit ends at this step too,
    # with a line saying so (services/usage/limit.py). That limit covers the
    # agent that answers the owner, not a managed employee job.
    answers_owner = bool(chat_run_id) and not (payload.get("attribution") or {}).get("employee_job_id")
    notice = None
    if answers_owner:
        from services.usage import spend_limit_notice

        notice = await spend_limit_notice(chat_run_id)

    # An employee that reached its monthly budget is paused, the way the
    # Workspace's Stop pauses it. A reply to the owner ends here with a line
    # saying so. Any other step runs, and its workflow holds at its next
    # boundary until the owner raises the budget and resumes.
    workflow_id = payload.get("workflow_id") or None
    if notice is None and workflow_id:
        from services.usage import BUDGET_NOTICE, BUDGET_PAUSED, monthly_budget_reached

        budget = await monthly_budget_reached(workflow_id)
        if budget is not None:
            from services.deployment.handlers import pause_generation_for_budget

            paused = await pause_generation_for_budget(workflow_id=workflow_id, detail=BUDGET_PAUSED.format(budget=budget))
            if paused and answers_owner:
                notice = BUDGET_NOTICE.format(budget=budget)

    if notice is not None:
        if emitter is not None:
            await emitter(StreamEvent("text", notice))
            emitter.end(final=True)
        return await _stopped_llm_step(payload, messages, partial=notice, reason="spend_limit")

    from services.llm.observation import observe_stage
    observe_stage("authentication")
    api_key = await _resolve_activity_api_key(payload)
    try:
        response = await _await_with_llm_heartbeats(
            _until_chat_run_stops(
                run_native_llm_step(
                    container.chat_unifier(),
                    provider=payload["provider"],
                    api_key=api_key,
                    messages=messages,
                    model=payload["model"],
                    temperature=payload.get("temperature", 0.7),
                    max_tokens=payload.get("max_tokens", 4096),
                    thinking=thinking,
                    tools=tool_defs,
                    context_management=payload.get("context_management"),
                    # Temporal owns retries; nested SDK retries would bypass
                    # quota classification and hide the wait from the UI.
                    sdk_max_retries=0,
                    explicit_max_retries=0,
                    # Keep structured metadata until this activity boundary,
                    # where it is converted to a safe Temporal failure.
                    translate_errors=False,
                    on_event=emitter,
                    # The level the owner picked in the chat, for the agent
                    # that answers them, else the agent's own Effort
                    # (prepare_agent_payload).
                    effort=payload.get("effort"),
                ),
                chat_run_id if isinstance(chat_run_id, str) else None,
            ),
            detail=f"LLM step waiting: {payload.get('model')}",
            provider=payload["provider"],
        )
    except LLMError as error:
        if emitter is not None:
            emitter.discard()
        if not error.retryable:
            await _save_failed_tool_results(payload, payload.get("messages") or [])
        attempt = _llm_activity_attempt()
        failure = _as_temporal_llm_error(error, attempt=attempt)
        if error.retryable:
            await _publish_llm_attempt_status(payload, error=error, delay=failure.next_retry_delay)
            # Logged like the interceptor logs the retry it schedules: WARN at
            # the first, at the limit and every 10th attempt after it.
            from ._interceptors import retry_limit, retry_warns

            log = logger.warning if retry_warns(attempt + 1, retry_limit("agent.execute_llm_step")) else logger.debug
            log(
                "LLM retry scheduled: provider=%s category=%s attempt=%s delay_seconds=%s",
                error.provider, error.category.value, attempt,
                failure.next_retry_delay.total_seconds() if failure.next_retry_delay is not None else None,
            )
        # The safe category and diagnostic fields are sufficient here. Raw
        # SDK bodies in chained tracebacks can include prompts or credentials.
        raise failure from None
    except asyncio.CancelledError:
        if emitter is not None:
            emitter.discard()
        raise

    # The provider answered and billed: a bug from here on fails once, since
    # a retry would pay for the same answer again (1b.26).
    try:
        if response is _STOPPED:
            # What the owner saw so far is the answer: the reply node posts it,
            # saved as stopped, and the run finishes ``stopped``.
            partial = shown_text(emitter.text).rstrip() if emitter is not None else ""
            if emitter is not None:
                emitter.end(final=True)
            return await _stopped_llm_step(payload, messages, partial=partial)
        if emitter is not None:
            # Text beside tool calls is narration; without them it is the reply.
            emitter.end(final=not response.tool_calls)

        assistant = response.assistant_message or Message(
            role="assistant",
            content=response.content or "",
            tool_calls=list(response.tool_calls or []),
        )
        assistant_wire = message_to_wire(assistant)
        usage = asdict(response.usage)

        # Book the call's tokens and cost. It is already billed, and the
        # recorder never raises; the session is the workflow's chat session,
        # and the iteration matches the ``llm-step-N`` activity id.
        from services.usage import record_llm_usage

        await record_llm_usage(
            provider=payload["provider"],
            model=payload["model"],
            usage=asdict(response.billing_usage or response.usage),
            session_id=workflow_id or "default",
            node_id=str(payload.get("node_id") or ""),
            iteration=int(payload.get("iteration") or 0) + 1,
            workflow_id=workflow_id,
            execution_id=(payload.get("attribution") or {}).get("execution_id"),
            chat_run_id=payload.get("chat_run_id"),
            cost=response.reported_cost,
        )

        # Persist the conversation exactly as it happened: the message list this
        # activity just sent to the provider plus the reply it got back.
        # ``messages`` above IS the argument handed to ``ChatUnifier.chat`` —
        # nothing is rebuilt, inferred, or re-typed, so the stored conversation
        # cannot drift from the request.
        observe_stage("persistence")
        await _save_conversation(
            payload,
            sent=[dict(message_to_wire(message)) for message in messages],
            assistant_wire=dict(assistant_wire),
        )

        if response.tool_calls:
            calls = []
            for tool_call in response.tool_calls:
                call = {
                    "id": tool_call.id,
                    "name": tool_call.name,
                    "args": tool_call.args,
                }
                raw_arguments = getattr(tool_call, "raw_arguments", None)
                parse_error = getattr(tool_call, "parse_error", None)
                if raw_arguments is not None:
                    call["raw_arguments"] = raw_arguments
                if parse_error:
                    call["parse_error"] = parse_error
                calls.append(call)
            result = {
                "kind": "tool_calls",
                "assistant_message": assistant_wire,
                "calls": calls,
                "usage": usage,
            }
            if payload.get("include_finish_reason"):
                result["finish_reason"] = response.finish_reason
            return result

        result = {
            "kind": "final",
            "assistant_message": assistant_wire,
            "content": response.content or "",
            "thinking": response.thinking,
            "usage": usage,
        }
        if payload.get("include_finish_reason"):
            result["finish_reason"] = response.finish_reason
        return result
    except ApplicationError:
        raise
    except Exception as exc:
        raise ApplicationError(
            f"The model's answer could not be handled: {type(exc).__name__}: {exc}",
            type="LLMStepInternalError",
            non_retryable=True,
        ) from exc


async def _save_conversation(
    payload: Dict[str, Any],
    *,
    sent: List[Dict[str, Any]],
    assistant_wire: Optional[Dict[str, Any]],
) -> None:
    """Persist the full transcript for this turn, when a key is attached.

    Persistence only: it never influences the request. ``sent`` is the
    exact list handed to the provider; ``sent + [assistant]`` IS the
    conversation after this turn, saved whole (last-write-wins upsert per
    key). Living inside the LLM activity means per-turn durability with
    zero extra activities and zero Temporal-history payload. A step stopped
    before the model wrote anything saves ``sent`` alone.
    """
    # Instance runs checkpoint after this activity result is durably recorded.
    # A bookkeeping retry must never repeat an already billed provider call.
    if (payload.get("conversation_key") or {}).get("agent_instance_id"):
        return
    key = payload.get("conversation_key")
    if not isinstance(key, dict):
        return
    try:
        from core.container import container
        from services.agent_context import save_conversation

        messages = [*sent, assistant_wire] if assistant_wire is not None else list(sent)
        saved_bytes = len(json.dumps(messages, default=str).encode("utf-8"))
        if saved_bytes > _SEED_TRANSCRIPT_MAX_BYTES // 2:
            # The next firing refuses to load a row over the cap
            # (ConversationTooLarge), so say so while there is still room.
            activity.logger.warning(
                f"Saved conversation for agent {key.get('agent_node_id')!r} "
                f"(workflow {key.get('workflow_id')!r}, generation "
                f"{key.get('generation')}) is {saved_bytes} bytes, over half "
                f"the {_SEED_TRANSCRIPT_MAX_BYTES}-byte limit a later run can "
                "load"
            )
        await save_conversation(
            container.database(),
            workflow_id=str(key.get("workflow_id") or ""),
            generation=int(key.get("generation") or 0),
            agent_node_id=str(key.get("agent_node_id") or ""),
            messages=messages,
        )
    except Exception:
        # Persistence must never fail the run. The provider has already
        # been called and billed by this point, so raising here would fail
        # the turn — and, for a team lead, stall its next delegation —
        # over a bookkeeping write.
        activity.logger.warning(
            "Conversation save failed; execution continues",
            exc_info=True,
        )


@activity.defn(name="agent.execute_llm_step")
async def execute_llm_step(payload: Dict[str, Any]) -> Dict[str, Any]:
    if payload.get("runtime_behavior_version") != 1:
        return await _execute_llm_step_body(payload)
    from core.logging import log_context
    from services.llm.observation import observed_attempt
    async with observed_attempt(payload):
        async with log_context(**(payload.get("attribution") or {})):
            return await _execute_llm_step_body(payload)


async def _execute_llm_step_body(payload: Dict[str, Any]) -> Dict[str, Any]:
    """Run one LLM turn with bound tools and return the structured response.

    The single LLM-step activity. There is exactly one implementation: the
    request is always built from ``payload["messages"]``. A ``context_ref``
    only asks for the turn to be journalled afterwards — attaching a Context
    node observes the agent, it never changes what the agent sends.

    ``payload`` shape::

        {
            "provider": "anthropic" | "openai" | ...,
            "model": "claude-sonnet-4-6",
            "node_id": "...",                  # credential lookup only
            "messages": [{"role": "user", "content": "..."}, ...],
            "tools": [                          # tool schemas (already built)
                {"name": "calculator", "description": "...", "args_schema": {...}}
            ],
            "system_message": Optional[str],
            "temperature": float,
            "max_tokens": int,
            "thinking_config": Optional[dict],
        }

    Returns one of:
    - ``{"kind": "final", "content": str, "thinking": Optional[str], "usage": dict}``
    - ``{"kind": "tool_calls", "calls": [{"id", "name", "args"}], "usage": dict}``

    The activity intentionally keeps no state across turns; the workflow
    owns the messages list. This makes replay safe per Temporal's
    determinism contract — each activity is a pure transformation.

    Heartbeats every 20 s while it waits on the provider, so a long
    answer doesn't trip ``heartbeat_timeout``.
    """

    from core.logging import log_context
    instance_key = payload.get("conversation_key") or {}
    if instance_key.get("agent_instance_id"):
        from services.temporal.agent_instance_workflow import admit_instance_operation
        admission = await admit_instance_operation({"instance_id": instance_key["agent_instance_id"], "run_id": instance_key["agent_run_id"]})
        if not admission["allowed"]:
            raise ApplicationError("Agent execution is halted", type="agent_turn_halted", non_retryable=True)

    activity.logger.info(
        f"Agent LLM step: provider={payload.get('provider')} " f"model={payload.get('model')} messages={len(payload.get('messages', []))}"
    )
    activity.heartbeat(f"LLM step starting: {payload.get('model')}")

    await _publish_llm_attempt_status(payload)
    # The run's ids reach the log context before the provider call starts, so
    # its logs and the LLM gateway's spend row carry them.
    async with log_context(**(payload.get("attribution") or {})):
        result = await _execute_native_llm_step(payload)
    activity.heartbeat("LLM step: model returned")
    return result


async def _save_failed_tool_results(payload: Dict[str, Any], results: List[Dict[str, Any]]) -> bool:
    key = payload.get("conversation_key")
    if not isinstance(key, dict) or not any(m.get("role") == "tool" for m in results):
        return False
    from core.container import container
    from services.agent_context.conversation import append_tool_results

    try:
        return await append_tool_results(
            container.database(), workflow_id=str(key.get("workflow_id") or ""),
            generation=int(key.get("generation") or 0),
            agent_node_id=str(key.get("agent_node_id") or ""), results=results,
        )
    except Exception:
        activity.logger.warning("Could not save failed tool turn", exc_info=True)
        return False


@activity.defn(name="agent.persist_turn")
async def persist_agent_turn(payload: Dict[str, Any]) -> Dict[str, Any]:
    """Append one ``(human, assistant)`` pair to the connected memory.

    A blocked tool turn supplies ``conversation_key`` and ``tool_results``
    instead: finish the already-saved Context turn without another LLM call.

    Per user decision in plan §15 (F4.B), memory appends per turn so
    failure mid-loop doesn't lose progress. Uses the same markdown
    helpers ``services/ai.py`` calls today via
    ``services.memory.markdown.append_to_memory_markdown``.

    ``payload``::

        {
            "memory_node_id": str,            # the simpleMemory node
            "human_text": str,
            "assistant_text": str,
            "window_size": int,
        }

    Returns ``{"appended": bool, "trimmed_count": int}``.

    No-op when ``memory_node_id`` is empty (the agent has no memory
    connected).
    """
    if "tool_results" in payload:
        return {"appended": await _save_failed_tool_results(payload, payload["tool_results"]), "trimmed_count": 0}
    memory_node_id = payload.get("memory_node_id") or ""
    if not memory_node_id:
        return {"appended": False, "trimmed_count": 0}

    from core.container import container
    from services.memory.runtime import append_memory_turns_atomic

    database = container.database()
    mutation_id = payload.get("mutation_id")
    if not mutation_id:
        # Temporal keeps activity_id stable across automatic retries, making
        # it a durable idempotency key without changing workflow payloads.
        try:
            info = activity.info()
            mutation_id = (
                f"temporal-memory:{info.workflow_id}:{info.activity_id}:"
                f"{memory_node_id}"
            )
        except Exception:  # pragma: no cover - direct unit invocation
            mutation_id = None

    params, trimmed_pairs, applied = await append_memory_turns_atomic(
        database,
        memory_node_id,
        [
            ("human", payload.get("human_text", "")),
            ("ai", payload.get("assistant_text", "")),
        ],
        window_size=int(payload.get("window_size", 10)),
        mutation_id=mutation_id,
    )

    # Broadcast so the parameter panel auto-refetches mid-run.
    # CloudEvents v1.0 envelope (RFC §6.4) — type is
    # ``com.opencompany.node.parameters.updated``; ``source_hint="agent"``
    # distinguishes this autonomous write from a user-edited save.
    # StatusBroadcaster is a module-level singleton (not on the DI
    # container) — same pattern handlers/tools.py / handlers/triggers.py
    # use. ``container.status_broadcaster()`` does NOT exist.
    from services.status_broadcaster import get_status_broadcaster

    broadcaster = get_status_broadcaster()
    if applied:
        await broadcaster.broadcast_node_parameters_updated(
            memory_node_id,
            parameters=params,
            source_hint="agent",
        )

    return {
        "appended": applied,
        "applied": applied,
        "trimmed_count": len(trimmed_pairs),
    }


@activity.defn(name="agent.broadcast_progress")
async def broadcast_agent_progress(payload: Dict[str, Any]) -> Dict[str, Any]:
    """Emit a CloudEvents-shaped ``agent_progress`` broadcast per turn.

    Wraps :meth:`services.status_broadcaster.StatusBroadcaster.broadcast_agent_progress`
    so ``AgentWorkflow`` can schedule it deterministically (workflows
    cannot call broadcaster methods directly — they have to go through
    an activity).

    Wire-format key ``agent_progress`` is the same channel the in-process
    agent-loop path uses (services/ai.py:execute_agent), and the inner
    payload is a CloudEvents v1.0 ``WorkflowEvent`` with
    ``type="com.opencompany.agent.progress"``. The FE routes
    ``data.iteration`` / ``data.max_iterations`` into
    ``nodeStatusStore`` so the "N / max" badge on the canvas updates
    in real time.

    ``payload`` shape::

        {
            "node_id": str,
            "workflow_id": Optional[str],
            "iteration": int,
            "max_iterations": int,
            "phase": Optional[str],  # e.g. "llm_step", "tool_dispatch"
        }

    Returns ``{"emitted": True}`` for completeness — callers don't
    typically inspect the result.
    """
    # StatusBroadcaster is a module-level singleton (not on the DI
    # container) — same pattern handlers/tools.py / handlers/triggers.py
    # use. ``container.status_broadcaster()`` does NOT exist.
    from services.status_broadcaster import get_status_broadcaster

    broadcaster = get_status_broadcaster()
    node_id = payload["node_id"]
    workflow_id = payload.get("workflow_id")
    phase = payload.get("phase")

    # Optional canvas-glow status update (raw-dict, same idiom F4.A's
    # _node_activity wrapper uses). Lets the FE swap node colors on
    # executing/success/error without a separate CloudEvents handler.
    status = payload.get("status")
    # Tool phases normally keep the AgentWorkflow itself in its existing
    # ``executing`` state, so their callers do not need to repeat a status on
    # every progress event.  They *do* carry the LLM-visible tool name though.
    # Previously this activity only copied payload details into ``node_status``
    # when ``status`` was explicitly present.  The parallel ``agent_progress``
    # CloudEvent contains phase/counter fields only, which meant normal
    # Temporal agents rendered a generic "Using Tool" phase and immediately
    # lost the actual capability name.  Team leads appeared healthier because
    # their Task Manager/skill paths also emitted dedicated status events.
    capability_data = {
        key: payload[key]
        for key in ("tool_name", "tool_node_id", "tool_failed")
        if payload.get(key) is not None
    }
    status_for_node = status or ("executing" if capability_data else None)
    if status_for_node:
        lifecycle_data = {
            "agent_type": "temporal",
            **({"phase": phase} if phase else {}),
            **capability_data,
        }
        if payload.get("llm_wait_execution_key"):
            lifecycle_data["execution_key"] = payload["llm_wait_execution_key"]
        if status == "error":
            lifecycle_data.update({
                key: payload[key]
                for key in ("error", "error_type", "hint", "requires_user_action")
                if payload.get(key) is not None
            })
        if phase == "starting":
            lifecycle_data.update({"active_skills": [], "last_skills": [], "last_tool_name": None, "last_capability": None})
        await broadcaster.update_node_status(
            node_id,
            status_for_node,
            lifecycle_data,
            workflow_id=workflow_id,
        )

    # Tool use is a first-class CloudEvents occurrence.  Keep it separate
    # from the raw node-status projection: the latter is a reconnect snapshot,
    # while this envelope supplies durable identity, ownership and retry
    # deduplication semantics to live consumers.
    tool_name = str(payload.get("tool_name") or "")
    if tool_name and tool_name != "Skill" and phase in {"executing_tool", "tool_completed"}:
        state = (
            "started"
            if phase == "executing_tool"
            else ("failed" if payload.get("tool_failed") else "completed")
        )
        identity = "|".join(
            (
                str(workflow_id or ""),
                str(payload.get("execution_id") or ""),
                node_id,
                str(payload.get("tool_call_id") or payload.get("iteration") or ""),
                tool_name,
                state,
            )
        )
        await broadcaster.broadcast_agent_capability(
            node_id,
            capability_kind="tool",
            capability_name=tool_name,
            state=state,
            workflow_id=workflow_id,
            execution_id=str(payload.get("execution_id") or "") or None,
            root_execution_id=str(payload.get("root_execution_id") or "") or None,
            target_node_id=str(payload.get("tool_node_id") or "") or None,
            provider=str(payload.get("provider") or "") or None,
            invocation_source="temporal",
            tool_call_id=str(payload.get("tool_call_id") or "") or None,
            error_code=("TOOL_EXECUTION_FAILED" if state == "failed" else None),
            event_id=f"agent-capability-{hashlib.sha256(identity.encode()).hexdigest()}",
        )

    # CloudEvents v1.0 envelope (com.opencompany.agent.progress). Drives
    # the iteration badge + phase indicator on the canvas.
    await broadcaster.broadcast_agent_progress(
        node_id,
        workflow_id=workflow_id,
        iteration=int(payload.get("iteration", 0)),
        max_iterations=int(payload.get("max_iterations", 0)),
        phase=phase,
    )
    return {"emitted": True}


@activity.defn(name="agent.progress.stream_forward")
async def forward_employee_progress_stream(payload: Dict[str, Any]) -> Dict[str, Any]:
    """Forward bounded Workflow Stream milestones to the existing status socket.

    The stream is an observer channel for an active managed turn. Assignment,
    review and completion remain in the database inbox and task receipts. A
    disconnected broadcaster or an unavailable stream must never change the
    work outcome.

    A forwarder reads the run that started it. A run that continues as new
    starts its own forwarder, which reads the carried stream from the start.
    """
    from temporalio.contrib.workflow_streams import WorkflowStreamClient
    from services.status_broadcaster import get_status_broadcaster

    forwarded = 0
    heartbeat_task = cancel_task = stream_task = None
    try:
        broadcaster = get_status_broadcaster()
        # A handle to this run, and no Temporal client. Given the client
        # (from_within_activity), the stream client follows continue-as-new,
        # and in temporalio 1.34 a follower polls without end once the last
        # run has closed and takes a cancellation that lands in a poll for a
        # rollover, so this activity never ended (errors.md entry 49). Items
        # are then decoded with the default payload converter, which every
        # OpenCompany client keeps: payload_store adds only external storage.
        info = activity.info()
        client = WorkflowStreamClient(
            activity.client().get_workflow_handle(info.workflow_id, run_id=info.workflow_run_id))
        topic = client.topic("employee_progress", type=dict)
        async def consume() -> None:
            nonlocal forwarded
            async for item in topic.subscribe():
                event = item.data
                if not isinstance(event, dict):
                    continue
                if any(payload.get(key) and event.get(key) != payload[key]
                       for key in ("workflow_id", "team_id", "job_id", "agent_instance_id", "agent_run_id")):
                    continue
                # Only forward the small lifecycle contract. Never relay arbitrary
                # stream values, which could contain prompts, results or tool data.
                milestone = event.get("milestone")
                if milestone not in {"running", "waiting", "decision_requested", "resumed", "submitted", "failed"}:
                    continue
                bounded = {
                    key: str(event[key])[:255]
                    for key in ("workflow_id", "team_id", "job_id", "agent_instance_id", "agent_run_id", "node_id", "task_id")
                    if isinstance(event.get(key), str) and event[key]
                }
                attempt = event.get("attempt")
                if isinstance(attempt, int) and not isinstance(attempt, bool) and attempt >= 0:
                    bounded["attempt"] = attempt
                bounded["milestone"] = milestone
                if isinstance(item.offset, int) and item.offset >= 0:
                    bounded["stream_offset"] = item.offset
                    if bounded.get("agent_run_id"):
                        bounded["event_id"] = f"{bounded['agent_run_id']}:{item.offset}"
                message = event.get("message")
                if isinstance(message, str) and message.strip():
                    bounded["message"] = message.strip()[:180]
                timestamp = event.get("timestamp")
                if isinstance(timestamp, str):
                    bounded["timestamp"] = timestamp[:40]
                await broadcaster.broadcast_employee_work_progress(bounded)
                forwarded += 1
                activity.heartbeat({"forwarded": forwarded, "milestone": milestone})
                if milestone in {"submitted", "failed"}:
                    break

        async def heartbeat_until_cancelled() -> None:
            while True:
                await asyncio.sleep(1)
                activity.heartbeat({"forwarded": forwarded})

        stream_task = asyncio.create_task(consume())
        heartbeat_task = asyncio.create_task(heartbeat_until_cancelled())
        cancel_task = asyncio.create_task(activity.wait_for_cancelled())
        done, _ = await asyncio.wait((stream_task, cancel_task), return_when=asyncio.FIRST_COMPLETED)
        if cancel_task in done:
            stream_task.cancel()
            raise asyncio.CancelledError()
        await stream_task
    except asyncio.CancelledError:
        # NotFound on a heartbeat: the run this observer served has closed or
        # continued as new, so nothing is left to forward. A local timeout
        # also reports NotFound and stays a failure.
        details = activity.cancellation_details()
        if details is None or not details.not_found or details.timed_out:
            raise
        logger.debug("Employee progress stream forwarding ended: its run has closed")
    except Exception as exc:  # noqa: BLE001 - observer failures are not task failures
        logger.debug("Employee progress stream forwarding ended", extra={"error": str(exc)[:200]})
    finally:
        tasks = [task for task in (heartbeat_task, cancel_task, stream_task) if task is not None]
        for task in tasks:
            if not task.done():
                task.cancel()
        if tasks:
            await asyncio.gather(*tasks, return_exceptions=True)
    return {"forwarded": forwarded}


@activity.defn(name="agent.store_output")
async def store_agent_output(payload: Dict[str, Any]) -> Dict[str, Any]:
    """Persist the agent's final ``result`` dict via the existing
    ``WorkflowService.store_node_output`` so ``ParameterResolver`` can
    resolve ``{{aiAgent.response}}`` template references in downstream
    nodes. The F4.A activity path stores via ``NodeExecutor``; F4.B
    needs this dedicated activity because ``AgentWorkflow`` doesn't go
    through ``WorkflowService.execute_node``.

    ``payload`` shape::

        {
            "node_id": str,
            "session_id": str,
            "result": dict,  # AgentWorkflow.run() return.result
        }

    Mirrors what ``NodeExecutor.execute`` writes for every output handle
    (``output_main`` / ``output_top`` / ``output_0``).
    """
    from core.container import container

    workflow_service = container.workflow_service()
    node_id = payload["node_id"]
    session_id = payload.get("session_id", "default")
    data = payload.get("result") or {}
    for output_name in ("output_main", "output_top", "output_0"):
        await workflow_service.store_node_output(session_id, node_id, output_name, data)
    return {"stored": True}


async def _chat_run_options(database: Any, context: Dict[str, Any]) -> Dict[str, Any]:
    """What the owner chose for the message the chat run answers
    (``ChatRun.options``: Web, and the model and effort of the agent that
    answers), or nothing outside a chat run. A run that can't be read fails
    the step, which is retried: the agent never answers on a model the owner
    didn't pick."""
    from services.chat.ledger import get_run
    from services.chat.stream import chat_run_id_of

    run_id = chat_run_id_of(context)
    if not run_id:
        return {}
    run = await get_run(database, run_id)
    return dict(run.options or {}) if run is not None else {}


def _without_web_tools(options: Dict[str, Any], tool_data: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """The tools, without the web search ones when the owner turned Web off
    for the message the chat run answers (``options.web``)."""
    if options.get("web", True) is not False or not tool_data:
        return tool_data
    from services.node_registry import get_node_class

    def searches(tool: Dict[str, Any]) -> bool:
        cls = get_node_class(str(tool.get("node_type") or ""))
        return cls is not None and "search" in tuple(getattr(cls, "group", ()) or ())

    return [tool for tool in tool_data if not searches(tool)]


async def _record_chat_cursor(
    database: Any, context: Dict[str, Any], *, node_id: str, generation: int, stored: List[Dict[str, Any]]
) -> None:
    """Keep, on the chat run this agent works for, where its stored
    conversation stood as the run began, so editing the owner's message or
    trying an answer again can take it back there
    (``services/chat/branches.py``). Best effort: a run that kept none
    leaves this agent's memory as it is when the chat moves."""
    from services.chat.stream import chat_run_id_of

    run_id = chat_run_id_of(context)
    if not run_id:
        return
    try:
        from services.chat.branches import record_cursor

        await record_cursor(database, run_id=run_id, agent_node_id=node_id, generation=generation, messages=stored)
    except Exception:  # noqa: BLE001 - the run goes on; only rewinding past it is lost
        activity.logger.warning("Chat run cursor not recorded for agent %s", node_id, exc_info=True)


@activity.defn(name="agent.prepare_payload")
async def prepare_agent_payload(context: Dict[str, Any]) -> Dict[str, Any]:
    """Resolve everything ``AgentWorkflow`` needs from the canvas + DB.

    The workflow itself cannot do DB lookups or tool builds
    (deterministic-replay constraint). This activity runs *before* the
    workflow is scheduled and returns the fully-resolved payload.

    Mirrors the prep half of ``services.ai.AIService.execute_agent``,
    minus the agent loop (which lives in ``AgentWorkflow.run`` for the
    F4.B Temporal path and ``services.agent_runtime.run_native_agent_loop``
    in-process):

    1. Read node parameters from DB via ``database.get_node_parameters``.
    2. Walk edges via ``services.plugin.edge_walker.collect_agent_connections``
       for ``memory_data``, ``skill_data``, ``tool_data``, ``input_data``.
    3. Resolve api_key / proxy from ``auth_service``.
    4. Resolve max_tokens / temperature / thinking config via the
       model-registry helpers.
    5. Build tool schemas — call ``AIService._build_tool_from_node`` per
       tool entry and serialise each ``StructuredTool.args_schema``
       Pydantic class to a JSON-schema dict (so the workflow can pass
       it back into the LLM activity for ``bind_tools``).
    6. Compose ``system_message`` (skill prompt injection + delegation
       contract).

    ``context`` shape (same as the legacy execute_node_activity context)::

        {
            "node_id": str,
            "node_type": str,
            "node_data": dict,    # node parameters from canvas
            "workflow_id": str,
            "session_id": str,
            "nodes": list,        # full canvas (for edge walking)
            "edges": list,
            "inputs": dict,       # upstream node outputs
            # Optional — present only for delegation children spawned by
            # a parent AgentWorkflow's delegate_to_* call. Per-invocation
            # input: applied AFTER config resolution, never overridden by
            # stored node parameters (the node's persisted ``prompt`` is
            # typically the empty Pydantic default).
            "invocation": {"task": str, "context": str},
        }

    Returns the dict that ``AgentWorkflow.run`` expects (see its
    docstring for the canonical shape).

    Falls back gracefully when fields are missing — agents with no
    connected tools / skills / memory still produce a valid payload
    that AgentWorkflow can run.
    """
    activity.logger.info(f"Preparing AgentWorkflow payload for {context.get('node_type')!r} " f"node_id={context.get('node_id')!r}")

    # Lazy imports — keep agent_activities.py top-level light so the
    # worker can register this activity without dragging the whole
    # AI service in for every plugin.
    from core.container import container
    from services.chat.choice import effort_of, model_of
    from services.llm.config import (
        agent_model,
        attempt_timeout_seconds,
        resolve_max_tokens,
        resolve_temperature,
    )
    from services.llm.protocol import ThinkingConfig
    from services.plugin.edge_walker import (
        collect_agent_connections,
        collect_teammate_connections,
        extract_task_event_payload,
        format_task_context,
    )
    node_id = context["node_id"]
    node_type = context["node_type"]
    workflow_id = context.get("workflow_id")
    session_id = context.get("session_id", "default")

    database = container.database()
    auth = container.auth_service()
    # AIService is a DI singleton — pull it from the container so its
    # constructor dependencies are wired. Direct ``AIService()`` raises
    # ``TypeError: missing 4 required positional arguments``.
    ai_service = container.ai_service()

    # ---- Node parameters ------------------------------------------------
    # A started generation runs on the settings it captured (Start, or Safe
    # Apply since): the copy in ``parameter_snapshot`` comes before the saved
    # row, so an edit reaches a running employee only through Apply. A node
    # the generation captured nothing for, and a manual canvas Run, read the
    # saved row.
    from services.employees.permissions import assert_runtime_access
    await assert_runtime_access(database, str(workflow_id or ""), node_id, node_type, context)
    from services.employees.team_runtime import attach_employee_job, employee_job_parameters, employee_review_input
    await attach_employee_job(database, context, employee_review_input(context))
    snapshot = await employee_job_parameters(database, context)
    context["parameter_snapshot"] = snapshot
    connection_database = ParameterSnapshotDatabase(database, snapshot)
    db_params = snapshot.get(node_id) if node_id in snapshot else await database.get_node_parameters(node_id) or {}
    from services.agent_runtime_policy import runtime_context
    frozen_runtime = runtime_context(db_params)
    # Policy is read before model options/templates/invocation merging. A
    # parent's policy never opts its delegated child in.
    context.pop("runtime_behavior_version", None)
    context.update(frozen_runtime)
    parameters = {**(context.get("node_data") or {}), **db_params}
    parameters.pop("runtime_behavior_version", None)
    parameters.update(frozen_runtime)
    if frozen_runtime:
        from services.browser_resources import validate_saved_browser_resources
        await validate_saved_browser_resources(database, str(workflow_id or ""), str(context.get("user_id") or "owner"),
            {"nodes": context.get("nodes") or [], "edges": context.get("edges") or []}, {**snapshot, node_id: db_params})
        from services.runtime_tool_context import fill_runtime_workspace
        await fill_runtime_workspace(database, context)
    if node_type == "browser_agent":
        from services.browser_agent_recipe import BROWSER_AGENT_ROLE
        # Delegation's compatibility remap puts its mission in node_data's
        # system field. Only saved Browser configuration defines this role.
        if context.get("invocation"):
            parameters["system_message"] = db_params.get("system_message") or BROWSER_AGENT_ROLE
        else:
            parameters["system_message"] = parameters.get("system_message") or BROWSER_AGENT_ROLE
    from core.config import Settings as _PreflightSettings
    if getattr(_PreflightSettings(), "distributed_mode", False) is True:
        from services.credentials.preflight import assert_cluster_credentials
        await assert_cluster_credentials(database, {"nodes": context.get("nodes") or [], "edges": context.get("edges") or []}, context)
    from services.employees.team_runtime import employee_runtime_plan
    employee_plan = await employee_runtime_plan(database, context)
    if employee_plan:
        context["employee_team_plan"] = employee_plan
    from services.agent_instances.protocol import is_chat_intake
    hierarchical = bool(employee_plan and employee_plan.get("version") == 3)
    chat_intake = is_chat_intake(employee_plan, context)

    # Resolve {{node.field}} template variables — same step NodeExecutor
    # runs before dispatching to handlers in the legacy path. Without
    # this the agent receives literal "{{chatTrigger.message}}" strings.
    workflow_service = container.workflow_service()
    nodes = context.get("nodes") or []
    edges = context.get("edges") or []
    if hierarchical and not chat_intake and not context.get("employee_job_id") and node_id == employee_plan["lead_node_id"]:
        source_id = employee_plan.get("intake_trigger_node_id")
        if source_id and source_id in {**(context.get("outputs") or {}), **(context.get("inputs") or {})}:
            parameters["prompt"] = employee_plan["app_intake_prompt"]
    from services.employees.email_input import project_managed_gmail_parameters
    parameters, projected_context, email_projected = await project_managed_gmail_parameters(
        database, node_id, parameters, context, getattr(getattr(workflow_service, "_param_resolver", None), "resolve", None))
    context.update(projected_context)
    if nodes and edges and not email_projected:
        # ``inputs`` holds this run's direct upstream outputs (the firing
        # trigger, for a deployed agent). Resolving from it keeps two
        # concurrent firings from reading each other's message out of the
        # shared session store.
        parameters = await workflow_service._param_resolver.resolve(
            parameters,
            node_id,
            nodes,
            edges,
            session_id,
            run_outputs=context.get("outputs") or context.get("inputs") or None,
        )

    options = parameters.get("options") or {}
    flattened = {**parameters, **options}

    prompt = parameters.get("prompt", "")
    system_message = parameters.get("system_message") or "You are a helpful assistant"

    # Per-invocation input (delegation contract) beats stored configuration.
    # The parent's delegate_to_* call passes {"task", "context"} as the
    # child workflow's ``invocation`` input field. Faithful mirror of the
    # legacy working path (``handlers.tools._execute_delegated_agent``,
    # which applies the remap AFTER loading DB params so it always wins):
    # ``task`` is the mission directive → system_message; ``context`` is
    # the input data → prompt, falling back to task (DelegateToAgentSchema
    # in services/ai.py declares task required, context optional). Applied
    # after the config merge so the node's persisted empty default
    # ``prompt`` can never clobber the delegated task.
    invocation = context.get("invocation") or {}
    if invocation.get("task") or invocation.get("context"):
        if node_type == "browser_agent" or context.get("agent_instance_id"):
            # A Browser Agent keeps its saved role and safety instructions.
            prompt = "\n\n".join(str(invocation[key]) for key in ("task", "context") if invocation.get(key))
        else:
            system_message = invocation.get("task") or "You are a helpful assistant"
            prompt = invocation.get("context") or invocation.get("task") or ""
    if context.get("native_workspace_version") == 1 and "workspace_task_prompt" in context:
        prompt = context["workspace_task_prompt"]

    from services.chat.stream import chat_run_id_of, chat_stream_for

    # The chat run this agent works for, and whether this agent answers it.
    chat_stream = chat_stream_for(context)
    chat_options = await _chat_run_options(database, context)

    api_key = flattened.get("api_key")
    provider, model = await agent_model(parameters, database)
    chosen = model_of(chat_options) if chat_stream else None
    if chosen is not None:
        # The model the owner picked in the chat answers them
        # (services/chat/choice.py). The node's own key is for its own
        # provider, so the chosen provider's key is checked below.
        provider, model = chosen
        api_key = None
    # How hard the model thinks: the level the owner picked in the chat, for
    # the agent that answers them, else the agent's own Effort option.
    effort = effort_of(chat_options) if chat_stream else None
    if effort is None:
        effort = effort_of(flattened)

    if not api_key:
        # Try auth_service one more time (covers chatAgent flow where
        # node params don't carry the api_key directly).
        if node_type == "browser_agent" or context.get("native_workspace_version") == 1 or context.get("browser_routing_version") == 1 or context.get("pi_harness_version") == 1:
            principal = str(context.get("user_id") or "owner")
            source = await auth.get_credential_source(provider, principal=principal)
            if not source:
                source = await auth.get_credential_source(f"{provider}_api_key", principal=principal)
            api_key = bool(source) or await auth.has_valid_key(provider) or await auth.has_valid_key(f"{provider}_api_key")
        else:
            api_key = await auth.has_valid_key(provider) or await auth.has_valid_key(f"{provider}_api_key")
    if not api_key:
        from services.gateway.routing import gateway_covers

        # No own key, but the OpenCompany Gateway serves the provider.
        api_key = await gateway_covers(provider)
    if not api_key:
        endpoint_error = _unsaved_endpoint_error(provider)
        if endpoint_error:
            raise endpoint_error
        raise ApplicationError(
            f"API key for provider {provider!r} is not configured",
            {"hint": "Connect the provider in Settings > Connectors, then resume.",
             "requires_user_action": True, "retryable": False},
            type="MissingAgentProviderCredential", non_retryable=True,
            category=ApplicationErrorCategory.BENIGN,
        )

    max_tokens = resolve_max_tokens(flattened, model, provider)

    thinking_config_obj: Any = None
    thinking_config_dict: Any = None
    if flattened.get("thinking_enabled"):
        thinking_config_obj = ThinkingConfig(
            enabled=True,
            budget=int(flattened.get("thinking_budget", 2048)),
            effort=flattened.get("reasoning_effort", "medium"),
            # Do not invent a level for Gemini 2.5/Vertex; those models reject
            # receiving thinking_level alongside a token budget.
            level=flattened.get("thinking_level"),
            format=flattened.get("reasoning_format", "parsed"),
        )
        thinking_config_dict = {
            "enabled": True,
            "budget": thinking_config_obj.budget,
            "effort": thinking_config_obj.effort,
            "level": thinking_config_obj.level,
            "format": thinking_config_obj.format,
        }

    temperature = resolve_temperature(
        flattened,
        model,
        provider,
        bool(thinking_config_obj and thinking_config_obj.enabled),
    )

    # ---- Edge walking ---------------------------------------------------
    # Carry the execution context through rather than rebuilding it from a
    # fixed key list. Connected nodes decide what they need from it: the
    # Context descriptor requires ``generation`` and refuses to build without
    # one, then reads ``session_id`` / ``explicit_session_id`` /
    # ``delegated_task_id`` to pick its thread. A four-key rebuild dropped all
    # of them, so every Temporal run walked edges as if it had no admitted
    # generation and the agent journalled nothing — while the in-process path
    # (nodes/agent/_inline.py) passed the context whole and worked.
    walk_context = {
        **context,
        "nodes": context.get("nodes") or [],
        "edges": context.get("edges") or [],
        "workflow_id": workflow_id,
        # MachinaWorkflow passes upstream results as ``inputs``. Edge walking
        # uses the legacy node-id keyed ``outputs`` name, so bridge the two
        # shapes for chat triggers and taskTrigger alike.
        "outputs": context.get("outputs") or context.get("inputs") or {},
    }
    memory_data, skill_data, tool_data, input_data, task_data = await collect_agent_connections(
        node_id,
        walk_context,
        connection_database,
        log_prefix=f"[AgentWorkflow:{node_type}]",
    )
    if context.get("native_workspace_version") == 1:
        # Direct tasks have their own transcript. A connected trigger or legacy
        # memory from employee chat must not steer this independent invocation.
        input_data, task_data, memory_data = {}, None, None
    if not prompt and input_data and not context.get("agent_instance_id"):
        # An agent with no prompt of its own reads the event that started its
        # run in its trigger's words (TriggerNode.event_message); the fallback
        # further down reads any other input.
        from services.plugin.trigger import event_message
        prompt = event_message(node_id, walk_context["nodes"], walk_context["edges"], walk_context["outputs"])

    # taskTrigger may be wired to input-task (task_data) or input-main
    # (input_data). In both cases preserve the CloudEvent payload as invokable
    # content. This is an external automation run, separate from the owning
    # AgentWorkflow which already receives the child result for durable review.
    trigger_task_data = task_data
    if not trigger_task_data and isinstance(input_data, dict):
        trigger_task_data = extract_task_event_payload(input_data)
    from services.employees.team_runtime import admit_employee_runtime_job
    if not chat_intake:
        # An app event the employee's "Wake me when" rule says is not for it
        # is dropped before it becomes a job (services/employees/triage.py);
        # the instance bootstrap ends the run as event_not_matched.
        from services.employees.triage import dropped_event
        dropped = await dropped_event(database, context, employee_plan, prompt, trigger_task_data)
        if dropped is not None:
            return {"employee_event_dropped": dropped}
        await admit_employee_runtime_job(database, context, employee_plan, prompt, trigger_task_data)
    if trigger_task_data:
        await attach_employee_job(database, context, trigger_task_data)
        task_prompt = format_task_context(trigger_task_data)
        prompt = f"{task_prompt}\n\n{prompt}" if prompt else task_prompt
    else:
        from services.employees.team_runtime import employee_lead_prompt
        prompt = await employee_lead_prompt(database, context, prompt)
    from services.employees.team_runtime import capture_employee_runtime
    if not hierarchical or node_id == employee_plan["lead_node_id"]:
        await capture_employee_runtime(database, context)
    from services.plugin.edge_walker import bind_employee_job_source
    await bind_employee_job_source(node_id, context, database, tool_data)

    # Team-handle edges are configuration edges and are intentionally not
    # returned by collect_agent_connections. Expand the direct reports for
    # Task Manager bindings. Older canvases also use them as delegate tools.
    execution_team_id: Optional[str] = context.get("team_id")
    team_execution_id: Optional[str] = None
    if trigger_task_data:
        # Completion automation runs in a new Temporal execution but reviews
        # the durable task in the execution that originally assigned it.
        execution_team_id = str(trigger_task_data.get("team_id") or "") or None
        team_execution_id = (
            str(trigger_task_data.get("execution_id") or "") or None
        )
    owns_execution_team = False
    teammates = []
    if node_type in {"orchestrator_agent", "ai_employee"} and not chat_intake:
        # Each teammate comes with its own tools (``child_tools``), already
        # past the owner's Generated UI switch, as on the inline path.
        teammates = await collect_teammate_connections(
            node_id, walk_context, connection_database
        )
        if teammates and not hierarchical:
            tool_data = [*(tool_data or []), *(dict(teammate) for teammate in teammates)]
        # A taskTrigger completion is a separate downstream automation run.
        # It must not mint a second empty "active" team for the same lead;
        # doing so makes the owning execution's submitted/accepted tasks seem
        # to disappear from Task Manager and Team Monitor.
        if teammates and workflow_id and not trigger_task_data and not context.get("agent_instance_id"):
            from services.agent_team import get_agent_team_service

            execution_id = str(context.get("execution_id") or "")
            root_execution_id = str(
                context.get("root_execution_id") or execution_id
            )
            if execution_id:
                team = await database.get_team(context["_employee_job_team_id"]) if context.get("_employee_job_team_id") else None
                if team and (team.get("workflow_id") != workflow_id or team.get("team_lead_node_id") != node_id):
                    raise ValueError("The captured job team does not belong to this lead")
                if hierarchical:
                    members = employee_plan["members"]
                else:
                    # The team also lists every agent beneath its teammates
                    # on team handles, as a hire's team lists every plan member.
                    from services.plugin.edge_walker import team_descendants
                    direct = {teammate["node_id"] for teammate in teammates}
                    members = [*teammates, *(agent for agent in team_descendants(node_id, walk_context)
                                             if agent["node_id"] not in direct)]
                team = team or await get_agent_team_service().get_or_create_execution_team(
                    team_lead_node_id=node_id,
                    teammates=members,
                    workflow_id=workflow_id,
                    execution_id=str(context.get("employee_job_id") or execution_id),
                    root_execution_id=root_execution_id,
                    team_lead_type=node_type,
                    team_lead_label=parameters.get("label") or node_type,
                    config={"mode": "parallel"},
                )
                if not team:
                    raise RuntimeError("Failed to persist agent execution team")
                execution_team_id = team.get("team_id") or team.get("id")
                if context.get("employee_job_id"):
                    team_execution_id = team.get("execution_id") or context["employee_job_id"]
                owns_execution_team = True
        if context.get("agent_instance_id") and context.get("agent_instance_role") == "lead":
            owns_execution_team = True

    if execution_team_id and workflow_id and (not hierarchical or node_id == employee_plan["lead_node_id"]):
        from services.employees.jobs import bind_job_team

        await bind_job_team(
            database, workflow_id=workflow_id, lead_node_id=node_id,
            execution_id=str(team_execution_id or context.get("execution_id") or ""),
            team_id=execution_team_id,
            employee_job_id=context.get("employee_job_id"),
        )

    # ---- Skill prompt injection ----------------------------------------
    from services.ai import _build_skill_system_prompt

    skill_prompt, has_personality = _build_skill_system_prompt(
        skill_data,
        log_prefix=f"[AgentWorkflow:{node_type}]",
    )
    if skill_prompt:
        system_message = skill_prompt if has_personality else f"{system_message}\n\n{skill_prompt}"

    # ---- Memory ---------------------------------------------------------
    # The descriptor is forwarded verbatim as ``context_descriptor``. Reading
    # it only through the legacy markdown keys below silently yields an empty
    # transcript for any descriptor that does not carry them, which is how a
    # journal-backed agent ends up starting every run with no history. The
    # keys are read with ``.get`` and never interpreted here — whichever
    # plugin produced the descriptor owns its meaning.
    #
    # Only a legacy memory descriptor names a node to append markdown turns
    # to (``agent.persist_turn``). A Context descriptor also carries a
    # ``node_id``, the Context node's own, and its conversation is saved by
    # the LLM step instead: reading it here wrote legacy markdown into the
    # Context node's parameter row every turn. The in-process path drops the
    # same data once a Context is connected (``AIService.execute_agent``).
    memory_node_id = ""
    memory_content = ""
    memory_window_size = 10
    context_descriptor: Dict[str, Any] = dict(memory_data or {})
    if memory_data and memory_data.get("kind") != "context":
        memory_node_id = memory_data.get("node_id") or ""
        memory_content = memory_data.get("memory_content") or ""
        memory_window_size = int(memory_data.get("window_size") or 10)

    # ---- Conversation (plain JSON transcript) ---------------------------
    # A connected Context node opts the agent into durable conversation
    # persistence: key (workflow_id, generation, agent_node_id), loaded here
    # as the fresh-run seed and saved per turn inside the LLM step. Every
    # firing — chat messages AND task-completion reviews — continues the
    # same conversation; Reset admits a new generation, which is a new key.
    # Load failures are LOUD: running the agent with its memory silently
    # missing wastes billed tokens on a run that has forgotten everything.
    # A transient DB error gets the activity retry budget; an over-sized
    # transcript is user-actionable (clear or compact) and fails fast.
    # See docs-internal/agent_context_flow.md.
    conversation: List[Dict[str, Any]] = []
    conversation_key: Optional[Dict[str, Any]] = None
    generation = int(context.get("generation") or 0)
    if context.get("agent_instance_id"):
        from services.agent_instances.service import AgentInstanceService
        stored_instance = await AgentInstanceService(database).get_transcript(context["agent_instance_id"])
        conversation = list(stored_instance.get("messages") or [])
        conversation_key = {"agent_instance_id": context["agent_instance_id"],
                            "agent_run_id": context["agent_run_id"],
                            "workflow_id": str(workflow_id), "generation": generation,
                            "agent_node_id": node_id}
        # The supervisor has already admitted provenance-bearing input messages.
        # They are appended by the workflow, never promoted to system policy.
        prompt = ""
    elif (
        context_descriptor.get("kind") == "context"
        and workflow_id
        and generation > 0
        and not context.get("_agent_instance_bootstrap")
    ):
        conversation_key = {
            "workflow_id": str(workflow_id),
            "generation": generation,
            "agent_node_id": node_id,
        }
        try:
            from services.agent_context import load_conversation
            from services.agent_context.conversation import close_unanswered_tool_calls

            stored = await load_conversation(database, **conversation_key)
            # A run stopped or crashed mid-tool left calls without results,
            # which no provider accepts: answer them before continuing.
            conversation = close_unanswered_tool_calls(stored)
        except Exception as exc:
            raise ApplicationError(
                f"Conversation load failed for agent {node_id!r} "
                f"(generation {generation}): {type(exc).__name__}",
                type="ConversationLoadFailed",
                non_retryable=False,
            ) from exc
        if conversation:
            seed_bytes = len(
                json.dumps(conversation, default=str).encode("utf-8")
            )
            if seed_bytes > _SEED_TRANSCRIPT_MAX_BYTES:
                raise ApplicationError(
                    f"Stored conversation for agent {node_id!r} is "
                    f"{seed_bytes} bytes (limit "
                    f"{_SEED_TRANSCRIPT_MAX_BYTES}). Clear the conversation "
                    "from the Context panel, then run again. Settings > "
                    "Tool Result Limit caps how much one tool call can add "
                    "to it.",
                    type="ConversationTooLarge",
                    non_retryable=True,
                )
        await _record_chat_cursor(database, context, node_id=node_id, generation=generation, stored=stored)

    # ---- Tools ----------------------------------------------------------
    # We call ``ai_service._build_tool_from_node`` once here ONLY to
    # extract the LLM-visible tool name (the workflow needs it to map
    # ``tool_call.name`` back to a node_id when scheduling the per-type
    # activity). The actual StructuredTool — with its proper Pydantic
    # ``args_schema`` — gets rebuilt inside ``execute_llm_step`` against
    # the same ``tool_info`` dict via the same helper. We never serialise
    # the schema to JSON-Schema-and-back: that round-trip strips type
    # info and the reconstructed ``(Any, default_string)`` placeholder
    # blew up Gemini's ``convert_to_genai_function_declarations``
    # (``properties.<field> Input should be a valid dictionary or object``).
    tools_payload: List[Dict[str, Any]] = []
    from services.skill_runtime import SkillRuntimeError, skill_tool_info

    effective_tool_data = _without_web_tools(chat_options, list(tool_data or []))
    from services.agent_instances.protocol import enabled as instance_protocol_enabled
    contact_turn = chat_intake if hierarchical else node_id == (employee_plan or {}).get("talk_node_id")
    talk_manager = (employee_plan or {}).get("talk_task_manager_node_id") if contact_turn else None
    instance_talk = bool(talk_manager or (instance_protocol_enabled(context) and employee_plan and contact_turn))
    role = context.get("agent_instance_role") or "teammate"
    if context.get("agent_instance_id") and role == "teammate" and teammates:
        # An agent with agents on its own team handle manages them.
        role = "manager"
    manager_id = None
    if hierarchical and context.get("agent_instance_id"):
        if node_id == employee_plan["lead_node_id"]:
            role, manager_id = "reviewer", employee_plan["task_manager_node_id"]
        else:
            member = next((m for m in employee_plan["members"] if m["node_id"] == node_id), {})
            manager_id = member.get("task_manager_node_id")
        # A background reviewer can act on its task and read tools explicitly
        # assigned for the work. Only an owner chat turn can change the team.
        effective_tool_data = [tool for tool in effective_tool_data if tool.get("node_type") not in {"agentBuilder", "chatUi"}]
    if context.get("agent_instance_id") and not any(item.get("node_type") == "taskManager" for item in effective_tool_data):
        effective_tool_data.append({"node_type": "taskManager", "node_id": f"{node_id}:instance_tools", "parameters": {}})
    try:
        progressive_skill_tool = skill_tool_info(skill_data or [], node_id)
    except SkillRuntimeError as exc:
        # Two Master Skills offer the same skill name: a wiring error that
        # no retry can fix, so the run fails once and says why.
        raise ApplicationError(str(exc), type=exc.code, non_retryable=True) from exc
    if progressive_skill_tool:
        effective_tool_data.append(progressive_skill_tool)
    for tool_info in unique_node_bindings(effective_tool_data):
        if context.get("agent_instance_id") or (instance_talk and tool_info.get("node_type") == "taskManager"):
            tool_info = {**tool_info, "agent_runtime": {
                **context, **(context.get("agent_instance_scope") or {}),
                "agent_instance_id": context.get("agent_instance_id"),
                "agent_run_id": context.get("agent_run_id"),
                "agent_lifecycle_version": 1, "agent_protocol_version": 1,
                "teammates": teammates if role in {"manager", "lead"} else [],
                "role": "talk" if instance_talk else role,
                "runtime_context": context,
            }}
        if frozen_runtime:
            from services.runtime_tool_context import bind_runtime_context
            tool_info = bind_runtime_context(tool_info, context, node_id)
        try:
            built = await node_tools(ai_service, tool_info)
        except Exception as e:  # noqa: BLE001 — defensive: skip a broken tool
            activity.logger.warning(f"prepare_payload: failed to build tool {tool_info.get('node_type')!r}: {e}")
            continue
        # Look up plugin class for activity-dispatch metadata.
        from services.node_registry import get_node_class

        cls = get_node_class(tool_info.get("node_type", ""))
        version = getattr(cls, "version", 1) if cls else 1
        task_queue = getattr(cls, "task_queue", "machina-default") if cls else "machina-default"

        for tool, config in built:
            tools_payload.append(
                {
                    "name": tool.name,
                    # Provider-neutral function declaration for the native
                    # activity branch.  It is JSON-only so it can live safely in
                    # Temporal history and never requires rebuilding a
                    # StructuredTool inside the native LLM activity.
                    "definition": _native_tool_definition(tool),
                    "node_type": tool_info.get("node_type", ""),
                    "version": version,
                    "task_queue": task_queue,
                    "tool_node_id": tool_info.get("node_id", ""),
                    # One entry per tool: a node that gives several
                    # (ToolNode.tool_bindings) has one per binding.
                    "binding_key": config.get("binding_key") or tool_info.get("node_id", ""),
                    "parameters": config.get("parameters") or {},
                    **{key: config[key] for key in ("agent_operation", "agent_template", "agent_runtime", "execution_traits") if key in config},
                    # Raw tool_info — what ``collect_agent_connections`` returned
                    # and what ``_build_tool_from_node`` accepts as input. Passed
                    # through the workflow verbatim so ``execute_llm_step`` can
                    # rebuild the real StructuredTool inside the activity.
                    "tool_info": tool_info,
                    **({"activity_policy": _tool_activity_policy(cls), "needs_canvas": bool(getattr(cls, "needs_canvas", False))}
                       if context.get("execution_control_version") == 1 or context.get("native_workspace_version") == 1
                       or context.get("browser_routing_version") == 1 or node_type == "browser_agent" or context.get("pi_harness_version") == 1 else {}),
                    # Team leads create and dispatch durable work through Task
                    # Manager. Delegate descriptors stay in workflow state for
                    # trusted assignee resolution, but are not callable directly
                    # by the model.
                    "llm_hidden": (
                        (context.get("agent_instance_id") or node_type in {"orchestrator_agent", "ai_employee"})
                        and tool.name.startswith("delegate_to_")
                    ),
                }
            )

    if talk_manager:
        operations = {tool.get("agent_operation") for tool in tools_payload if tool["tool_node_id"] == talk_manager}
        if operations != {"submit_job", "get_job_status"}:
            raise ApplicationError("The contact's assigned Task Manager could not bind its job submission and status tools.",
                                   type="EmployeeTaskManagerUnavailable", non_retryable=True)
    if hierarchical and manager_id and role in {"manager", "reviewer"}:
        available = {tool["agent_template"]["node_id"] for tool in tools_payload
                     if tool["tool_node_id"] == manager_id and tool.get("agent_operation") == "spawn"}
        assigned = {m["node_id"] for m in employee_plan["members"] if m.get("parent_node_id") == node_id}
        operations = {tool.get("agent_operation") for tool in tools_payload if tool["tool_node_id"] == manager_id}
        if "accept_task" not in operations or (role == "manager" and assigned != available):
            raise ApplicationError("The employee's assigned Task Manager does not match the admitted team.",
                                   type="EmployeeTaskManagerUnavailable", non_retryable=True)
    elif (not hierarchical and employee_plan and node_id == employee_plan.get("lead_node_id")
            and employee_plan.get("task_manager_node_id") and context.get("agent_instance_role") == "lead"):
        assigned = {member["node_id"] for member in employee_plan["members"]}
        available = {tool["agent_template"]["node_id"] for tool in tools_payload
                     if tool["tool_node_id"] == employee_plan["task_manager_node_id"] and tool.get("agent_operation") == "spawn"}
        if not assigned <= available:
            raise ApplicationError("The lead's assigned Task Manager could not bind its connected specialists.",
                                   type="EmployeeTaskManagerUnavailable", non_retryable=True)

    if node_type == "coding_agent" and context.get("pi_harness_version") == 1:
        from services.coding_workspace_tools import build_workspace_tools, validate_tool_names
        validate_tool_names(tools_payload)
        if parameters.get("tool_mode", "connected") == "workspace":
            tools_payload.extend(await build_workspace_tools(
                ai_service, node_id, tools_payload, definition=_native_tool_definition, policy=_tool_activity_policy,
                connected_types=[info.get("node_type") for info in effective_tool_data],
            ))
        elif parameters.get("tool_mode", "connected") != "connected":
            raise ApplicationError("Invalid Coding Agent tool mode", type="CodingToolModeInvalid", non_retryable=True)

    if instance_talk:
        from services.employees.prompt import TALK_TEAM_CHANGES

        roster = sorted({member["node_type"] for member in employee_plan.get("members", []) if member.get("node_type")})
        system_message += "\n\nSpecialist types in the current team for this job: " + (", ".join(roster) or "none") + "."
        from services.agent_role import job_mission_note
        system_message += "\n" + job_mission_note(employee_plan)
        if any(tool["node_type"] == "agentBuilder" for tool in tools_payload):
            from services.approvals.rules import ask_first

            # Existing hires keep their saved instructions. Supply today's routing
            # when preparing a new turn without rewriting the owner's prompt.
            if TALK_TEAM_CHANGES not in system_message:
                system_message += "\n" + TALK_TEAM_CHANGES
            try:
                current_ask_first = await ask_first(database, workflow_id)
            except Exception:
                activity.logger.warning("Could not read Ask first for the employee Talk prompt", exc_info=True)
                current_ask_first = None
            if current_ask_first is not None:
                state = "on" if current_ask_first else "off"
                system_message += f"\nThe current Ask first setting for this employee is {state}. It supersedes earlier instructions about that setting."
            system_message += (
                "\nWhen the owner requests a team change, call Agent Builder immediately. The tool checks the current rule. "
                "Ask the owner to act only when the tool reports required_access or waiting_for_owner."
            )
        else:
            system_message += "\nAgent Builder is unavailable in this turn. If a team change is needed, report the missing Builder connection."
        system_message += ("\nFor work the current team can perform, call submit_job(instructions). The runtime handles the job and returns its reviewed result here. "
                           "Use get_job_status before reporting progress or retrying a job. Queued does not mean started or completed. "
                           "If the job failed, report its failure instead of telling the owner to keep waiting. Keep this conversation with the owner.")
    elif hierarchical and employee_plan.get("delegation_runtime_version") == 1:
        # New admitted team members use their configured node instructions,
        # connected skill and specialized-agent prompt as authored. Their
        # permissions and handoff behavior come from the admitted Task Manager
        # bindings and durable inbox, not an appended orchestration prompt.
        # The chat contact reviewing its Orchestrator's result is reminded
        # that feedback names what is missing, not who should do it.
        if role == "reviewer":
            from services.agent_role import REVIEW_FEEDBACK_NOTE
            system_message += "\n" + REVIEW_FEEDBACK_NOTE
    elif role == "manager" or (hierarchical and role == "reviewer"):
        if role == "reviewer":
            system_message += ("\nYou are reviewing the Orchestrator's existing assignment for the original request. "
                               "The intake instructions for new owner messages apply only during chat intake.")
        else:
            from services.agent_instances.tools import orchestration_prompt
            system_message += f"\n\n{orchestration_prompt()}"
        system_message += (
            " On a review or review retry, read the task with get_task and inspect_task as needed. "
            "Use its latest task_ref and allowed_actions. If the submitted result meets the requirements, "
            "call accept_task(task_ref). If the worker can correct it, call request_changes(task_ref, feedback) "
            "and wait for the revised submission. If submitted or failed work requires owner action to proceed, "
            "call cancel_task(task_ref, reason) with the blocker and the action needed before a new attempt. "
            "Verify the review tool succeeded before reporting its outcome. Only retry blocked work after "
            "the blocker has been resolved."
        )
        if role == "reviewer":
            system_message += (" After resolving the outer task, write the final reply to the owner in your own words. "
                               "Give the accepted result and evidence, or explain what could be verified, what remains "
                               "unfinished, and the specific action needed from the owner.")
        else:
            system_message += (" Return the reviewed evidence to your assigning employee. If a task was cancelled "
                               "because it needs owner action, identify the unfinished work and the blocker in your report.")
    elif hierarchical and context.get("agent_instance_id"):
        from services.agent_role import WORKER_PROMPT
        system_message += "\n" + WORKER_PROMPT
    elif context.get("agent_instance_id") and role != "lead":
        # A teammate cannot assign work (its Task Manager binds peer
        # operations only), so it reads where its result goes rather than the
        # lead's paragraph about assigning work.
        from services.agent_role import WORKER_PROMPT
        system_message = f"{system_message}\n\n{WORKER_PROMPT}"
    elif context.get("agent_instance_id"):
        from services.agent_instances.tools import orchestration_prompt
        # A lead that answers first holds no wait_for_agents in this turn
        # (turn_context decided it; build_bindings left the tool out), so
        # neither text speaks of waiting.
        reply_first = context.get("agent_reply_first") is True and node_type == "ai_employee" and not employee_plan
        system_message = f"{system_message}\n\n{orchestration_prompt(waits=not reply_first)}"
        if node_type == "ai_employee" and not employee_plan:
            # An AI Employee built in the editor hands every request to the
            # team lead wired beneath it (services/agent_role.py).
            from services.agent_role import TEAM_LEAD_TYPES, employee_handoff_prompt
            handoff = employee_handoff_prompt(
                (((tool.get("agent_template") or {}).get("label") or (tool.get("agent_template") or {}).get("node_id"), tool["name"])
                 for tool in tools_payload
                 if tool.get("agent_operation") == "spawn"
                 and (tool.get("agent_template") or {}).get("node_type") in TEAM_LEAD_TYPES),
                reply_first=reply_first)
            if handoff:
                system_message = f"{system_message}\n\n{handoff}"
    elif any(tool["name"].startswith("delegate_to_") for tool in tools_payload):
        from services.plugin.edge_walker import TEAMMATE_ROSTER_NOTE, format_teammate_roster_line

        delegates = "\n".join(
            format_teammate_roster_line({**(tool.get("tool_info") or {}), "node_type": tool["node_type"]})
            for tool in tools_payload
            if tool["name"].startswith("delegate_to_")
        )
        system_message = (
            f"{system_message}\n\n"
            "You lead a team of independent agents. All delegation MUST use the "
            "task_manager tool with operation='assign_task'. Provide title, a bounded "
            "mission, relevant context, acceptance criteria, and exactly one connected "
            "assignee_node_id. Never call delegate_to_* directly. You may issue multiple "
            "assign_task tool calls in one response; they are durably queued and run in "
            "parallel subject to the team limit. Review submitted tasks with list_tasks "
            "and get_task, then accept, retry, modify, reassign, or cancel before finishing.\n"
            "When assign_task returns status='queued', do not poll or wait in this run. "
            "Tell the user the task was delegated and return immediately. Completion starts "
            "a separate taskTrigger review with the owning task context.\n"
            "For mutations, copy task.id into task_id and task.revision into expected_revision. "
            "After a single child submits work, accept_task may omit them only when that submitted "
            "task is unambiguous.\n"
            f"{TEAMMATE_ROSTER_NOTE}\n"
            f"Connected teammates (assignee_node_id: label/type):\n{delegates}"
        )

    # A specialized agent's own role comes first, whatever was composed above:
    # a personality skill that replaced the System Message, a delegated task,
    # team text (services/agent_role.py). A hired member keeps the role its
    # hire wrote.
    from services.agent_role import own_prompt, with_own_prompt
    system_message = with_own_prompt(own_prompt(node_type, context, hired=bool(employee_plan)), system_message)

    # ---- Compaction threshold ------------------------------------------
    # Model-aware threshold (the compaction ratio times the model's context
    # window; see services/compaction.py for where the ratio comes from).
    # Reuse the existing CompactionService helper.
    # ``anthropic_config`` is async (awaits _get_compaction_ratio) — must
    # be awaited. ``get_compaction_service`` returns Optional[...] so the
    # service may not be initialized yet (e.g. worker bootstrap order).
    compaction_threshold: int | None = None
    try:
        from services.compaction import get_compaction_service

        svc = get_compaction_service()
        if svc is not None:
            cfg = await svc.anthropic_config(model=model, provider=provider)
            # A disabled service must actually disable compaction — the
            # workflow treats a falsy threshold as "never compact".
            if cfg.get("enabled"):
                compaction_threshold = int(cfg.get("context_token_threshold") or 0) or None
    except Exception:  # noqa: BLE001 — defensive, optional feature
        compaction_threshold = None
        activity.logger.warning(
            f"Compaction threshold unavailable for agent {node_id!r}; this "
            "run will not summarize its conversation",
            exc_info=True,
        )

    # ---- Optional auto-prompt fallback from input_data -----------------
    # When `prompt` is empty AND a chatTrigger / whatsappReceive / etc.
    # is connected via input-main, use the upstream output's `message`
    # / `text` / `content` as the user prompt. Same fallback the legacy
    # agent path uses.
    if not prompt and input_data and not context.get("agent_instance_id"):
        out = input_data.get("result") or input_data
        for field in ("message", "text", "content"):
            if field in out and out[field]:
                prompt = str(out[field])
                break
        if not prompt and isinstance(out, dict) and out:
            prompt = json.dumps(out, ensure_ascii=False, default=str)

    # Read user-overridable globals once at prep time.
    #   - auto_rebind_tools: forwarded into every per-tool activity so
    #     agentBuilder's summary + the workflow rebind branch read the
    #     same value.
    #   - agent_recursion_limit: applied to the agent loop's hard step
    #     cap. Per-user override beats env Settings.
    #   - tool_result_max_chars: the most one external tool result may add
    #     to the transcript. Per-user override beats env Settings.
    auto_rebind_tools = True
    settings_recursion_limit: Optional[int] = None
    from core.config import Settings as _DelegationSettings
    from services.tool_output import resolve_tool_output_limit

    delegation_settings = _DelegationSettings()
    max_concurrent_subagents = int(delegation_settings.max_concurrent_subagents)
    max_delegation_depth = int(delegation_settings.max_delegation_depth)
    tool_result_max_chars = resolve_tool_output_limit(None, delegation_settings)
    try:
        user_settings = await database.get_user_settings()
        if user_settings is not None:
            auto_rebind_tools = bool(
                user_settings.get("auto_rebind_tools_after_canvas_change", True)
            )
            tool_result_max_chars = resolve_tool_output_limit(
                user_settings, delegation_settings
            )
            raw_limit = user_settings.get("agent_recursion_limit")
            if isinstance(raw_limit, int) and raw_limit > 0:
                settings_recursion_limit = raw_limit
            raw_concurrency = user_settings.get("max_concurrent_subagents")
            if isinstance(raw_concurrency, int) and raw_concurrency > 0:
                max_concurrent_subagents = raw_concurrency
            raw_depth = user_settings.get("max_delegation_depth")
            if isinstance(raw_depth, int) and raw_depth > 0:
                max_delegation_depth = min(2, raw_depth)
    except Exception as exc:  # noqa: BLE001 — defensive read
        activity.logger.debug(f"user_settings read failed: {exc}")

    if context.get("agent_instance_id"):
        # Reusable instances retain the limits captured at job admission.
        max_concurrent_subagents = max(1, int(context.get("max_concurrent_subagents") or max_concurrent_subagents))
        max_delegation_depth = max(1, min(2, int(context.get("max_delegation_depth") or max_delegation_depth)))

    # Precedence: per-node parameter > per-user UserSettings > env Settings.
    node_param_limit = parameters.get("max_iterations")
    if isinstance(node_param_limit, int) and node_param_limit > 0:
        effective_recursion_limit = node_param_limit
    elif settings_recursion_limit is not None:
        effective_recursion_limit = settings_recursion_limit
    else:
        from core.config import Settings as _Settings

        try:
            effective_recursion_limit = int(_Settings().agent_recursion_limit)
        except Exception:  # noqa: BLE001 — last-resort fallback
            effective_recursion_limit = 200

    from services.temporal.agent_context_pressure import (
        CONTEXT_PRESSURE_VERSION,
        transcript_budget_bytes,
    )
    from services.temporal.agent_tool_errors import TOOL_ERROR_VERSION
    if chat_stream:
        # The agent answering the owner's chat reads the chat's guide after
        # its own system prompt (the same bytes every turn), and what the
        # owner did in the chat since its last turn ahead of their message
        # (services/chat/guide.py, services/chat/notes.py).
        from services.chat.guide import chat_turn

        system_message, prompt = await chat_turn(
            database, chat_stream, system_message=system_message, prompt=prompt
        )
        from services.chat.attachments import image_refs
        from services.chat.guide import run_attachments

        user_images = image_refs(await run_attachments(database, chat_stream))
    else:
        user_images = []

    if context.get("native_workspace_version") == 1 and "workspace_task_prompt" in context:
        prompt = context["workspace_task_prompt"]

    browser_bindings, browser_runtime_version = await _freeze_browser_tools(database, tools_payload, context, browser_agent=node_type == "browser_agent")
    if node_type == "browser_agent" and len([tool for tool in tools_payload if tool.get("node_type") == "browser"]) != 1:
        raise ApplicationError("Connect one enabled Browser tool", type="NodeUserError", non_retryable=True)

    observer_config = {}
    if frozen_runtime:
        from services.llm.observation import warning_seconds
        observer_config["llm_warning_seconds"] = warning_seconds()

    from services.workflow_sanitizer import sanitize_runtime_payload
    prepared = {
        **frozen_runtime,
        **observer_config,
        **({"workspace_dir": context.get("workspace_dir") or ""} if frozen_runtime else {}),
        **({"agent_label": next((str((node.get("data") or {}).get("label") or node_type)
            for node in nodes if node.get("id") == node_id), node_type)} if frozen_runtime else {}),
        # The chat run this agent works for (stops when the owner presses
        # Stop), and, for the agent that answers it, where its text streams.
        "chat_run_id": chat_run_id_of(context),
        "chat_stream": chat_stream,
        "node_id": node_id,
        "node_type": node_type,
        **({"pi_harness_version": 1, "tool_mode": parameters.get("tool_mode", "connected")}
           if context.get("pi_harness_version") == 1 else {}),
        "workflow_id": workflow_id,
        "session_id": session_id,
        "parameter_snapshot": snapshot,
        **({"instance_template_parameters": sanitize_runtime_payload(parameters)} if context.get("_agent_instance_bootstrap") else {}),
        "browser_bindings": browser_bindings,
        "browser_runtime_version": browser_runtime_version,
        "employee_job_id": context.get("employee_job_id"),
        "employee_team_plan": employee_plan,
        "employee_runtime_delivery": bool(not hierarchical and employee_plan and node_id == employee_plan.get("lead_node_id")
                                          and not context.get("agent_instance_id")),
        "provider": provider,
        "model": model,
        # How long one LLM attempt may take for this provider (None: the
        # workflow's default). The workflow reads it here, never in config.
        "llm_attempt_timeout_seconds": attempt_timeout_seconds(provider),
        # Quick (low) or Thorough (high); the LLM step sends it.
        "effort": effort,
        "max_tokens": max_tokens,
        "temperature": temperature,
        "system_message": system_message,
        "user_prompt": prompt,
        # Images the owner attached to the message this run answers: the
        # opening user message carries them (services/llm/media.py).
        "user_images": user_images,
        "tools": tools_payload,
        "memory_node_id": memory_node_id,
        "memory_content": memory_content,
        "memory_window_size": memory_window_size,
        "context_descriptor": context_descriptor,
        "conversation": conversation,
        "conversation_key": conversation_key,
        **({"agent_lifecycle_version": 1, "agent_protocol_version": 1,
            "agent_instance_id": context["agent_instance_id"], "agent_run_id": context["agent_run_id"],
            "agent_input_messages": context.get("agent_input_messages") or [],
            "agent_delivery_ids": context.get("agent_delivery_ids") or [],
            "agent_transcript_revision": context.get("agent_transcript_revision", 0),
            "agent_admission_state": await AgentInstanceService(database).admission_state(
                context["agent_instance_id"], context["agent_run_id"])} if context.get("agent_instance_id") else {}),
        "max_iterations": effective_recursion_limit,
        "thinking_config": thinking_config_dict,
        "compaction_threshold": compaction_threshold,
        # Transcript-pressure controls. Recording them in this result pins
        # the run's behavior on replay: a history recorded before these keys
        # existed replays through AgentWorkflow's original paths.
        "tool_result_max_chars": tool_result_max_chars,
        "transcript_budget_bytes": transcript_budget_bytes(),
        "context_pressure_version": CONTEXT_PRESSURE_VERSION,
        # What the model reads when a tool fails, pinned the same way.
        "tool_error_version": TOOL_ERROR_VERSION,
        "auto_rebind_tools": auto_rebind_tools and not hierarchical,
        "max_concurrent_subagents": max_concurrent_subagents,
        "max_delegation_depth": max_delegation_depth,
        "team_id": execution_team_id,
        "team_execution_id": team_execution_id,
        "team_task_id": context.get("team_task_id"),
        # Hierarchical teams close with the accepted outer task's delivery.
        # A previous subtask attempt may have failed and subsequently been replaced.
        "owns_execution_team": owns_execution_team and not hierarchical,
        "root_execution_id": str(
            context.get("root_execution_id")
            or context.get("execution_id")
            or ""
        ),
    }
    if context.get("agent_instance_id") or instance_talk:
        from services.agent_instances.protocol import capture_runtime_context
        # One graph/snapshot per preparation, not four copies per lifecycle
        # function. A two-member team already has 21 lifecycle bindings.
        prepared["agent_tool_runtime"] = capture_runtime_context(context)
        prepared["tools"] = [compact_temporal_binding(tool) for tool in tools_payload]
    if context.get("pi_harness_version") == 1:
        return _strip_pi_credentials(prepared)
    if browser_runtime_version == 1 or context.get("native_workspace_version") == 1:
        return _strip_credentials(prepared)
    return prepared


@activity.defn(name="coding.workspace_tool")
async def coding_workspace_tool(payload: Dict[str, Any]) -> Dict[str, Any]:
    from services.coding_workspace_tools import execute_workspace_tool
    task = asyncio.create_task(execute_workspace_tool(payload))
    try:
        while not task.done():
            done, _ = await asyncio.wait({task}, timeout=5)
            if not done:
                activity.heartbeat("Executing automatic coding workspace tool")
        return await task
    finally:
        if not task.done():
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)


@activity.defn(name="agent.refresh_tools")
async def refresh_agent_tools(payload: Dict[str, Any]) -> Dict[str, Any]:
    """Build fresh ``tool_payload`` entries from a workflow_ops batch.

    Called by ``AgentWorkflow.run`` after a tool returns
    ``operations`` (canvas mutation, today only from ``agentBuilder``).
    The activity translates each ``add_node`` op with
    ``component_kind="tool"`` into the same ``tool_payload`` shape
    :func:`prepare_agent_payload` emits — so the workflow body can
    splice the new entries into its existing ``tools`` / ``tool_index``
    structures with zero schema drift.

    Reuses (no duplication):

      * :meth:`AIService._build_tool_from_node` — the canonical
        StructuredTool builder.
      * :func:`services.node_registry.get_node_class` — for
        ``component_kind`` + ``version`` + ``task_queue`` metadata.
      * The exact loop body from :func:`prepare_agent_payload`
        lines 584-614.

    Payload shape::

        {"operations": [<workflow_op>, ...]}

    Returns::

        {"tools": [<tool_payload entry>, ...]}
    """
    from core.container import container
    from services.node_registry import get_node_class

    ai_service = container.ai_service()
    operations: List[Dict[str, Any]] = payload.get("operations") or []
    team_lead_refresh = payload.get("agent_node_type") in {"orchestrator_agent", "ai_employee"}
    invoking_agent_id = payload.get("invoking_agent_node_id")
    database = container.database() if invoking_agent_id else None
    saved = await database.get_workflow(str(payload.get("workflow_id") or "")) if database else None
    graph = getattr(saved, "data", None) or {}
    new_tools_payload: List[Dict[str, Any]] = []
    bound = set(payload.get("bound_node_ids") or [])

    for op in operations:
        if op.get("type") != "add_node":
            continue
        if not rebind_allowed(op, invoking_agent_id, nodes=graph.get("nodes", []), edges=graph.get("edges", []), operations=() if graph else operations):
            continue
        node_type = op.get("node_type") or ""
        if not node_type:
            continue
        cls = get_node_class(node_type)
        if cls is None:
            continue
        kind = getattr(cls, "component_kind", "")
        # Match the catalogue filter: pure ToolNode (kind=='tool') OR
        # dual-purpose ActionNode with usable_as_tool=True (the bulk of
        # spawnable plugins — twitterSearch / googleGmail / pythonExecutor
        # / fileRead / etc.). Exclude chat-model plugins even when
        # usable_as_tool=True, and the Skills node (masterSkill is
        # tool-kind but feeds input-skill; it is never an LLM tool).
        is_agent_delegate = kind == "agent"
        if not is_runtime_tool(cls):
            continue
        if (getattr(cls, "ui_hints", None) or {}).get("isMasterSkillEditor"):
            continue
        tool_info: Dict[str, Any] = {
            "node_id": op.get("minted_id") or op.get("client_ref") or f"new_{node_type}",
            "node_type": node_type,
            "parameters": op.get("parameters") or {},
            "label": op.get("label") or node_type,
        }
        if tool_info["node_id"] in bound:
            continue
        if database:
            tool_info["parameters"] = await database.get_node_parameters(str(tool_info["node_id"])) or {}
        if payload.get("runtime_behavior_version") == 1:
            from services.runtime_tool_context import bind_runtime_context
            tool_info = bind_runtime_context(tool_info, payload, str(invoking_agent_id or ""))
        try:
            built = await node_tools(ai_service, tool_info)
        except Exception as e:  # noqa: BLE001 — skip one, keep building the batch
            activity.logger.warning(
                f"refresh_tools: failed to build tool {node_type!r}: {e}"
            )
            continue
        if not built:
            continue
        bound.add(tool_info["node_id"])
        version = getattr(cls, "version", 1)
        task_queue = getattr(cls, "task_queue", "machina-default")
        for tool, config in built:
            new_tools_payload.append(
                {
                    "name": tool.name,
                    "definition": _native_tool_definition(tool),
                    "node_type": node_type,
                    "version": version,
                    "task_queue": task_queue,
                    "tool_node_id": tool_info["node_id"],
                    "binding_key": config.get("binding_key") or tool_info["node_id"],
                    "parameters": config.get("parameters") or {},
                    "tool_info": tool_info,
                    **({"activity_policy": _tool_activity_policy(cls), "needs_canvas": bool(getattr(cls, "needs_canvas", False))}
                       if payload.get("execution_control_version") == 1 or payload.get("native_workspace_version") == 1
                       or payload.get("browser_runtime_version") == 1 or payload.get("browser_routing_version") == 1 or payload.get("pi_harness_version") == 1 else {}),
                    "llm_hidden": bool(team_lead_refresh and is_agent_delegate),
                }
            )

    activity.logger.info(
        "refresh_tools: built %d tool(s) from %d operation(s)",
        len(new_tools_payload),
        len(operations),
    )
    parameter_updates = {}
    if database:
        for op in operations:
            identifier = op.get("minted_id") or op.get("client_ref")
            if op.get("type") == "add_node" and identifier and identifier not in (payload.get("parameter_snapshot") or {}):
                parameter_updates[str(identifier)] = await database.get_node_parameters(str(identifier)) or {}
    old_snapshot = payload.get("graph_snapshot") or {}
    runtime_graph = extend_runtime_graph(old_snapshot, graph, operations) if old_snapshot else graph
    identity = payload.get("agent_tool_identity") or {}
    if payload.get("agent_tool_runtime") is not None and identity.get("role") in {"lead", "team_lead"}:
        from services.plugin.edge_walker import collect_teammate_connections
        runtime_context = {**payload["agent_tool_runtime"], **runtime_graph,
                           "parameter_snapshot": {**(payload.get("parameter_snapshot") or {}), **parameter_updates}}
        teammates = await collect_teammate_connections(str(invoking_agent_id), runtime_context, database)
        manager_info = {"node_id": payload["agent_task_manager_node_id"], "node_type": "taskManager", "parameters": {},
                        "agent_runtime": {**identity, "runtime_context": runtime_context, "teammates": teammates}}
        known_bindings = set(payload.get("bound_binding_keys") or [])
        manager_cls = get_node_class("taskManager")
        for tool, config in await node_tools(ai_service, manager_info):
            if config.get("binding_key") in known_bindings:
                continue
            new_tools_payload.append(compact_temporal_binding({
                "name": tool.name, "definition": _native_tool_definition(tool), "node_type": "taskManager",
                "version": getattr(manager_cls, "version", 1), "task_queue": getattr(manager_cls, "task_queue", "machina-default"),
                "tool_node_id": manager_info["node_id"], "binding_key": config["binding_key"],
                "parameters": config.get("parameters") or {}, "tool_info": manager_info,
                **{key: config[key] for key in ("agent_operation", "agent_template", "agent_runtime", "execution_traits") if key in config},
                "activity_policy": _tool_activity_policy(manager_cls), "needs_canvas": True, "llm_hidden": False,
            }))
    result = {"tools": new_tools_payload, "graph_snapshot": runtime_graph, "parameter_updates": parameter_updates}
    browser_runtime = payload.get("browser_runtime_version") == 1 or payload.get("browser_routing_version") == 1
    if browser_runtime:
        bindings, version = await _freeze_browser_tools(database, new_tools_payload, payload)
        result.update(browser_bindings=bindings, browser_runtime_version=version)
    if payload.get("pi_harness_version") == 1:
        return _strip_pi_credentials(result)
    if browser_runtime:
        return _strip_credentials(result)
    return result


@activity.defn(name="agent.skill.invoke")
async def invoke_agent_skill(payload: Dict[str, Any]) -> Dict[str, Any]:
    """Retry-safe, history-recorded progressive skill invocation.

    A refused call (a skill that is not connected, a resource read before the
    load, an unknown action) comes back as a failed result carrying the
    reason, the way a plugin tool's ``NodeUserError`` does: the model reads
    the reason and corrects its call, and Temporal does not retry a call that
    cannot succeed.
    """
    from services.skill_runtime import SkillRuntimeError, execute_skill_tool

    node_data = dict(payload.get("node_data") or {})
    descriptors = node_data.pop("skill_descriptors", [])
    action_args = {
        key: node_data.get(key)
        for key in ("action", "skill_name", "path", "query", "cursor", "limit")
        if key in node_data
    }
    try:
        return await execute_skill_tool(
            action_args,
            {
                "parameters": {"skill_descriptors": descriptors, "agent_node_id": payload.get("parent_node_id")},
                "workflow_id": payload.get("workflow_id"),
                "execution_id": payload.get("execution_id"),
                "root_execution_id": payload.get("root_execution_id"),
                "parent_node_id": payload.get("parent_node_id"),
                # New histories carry the provider call id. The Temporal activity
                # id is a stable fallback for pre-marker histories and remains
                # identical across activity retries.
                "tool_call_id": payload.get("tool_call_id") or activity.info().activity_id,
                "provider": payload.get("provider"),
                "skill_invocation_source": "temporal",
            },
        )
    except SkillRuntimeError as exc:
        logger.warning("Skill call refused (%s): %s", exc.code, exc)
        return {"success": False, "error": str(exc), "error_type": exc.code}


@activity.defn(name="agent.skill.clear")
async def clear_agent_skills(payload: Dict[str, Any]) -> Dict[str, Any]:
    from services.skill_runtime import clear_skill_turn

    await clear_skill_turn(
        str(payload.get("workflow_id") or ""),
        str(payload.get("execution_id") or ""),
        str(payload.get("agent_node_id") or ""),
    )
    return {"cleared": True}


def _delegation_attempt(task: Dict[str, Any], payload: Dict[str, Any], *, registering: bool = False) -> Optional[int]:
    """Resolve immutable ownership for old activity inputs without guessing a retry.

    New scheduling envelopes contain the durable attempt. Recorded inputs do
    not, so their runner/run identity must match the persisted attempt history.
    Only initial registration may attach a fresh runner to an unowned attempt.
    """
    if "attempt_number" in payload:
        return int(payload["attempt_number"])
    try:
        info = activity.info()
        workflow_id, run_id = info.workflow_id, info.workflow_run_id
    except RuntimeError:  # Unit calls outside an activity, and legacy inline callers.
        workflow_id, run_id = payload.get("runner_workflow_id"), payload.get("runner_run_id")
    attempts = task.get("attempts") or []
    if workflow_id and run_id:
        for prefix in ("runner", "parent"):
            matches = [item for item in attempts
                       if item.get(f"{prefix}_workflow_id") == workflow_id and item.get(f"{prefix}_run_id") == run_id]
            if len(matches) == 1:
                return int(matches[0]["attempt_number"])
        # Older rows may have registration on the task but no attempt record.
        if int(task.get("current_attempt", 0)) == 0 and task.get("runner_workflow_id") == workflow_id and task.get("runner_run_id") == run_id:
            return 0
    current = int(task.get("current_attempt", 0))
    if current == 0:
        return 0
    if registering:
        current_row = next((item for item in attempts if item["attempt_number"] == current), {})
        previous_owner = any(item["attempt_number"] < current and item.get("runner_run_id") == task.get("runner_run_id") for item in attempts)
        if not current_row.get("runner_run_id") and (not task.get("runner_run_id") or previous_owner):
            return current
    return None


def _delegation_event_id(payload: Dict[str, Any], task_id: str, suffix: str, attempt: int) -> str:
    base = str(payload.get(f"{suffix}_event_id") or f"{task_id}:{suffix}")
    return f"{base}:attempt:{attempt}" if attempt else base


def _require_current_delegation_attempt(task: Dict[str, Any], payload: Dict[str, Any], *, registering: bool = False) -> int:
    attempt = _delegation_attempt(task, payload, registering=registering)
    if attempt is None or attempt != int(task.get("current_attempt", 0)):
        raise ApplicationError("Delegated task attempt was superseded", type="DelegationAttemptSuperseded", non_retryable=True)
    return attempt


@activity.defn(name="agent.begin_delegation")
async def begin_agent_delegation(payload: Dict[str, Any]) -> Dict[str, Any]:
    """Idempotently persist and claim a delegation before child startup."""
    from services.agent_team import get_agent_team_service
    from temporalio.exceptions import ApplicationError

    team_id = str(payload.get("team_id") or "")
    task_id = str(payload.get("team_task_id") or "")
    child_id = str(payload.get("child_agent_node_id") or "")
    parent_id = str(payload.get("parent_agent_node_id") or "")
    mission = str(payload.get("task") or "")
    if not all((team_id, task_id, child_id, parent_id, mission)):
        raise ValueError("Incomplete durable delegation payload")

    service = get_agent_team_service()
    task = await service.database.get_durable_team_task(team_id, task_id)
    if task is None:
        task = await service.add_task(
            team_id, title=mission[:200], description=mission,
            created_by=parent_id, task_id=task_id,
        )
        if not task:
            raise RuntimeError("Failed to persist delegated team task")
    attempt = _require_current_delegation_attempt(task, payload)

    terminal_statuses = {
        "submitted",
        "accepted",
        "failed",
        "cancelled",
        "skipped",
        "completed",
    }

    def raise_terminal(status: str) -> None:
        raise ApplicationError(
            f"Delegated team task {task_id} is already terminal ({status})",
            type="DelegationTaskTerminal",
            non_retryable=True,
        )

    status = str(task.get("status") or "")
    if status in {"pending", "queued"}:
        claimed = await service.claim_task(team_id, task_id, child_id, expected_attempt=attempt)
        tasks = await service.database.get_team_tasks(team_id)
        task = next((item for item in tasks if item.get("id") == task_id), None)
        status = str((task or {}).get("status") or "")
        if status in terminal_statuses:
            raise_terminal(status)
        if (
            not claimed
            or status != "running"
            or task.get("assigned_to") != child_id
        ):
            raise RuntimeError("Failed to claim delegated team task")
    elif status in terminal_statuses:
        raise_terminal(status)
    elif status != "running" or task.get("assigned_to") != child_id:
        raise RuntimeError("Delegated team task is claimed by another agent")

    message = await service.send_message(
        team_id, parent_id, f"Assigned task to {child_id}: {mission}",
        to_agent=child_id, message_type="assignment",
        event_id=_delegation_event_id({"assigned_event_id": payload.get("assignment_event_id")}, task_id, "assigned", attempt),
        extra_data={
            "status": "started", "task_id": task_id,
            "attempt_number": attempt,
            "root_execution_id": payload.get("root_execution_id"),
            "delegation_depth": payload.get("delegation_depth"),
            "trace_id": payload.get("trace_id"),
        },
    )
    if not message:
        raise RuntimeError("Failed to persist delegation assignment event")

    # Cancellation may commit while the idempotent assignment message is
    # being persisted. Re-read immediately before returning permission to
    # start the child so a terminal task is never reported as claimed.
    tasks = await service.database.get_team_tasks(team_id)
    task = next((item for item in tasks if item.get("id") == task_id), None)
    status = str((task or {}).get("status") or "")
    if task:
        _require_current_delegation_attempt(task, {**payload, "attempt_number": attempt})
    if status in terminal_statuses:
        raise_terminal(status)
    if (
        not task
        or status != "running"
        or task.get("assigned_to") != child_id
    ):
        raise RuntimeError("Delegated team task lost its claim before child startup")
    return {"team_id": team_id, "team_task_id": task_id, "claimed": True}


@activity.defn(name="agent.queue_delegation")
async def queue_agent_delegation(payload: Dict[str, Any]) -> Dict[str, Any]:
    """Create a pending task before it waits for a root-wide permit."""
    from services.agent_team import get_agent_team_service
    from services.employees.team_runtime import validate_managed_assignment
    validate_managed_assignment(payload, payload)

    team_id = str(payload.get("team_id") or "")
    task_id = str(payload.get("team_task_id") or "")
    parent_id = str(payload.get("parent_agent_node_id") or "")
    child_id = str(payload.get("child_agent_node_id") or "")
    mission = str(payload.get("task") or "")
    if not all((team_id, task_id, parent_id, child_id, mission)):
        raise ValueError("Incomplete queued delegation payload")
    service = get_agent_team_service()
    tasks = await service.database.get_team_tasks(team_id)
    task = next((item for item in tasks if item.get("id") == task_id), None)
    if task is None:
        task = await service.add_task(
            team_id, title=mission[:200], description=mission,
            created_by=parent_id, task_id=task_id,
        )
        if not task:
            raise RuntimeError("Failed to persist queued delegation")
    attempt = int(payload.get("attempt_number", task.get("current_attempt", 0)))
    if attempt != int(task.get("current_attempt", 0)):
        return {"team_id": team_id, "team_task_id": task_id, "status": "superseded"}
    message = await service.send_message(
        team_id, parent_id, f"Queued task for {child_id}: {mission}",
        to_agent=child_id, message_type="assignment",
        event_id=_delegation_event_id(payload, task_id, "queued", attempt),
        extra_data={"status": "queued", "task_id": task_id, "attempt_number": attempt},
    )
    if not message:
        raise RuntimeError("Failed to persist delegation queue event")
    return {"team_id": team_id, "team_task_id": task_id, "status": "queued"}


@activity.defn(name="agent.cancel_delegation")
async def cancel_agent_delegation(payload: Dict[str, Any]) -> Dict[str, Any]:
    """Persist cancellation as a terminal state without failure requeueing.

    A task with no row answers ``absent``: it retries without limit
    (``DELEGATION_CLEANUP_RETRY``), and a retry would never change that."""
    from services.agent_team import get_agent_team_service

    team_id = str(payload.get("team_id") or "")
    task_id = str(payload.get("team_task_id") or "")
    child_id = str(payload.get("child_agent_node_id") or "")
    parent_id = str(payload.get("parent_agent_node_id") or "")
    reason = str(
        payload.get("reason")
        or payload.get("error")
        or "Delegated agent cancelled"
    )
    if not all((team_id, task_id, child_id, parent_id)):
        raise ValueError("Incomplete delegation cancellation payload")

    service = get_agent_team_service()
    existing = await service.database.get_durable_team_task(team_id, task_id)
    attempt = _delegation_attempt(existing, payload) if existing else 0
    if existing and (attempt is None or attempt != int(existing.get("current_attempt", 0))):
        return {"team_id": team_id, "team_task_id": task_id, "status": "superseded",
                "cancelled": False, "cancellation_applied": False, "reason": None}
    task = await service.cancel_delegation(team_id, task_id, reason, expected_attempt=attempt)
    if task is None:
        # A cancel can come before agent.queue_delegation wrote the row (a lead
        # parked while stopped): there is nothing to cancel. A failed write
        # leaves the row, so it still raises and is retried.
        if await service.database.get_durable_team_task(team_id, task_id) is None:
            logger.info("agent.cancel_delegation: task %s has no row in team %s", task_id, team_id)
            return {"team_id": team_id, "team_task_id": task_id, "status": "absent",
                    "cancelled": False, "cancellation_applied": False, "reason": None}
        raise RuntimeError("Failed to cancel delegated team task")

    status = str(task.get("status") or "")
    cancellation_applied = bool(task.get("cancellation_applied"))
    if status == "cancelled":
        persisted_reason = str(task.get("cancellation_reason") or reason)
        message = await service.send_message(
            team_id,
            child_id,
            f"Task {task_id} cancelled: {persisted_reason}",
            to_agent=parent_id,
            message_type="error",
            event_id=_delegation_event_id({"cancelled_event_id": payload.get("terminal_event_id")}, task_id, "cancelled", attempt),
            extra_data={
                "status": "cancelled",
                "task_id": task_id,
                "attempt_number": attempt,
                "reason": persisted_reason,
                "root_execution_id": payload.get("root_execution_id"),
                "trace_id": payload.get("trace_id"),
            },
        )
        if not message:
            raise RuntimeError("Failed to persist delegation cancellation event")
    else:
        persisted_reason = None

    return {
        "team_id": team_id,
        "team_task_id": task_id,
        "status": status,
        "cancelled": status == "cancelled",
        "cancellation_applied": cancellation_applied,
        "reason": persisted_reason,
    }


def _subagent_lease_id(
    permit_id: str,
    temporal_activity_id: str,
    attempt: int,
    *,
    workflow_id: str,
    workflow_run_id: str,
) -> str:
    """Identify one physical activity attempt, including its owning run.

    A Task Manager retry keeps the logical task/permit ID, and a fresh runner
    can schedule the same activity ID at attempt 1. Without the workflow/run
    namespace it would wait forever on the original runner's released lease.
    """
    identity = f"{workflow_id}\0{workflow_run_id}\0{permit_id}\0{temporal_activity_id}\0{attempt}".encode()
    return f"subagent-lease-v2-{hashlib.sha256(identity).hexdigest()}"


@activity.defn(name="agent.acquire_subagent_permit")
async def acquire_subagent_permit(payload: Dict[str, Any]) -> Dict[str, Any]:
    """Poll the durable root coordinator until this delegation is admitted."""
    from services.agent_team import get_agent_team_service

    root_id = str(payload.get("root_execution_id") or "")
    permit_id = str(payload.get("permit_id") or "")
    limit = max(1, int(payload.get("limit") or 3))
    lease_version = int(payload.get("lease_version") or 1)
    if not root_id or not permit_id:
        raise ValueError("root_execution_id and permit_id are required")
    if lease_version not in {1, 2}:
        raise ValueError("lease_version must be 1 or 2")

    service = get_agent_team_service()
    lease_id = permit_id
    instance_store = None
    if payload.get("agent_instance_id") and payload.get("agent_run_id"):
        from services.agent_instances.service import AgentInstanceService
        instance_store = AgentInstanceService(service.database)
    attempt = 1
    owner: Dict[str, str] = {}
    if lease_version == 2:
        info = activity.info()
        temporal_activity_id = str(info.activity_id)
        owner = {
            "workflow_id": str(info.workflow_id or ""),
            "workflow_run_id": str(info.workflow_run_id or ""),
        }
        if not all(owner.values()):
            raise ValueError("A version 2 subagent lease requires its Temporal workflow/run identity")
        attempt = max(1, int(info.attempt))
        lease_id = _subagent_lease_id(
            permit_id,
            temporal_activity_id,
            attempt,
            **owner,
        )
        # Only this run's earlier physical attempts can be reconciled. The
        # old unscoped hash may belong to a different runner, so never release
        # that lease while migrating an already-scheduled version 2 request.
        for prior_attempt in range(1, attempt):
            prior_lease_id = _subagent_lease_id(
                permit_id,
                temporal_activity_id,
                prior_attempt,
                **owner,
            )
            if not await service.release_subagent_permit(
                root_id,
                prior_lease_id,
            ):
                raise RuntimeError(
                    "Failed to reconcile prior subagent permit lease "
                    f"{prior_lease_id}"
                )

    if instance_store:
        from services.agent_instances.service import InstanceError
        try:
            await instance_store.record_run_permit(payload["agent_instance_id"], payload["agent_run_id"], lease={
                "lease_id": lease_id, "root_execution_id": root_id, **owner})
        except InstanceError as exc:
            raise ApplicationError(str(exc), type=exc.code, non_retryable=True) from exc

    async def ensure_instance_admission():
        if instance_store:
            state = await instance_store.admission_state(payload["agent_instance_id"], payload["agent_run_id"])
            if state.get("reason"):
                if not await service.release_subagent_permit(root_id, lease_id):
                    raise RuntimeError("Failed to release fenced instance permit")
                await instance_store.release_run_permit(payload["agent_instance_id"], payload["agent_run_id"], lease_id=lease_id)
                raise ApplicationError("Agent execution is halted", type="agent_turn_halted", non_retryable=True)

    try:
        while True:
            await ensure_instance_admission()
            if await service.acquire_subagent_permit(root_id, lease_id, limit):
                await ensure_instance_admission()
                result = {
                    "root_execution_id": root_id,
                    "permit_id": permit_id,
                    "acquired": True,
                }
                if lease_version == 2:
                    result.update({
                        "lease_version": 2,
                        "lease_id": lease_id,
                        "attempt": attempt,
                    })
                return result

            heartbeat = {
                "root_execution_id": root_id,
                "permit_id": permit_id,
                "status": "queued",
            }
            if lease_version == 2:
                heartbeat.update({
                    "lease_version": 2,
                    "lease_id": lease_id,
                    "attempt": attempt,
                    "activity_id": temporal_activity_id,
                    **owner,
                })
            activity.heartbeat(heartbeat)
            await asyncio.sleep(1)
    except asyncio.CancelledError:
        # The database commit may have completed even when cancellation wins
        # the await race and the activity result never reaches workflow
        # history. Always compensate the attempted permit locally. Releasing
        # a permit that was never acquired is an expected no-op here.
        try:
            compensated = await service.release_subagent_permit(
                root_id,
                lease_id,
            )
            if not compensated:
                raise RuntimeError("Permit compensation was rejected")
            if instance_store:
                await instance_store.release_run_permit(payload["agent_instance_id"], payload["agent_run_id"], lease_id=lease_id)
        except Exception as release_exc:  # noqa: BLE001
            logger.error(
                "Failed to compensate cancelled subagent permit acquisition",
                extra={
                    "root_execution_id": root_id,
                    "permit_id": permit_id,
                    "lease_id": lease_id,
                    "error": str(release_exc),
                },
            )
        raise


@activity.defn(name="agent.release_subagent_permit")
async def release_subagent_permit(payload: Dict[str, Any]) -> Dict[str, Any]:
    """Idempotently release a durable root-wide concurrency permit."""
    from services.agent_team import get_agent_team_service

    root_id = str(payload.get("root_execution_id") or "")
    permit_id = str(payload.get("permit_id") or "")
    lease_id = str(payload.get("lease_id") or permit_id)
    lease_version = int(payload.get("lease_version") or (2 if payload.get("lease_id") else 1))
    if not root_id or not permit_id or not lease_id:
        raise ValueError("root_execution_id and permit_id are required")
    released = await get_agent_team_service().release_subagent_permit(
        root_id,
        lease_id,
    )
    if not released:
        raise RuntimeError("Failed to release subagent permit")
    if payload.get("agent_instance_id") and payload.get("agent_run_id"):
        from services.agent_instances.service import AgentInstanceService
        await AgentInstanceService(get_agent_team_service().database).release_run_permit(
            payload["agent_instance_id"], payload["agent_run_id"], lease_id=lease_id)
    result = {
        "root_execution_id": root_id,
        "permit_id": permit_id,
        "released": True,
    }
    if lease_version == 2:
        result.update({"lease_version": 2, "lease_id": lease_id})
    return result


@activity.defn(name="agent.finish_delegation")
async def finish_agent_delegation(payload: Dict[str, Any]) -> Dict[str, Any]:
    """Idempotently persist a delegated child's terminal result."""
    from services.agent_team import get_agent_team_service

    team_id = str(payload.get("team_id") or "")
    task_id = str(payload.get("team_task_id") or "")
    child_id = str(payload.get("child_agent_node_id") or "")
    parent_id = str(payload.get("parent_agent_node_id") or "")
    if not all((team_id, task_id, child_id, parent_id)):
        raise ValueError("Incomplete delegation completion payload")
    service = get_agent_team_service()
    task = await service.database.get_durable_team_task(team_id, task_id)
    if task is None:
        raise RuntimeError("Delegated team task does not exist")
    attempt = _delegation_attempt(task, payload)
    if attempt is None or attempt != int(task.get("current_attempt", 0)):
        return {"team_id": team_id, "team_task_id": task_id, "status": "superseded"}

    succeeded = bool(payload.get("success"))
    target_status = "submitted" if succeeded else "failed"
    if task.get("status") not in {"submitted", "accepted", "failed", "cancelled", "skipped"}:
        if succeeded:
            ok = await service.complete_task(team_id, task_id, payload.get("result") or {}, expected_attempt=attempt)
        else:
            # A stop only the owner can fix (no credits, no key) would meet
            # the next attempt too: the task fails and the lead is told now.
            ok = await service.fail_task(
                team_id, task_id, str(payload.get("error") or "Delegated agent failed"), expected_attempt=attempt,
                retryable=not payload.get("requires_user_action"),
            )
        if not ok:
            raise RuntimeError(f"Failed to mark delegated task {target_status}")

    # Re-read the authoritative state. ``fail_task`` may queue another
    # attempt, so the requested failure is not necessarily terminal.
    tasks = await service.database.get_team_tasks(team_id)
    task = next((item for item in tasks if item.get("id") == task_id), task)
    if attempt != int(task.get("current_attempt", 0)):
        return {"team_id": team_id, "team_task_id": task_id, "status": "superseded"}
    persisted_status = str(task.get("status") or target_status)
    is_requeued = (not succeeded) and persisted_status in {"pending", "queued", "blocked"}
    target_status = "requeued" if is_requeued else persisted_status

    error = str(payload.get("error") or "Delegated agent failed")
    if not succeeded:
        # One line for what became of a teammate's failure. A stop only the
        # owner can fix is BENIGN, so the SDK logs it at DEBUG only.
        logger.warning("Delegated task %s %s: %s", task_id, target_status, error)
    content = f"Task {task_id} completed" if succeeded else f"Task {task_id} failed: {error}"
    message = await service.send_message(
        team_id, child_id, content, to_agent=parent_id,
        message_type="result" if succeeded else "error",
        event_id=_delegation_event_id({"terminal_event_id": payload.get("terminal_event_id") or f"{task_id}:{target_status}"}, task_id, "terminal", attempt),
        extra_data={
            "status": target_status, "task_id": task_id,
            "attempt_number": attempt,
            "root_execution_id": payload.get("root_execution_id"),
            "trace_id": payload.get("trace_id"),
        },
    )
    if not message:
        raise RuntimeError("Failed to persist delegation terminal event")

    # taskTrigger is an external automation consumer. Publish only after the
    # durable transition/message succeed, and never publish a terminal failure
    # for an attempt that the database actually requeued.
    if succeeded or not is_requeued:
        from nodes.agent._events import (
            broadcast_agent_task_completed,
            broadcast_agent_task_failed,
        )

        lifecycle_data = {
            "team_id": team_id,
            "attempt_number": attempt,
            "execution_id": task.get("execution_id"),
            "root_execution_id": payload.get("root_execution_id"),
            "trace_id": payload.get("trace_id"),
            "parent_agent_workflow_id": payload.get("parent_agent_workflow_id"),
        }
        event_id = _delegation_event_id({"terminal_event_id": payload.get("terminal_event_id") or f"{task_id}:{target_status}"}, task_id, "terminal", attempt)
        if succeeded:
            result = payload.get("result") or {}
            if isinstance(result, dict):
                result_value = result.get("response", result.get("result", result))
            else:
                result_value = result
            result_text = str(result_value)
            await broadcast_agent_task_completed(
                task_id=task_id,
                agent_name=str(payload.get("child_agent_name") or child_id),
                agent_node_id=child_id,
                parent_node_id=parent_id,
                workflow_id=payload.get("workflow_id"),
                result=result_text,
                event_id=event_id,
                lifecycle_data=lifecycle_data,
            )
        else:
            await broadcast_agent_task_failed(
                task_id=task_id,
                agent_name=str(payload.get("child_agent_name") or child_id),
                agent_node_id=child_id,
                parent_node_id=parent_id,
                workflow_id=payload.get("workflow_id"),
                error=error,
                event_id=event_id,
                lifecycle_data=lifecycle_data,
            )
    return {"team_id": team_id, "team_task_id": task_id, "status": target_status}


@activity.defn(name="agent.register_task_execution")
async def register_task_execution(payload: Dict[str, Any]) -> Dict[str, Any]:
    """Persist actual runner/child Temporal identities for trace inspection."""
    from services.agent_team import get_agent_team_service

    team_id = str(payload.get("team_id") or "")
    task_id = str(payload.get("team_task_id") or "")
    if not team_id or not task_id:
        raise ValueError("team_id and team_task_id are required")
    task = await get_agent_team_service().database.get_durable_team_task(team_id, task_id)
    if not task:
        raise ValueError("Delegated team task does not exist")
    attempt = _require_current_delegation_attempt(task, payload, registering=True)
    registered = await get_agent_team_service().database.register_team_task_execution(
        team_id=team_id, task_id=task_id,
        attempt_number=attempt,
        runner_workflow_id=payload.get("runner_workflow_id"),
        runner_run_id=payload.get("runner_run_id"),
        child_workflow_id=payload.get("child_workflow_id"),
        child_run_id=payload.get("child_run_id"),
        parent_workflow_id=payload.get("parent_workflow_id"),
        parent_run_id=payload.get("parent_run_id"),
    )
    if not registered:
        raise ApplicationError("Delegated task attempt is no longer owned by this runner",
                               type="DelegationAttemptSuperseded", non_retryable=True)
    return {"team_id": team_id, "team_task_id": task_id, "registered": True}


@activity.defn(name="agent.finalize_team")
async def finalize_agent_team(payload: Dict[str, Any]) -> Dict[str, Any]:
    """Finalize a lead's team after all delegated tasks become terminal."""
    from services.agent_team import get_agent_team_service

    team_id = str(payload.get("team_id") or "")
    if not team_id:
        raise ValueError("team_id is required")
    service = get_agent_team_service()
    from services.employees.jobs import check_lead_assignments
    guard = await check_lead_assignments(service.database, payload)
    if guard.get("requires_delegation") or guard.get("protected"):
        return guard
    # Read directly: a database outage cannot masquerade as an empty team.
    from models.database import TeamTask
    from sqlmodel import select
    async with service.database.get_session() as session:
        tasks = [{"status": task.status} for task in (await session.execute(select(TeamTask).where(TeamTask.team_id == team_id))).scalars()]
    # Child completion is only a submission.  The lead (or a human operator)
    # must explicitly accept every required task before the execution team can
    # be finalized.
    if any(task.get("status") not in {"accepted", "failed", "cancelled", "skipped"} for task in tasks):
        return {"team_id": team_id, "status": "active"}
    status = "failed" if any(task.get("status") == "failed" for task in tasks) else "completed"
    if not await service.database.update_team_status(team_id, status):
        raise RuntimeError(f"Failed to finalize team as {status}")
    if service.broadcaster:
        await service.broadcaster.broadcast_team_event(
            team_id, f"team_{status}", {"team_id": team_id, "status": status}
        )
    return {"team_id": team_id, "status": status}


def collect_agent_activities() -> List[Any]:
    """Return the F4.B agent activities for worker registration.

    Mirrors :func:`services.temporal.plugin_activities.collect_plugin_activities`
    for the workflow-orchestrated agent loop. Workers register these so
    ``AgentWorkflow`` can schedule them; ``MachinaWorkflow`` doesn't
    invoke any of them directly — AgentWorkflow.run() owns the entire
    setup + execution + observation pipeline.
    """
    from services.temporal.employee_job_workflow import deliver_employee_job, fail_employee_job, resolve_employee_job_delivery
    from services.temporal.controller_queue import spill_controller_events, read_controller_events

    return [
        deliver_employee_job,
        resolve_employee_job_delivery,
        fail_employee_job,
        spill_controller_events,
        read_controller_events,
        execute_llm_step,
        persist_agent_turn,
        prepare_agent_payload,
        coding_workspace_tool,
        broadcast_agent_progress,
        forward_employee_progress_stream,
        store_agent_output,
        refresh_agent_tools,
        invoke_agent_skill,
        clear_agent_skills,
        begin_agent_delegation,
        queue_agent_delegation,
        # Scheduled unconditionally by the cancellation-unwind paths in
        # AgentWorkflow/DelegatedTaskWorkflow. Its absence here left
        # agent.cancel_delegation.v1 unregistered, so every cancelled
        # delegation retried against an unknown activity type, leaving team
        # task rows non-terminal; DELEGATION_CLEANUP_RETRY now retries without
        # limit, so a missing registration would hang the unwind.
        cancel_agent_delegation,
        acquire_subagent_permit,
        release_subagent_permit,
        register_task_execution,
        finish_agent_delegation,
        finalize_agent_team,
        # Conversation persistence is inside execute_llm_step (save) and
        # prepare_agent_payload (load); the summarizer is the one extra
        # activity this surface needs.
        compact_context,
    ]


# ---------------------------------------------------------------------------
# Conversation persistence surface.
#
# Persistence observes the agent; it never feeds the request directly.
# ``prepare_agent_payload`` loads the stored conversation as a fresh-run
# seed, ``_save_conversation`` (inside the LLM step) persists each turn,
# and ``compact_context`` summarizes the live conversation.
# ---------------------------------------------------------------------------

_SENSITIVE_GRAPH_KEYS = frozenset(
    {
        "apikey",
        "accesstoken",
        "refreshtoken",
        "password",
        "secret",
        "clientsecret",
        "authorization",
    }
)
def _normalise_key(value: Any) -> str:
    return re.sub(r"[^a-z0-9]", "", str(value).lower())
def _strip_credentials(value: Any) -> Any:
    """Copy graph/runtime metadata without credential-shaped fields."""

    if isinstance(value, Mapping):
        return {
            str(key): _strip_credentials(item)
            for key, item in value.items()
            if _normalise_key(key) not in _SENSITIVE_GRAPH_KEYS
        }
    if isinstance(value, list):
        return [_strip_credentials(item) for item in value]
    if isinstance(value, tuple):
        return [_strip_credentials(item) for item in value]
    return value


def _strip_pi_credentials(payload: Mapping[str, Any]) -> Dict[str, Any]:
    """Redact runtime configuration without rewriting admitted model data.

    Credential-shaped names in tool arguments, provider continuation state,
    media metadata, and tool schemas are part of their canonical contracts.
    Preserve only those explicit payload paths. Everything else, including
    parameter snapshots, tool execution configuration, and runtime graphs,
    keeps the recursive configuration redaction; an arbitrary configuration
    dictionary named ``provider_state`` or ``properties`` grants no exemption.
    """

    canonical_fields = {"conversation", "user_images", "tools"}
    result = _strip_credentials({
        key: value for key, value in payload.items() if key not in canonical_fields
    })
    for key in ("conversation", "user_images"):
        if key in payload:
            result[key] = payload[key]
    if "tools" in payload:
        result["tools"] = []
        for tool in payload["tools"]:
            redacted = _strip_credentials({
                key: value for key, value in tool.items() if key != "definition"
            })
            if "definition" in tool:
                redacted["definition"] = tool["definition"]
            result["tools"].append(redacted)
    return result

def _non_retryable(message: str, error_type: str) -> ApplicationError:
    return ApplicationError(
        message,
        type=error_type,
        non_retryable=True,
    )
def _tool_identity(tool: Mapping[str, Any]) -> Dict[str, Any]:
    return {
        "name": str(tool.get("name") or ""),
        "node_id": str(tool.get("tool_node_id") or ""),
        "node_type": str(tool.get("node_type") or ""),
        "version": int(tool.get("version") or 1),
        "task_queue": str(tool.get("dispatch_task_queue") or ""),
    }
@activity.defn(name="agent.compact_context")
async def compact_context(payload: Dict[str, Any]) -> Dict[str, Any]:
    """Summarize the live conversation into a compact replacement.

    Simple by design: render the wire messages to text, ask
    ``CompactionService`` for its five-section summary, return it. The
    workflow swaps its ``messages`` for the summary. No journal side
    effects and no checkpoints — the next LLM turn journals a fresh
    ``request.snapshot`` containing the compacted messages, so the
    Context panel and any later rollover see the compacted state
    naturally.

    ``payload``::

        {
            "session_id": str,
            "node_id": str,
            "messages": [<message wire>],   # the live transcript
            "provider": str,
            "model": str,
        }

    Returns ``{"success": bool, "summary": str, "usage": dict}``. The
    summarizer runs like an LLM step: it heartbeats while it waits, and the
    workflow gives it the step's retry policy and attempt timeout.
    """

    from services.compaction import get_compaction_service
    from services.llm.protocol import message_from_wire

    activity.heartbeat("Compacting agent context")
    svc = get_compaction_service()
    if svc is None:
        # Singleton wired by the FastAPI lifespan (main.py). Retryable:
        # a worker bootstrap race resolves itself within the retry
        # policy's backoff window.
        raise ApplicationError(
            "CompactionService not initialized (worker bootstrap race)",
            type="CompactionFailed",
            non_retryable=False,
        )

    lines: List[str] = []
    for wire in payload.get("messages") or []:
        if not isinstance(wire, dict):
            continue
        try:
            message = message_from_wire(wire)
        except Exception:
            continue
        line = f"{message.role.upper()}: {message.content}"
        if message.tool_calls:
            line += "\nTOOL_CALLS: " + json.dumps(
                [
                    {"name": call.name, "args": call.args}
                    for call in message.tool_calls
                ],
                ensure_ascii=False,
                default=str,
            )
        if message.tool_call_id:
            line += (
                f"\nTOOL_RESULT_FOR: {message.name or message.tool_call_id}"
            )
        lines.append(line)

    rendered = "\n\n".join(lines)
    activity.logger.info(
        f"Compacting agent context: {len(lines)} messages "
        f"({len(rendered)} rendered chars) via "
        f"{payload['provider']}/{payload['model']}"
    )
    from core.logging import log_context
    from services.llm.protocol import LLMError

    attribution = payload.get("attribution") or {}
    try:
        async with log_context(**attribution):
            result = await _await_with_llm_heartbeats(
                svc.compact_context(
                    session_id=str(payload.get("session_id") or "default"),
                    node_id=payload["node_id"],
                    memory_content=rendered,
                    provider=payload["provider"],
                    api_key=await _resolve_activity_api_key(payload),
                    model=payload["model"],
                    # The summarizer's usage row counts for this employee
                    # and this chat run.
                    workflow_id=attribution.get("workflow_id"),
                    chat_run_id=attribution.get("chat_run_id"),
                    # Temporal owns activity retries; never repeat an ambiguous provider
                    # request inside the activity or SDK.
                    explicit_max_retries=0,
                    # Every LLM error comes back here, as for an LLM step: a
                    # retryable one waits out the outage, and one only the owner
                    # can fix stops the run with its reason.
                    raise_llm_errors=True,
                ),
                detail="Compacting agent context",
            )
    except LLMError as error:
        raise _as_temporal_llm_error(error, attempt=_llm_activity_attempt()) from None
    if result.get("success") and result.get("summary"):
        usage = result.get("usage") or {}
        activity.logger.info(
            f"Agent context compacted: summary {len(result['summary'])} "
            f"chars (summarizer usage: "
            f"in={usage.get('input_tokens', 0)} "
            f"out={usage.get('output_tokens', 0)})"
        )
    if not result.get("success") or not result.get("summary"):
        # Compaction is the run's pressure-relief valve. A failure that is no
        # LLM error (an empty summary, a summarizer bug) gets two more tries
        # under the step's unlimited policy, then the workflow fails the run
        # loudly rather than letting the transcript grow unbounded. One the
        # summarizer marks as not worth repeating (a summary cut at the
        # model's output limit) stops at once: each try is a paid call.
        raise ApplicationError(
            f"Compaction failed: {result.get('error') or 'empty summary'}",
            type="CompactionFailed",
            non_retryable=_llm_activity_attempt() >= 3 or result.get("retryable") is False,
        )
    return result


