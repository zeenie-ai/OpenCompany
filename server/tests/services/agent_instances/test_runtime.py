"""Exercise durable wake delivery with the real store and a fake Temporal client."""

from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import pytest
from temporalio.common import SearchAttributeKey, TypedSearchAttributes, WorkflowIDConflictPolicy, WorkflowIDReusePolicy
from temporalio.service import RPCError, RPCStatusCode
from temporalio.testing import ActivityEnvironment

from models.agent_instances import AgentDelivery, AgentInstance, AgentRun
from services.agent_instances import runtime
from services.temporal.agent_instance_workflow import dispatch_wait


@pytest.fixture
async def wake_setup(real_database, monkeypatch):
    control = {
        "workflow_id": "wf",
        "generation": 3,
        "execution_id": "execution",
        "root_execution_id": "root",
        "execution_control_version": 1,
        "controller_workflow_id": "workflow-control-wf-g3",
    }
    async with real_database.reserved_session() as session:
        session.add(AgentInstance(
            id="instance", workflow_id="wf", generation=3, team_id="team", job_id="job",
            template_node_id="lead", config={"runtime_context": {**control, "nodes": []}},
        ))
        session.add(AgentDelivery(
            id="delivery", recipient_id="instance", team_id="team", generation=3,
            sequence=1, content="Resume this job", fingerprint="delivery-fingerprint",
        ))
        await session.commit()
    handle = SimpleNamespace(result=AsyncMock(return_value={"success": True, "response": "done"}))
    client = SimpleNamespace(start_workflow=AsyncMock(return_value=handle))
    monkeypatch.setattr("core.config.Settings", lambda: SimpleNamespace(temporal_task_queue="test-tasks"))
    monkeypatch.setattr("core.container.container", SimpleNamespace(
        database=lambda: real_database,
        temporal_client=lambda: SimpleNamespace(client=client),
    ))
    return SimpleNamespace(database=real_database, control=control, handle=handle, client=client)


@pytest.mark.parametrize("workflow_id", ["wf", ""])
async def test_wake_starts_the_existing_instance_identity_with_typed_visibility(wake_setup, workflow_id):
    setup = wake_setup
    if not workflow_id:
        async with setup.database.reserved_session() as session:
            instance = await session.get(AgentInstance, "instance")
            instance.workflow_id = workflow_id
            await session.commit()

    handle = await runtime.wake_instance(
        "instance", client=setup.client, database=setup.database,
        context={"execution_id": "current-execution", "instance_id": "cannot-replace-owner"},
    )

    assert handle is setup.handle
    setup.client.start_workflow.assert_awaited_once()
    args, options = setup.client.start_workflow.await_args
    assert args == ("AgentInstanceSessionWorkflow", {
        **setup.control, "execution_id": "current-execution", "instance_id": "instance",
    })
    assert options["id"] == "agent-instance:instance"
    assert options["task_queue"] == "test-tasks"
    assert options["id_reuse_policy"] == WorkflowIDReusePolicy.ALLOW_DUPLICATE
    assert options["id_conflict_policy"] == WorkflowIDConflictPolicy.USE_EXISTING
    assert options["start_signal"] == "wake"
    assert options["start_signal_args"] == [{}]
    if workflow_id:
        attributes = options["search_attributes"]
        assert isinstance(attributes, TypedSearchAttributes)
        assert attributes[SearchAttributeKey.for_keyword("EventWorkflowId")] == workflow_id
    else:
        assert "search_attributes" not in options


@pytest.mark.parametrize("state", ["closed", "halted"])
async def test_wake_does_not_restart_a_closed_or_halted_instance(wake_setup, state):
    setup = wake_setup
    async with setup.database.reserved_session() as session:
        instance = await session.get(AgentInstance, "instance")
        instance.state = state
        await session.commit()

    assert await runtime.wake_instance("instance", client=setup.client, database=setup.database) is None
    setup.client.start_workflow.assert_not_awaited()


async def running_turn(setup, signal):
    """Give the instance a running turn and the client a handle for it."""
    async with setup.database.reserved_session() as session:
        instance = await session.get(AgentInstance, "instance")
        instance.active_run_id = "run-7"
        await session.commit()
    setup.client.get_workflow_handle = Mock(return_value=SimpleNamespace(signal=signal))


async def test_wake_also_reaches_the_turn_the_instance_is_running(wake_setup):
    """The session does not pass its wake on, so a turn waiting on its
    teammates (wait_for_agents) is signalled by its own workflow id."""
    setup = wake_setup
    signal = AsyncMock()
    await running_turn(setup, signal)

    handle = await runtime.wake_instance("instance", client=setup.client, database=setup.database)

    assert handle is setup.handle
    setup.client.start_workflow.assert_awaited_once()
    setup.client.get_workflow_handle.assert_called_once_with("agent-instance-run:run-7")
    signal.assert_awaited_once_with("wake", {})


