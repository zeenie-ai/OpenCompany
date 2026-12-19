"""Serialized, durable execution for a reusable agent conversation.

An owner drains a busy period and exits when idle. The instance and inbox
remain durable, and signal-with-start reopens the same owner identity. A
database run fence also protects against late executors after cancellation.
"""
from __future__ import annotations

import asyncio
from datetime import timedelta
from typing import Any

from temporalio import activity, workflow
from temporalio.common import RetryPolicy
from temporalio.exceptions import ApplicationError
from temporalio.workflow import ActivityCancellationType, ChildWorkflowCancellationType

from services.temporal.execution_control import ExecutionControl
from services.temporal._exits import is_workflow_bug

BOOKKEEPING = RetryPolicy(initial_interval=timedelta(seconds=1), maximum_interval=timedelta(seconds=30))
#: How often dispatch_wait looks for its own turn's answer while the session runs on.
FIRING_POLL_SECONDS = 2


def _store():
    from core.container import container
    from services.agent_instances.service import AgentInstanceService
    return AgentInstanceService(container.database())


async def _notify_instance(instance_id: str) -> None:
    """Wake UI readers after commit; transport failures cannot roll back work."""
    try:
        from services.status_broadcaster import get_status_broadcaster
        from services.employees.events import employee_changed_now
        instance = await _store().get_instance(instance_id)
        broadcaster = get_status_broadcaster()
        if broadcaster:
            await broadcaster.broadcast_team_event(instance["team_id"], "agent.instance.updated", {
                "workflow_id": instance["workflow_id"], "team_id": instance["team_id"],
                "agent_instance_id": instance_id, "state": instance["state"],
            })
        employee_changed_now(instance["workflow_id"])
    except Exception:
        import logging
        logging.getLogger(__name__).warning("Agent state notification deferred", exc_info=True)


def turn_context(claim: dict[str, Any]) -> dict[str, Any]:
    """Project admitted configuration; peer text never supplies runtime scope."""
    instance = claim["instance"]
    config = instance.get("config") or {}
    template = config.get("template") or config
    scope = config.get("scope") or instance.get("scope") or {}
    original = config.get("runtime_context") or template.get("runtime_context") or scope.get("runtime_context") or {}
    context = {**original, **{key: value for key, value in scope.items() if key != "runtime_context"}}
    context.update({
        "node_id": instance.get("template_node_id") or template.get("node_id"),
        "node_type": template.get("node_type") or instance.get("node_type") or "aiAgent",
        "node_data": template.get("parameters") or {},
        "agent_lifecycle_version": 1, "agent_protocol_version": 1,
        "agent_instance_id": instance["id"], "agent_run_id": claim["run_id"],
        "session_id": f"agent-instance:{instance['id']}",
        "context_session_id": f"agent-instance:{instance['id']}",
        "agent_instance_role": instance.get("role"),
        "agent_instance_scope": {**scope, "template_node_id": instance.get("template_node_id")},
        "agent_delivery_ids": claim.get("deliveries") or [],
        "agent_transcript_revision": claim.get("transcript_revision", 0),
        "agent_input_messages": claim.get("messages") or [],
        "agent_initial_transcript": claim.get("transcript") or [],
        "managed_waiting_task_ids": claim.get("managed_waiting_task_ids") or [],
        "managed_pending_decision_ids": claim.get("managed_pending_decision_ids") or [],
        "team_id": instance.get("team_id") or scope.get("team_id"),
        "employee_job_id": original.get("employee_job_id"),
    })
    # Stored template configuration wins over mutable graph defaults.
    context["parameter_snapshot"] = {**(context.get("parameter_snapshot") or {}),
                                     context["node_id"]: template.get("parameters") or {}}
    task = claim.get("task") or {}
    if instance.get("role") == "lead" and not claim.get("transcript") and "review_history" in template:
        original_request = template["review_history"] or [
            {"role": "user", "content": f"Original assignment for review:\n{template['initial_instructions']}"}
        ]
        context["agent_input_messages"] = [*original_request, *context["agent_input_messages"]]
    if task:
        context.update(team_task_id=task["id"], parent_task_id=task["id"],
                       task_attempt=task.get("current_attempt", 0),
                       parent_node_id=task.get("parent_agent_id") or scope.get("lead_node_id"))
    context.pop("invocation", None)
    # The saved configuration is the latest firing's, so its chat run may be
    # another turn's. A turn answers only the chat run of the firing whose
    # input it read (claim_run); chat_stream_for derives identity from it.
    context.pop("chat_run_id", None)
    context.pop("run_scope", None)
    if claim.get("run_scope"):
        context["run_scope"] = dict(claim["run_scope"])
    # A lead that answers first does so in the turn that reads a Talk message,
    # and in a turn woken by work that came back (it read no firing's input).
    # A turn that reads a schedule's or an app's firing waits for its team, as
    # that run's own answer is the one its gate or report sends. A teammate
    # carries its lead's context, so the answer is set for every turn.
    from services.agent_instances.protocol import replies_first
    context["agent_reply_first"] = bool(
        replies_first(instance.get("role"), context["node_type"], original)
        and (claim.get("run_scope") or not claim.get("handoff")))
    context.pop("_agent_resume", None)
    context.pop("execution_control_root_run_id", None)
    context.pop("execution_control_released_revision", None)
    return context


