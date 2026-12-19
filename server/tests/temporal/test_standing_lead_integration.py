"""A team built in the editor, on a local Temporal worker: a chat trigger wired
straight into a lead that has teammates.

Every run a trigger starts carries its generation's execution id, so the
generation has one lead. Each chat message must reach it, and it answers with
the earlier messages behind it. The second message used to fail with "Agent
execution is halted.", because the lead was retired when the first one's work
was finished.

The second half runs the same team under a real controller: the owner's Stop
pauses the generation, Resume continues it, and neither loses the run in
flight or the conversation.

The last part is a lead that answers first: it replies to a Talk message once
the work is assigned, answers the next message while its team lead works, and
the run its Task Completed trigger starts returns the reviewed result. Runs
only when TEMPORAL_TEST_CLI names a native Temporal CLI.
"""
import asyncio
import os
from contextlib import asynccontextmanager
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import pytest
from sqlmodel import select
from temporalio import activity
from temporalio.common import SearchAttributeKey
from temporalio.testing import WorkflowEnvironment
from temporalio.worker import Worker

from models.agent_instances import AgentInstance, AgentRun
from models.database import AgentTeam
from services.agent_team import AgentTeamService
from services.deployment.execution_control import transition_generation
from services.llm.protocol import Message, ToolCall, message_to_wire
from services.plugin.scaling import TaskQueue
from services.temporal.agent_activities import collect_agent_activities
from services.temporal.agent_instance_workflow import AgentInstanceSessionWorkflow, INSTANCE_ACTIVITIES
from services.temporal.agent_workflow import AgentWorkflow
from services.temporal.execution_control_activities import ExecutionControlActivities
from services.temporal.trigger_listener_workflow import _build_run_graph
from services.temporal.workflow import MachinaWorkflow
from services.temporal.workflow_control_workflow import WorkflowControlWorkflow
from tests.temporal.test_agent_workflow_replay import _broadcast_progress, _clear_skills, _store_output

PARAMETERS = {"provider": "openai", "model": "test-model", "system_message": "Coordinate the team.",
              "prompt": "{{chat.message}}"}
NODES = [{"id": "chat", "type": "chatTrigger", "data": {}}, {"id": "lead", "type": "ai_employee", "data": {}},
         {"id": "worker", "type": "aiAgent", "data": {}}]
EDGES = [{"source": "chat", "target": "lead", "targetHandle": "input-main"},
         {"source": "worker", "target": "lead", "targetHandle": "input-teammates"}]


async def _message_of_the_run(parameters, node_id, nodes, edges, session_id, run_outputs=None):
    """Resolve the lead's prompt from the firing's own trigger output."""
    message = ((run_outputs or {}).get("chat") or {}).get("message", "")
    return {key: value.replace("{{chat.message}}", message) if isinstance(value, str) else value
            for key, value in parameters.items()}


@pytest.fixture
def editor_team(real_database, monkeypatch):
    from core.config import Settings

    db = real_database
    settings = Settings()
    settings.temporal_enabled = settings.temporal_agent_workflow_enabled = True
    settings.temporal_task_queue = TaskQueue.DEFAULT
    settings.agent_recursion_limit = 6
    container = SimpleNamespace(
        database=lambda: db, settings=lambda: settings,
        auth_service=lambda: SimpleNamespace(get_api_key=AsyncMock(return_value=None), has_valid_key=AsyncMock(return_value=True)),
        ai_service=lambda: SimpleNamespace(),
        workflow_service=lambda: SimpleNamespace(_param_resolver=SimpleNamespace(resolve=_message_of_the_run)))
    monkeypatch.setattr("core.container.container", container)
    monkeypatch.setattr("core.config.Settings", lambda: settings)
    monkeypatch.setattr("services.plugin.deps.get_database", lambda: db)
    monkeypatch.setattr("services.agent_team.get_agent_team_service", lambda: AgentTeamService(db))
    monkeypatch.setattr(db, "get_node_parameters", AsyncMock(return_value=dict(PARAMETERS)))
    monkeypatch.setattr(db, "get_user_settings", AsyncMock(return_value=None))
    monkeypatch.setattr("services.llm.config.is_model_valid_for_provider", lambda *_: True)
    monkeypatch.setattr("services.llm.config.resolve_max_tokens", lambda *_: 1000)
    monkeypatch.setattr("services.llm.config.resolve_temperature", lambda *_: 0.2)
    monkeypatch.setattr("services.compaction.get_compaction_service", lambda: None)
    monkeypatch.setattr("services.employees.permissions.assert_runtime_access", AsyncMock())
    monkeypatch.setattr("services.employees.events.employee_changed", Mock())
    monkeypatch.setattr("services.employees.events.employee_changed_now", Mock())
    monkeypatch.setattr("services.plugin.edge_walker.collect_agent_connections", AsyncMock(return_value=(None, [], [], {}, None)))
    teammate = {"node_id": "worker", "node_type": "aiAgent", "label": "Research", "parameters": dict(PARAMETERS)}
    monkeypatch.setattr("services.plugin.edge_walker.collect_teammate_connections", AsyncMock(return_value=[teammate]))
    return db, container, settings