async def test_a_turn_that_is_not_a_workflow_does_not_fail_the_wake(wake_setup):
    """A CLI agent's turn is an activity, and a turn may just have closed."""
    setup = wake_setup
    await running_turn(setup, AsyncMock(side_effect=RPCError("workflow not found", RPCStatusCode.NOT_FOUND, b"")))

    assert await runtime.wake_instance("instance", client=setup.client, database=setup.database) is setup.handle


async def test_another_failure_to_reach_the_turn_is_not_hidden(wake_setup):
    setup = wake_setup
    await running_turn(setup, AsyncMock(side_effect=RPCError("unavailable", RPCStatusCode.UNAVAILABLE, b"")))

    with pytest.raises(RPCError):
        await runtime.wake_instance("instance", client=setup.client, database=setup.database)


async def test_reconciliation_retries_the_real_wake_path_without_consuming_queued_delivery(wake_setup):
    setup = wake_setup
    setup.client.start_workflow.side_effect = [RuntimeError("temporary transport failure"), setup.handle]
    await runtime.wake_instances({"instance_wake": ["instance"]}, client=setup.client, database=setup.database)

    assert await runtime.reconcile_pending(client=setup.client, database=setup.database) == 1
    assert setup.client.start_workflow.await_count == 2
    assert all(call.kwargs["id"] == "agent-instance:instance" for call in setup.client.start_workflow.await_args_list)
    async with setup.database.get_session() as session:
        delivery = await session.get(AgentDelivery, "delivery")
        instance = await session.get(AgentInstance, "instance")
        assert delivery.state == "queued"
        assert instance.active_run_id is None


async def test_dispatch_wait_uses_the_real_wake_path_and_returns_session_result(wake_setup):
    setup = wake_setup
    result = await ActivityEnvironment().run(dispatch_wait, {"instance_id": "instance"})

    assert result == {"success": True, "response": "done", "instance_managed": True}
    setup.client.start_workflow.assert_awaited_once()
    setup.handle.result.assert_awaited_once()


async def test_dispatch_wait_says_why_an_instance_cannot_run(wake_setup):
    setup = wake_setup
    async with setup.database.reserved_session() as session:
        instance = await session.get(AgentInstance, "instance")
        instance.state, instance.halt_reason = "closed", "generation_reset"
        await session.commit()

    result = await ActivityEnvironment().run(dispatch_wait, {"instance_id": "instance"})

    assert result == {"success": False, "error_type": "agent_turn_halted",
                      "error": "Agent execution is halted (generation_reset).", "instance_managed": True}
    setup.client.start_workflow.assert_not_awaited()


async def answered(database, result=None, *, status="completed", error=None, state="idle", halt_reason=None):
    """The turn that read the queued input has ended, and the instance moved on."""
    async with database.reserved_session() as session:
        session.add(AgentRun(id="run", instance_id="instance", request_id="turn", fence=1, status=status,
                             result=result, error=error))
        delivery = await session.get(AgentDelivery, "delivery")
        delivery.state, delivery.run_id = "consumed", "run"
        instance = await session.get(AgentInstance, "instance")
        instance.state, instance.halt_reason = state, halt_reason
        await session.commit()


FIRING = {"instance_id": "instance", "delivery_id": "delivery"}


async def test_a_retried_wait_answers_for_a_lead_that_finished_and_was_retired(wake_setup):
    """The worker died while dispatch_wait waited. By its next attempt the lead
    had answered and been closed; that used to fail the run as halted."""
    setup = wake_setup
    await answered(setup.database, {"response": "The work is done."}, state="closed", halt_reason="job_delivered")

    result = await ActivityEnvironment().run(dispatch_wait, FIRING)

    assert result == {"success": True, "result": {"response": "The work is done."}, "instance_managed": True}
    setup.client.start_workflow.assert_not_awaited()


async def test_a_retried_wait_does_not_answer_with_a_later_firings_turn(wake_setup):
    """The lead was opened again for the next message and is working on it: the
    retried attempt answers for its own firing and wakes nothing."""
    setup = wake_setup
    await answered(setup.database, {"response": "The work is done."}, state="running")

    result = await ActivityEnvironment().run(dispatch_wait, FIRING)

    assert result == {"success": True, "result": {"response": "The work is done."}, "instance_managed": True}
    setup.client.start_workflow.assert_not_awaited()


async def test_a_wait_answers_when_its_session_found_nothing_left_to_read(wake_setup):
    """Another session read this firing's input before this one started."""
    setup = wake_setup

    async def read_elsewhere_then_idle():
        await answered(setup.database, {"response": "The work is done."})
        return {"success": True, "status": "idle"}

    setup.handle.result = AsyncMock(side_effect=read_elsewhere_then_idle)

    result = await ActivityEnvironment().run(dispatch_wait, FIRING)

    assert result == {"success": True, "result": {"response": "The work is done."}, "instance_managed": True}
    setup.client.start_workflow.assert_awaited_once()