@activity.defn(name="agent.instance.bootstrap")
async def bootstrap_instance(context: dict) -> dict:
    from services.agent_instances.protocol import capture_runtime_context, is_chat_intake
    from services.workflow_sanitizer import sanitize_runtime_payload
    from services.temporal.agent_activities import prepare_agent_payload
    review = await route_instance_task_event(context)
    if review is not None:
        if review.get("review_delivery_id"):
            # dispatch_wait follows the review notice to the turn that reads
            # it, as it follows a firing's own input, and answers with that
            # turn's result. AgentWorkflow already runs it for an applicable
            # admission, so this ending needs no patch.
            return {"applicable": True, "instance_id": review["agent_instance_id"],
                    "delivery_id": review["review_delivery_id"]}
        return {"applicable": False, "review_event": True, "result": review}
    node = next((item for item in context.get("nodes") or [] if item.get("id") == context.get("node_id")), {})
    if is_chat_intake((node.get("data") or {}).get("employee_team_plan"), context):
        return {"applicable": False}
    prepared = await prepare_agent_payload({**context, "_agent_instance_bootstrap": True})
    dropped = prepared.get("employee_event_dropped")
    if dropped:
        # The wake rule judged the event not the employee's: no job, no
        # instance, no model run. The workflow already returns a review
        # event's result at once, so this ending needs no patch.
        return {"applicable": False, "review_event": True, "result": {
            "success": True, "status": "event_not_matched", "instance_managed": True,
            "probability": dropped["probability"]}}
    team_id = prepared.get("team_id")
    if not team_id:
        return {"applicable": False}
    scope = {key: context.get(key) for key in (
        "workflow_id", "generation", "execution_id", "root_execution_id", "user_id")}
    scope.update(team_id=team_id, job_id=prepared.get("employee_job_id") or prepared.get("team_execution_id") or context.get("execution_id"),
                 lead_node_id=context["node_id"])
    scope["execution_id"] = prepared.get("team_execution_id") or context.get("execution_id")
    captured = capture_runtime_context({**context, "parameter_snapshot": prepared.get("parameter_snapshot") or {},
                "employee_team_plan": prepared.get("employee_team_plan"),
                "employee_job_id": prepared.get("employee_job_id"),
                "max_concurrent_subagents": prepared.get("max_concurrent_subagents", 3),
                "max_delegation_depth": prepared.get("max_delegation_depth", 2),
                "lead_reply_first": await _answers_first(context, prepared)})
    template = {"node_id": context["node_id"], "node_type": context["node_type"],
                "parameters": sanitize_runtime_payload(prepared.get("instance_template_parameters") or
                    (prepared.get("parameter_snapshot") or {}).get(context["node_id"], context.get("node_data") or {})),
                "runtime_context": captured,
                "initial_instructions": prepared.get("user_prompt") or "Review the current job and coordinate its tasks."}
    if (prepared.get("employee_team_plan") or {}).get("version") == 3:
        template["review_history"] = context.get("employee_review_history") or []
    run_scope = context.get("run_scope") if isinstance(context.get("run_scope"), dict) else None
    instance = await _store().ensure_lead(scope=scope, template=template, request_id=_firing_key(context), run_scope=run_scope)
    admitted = {"applicable": True, "instance_id": instance["id"], "context": captured}
    if instance.get("input_delivery_id"):
        # dispatch_wait follows this firing's own input to its answer.
        admitted["delivery_id"] = instance["input_delivery_id"]
    return admitted


async def _answers_first(context: dict, prepared: dict) -> bool:
    """Whether this firing's lead answers its owner before its team has
    finished (``protocol.decide_reply_first``).

    Decided here for each firing, where the whole graph the generation
    admitted can be read, and kept on the lead with the rest of the firing's
    context. The store, the Task Completed run and the lead's own turns then
    read one answer, whatever part of the graph each of them runs in.
    """
    from services.agent_instances.protocol import decide_reply_first
    if (context.get("node_type") != "ai_employee" or context.get("lead_reply_version") != 1
            or prepared.get("employee_job_id") or prepared.get("employee_team_plan")):
        return False
    from services.employees.team_runtime import admitted_graph
    return decide_reply_first(context.get("node_id"), context.get("node_type"), context,
                              await admitted_graph(_store().database, context))