def _firing(message: str) -> dict:
    """What the chat trigger's run hands the lead node. The execution id is the generation's."""
    return {"node_id": "lead", "node_type": "ai_employee", "workflow_id": "wf", "session_id": "wf", "user_id": "owner",
            "generation": 1, "execution_id": "wf:execution:1", "root_execution_id": "wf:execution:1",
            "nodes": NODES, "edges": EDGES, "outputs": {"chat": {"message": message}},
            "parameter_snapshot": {"lead": dict(PARAMETERS), "worker": dict(PARAMETERS)},
            "agent_lifecycle_version": 1, "agent_protocol_version": 1}


async def test_an_editor_built_lead_answers_every_chat_message_of_one_start(editor_team):
    cli = os.environ.get("TEMPORAL_TEST_CLI")
    if not cli or not Path(cli).is_file():
        pytest.skip("Set TEMPORAL_TEST_CLI to the local Temporal CLI binary")
    db, container, settings = editor_team
    requests = []

    @activity.defn(name="agent.execute_llm_step")
    async def model(step: dict) -> dict:
        """The lead answers each message itself, so no task is left open."""
        read = [message["content"] for message in step["messages"] if message["role"] != "system"]
        requests.append(read)
        text = f"Answer {len(requests)}"
        return {"kind": "final", "content": text,
                "assistant_message": message_to_wire(Message(role="assistant", content=text))}

    overrides = [model, _broadcast_progress, _store_output, _clear_skills]
    names = {activity._Definition.from_callable(fn).name for fn in overrides}
    activities = [fn for fn in collect_agent_activities() if activity._Definition.from_callable(fn).name not in names]
    async with await WorkflowEnvironment.start_local(dev_server_existing_path=cli, ip="127.0.0.1",
            search_attributes=[SearchAttributeKey.for_keyword("EventWorkflowId")]) as environment:
        client = environment.client
        container.temporal_client = lambda: SimpleNamespace(is_connected=True, client=client)
        async with Worker(client, task_queue=settings.temporal_task_queue,
                          workflows=[AgentWorkflow, AgentInstanceSessionWorkflow],
                          activities=[*activities, *overrides, *INSTANCE_ACTIVITIES]):
            results = []
            for number, message in enumerate(["First message", "Second message", "Third message"], 1):
                # One run of the lead node for each chat message, as MachinaWorkflow starts it.
                handle = await client.start_workflow("AgentWorkflow", _firing(message),
                    id=f"wf-chat-r_{number}-agent-lead", task_queue=settings.temporal_task_queue)
                results.append(await asyncio.wait_for(handle.result(), timeout=40))

    assert [(result["success"], (result.get("result") or {}).get("response"), result.get("error")) for result in results] == [
        (True, "Answer 1", None), (True, "Answer 2", None), (True, "Answer 3", None)]
    assert all(result["instance_managed"] for result in results)
    # One lead read all three, each time with the earlier exchange behind it.
    assert requests == [
        ["[handoff]\nFirst message"],
        ["[handoff]\nFirst message", "Answer 1", "[handoff]\nSecond message"],
        ["[handoff]\nFirst message", "Answer 1", "[handoff]\nSecond message", "Answer 2", "[handoff]\nThird message"],
    ]
    async with db.get_session() as session:
        lead, = (await session.execute(select(AgentInstance))).scalars().all()
        runs = (await session.execute(select(AgentRun))).scalars().all()
        team, = (await session.execute(select(AgentTeam))).scalars().all()
    assert (lead.role, lead.state, lead.halt_reason) == ("lead", "closed", "job_delivered")
    assert [run.status for run in runs] == ["completed"] * 3
    assert team.status == "completed"