async def test_a_retried_wait_reports_the_failure_of_the_turn_that_read_its_input(wake_setup):
    setup = wake_setup
    await answered(setup.database, status="failed", error="The model refused the request.", state="halted",
                   halt_reason="interrupted")

    result = await ActivityEnvironment().run(dispatch_wait, FIRING)

    assert result == {"success": False, "error": "The model refused the request.", "instance_managed": True}


async def test_an_unread_input_of_a_halted_lead_still_says_why(wake_setup):
    setup = wake_setup
    async with setup.database.reserved_session() as session:
        instance = await session.get(AgentInstance, "instance")
        instance.state, instance.halt_reason = "halted", "interrupted"
        await session.commit()

    result = await ActivityEnvironment().run(dispatch_wait, FIRING)

    assert result["error"] == "Agent execution is halted (interrupted)." and not result["success"]


async def test_a_wait_answers_when_its_turn_ends_while_the_session_runs_on(wake_setup, monkeypatch):
    """The session went on to a later firing's turn. This firing is answered
    when its own turn has ended, not when the session has."""
    import asyncio
    setup = wake_setup
    monkeypatch.setattr("services.temporal.agent_instance_workflow.FIRING_POLL_SECONDS", 0.01)

    async def session_runs_on():
        await answered(setup.database, {"response": "The work is started."}, state="running")
        await asyncio.Event().wait()

    setup.handle.result = AsyncMock(side_effect=session_runs_on)

    result = await asyncio.wait_for(ActivityEnvironment().run(dispatch_wait, FIRING), timeout=10)

    assert result == {"success": True, "result": {"response": "The work is started."}, "instance_managed": True}
    setup.client.start_workflow.assert_awaited_once()


async def test_a_lead_retired_as_the_wait_began_still_answers(wake_setup, monkeypatch):
    """The lead answered and was retired between the first look and the wake;
    that read as a halted lead."""
    setup = wake_setup

    async def retired_meanwhile(instance_id, **_):
        await answered(setup.database, {"response": "The work is done."}, state="closed", halt_reason="job_delivered")
        return None

    monkeypatch.setattr("services.agent_instances.runtime.wake_instance", retired_meanwhile)

    result = await ActivityEnvironment().run(dispatch_wait, FIRING)

    assert result == {"success": True, "result": {"response": "The work is done."}, "instance_managed": True}


REVIEW = {"instance_id": "instance", "delivery_id": "notice"}


async def review_notice(database, *, state="consumed", run_id="run"):
    """The notice of submitted work, read by the turn ``answered`` records."""
    async with database.reserved_session() as session:
        session.add(AgentDelivery(
            id="notice", recipient_id="instance", team_id="team", generation=3, sequence=2, kind="task_review",
            content="Task task is submitted.", fingerprint="notice-fingerprint", state=state, run_id=run_id,
            payload={"task_id": "task", "attempt": 1, "revision": 2, "status": "submitted"},
        ))
        await session.commit()


async def test_a_task_completed_run_answers_with_the_review_turn(wake_setup):
    setup = wake_setup
    async with setup.database.reserved_session() as session:
        await session.delete(await session.get(AgentDelivery, "delivery"))
        session.add(AgentRun(id="run", instance_id="instance", request_id="turn", fence=1, status="completed",
                             result={"response": "Here are the facts."}))
        await session.commit()
    await review_notice(setup.database)

    result = await ActivityEnvironment().run(dispatch_wait, REVIEW)

    assert result == {"success": True, "result": {"response": "Here are the facts."}, "instance_managed": True}
    setup.client.start_workflow.assert_not_awaited()


async def test_a_task_completed_run_says_nothing_more_when_its_firing_answered(wake_setup):
    """The turn that read the notice also read a firing's input, so that
    firing's answer carried the result: NO_REPLY, which Reply in Chat drops."""
    setup = wake_setup
    async with setup.database.reserved_session() as session:
        (await session.get(AgentDelivery, "delivery")).kind = "handoff"
        await session.commit()
    await answered(setup.database, {"response": "Here are the facts."})
    await review_notice(setup.database)

    result = await ActivityEnvironment().run(dispatch_wait, REVIEW)

    assert result == {"success": True, "result": {"response": "NO_REPLY"}, "status": "review_not_reported",
                      "reason": "answered_by_firing", "instance_managed": True}
    setup.client.start_workflow.assert_not_awaited()


async def test_a_task_completed_run_ends_for_a_notice_a_closed_lead_never_read(wake_setup):
    setup = wake_setup
    async with setup.database.reserved_session() as session:
        instance = await session.get(AgentInstance, "instance")
        instance.state, instance.halt_reason = "closed", "generation_reset"
        await session.commit()
    await review_notice(setup.database, state="recipient_closed", run_id=None)

    result = await ActivityEnvironment().run(dispatch_wait, REVIEW)

    assert result["result"] == {"response": "NO_REPLY"} and result["reason"] == "notice_closed"
    setup.client.start_workflow.assert_not_awaited()