def _firing_key(context: dict) -> str:
    """Name the run that asks for its lead.

    A lead with no employee job serves every firing of its generation and
    queues one input for each (``AgentInstanceService.ensure_lead``). The
    workflow that schedules this activity is one firing's run of the lead
    node, so its id is the same on a retried attempt and new for each firing.
    It keys a row in the instance store, not a Temporal command.
    """
    if activity.in_activity():
        return activity.info().workflow_id
    return str(context.get("context_execution_id") or context.get("execution_id") or "")


async def route_instance_task_event(context: dict) -> dict | None:
    """Treat taskTrigger as a hint for its exact existing instance owner.

    Submission already committed the canonical review delivery. External
    events neither create a second delivery nor bootstrap a replacement job.
    For a lead that answers its owner before its team has finished, the result
    names that delivery (``review_delivery_id``), and the bootstrap hands it to
    dispatch_wait, which returns the answer of the turn that reads it.
    """
    from sqlmodel import select
    from models.database import TeamTask
    from models.agent_instances import AgentInstance, AgentRun
    from services.plugin.edge_walker import extract_task_event_payload
    from services.agent_instances.runtime import wake_instances
    nodes = {node.get("id"): node for node in context.get("nodes") or []}
    outputs = context.get("outputs") or context.get("inputs") or {}
    event = None
    for edge in context.get("edges") or []:
        if edge.get("target") != context.get("node_id") or (nodes.get(edge.get("source")) or {}).get("type") != "taskTrigger":
            continue
        if edge.get("targetHandle") not in {None, "", "input-main", "input-task"}:
            continue
        event = extract_task_event_payload(outputs.get(edge.get("source")))
        if event:
            break
    if event is None:
        return None
    ignored = {"success": True, "status": "ignored_task_event", "instance_managed": True}
    database = _store().database
    async with database.get_session() as session:
        task = await session.get(TeamTask, str(event["task_id"]))
        if (task is None or task.protocol_version != 1 or not task.assigned_instance_id
                or task.workflow_id != context.get("workflow_id")
                or task.parent_agent_id != context.get("node_id")):
            return ignored
        owner = await session.get(AgentInstance, task.assigned_instance_id)
        if (owner is None or owner.generation != int(context.get("generation") or 0)
                or owner.workflow_id != context.get("workflow_id")
                or owner.team_id != task.team_id):
            return ignored
        notice = await _review_notice(session, context, task, owner, event)
        if notice is not None:
            return {"success": True, "status": "review_queued", "agent_instance_id": notice.recipient_id,
                    "instance_managed": True, "review_delivery_id": notice.id}
        if task.status not in {"submitted", "failed"}:
            return ignored
        for key, expected in (("team_id", task.team_id), ("workflow_id", task.workflow_id),
                              ("attempt", task.current_attempt), ("task_attempt", task.current_attempt),
                              ("revision", task.revision), ("generation", owner.generation)):
            if key in event and str(event[key]) != str(expected):
                return ignored
        if task.assigning_run_id:
            issuer = await session.get(AgentRun, task.assigning_run_id)
            reviewer = await session.get(AgentInstance, issuer.instance_id) if issuer else None
            if (reviewer is None or reviewer.state == "closed" or reviewer.workflow_id != task.workflow_id
                    or reviewer.team_id != task.team_id or reviewer.job_id != owner.job_id
                    or reviewer.generation != owner.generation or reviewer.template_node_id != task.parent_agent_id):
                return ignored
            lead_id = reviewer.id
        else:
            leads = (await session.execute(select(AgentInstance).where(
                AgentInstance.team_id == task.team_id, AgentInstance.job_id == owner.job_id,
                AgentInstance.generation == owner.generation, AgentInstance.role == "lead",
                AgentInstance.template_node_id == context["node_id"], AgentInstance.state != "closed"))).scalars().all()
            if len(leads) != 1:
                return ignored
            lead_id = leads[0].id
    await wake_instances({"instance_wake": [lead_id]})
    return {"success": True, "status": "review_queued", "agent_instance_id": lead_id, "instance_managed": True}