# ---- Stop and Resume ---------------------------------------------------------

CONTROLLER = "workflow-control-wf-g1"
HANDOFF_1, HANDOFF_2 = "[handoff]\nFirst message", "[handoff]\nSecond message"


@activity.defn(name="store_node_output_activity")
async def _store_trigger_output(payload: dict) -> dict:
    return {"stored": True}


@activity.defn(name="workflow_runs.record_completion")
async def _record_run(payload: dict) -> dict:
    return {"recorded": True}


@activity.defn(name="workflow_control.pause_on_failure")
async def _count_failure(payload: dict) -> dict:
    return {}


def _chat_run(root_id: str, message: str) -> dict:
    """The run a generation's controller starts for one chat message."""
    nodes, edges = _build_run_graph(trigger_node_id="chat", trigger_output={"message": message}, nodes=NODES, edges=EDGES)
    return {"nodes": nodes, "edges": edges, "workflow_id": "wf", "workflow_slug": "wf", "session_id": "wf", "user_id": "owner",
            "execution_id": "wf:execution:1", "root_execution_id": "wf:execution:1", "context_execution_id": root_id,
            "execution_control_version": 1, "generation": 1, "graphVersion": 2, "controller_workflow_id": CONTROLLER,
            "parameter_snapshot": {"lead": dict(PARAMETERS), "worker": dict(PARAMETERS)},
            "_temporal_routing_v1": {"version": 1, "agent_workflow_enabled": True, "per_type_dispatch_enabled": False,
                                     "worker_pool_enabled": False, "agent_lifecycle_version": 1, "agent_protocol_version": 1}}


@asynccontextmanager
async def started_generation(team):
    """A generation with its controller and one worker.

    The model reads the task list once for a message that asks it to, then
    answers. Its first call can be held open, so a Stop arrives mid-turn.
    """
    cli = os.environ.get("TEMPORAL_TEST_CLI")
    if not cli or not Path(cli).is_file():
        pytest.skip("Set TEMPORAL_TEST_CLI to the local Temporal CLI binary")
    db, container, settings = team
    model = SimpleNamespace(requests=[], hold=False, entered=asyncio.Event(), release=asyncio.Event())

    @activity.defn(name="agent.execute_llm_step")
    async def step(payload: dict) -> dict:
        read = [(message["role"], message.get("content") or "") for message in payload["messages"] if message["role"] != "system"]
        model.requests.append(read)
        if model.hold:
            model.entered.set()
            await model.release.wait()
        if read[-1][0] == "user" and "check the tasks" in read[-1][1]:
            calls = [{"id": f"call-{len(model.requests)}", "name": "list_tasks", "args": {}}]
            return {"kind": "tool_calls", "calls": calls,
                    "assistant_message": message_to_wire(Message(role="assistant", tool_calls=[ToolCall(**call) for call in calls]))}
        text = f"Answer {len(model.requests)}"
        return {"kind": "final", "content": text, "assistant_message": message_to_wire(Message(role="assistant", content=text))}

    overrides = [step, _broadcast_progress, _store_output, _clear_skills, _store_trigger_output, _record_run, _count_failure]
    names = {activity._Definition.from_callable(fn).name for fn in overrides}
    activities = [fn for fn in collect_agent_activities() if activity._Definition.from_callable(fn).name not in names]
    async with await WorkflowEnvironment.start_local(dev_server_existing_path=cli, ip="127.0.0.1",
            search_attributes=[SearchAttributeKey.for_keyword("EventWorkflowId")]) as environment:
        client = environment.client
        container.temporal_client = lambda: SimpleNamespace(is_connected=True, client=client)
        queue = settings.temporal_task_queue

        def worker() -> Worker:
            return Worker(client, task_queue=queue,
                          workflows=[WorkflowControlWorkflow, MachinaWorkflow, AgentWorkflow, AgentInstanceSessionWorkflow],
                          activities=[*activities, *overrides, *INSTANCE_ACTIVITIES, *ExecutionControlActivities(client).activities()])

        backend = SimpleNamespace(worker=worker(), revision=0)
        backend.task = asyncio.create_task(backend.worker.run())

        async def restart_backend() -> None:
            """Every activity in flight dies with the worker; Temporal keeps the workflows."""
            await backend.worker.shutdown()
            await asyncio.gather(backend.task, return_exceptions=True)
            backend.worker = worker()
            backend.task = asyncio.create_task(backend.worker.run())

        try:
            controller = await client.start_workflow("WorkflowControlWorkflow",
                {"execution_control_version": 1, "generation": 1}, id=CONTROLLER, task_queue=queue)

            async def control(*, paused: bool, on_admission=None) -> dict:
                """The owner's Stop (paused) or Resume, as the deployment handlers run it."""
                backend.revision += 1
                scope = SimpleNamespace(controller_workflow_id=CONTROLLER, controller_run_id=controller.first_execution_run_id,
                                        workflow_id="wf", generation=1, revision=backend.revision)
                return await asyncio.wait_for(transition_generation(client, scope, paused=paused, on_admission=on_admission), 120)

            async def send(number: int, message: str):
                root_id = f"wf-chat-r_{number}"
                return await client.start_workflow("MachinaWorkflow", _chat_run(root_id, message), id=root_id, task_queue=queue)

            async def reply(run) -> str:
                result = await asyncio.wait_for(run.result(), 150)
                assert result["success"], result
                return result["outputs"]["lead"]["result"]["response"]

            async def enrolled(run) -> None:
                """Wait until the controller knows the run."""
                async with asyncio.timeout(60):
                    while run.id not in (await controller.query("status"))["live_roots"]:
                        await asyncio.sleep(0.05)

            yield SimpleNamespace(model=model, control=control, send=send, reply=reply, enrolled=enrolled,
                                  restart_backend=restart_backend)
        finally:
            await backend.worker.shutdown()
            await asyncio.gather(backend.task, return_exceptions=True)