async def _review_notice(session, context: dict, task, owner, event: dict):
    """The review notice this task event reports for, when the lead answers
    its owner before its team has finished (``protocol.replies_first``).

    The event names one submission of the task (attempt, revision, status), and
    that submission's notice has the same identity whatever the task has become
    since, so an event that arrives after the lead reviewed the work still
    finds the turn that read it. None for any other lead or event: the caller
    then treats the event as the hint it has always been.
    """
    from models.agent_instances import AgentDelivery, AgentInstance
    from models.employees import EmployeeJob
    from services.agent_instances.service import AgentInstanceService
    if task.assigning_run_id or context.get("node_type") != "ai_employee" or context.get("lead_reply_version") != 1:
        return None
    if await session.get(EmployeeJob, owner.job_id) is not None:
        return None
    status = {"completed": "submitted", "error": "failed"}.get(str(event.get("status")))
    try:
        attempt, revision = int(event.get("attempt", event.get("task_attempt"))), int(event["revision"])
    except (KeyError, TypeError, ValueError):
        return None
    if status is None:
        return None
    for key, expected in (("team_id", task.team_id), ("workflow_id", task.workflow_id), ("generation", owner.generation)):
        if key in event and str(event[key]) != str(expected):
            return None
    notice = await session.get(AgentDelivery, AgentInstanceService.review_delivery_id(task.id, attempt, revision, status))
    if notice is None or notice.kind != "task_review":
        return None
    lead = await session.get(AgentInstance, notice.recipient_id)
    if (lead is None or not AgentInstanceService.answers_first(lead) or lead.template_node_id != context.get("node_id")
            or lead.workflow_id != task.workflow_id or lead.team_id != task.team_id
            or lead.job_id != owner.job_id or lead.generation != owner.generation):
        return None
    return notice


@activity.defn(name="agent.instance.dispatch_wait")
async def dispatch_wait(payload: dict) -> dict:
    """Wake the lead and wait for the turn that answers this firing.

    A lead with no employee job reads each firing's input in a turn of its own
    (``AgentInstanceService._admit_deliveries``), and its session runs every
    turn it can before it ends, so the answer comes from the run that read
    this firing's input, never from the session's last turn, which may be a
    later firing's. It answers as soon as that run has ended, while the session
    goes on to its later turns. An attempt that runs again, because the worker
    died while it waited, finds that run the same way. A run started by the
    lead's Task Completed trigger follows its review notice in the same way.
    """
    from services.agent_instances.runtime import wake_instance
    answered = await _firing_outcome(payload)
    if answered is not None:
        return answered
    # A session that ends before this firing's turn (it had read the others
    # first, then stopped) is woken again: the next one reads this input or,
    # finding nothing it may read, answers idle.
    for _wake in range(3):
        handle = await wake_instance(payload["instance_id"], context=payload.get("context"))
        if handle is None:
            # The lead may have answered and been retired since the look above.
            answered = await _firing_outcome(payload)
            if answered is not None:
                return answered
            # Say why: a halted lead and one closed by a Reset need different fixes.
            instance = await _store().get_instance(payload["instance_id"])
            reason = instance.get("halt_reason") or instance.get("state")
            return {"success": False, "error_type": "agent_turn_halted",
                    "error": f"Agent execution is halted ({reason}).", "instance_managed": True}
        waiter = asyncio.create_task(handle.result())
        try:
            while not waiter.done():
                await asyncio.wait({waiter}, timeout=FIRING_POLL_SECONDS)
                activity.heartbeat("Waiting for serialized agent instance")
                if not waiter.done():
                    # The session runs every turn it can before it ends, and
                    # this firing's turn may be an early one: answer when that
                    # turn has ended, not when the last one has.
                    answered = await _firing_outcome(payload)
                    if answered is not None:
                        return answered
            result = await waiter
        finally:
            if not waiter.done():
                waiter.cancel()
                await asyncio.gather(waiter, return_exceptions=True)
        answered = await _firing_outcome(payload)
        if answered is not None:
            return answered
        if not payload.get("delivery_id") or result.get("status") == "idle":
            # A lead with an employee job reads one input, so its session's
            # turn is this firing's; an idle session read nothing at all.
            return {**result, "instance_managed": True}
    return {"success": False, "error_type": "agent_turn_halted",
            "error": "The agent did not read this message.", "instance_managed": True}


async def _firing_outcome(payload: dict) -> dict | None:
    """The ended run that read this firing's input, as dispatch_wait answers.

    A review notice whose turn answered another request gives the owner
    nothing more to read: the run ends with NO_REPLY, which Reply in Chat and
    an approval gate drop.
    """
    if not payload.get("delivery_id"):
        return None
    outcome = await _store().input_outcome(payload["delivery_id"])
    if not outcome:
        return None
    if outcome.get("silent"):
        from services.approvals.contract import NO_REPLY
        return {"success": True, "result": {"response": NO_REPLY}, "status": "review_not_reported",
                "reason": outcome["silent"], "instance_managed": True}
    return {**outcome, "instance_managed": True}