async def _stop_between_the_model_call_and_its_tool(app):
    """Start the first message and Stop while the lead's model call is in flight.

    The call is let go once every running workflow is fenced, so the turn
    reaches its pause before the tool the model asked for."""
    app.model.hold = True
    run = await app.send(1, "First message, check the tasks")
    await asyncio.wait_for(app.model.entered.wait(), 60)

    async def let_the_model_answer(status) -> None:
        app.model.hold = False
        app.model.release.set()

    stopped = await app.control(paused=True, on_admission=let_the_model_answer)
    # The controller, the run, its lead node, and the lead's session and turn.
    assert stopped["controlled_executions"] == 5
    assert len(app.model.requests) == 1
    return run


async def test_stop_during_the_leads_turn_then_resume_finishes_the_run(editor_team):
    async with started_generation(editor_team) as app:
        run = await _stop_between_the_model_call_and_its_tool(app)

        await app.control(paused=False)

        assert await app.reply(run) == "Answer 2"
        assert [role for role, _ in app.model.requests[1]] == ["user", "assistant", "tool"]
        assert await app.reply(await app.send(2, "Second message")) == "Answer 3"
        assert app.model.requests[2][-2:] == [("assistant", "Answer 2"), ("user", HANDOFF_2)]


async def test_a_backend_restart_while_stopped_then_resume_finishes_the_run(editor_team):
    async with started_generation(editor_team) as app:
        run = await _stop_between_the_model_call_and_its_tool(app)

        await app.restart_backend()
        await app.control(paused=False)

        assert await app.reply(run) == "Answer 2"
        assert await app.reply(await app.send(2, "Second message")) == "Answer 3"
        assert app.model.requests[2][-2:] == [("assistant", "Answer 2"), ("user", HANDOFF_2)]


async def test_a_message_that_arrives_while_stopped_is_answered_after_resume(editor_team):
    async with started_generation(editor_team) as app:
        assert await app.reply(await app.send(1, "First message")) == "Answer 1"
        await app.control(paused=True)
        late = await app.send(2, "Second message")
        await app.enrolled(late)
        assert len(app.model.requests) == 1

        await app.control(paused=False)

        assert await app.reply(late) == "Answer 2"
        assert app.model.requests[1] == [("user", HANDOFF_1), ("assistant", "Answer 1"), ("user", HANDOFF_2)]


# ---- A lead that answers first -------------------------------------------------