@activity.defn(name="agent.instance.claim")
async def claim_instance(payload: dict) -> dict | None:
    store = _store()
    claim = await store.claim_run(payload["instance_id"], request_id=payload["request_id"],
        workflow_id=payload.get("workflow_id"), workflow_run_id=payload.get("workflow_run_id"))
    if claim:
        if claim.get("instance_wake"):
            from services.agent_instances.runtime import wake_instances
            await wake_instances(claim)
        if "instance" in claim:
            claim["context"] = turn_context(claim)
            claim = await _auto_review(store, claim)
        await _notify_instance(payload["instance_id"])
    return claim


async def _auto_review(store, claim: dict) -> dict:
    """Settle a review the owner lets a calibrated judgment make
    (services/agent_instances/auto_review.py). A settled claim comes back
    completed, which the session loop already skips, so no model turn runs
    and no patch is needed; any other claim comes back as it was."""
    from services.agent_instances.auto_review import settle
    try:
        settled = await settle(store, claim)
    except Exception:
        from core.logging import get_logger
        get_logger(__name__).warning("Review auto-accept failed; the reviewer takes its turn",
                                     run_id=claim.get("run_id"), exc_info=True)
        return claim
    if settled is None:
        return claim
    from services.agent_instances.runtime import publish_task_event, wake_instances
    await wake_instances(settled)
    await publish_task_event(store, settled)
    return {"run_id": claim["run_id"], "instance": claim["instance"], "status": settled.get("status", "completed"),
            "result": settled.get("result")}


@activity.defn(name="agent.instance.checkpoint")
async def checkpoint_instance(payload: dict) -> dict:
    from services.agent_instances.service import InstanceError
    try:
        result = await _store().checkpoint(payload["instance_id"], payload["run_id"],
            messages=payload["messages"], expected_revision=payload["expected_revision"],
            delivery_ids=payload.get("delivery_ids") or [], request_id=payload["request_id"])
        await _notify_instance(payload["instance_id"])
        return result
    except InstanceError as exc:
        raise ApplicationError(str(exc), type=exc.code, non_retryable=True) from exc


@activity.defn(name="agent.instance.drain")
async def drain_instance(payload: dict) -> dict:
    state = await _store().admission_state(payload["instance_id"], payload["run_id"])
    if state.get("reason"):
        return {"messages": [], "deliveries": [], "halted": True}
    return await _store().drain_messages(payload["instance_id"], payload["run_id"], request_id=payload["request_id"])


@activity.defn(name="agent.instance.admit")
async def admit_instance_operation(payload: dict) -> dict:
    state = await _store().admission_state(payload["instance_id"], payload["run_id"])
    return {"allowed": not state.get("reason"), "admission_state": state}


@activity.defn(name="agent.instance.halt")
async def halt_instance(payload: dict) -> dict:
    result = await _store().halt_instance(payload["instance_id"], reason=payload["reason"], request_id=payload["request_id"])
    await _notify_instance(payload["instance_id"])
    return result


@activity.defn(name="agent.instance.invalid")
async def record_invalid_instance_request(payload: dict) -> dict:
    return await _store().record_invalid_request(payload["instance_id"], payload["run_id"],
        request_id=payload["request_id"])


@activity.defn(name="agent.instance.complete")
async def complete_instance(payload: dict) -> dict:
    from services.agent_instances.runtime import publish_task_event, wake_instances
    store = _store()
    result = await store.complete_run(payload["instance_id"], payload["run_id"],
        result=payload.get("result"), error=payload.get("error"), request_id=payload["request_id"])
    await wake_instances(result)
    await publish_task_event(store, result)
    await _notify_instance(payload["instance_id"])
    return result


@activity.defn(name="agent.instance.park")
async def park_instance(payload: dict) -> dict:
    """Persist a checkpointed turn boundary without completing its task."""
    store = _store()
    result = await store.park_run(payload["instance_id"], payload["run_id"],
        reason=payload.get("reason") or "child_work",
        waiting_task_ids=payload.get("waiting_task_ids") or [],
        decision_ids=payload.get("decision_ids") or [], request_id=payload["request_id"])
    await _notify_instance(payload["instance_id"])
    return result


@activity.defn(name="agent.instance.reconcile")
async def reconcile_instances(payload: dict) -> dict:
    from services.agent_instances.runtime import reconcile_pending
    return {"woken": await reconcile_pending(limit=100)}


@activity.defn(name="agent.instance.tool")
async def execute_instance_tool(payload: dict) -> dict:
    from services.agent_instances.protocol import INSTANCE_TOOL_KEYS
    from services.handlers.tools import execute_tool
    config = {**(payload.get("agent_tool_config") or {}), **{
        key: payload[key] for key in INSTANCE_TOOL_KEYS if key in payload}}
    # Name and public arguments are preserved; only the execution projection
    # carries the trusted manifest binding and authenticated scope.
    config["node_id"] = config.get("tool_node_id") or payload.get("node_id")
    if config.get("agent_operation") in {"submit_job", "get_job_status"}:
        # Talk has its own conversation. The existing job admission validates
        # its authenticated graph role before creating an independent lead.
        return await execute_tool(config.get("name") or config["agent_operation"], payload.get("tool_args") or {}, config)
    runtime = config.get("agent_runtime") or config
    admitted = await admit_instance_operation({"instance_id": runtime["agent_instance_id"], "run_id": runtime["agent_run_id"]})
    if not admitted["allowed"]:
        return {"success": False, "error_type": "agent_turn_halted", "error": "Agent execution is halted."}
    return await execute_tool(config.get("name") or "", payload.get("tool_args") or {}, config)


@activity.defn(name="agent.instance.execute")
async def execute_instance_node(context: dict) -> dict:
    """Execute an opaque turn in the owning worker, preserving cancellation.

    The legacy websocket bridge omits instance identity and disconnecting it
    does not await the remote executor. Direct dispatch keeps provider session
    affinity, trusted context and the real coroutine in the activity lifetime.
    """
    from core.container import container
    admitted = await admit_instance_operation({"instance_id": context["agent_instance_id"],
        "run_id": context["agent_run_id"]})
    if not admitted["allowed"]:
        return {"success": False, "error_type": "agent_turn_halted", "error": "Agent execution is halted."}
    service = container.workflow_service()
    execution = asyncio.create_task(service.execute_node(
        node_id=context["node_id"], node_type=context["node_type"], parameters=context.get("node_data") or {},
        nodes=context.get("nodes") or [], edges=context.get("edges") or [],
        session_id=context.get("session_id") or "default", execution_id=context.get("execution_id"),
        workflow_id=context.get("workflow_id"), workflow_slug=context.get("workflow_slug"),
        outputs=context.get("outputs") or context.get("inputs") or {}, extras=context,
        user_id=str(context.get("user_id") or "owner")))
    try:
        while not execution.done():
            await asyncio.wait({execution}, timeout=10)
            activity.heartbeat("Executing isolated agent turn")
        return execution.result()
    except asyncio.CancelledError:
        execution.cancel()
        # RLM may still be draining an admitted Python completion. A second
        # cancellation must not falsely acknowledge that it has stopped.
        while not execution.done():
            try:
                # wait() does not propagate cancellation into its children.
                # Continue heartbeating so a long drain is not mistaken for a
                # dead worker and released while effects are still running.
                await asyncio.wait({execution}, timeout=10)
                activity.heartbeat("Draining interrupted agent execution")
            except asyncio.CancelledError:
                continue
        if not execution.cancelled():
            execution.exception()  # retrieve any failure from the drained call
        raise