TEAM_NODES = [{"id": "chat", "type": "chatTrigger", "data": {}}, {"id": "lead", "type": "ai_employee", "data": {}},
              {"id": "orch", "type": "orchestrator_agent", "data": {}}, {"id": "done", "type": "taskTrigger", "data": {}},
              {"id": "reply", "type": "chatReply", "data": {}}]
TEAM_EDGES = [{"source": "chat", "target": "lead", "targetHandle": "input-main"},
              {"source": "done", "target": "lead", "targetHandle": "input-task"},
              {"source": "orch", "target": "lead", "targetHandle": "input-teammates"},
              {"source": "lead", "target": "reply", "targetHandle": "input-main"}]


def _lead_run(trigger: str, output: dict, **scope) -> dict:
    """What a run ``trigger`` starts hands the lead node: its own part of the
    graph, with the generation's flag."""
    nodes, edges = _build_run_graph(trigger_node_id=trigger, trigger_output=output, nodes=TEAM_NODES, edges=TEAM_EDGES)
    return {"node_id": "lead", "node_type": "ai_employee", "workflow_id": "wf", "session_id": "wf", "user_id": "owner",
            "generation": 1, "execution_id": "wf:execution:1", "root_execution_id": "wf:execution:1",
            "nodes": nodes, "edges": edges, "parameter_snapshot": {"lead": dict(PARAMETERS), "orch": dict(PARAMETERS)},
            "agent_lifecycle_version": 1, "agent_protocol_version": 1, "lead_reply_version": 1, **scope}


@pytest.mark.parametrize("review", ["accepted", "sent back"])
async def test_a_lead_that_answers_first_replies_at_once_and_reports_when_the_work_is_back(editor_team, monkeypatch, review):
    import re
    from models.database import WorkflowControlExecution

    cli = os.environ.get("TEMPORAL_TEST_CLI")
    if not cli or not Path(cli).is_file():
        pytest.skip("Set TEMPORAL_TEST_CLI to the local Temporal CLI binary")
    db, container, settings = editor_team
    async with db.reserved_session() as session:
        # The whole graph the generation admitted; each run holds only its trigger's part.
        session.add(WorkflowControlExecution(id="control", workflow_id="wf", generation=1, execution_id="wf:execution:1",
            root_execution_id="wf:execution:1", status="running", idempotency_key="start", graph_hash="admitted",
            graph_snapshot={"nodes": TEAM_NODES, "edges": TEAM_EDGES}))
        await session.commit()
    orchestrator = {"node_id": "orch", "node_type": "orchestrator_agent", "label": "Orchestrator", "parameters": dict(PARAMETERS)}
    monkeypatch.setattr("services.plugin.edge_walker.collect_teammate_connections",
                        AsyncMock(side_effect=lambda node_id, *_: [orchestrator] if node_id == "lead" else []))
    events = []

    async def emit(envelope, **_):
        events.append(envelope.data)
    monkeypatch.setattr("services.events.dispatch.emit", emit)
    working, finish, steps = asyncio.Event(), asyncio.Event(), []

    def say(text):
        return {"kind": "final", "content": text, "assistant_message": message_to_wire(Message(role="assistant", content=text))}

    def call(name, **args):
        calls = [{"id": f"call-{len(steps)}", "name": name, "args": args}]
        return {"kind": "tool_calls", "calls": calls,
                "assistant_message": message_to_wire(Message(role="assistant", tool_calls=[ToolCall(**item) for item in calls]))}

    @activity.defn(name="agent.execute_llm_step")
    async def model(step: dict) -> dict:
        """The lead assigns work a message asks for, answers a status question
        itself, and reviews returned work; the Orchestrator does the work."""
        messages = step["messages"]
        tools = {tool["name"] for tool in step.get("tools") or []}
        role, text = messages[-1]["role"], str(messages[-1].get("content") or "")
        steps.append(SimpleNamespace(role=role, text=text, tools=tools, system=str(messages[0].get("content") or "")))
        if role == "user" and text.startswith("[task_assignment]"):
            if "Review feedback" in text:
                return say("The facts, with sources")
            working.set()
            await finish.wait()
            return say("The facts")
        if role == "user" and text.startswith("[handoff]"):
            if "status" in text:
                return say("Still working on it.")
            return call(next(name for name in tools if name.startswith("spawn_")), instructions="Find the facts")
        if role == "user" and text.startswith("[task_review]"):
            return call("get_task", task_ref=re.search(r"Task (\S+) is", text).group(1))
        asked = (messages[-2].get("tool_calls") or [{}])[0].get("name", "")
        if asked.startswith("spawn_"):
            return say("I have started on it.")
        if asked == "get_task":
            found = re.search(r"taskref_[A-Za-z0-9_-]+", text)
            assert found, f"get_task answered without a task_ref: {text[:600]}"
            ref = found.group(0)
            if review == "sent back" and "with sources" not in text:
                return call("request_changes", task_ref=ref, feedback="Add the sources")
            return call("accept_task", task_ref=ref)
        return say("I asked for the sources." if asked == "request_changes" else "Here are the facts.")

    overrides = [model, _broadcast_progress, _store_output, _clear_skills]
    names = {activity._Definition.from_callable(fn).name for fn in overrides}
    activities = [fn for fn in collect_agent_activities() if activity._Definition.from_callable(fn).name not in names]

    async def published(count: int) -> dict:
        async with asyncio.timeout(60):
            while len(events) < count:
                await asyncio.sleep(0.05)
        return events[count - 1]

    async with await WorkflowEnvironment.start_local(dev_server_existing_path=cli, ip="127.0.0.1",
            search_attributes=[SearchAttributeKey.for_keyword("EventWorkflowId")]) as environment:
        client = environment.client
        container.temporal_client = lambda: SimpleNamespace(is_connected=True, client=client)
        async with Worker(client, task_queue=settings.temporal_task_queue,
                          workflows=[AgentWorkflow, AgentInstanceSessionWorkflow],
                          activities=[*activities, *overrides, *INSTANCE_ACTIVITIES]):

            async def run_of(identity: str, context: dict) -> dict:
                """One run of the lead node, as MachinaWorkflow starts it for a firing."""
                handle = await client.start_workflow("AgentWorkflow", context, id=f"wf-{identity}-agent-lead",
                                                     task_queue=settings.temporal_task_queue)
                return await asyncio.wait_for(handle.result(), timeout=60)

            def talk(run: str, message: str) -> dict:
                return _lead_run("chat", {"message": message}, outputs={"chat": {"message": message}},
                                 run_scope={"run_id": run, "session_id": "wf"})

            # The reply comes back while the Orchestrator is still working.
            first = await run_of("chat-r_1", talk("r_1", "Find the facts"))
            await asyncio.wait_for(working.wait(), 60)
            assert (first["success"], first["result"]["response"]) == (True, "I have started on it.")
            # So the next message is answered meanwhile, and nothing is reported yet.
            second = await run_of("chat-r_2", talk("r_2", "What is the status?"))
            assert (second["success"], second["result"]["response"]) == (True, "Still working on it.")
            assert events == []

            finish.set()
            event = await published(1)
            # The run the lead's Task Completed trigger starts for that submission.
            reported = await run_of("done-e_1", _lead_run("done", event, inputs={"done": {"result": event}}))
            if review == "sent back":
                assert (reported["result"]["response"], reported["reason"]) == ("NO_REPLY", "work_sent_back")
                event = await published(2)
                reported = await run_of("done-e_2", _lead_run("done", event, inputs={"done": {"result": event}}))

    assert (reported["success"], reported["result"]["response"]) == (True, "Here are the facts.")
    assert reported["instance_managed"] and (event["status"], event["parent_node_id"]) == ("completed", "lead")
    lead_steps = [step for step in steps if not (step.role == "user" and step.text.startswith("[task_assignment]"))
                  and "Your team: Orchestrator runs it." in step.system]
    # Every turn of the lead answered first: none could wait, and each was told to end its turn.
    assert lead_steps and all("wait_for_agents" not in step.tools and "wait_for_agents" not in step.system for step in lead_steps)
    assert all("End your turn with that answer." in step.system for step in lead_steps)
    async with db.get_session() as session:
        lead = (await session.execute(select(AgentInstance).where(AgentInstance.role == "lead"))).scalar_one()
        team, = (await session.execute(select(AgentTeam))).scalars().all()
    # The work is accepted, so the team is finished and the lead retired until the next message.
    assert (lead.state, lead.halt_reason, team.status) == ("closed", "job_delivered", "completed")