@workflow.defn(name="AgentInstanceSessionWorkflow", sandboxed=False)
class AgentInstanceSessionWorkflow:
    @workflow.init
    def __init__(self, request: dict | None = None):
        self._wake_revision = 0
        self._opaque_handle = None
        self._current_handle = None
        self._current_run_id = None
        self._control = ExecutionControl()
        if request:
            self._control.bind(request)

    @workflow.signal
    def wake(self, payload: dict | None = None):
        self._wake_revision += 1

    @workflow.signal
    async def stop_current(self, payload: dict | None = None):
        captured_run, captured_handle = self._current_run_id, self._current_handle
        if captured_run is None or captured_handle is None:
            return
        state = await workflow.execute_activity("agent.instance.admit", {
            "instance_id": self._instance_id, "run_id": captured_run},
            start_to_close_timeout=timedelta(seconds=60), retry_policy=BOOKKEEPING)
        if not state["allowed"] and self._current_run_id == captured_run and self._current_handle is not None:
            self._current_handle.cancel()

    @workflow.update
    async def set_control_state(self, payload: dict) -> dict:
        return await self._control.set_control_state(payload)

    @set_control_state.validator
    def validate_control(self, payload: dict):
        self._control.validate_control(payload)

    @workflow.update
    async def wait_for_checkpoint(self, payload: dict | None = None) -> dict:
        return await self._control.wait_for_checkpoint(payload)

    @workflow.query
    def execution_control_status(self) -> dict:
        return self._control.status()

    @workflow.run
    async def run(self, request: dict | None = None) -> dict:
        from services.coding_agent_runtime import agent_workflow_name
        from services.temporal.agent_workflow import _normalise_delegated_result
        request = request or {}
        event_driven_parking = request.get("delegation_runtime_version") == 1
        self._instance_id = request["instance_id"]
        self._control.bind(request)
        await self._control.register_root()
        last = {"success": True, "status": "idle"}
        sequence = int(request.get("sequence") or 0)
        workflow_bug = False
        try:
            while True:
                await self._control.wait_until_running()
                wake_revision = self._wake_revision
                claim = await workflow.execute_activity("agent.instance.claim", {
                    "instance_id": request["instance_id"],
                    "request_id": f"{workflow.info().first_execution_run_id}:{sequence}",
                    "workflow_id": workflow.info().workflow_id,
                    "workflow_run_id": workflow.info().run_id},
                    start_to_close_timeout=timedelta(seconds=60), retry_policy=BOOKKEEPING)
                if not claim:
                    if wake_revision != self._wake_revision:
                        continue
                    return last
                sequence += 1
                if claim.get("status") in {"completed", "failed", "cancelled"}:
                    last = {"success": claim["status"] == "completed", "result": claim.get("result"), "error": claim.get("error")}
                    continue
                context = claim["context"]
                node_type = context.get("node_type")
                checkpoint_capable = node_type not in {"claude_code_agent", "codex_agent", "rlm_agent", "gemini_cli_agent"}
                context["managed_delegation_active"] = bool(event_driven_parking and checkpoint_capable)
                run_id = claim["run_id"]
                self._current_run_id = run_id
                permit_id = None
                error = None
                parked = False
                try:
                    if (claim.get("instance") or {}).get("role") != "lead":
                        permit_handle = workflow.start_activity("agent.acquire_subagent_permit", {
                            "agent_instance_id": request["instance_id"], "agent_run_id": run_id,
                            "root_execution_id": context.get("root_execution_id") or context.get("execution_id"),
                            "permit_id": run_id, "limit": max(1, int(context.get("max_concurrent_subagents") or 3)), "lease_version": 2},
                            start_to_close_timeout=timedelta(hours=1), heartbeat_timeout=timedelta(seconds=10), retry_policy=BOOKKEEPING,
                            cancellation_type=ActivityCancellationType.WAIT_CANCELLATION_COMPLETED)
                        self._current_handle = permit_handle
                        permit = await permit_handle
                        permit_id = permit.get("lease_id") or run_id
                        context["team_permit_id"] = permit_id
                    admission = await workflow.execute_activity("agent.instance.admit", {
                        "instance_id": request["instance_id"], "run_id": run_id},
                        start_to_close_timeout=timedelta(seconds=60), retry_policy=BOOKKEEPING)
                    if not admission.get("allowed"):
                        raise asyncio.CancelledError()
                    async def execute_turn():
                        async with self._control.child_start():
                            if context["node_type"] in {"claude_code_agent", "codex_agent", "rlm_agent", "gemini_cli_agent"}:
                                handle = workflow.start_activity("agent.instance.execute", context,
                                    start_to_close_timeout=timedelta(days=1), heartbeat_timeout=timedelta(minutes=2),
                                    retry_policy=RetryPolicy(maximum_attempts=1),
                                    cancellation_type=ActivityCancellationType.WAIT_CANCELLATION_COMPLETED)
                                self._opaque_handle = handle
                            else:
                                handle = await workflow.start_child_workflow(
                                    agent_workflow_name(context["node_type"], context), context,
                                    id=f"agent-instance-run:{run_id}",
                                    cancellation_type=ChildWorkflowCancellationType.WAIT_CANCELLATION_COMPLETED)
                        return await handle
                    # The cancellable turn includes the child-start control
                    # gate. stop_agent can drain a fenced queued turn even
                    # while the generation remains stopped.
                    self._current_handle = asyncio.create_task(execute_turn())
                    last = await self._current_handle
                    if not isinstance(last, dict):
                        last = {"success": True, "result": last}
                    transcript = last.pop("agent_transcript", None)
                    if transcript is None and isinstance(last.get("result"), dict):
                        transcript = last["result"].pop("agent_transcript", None)
                    if transcript:
                        await workflow.execute_activity("agent.instance.checkpoint", {
                            **transcript, "instance_id": request["instance_id"], "run_id": run_id},
                            start_to_close_timeout=timedelta(seconds=60), retry_policy=BOOKKEEPING)
                    parked = bool(context.get("managed_delegation_active") and last.get("success", True)
                                  and last.get("disposition") == "parked")
                    error = last.get("error") if not last.get("success", True) else None
                except Exception as exc:
                    if is_workflow_bug(exc):
                        workflow_bug = True
                        raise
                    if (claim.get("instance") or {}).get("role") == "lead" and context.get("employee_job_id") and workflow.patched("agent-instance-lead-failures-v1"):
                        from services.employees.failures import lead_failure
                        failure = lead_failure(exc)
                        error = failure["message"]
                        last = {"success": False, "error": error, "error_type": failure["code"]}
                    else:
                        error = str(exc)
                        last = {"success": False, "error": error}
                except asyncio.CancelledError:
                    error = "interrupted"
                    last = {"success": False, "error": error, "error_type": "agent_turn_halted"}
                finally:
                    self._opaque_handle = None
                    self._current_handle = None
                    self._current_run_id = None
                    if not workflow_bug:
                        if parked:
                            await workflow.execute_activity("agent.instance.park", {
                                "instance_id": request["instance_id"], "run_id": run_id,
                                "reason": last.get("reason") or "child_work",
                                "waiting_task_ids": last.get("waiting_task_ids") or [],
                                "decision_ids": last.get("decision_ids") or [],
                                "request_id": f"park:{run_id}"},
                                start_to_close_timeout=timedelta(seconds=60), retry_policy=BOOKKEEPING)
                        else:
                            _text, summary = _normalise_delegated_result(last)
                            await workflow.execute_activity("agent.instance.complete", {
                                "instance_id": request["instance_id"], "run_id": run_id,
                                "result": summary, "error": error, "request_id": f"complete:{run_id}"},
                                start_to_close_timeout=timedelta(seconds=60), retry_policy=BOOKKEEPING)
                        if permit_id:
                            await workflow.execute_activity("agent.release_subagent_permit", {
                                "agent_instance_id": request["instance_id"], "agent_run_id": run_id,
                                "root_execution_id": context.get("root_execution_id") or context.get("execution_id"), "permit_id": permit_id},
                                start_to_close_timeout=timedelta(seconds=60), retry_policy=BOOKKEEPING)
                if parked:
                    last = {"success": True, "status": "parked", "task_id": context.get("team_task_id"),
                            "reason": last.get("reason") or "child_work"}
                    if sequence % 100 == 0:
                        workflow.continue_as_new({**request, "sequence": sequence})
                    continue
                if error and (claim.get("instance") or {}).get("role") == "lead" and context.get("employee_job_id"):
                    # This transaction refuses to fail a job with any child
                    # tasks. Those jobs remain recoverable through review.
                    failure_payload = {"failure_code": "lead_no_assignments", "correction_count": 3}
                    if workflow.patched("agent-instance-lead-failures-v1"):
                        from services.employees.failures import lead_failure
                        failure_payload = {"failure_code": lead_failure(last)["code"]}
                    await workflow.execute_activity("employee.job.failed", {**context, **failure_payload},
                        start_to_close_timeout=timedelta(seconds=60), retry_policy=BOOKKEEPING)
                if last.get("success", True) and (claim.get("instance") or {}).get("role") == "lead" and context.get("employee_job_id"):
                    delivery = {**context, "outputs": {**(context.get("outputs") or {}), context["node_id"]: {
                        **summary, "team_id": context.get("team_id"), "execution_id": context.get("execution_id")}}}
                    await workflow.execute_activity("employee.job.deliver", delivery,
                        start_to_close_timeout=timedelta(days=31), heartbeat_timeout=timedelta(minutes=2), retry_policy=BOOKKEEPING)
                if sequence % 100 == 0:
                    workflow.continue_as_new({**request, "sequence": sequence})
        except BaseException as exc:
            workflow_bug = workflow_bug or is_workflow_bug(exc)
            raise
        finally:
            if not workflow_bug:
                await self._control.unregister_root()


@workflow.defn(name="AgentInstanceReconcilerWorkflow", sandboxed=False)
class AgentInstanceReconcilerWorkflow:
    @workflow.run
    async def run(self, request: dict) -> None:
        for _ in range(100):
            await workflow.execute_activity("agent.instance.reconcile", {},
                start_to_close_timeout=timedelta(minutes=2), retry_policy=BOOKKEEPING)
            await workflow.sleep(timedelta(seconds=30))
        workflow.continue_as_new({})


INSTANCE_ACTIVITIES = [bootstrap_instance, dispatch_wait, claim_instance, checkpoint_instance,
                       drain_instance, admit_instance_operation, halt_instance, record_invalid_instance_request,
                       complete_instance, park_instance, reconcile_instances, execute_instance_tool, execute_instance_node]
