"""Deterministic execution tests for serialized reusable agent turns."""
from copy import deepcopy
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest

from services.agent_instances.protocol import enabled, should_bootstrap
from services.temporal.agent_instance_workflow import AgentInstanceSessionWorkflow, turn_context


def claim(run="r1", *, role="teammate", node_type="aiAgent", job=False):
    original = {"nodes": [{"id": "template", "type": node_type}], "edges": [],
                "user_id": "owner", "chat_run_id": "private-chat",
                "execution_control_root_run_id": "ancestor", "execution_control_released_revision": 10}
    if job:
        original["employee_job_id"] = "job"
    value = {"run_id": run, "instance": {"id": "instance", "role": role,
        "template_node_id": "template", "team_id": "team", "job_id": "job", "config": {
            "template": {"node_id": "template", "node_type": node_type, "parameters": {"system_message": "role"}},
            "runtime_context": original,
            "scope": {"workflow_id": "workflow", "generation": 2, "team_id": "team", "job_id": "job",
                      "execution_id": "execution", "root_execution_id": "root", "lead_node_id": "lead"}}},
        "messages": [{"role": "user", "content": "[peer] research"}], "deliveries": [f"delivery-{run}"],
        "transcript": [], "transcript_revision": 0}
    value["context"] = turn_context(value)
    return value


def test_context_separates_template_instance_run_and_owner_chat():
    value = claim()
    context = value["context"]
    assert context["node_id"] == "template"
    assert context["agent_instance_id"] == "instance"
    assert context["agent_run_id"] == "r1"
    assert context["agent_delivery_ids"] == ["delivery-r1"]
    assert context["employee_job_id"] is None
    assert "chat_run_id" not in context
    assert "execution_control_root_run_id" not in context
    assert "execution_control_released_revision" not in context
    assert context["parameter_snapshot"]["template"] == {"system_message": "role"}


CHAT_RUN = {"run_id": "r_1", "session_id": "wf"}


@pytest.mark.parametrize("role,node_type,recorded,read,expected", [
    # A Talk message, and work that came back (the turn read no firing's input).
    ("lead", "ai_employee", True, {"handoff": True, "run_scope": CHAT_RUN}, True),
    ("lead", "ai_employee", True, {}, True),
    # A schedule's or an app's firing is answered by its own run.
    ("lead", "ai_employee", True, {"handoff": True}, False),
    # The lead's firing did not record that it answers first.
    ("lead", "ai_employee", False, {"handoff": True, "run_scope": CHAT_RUN}, False),
    ("lead", "ai_employee", None, {}, False),
    # A teammate carries its lead's context, the lead's turn answer included.
    ("teammate", "orchestrator_agent", True, {}, False),
    ("teammate", "ai_employee", True, {}, False),
])
def test_a_turn_answers_first_for_a_talk_message_or_returned_work_only(role, node_type, recorded, read, expected):
    value = claim(role=role, node_type=node_type)
    carried = value["instance"]["config"]["runtime_context"]
    carried["agent_reply_first"] = True
    if recorded is not None:
        carried["lead_reply_first"] = recorded

    assert turn_context({**value, **read})["agent_reply_first"] is expected


def test_version_is_explicit_and_existing_instances_do_not_bootstrap_again():
    assert not enabled({})
    assert enabled({"agent_lifecycle_version": 1})
    assert enabled({"agent_protocol_version": 1})
    context = {"agent_lifecycle_version": 1, "node_type": "ai_employee"}
    assert should_bootstrap(context)
    assert not should_bootstrap({**context, "agent_instance_id": "existing"})


@pytest.mark.asyncio
async def test_session_serializes_turns_and_releases_each_run_permit(monkeypatch):
    import services.temporal.agent_instance_workflow as module
    claimed = [claim("r1"), claim("r2"), None]
    for item in claimed[:-1]:
        item["context"]["max_concurrent_subagents"] = 7
    events = []
    async def execute(name, payload, **kwargs):
        events.append((name, deepcopy(payload)))
        if name == "agent.instance.claim":
            return claimed.pop(0)
        if name == "agent.acquire_subagent_permit":
            assert payload["limit"] == 7
            return {"lease_id": f"lease-{payload['permit_id']}"}
        if name == "agent.instance.admit":
            return {"allowed": True}
        return {}
    async def start(name, context, **kwargs):
        events.append(("child-start", context["agent_run_id"]))
        async def finish():
            events.append(("child-finish", context["agent_run_id"]))
            return {"success": True, "result": {"response": "done"}}
        return finish()
    monkeypatch.setattr(module.workflow, "execute_activity", execute)
    monkeypatch.setattr(module.workflow, "start_activity", lambda name, payload, **kwargs: __import__("asyncio").create_task(execute(name, payload, **kwargs)))
    monkeypatch.setattr(module.workflow, "start_child_workflow", start)
    monkeypatch.setattr(module.workflow, "info", lambda: SimpleNamespace(first_execution_run_id="owner-chain", workflow_id="owner", run_id="physical-run"))
    result = await AgentInstanceSessionWorkflow({}).run({"instance_id": "instance"})
    assert result["success"]
    assert [event for event in events if event[0].startswith("child-")] == [
        ("child-start", "r1"), ("child-finish", "r1"), ("child-start", "r2"), ("child-finish", "r2")]
    names = [name for name, _ in events]
    assert names.index("agent.instance.claim") < names.index("agent.acquire_subagent_permit")
    assert names.index("agent.instance.complete") < names.index("agent.release_subagent_permit")
    assert len([name for name in names if name == "agent.release_subagent_permit"]) == 2
    assert all(payload["workflow_run_id"] == "physical-run" for name, payload in events if name == "agent.instance.claim")


@pytest.mark.asyncio
async def test_opaque_result_checkpoint_is_separate_from_execution(monkeypatch):
    import asyncio
    import services.temporal.agent_instance_workflow as module
    claimed = [claim(node_type="rlm_agent"), None]
    events = []
    async def execute(name, payload, **kwargs):
        events.append(name)
        if name == "agent.instance.claim":
            return claimed.pop(0)
        if name == "agent.acquire_subagent_permit":
            return {"lease_id": "lease"}
        if name == "agent.instance.admit":
            return {"allowed": True}
        return {}
    def start(name, context, **kwargs):
        if name == "agent.acquire_subagent_permit":
            return asyncio.create_task(execute(name, context, **kwargs))
        assert name == "agent.instance.execute"
        assert kwargs["retry_policy"].maximum_attempts == 1
        events.append("opaque")
        future = asyncio.get_running_loop().create_future()
        future.set_result({"success": True, "agent_transcript": {
            "messages": [{"role": "assistant", "content": "done"}], "expected_revision": 0,
            "delivery_ids": ["delivery-r1"], "request_id": "opaque-turn"}})
        return future
    monkeypatch.setattr(module.workflow, "execute_activity", execute)
    monkeypatch.setattr(module.workflow, "start_activity", start)
    monkeypatch.setattr(module.workflow, "info", lambda: SimpleNamespace(first_execution_run_id="owner-chain", workflow_id="owner", run_id="physical-run"))
    await AgentInstanceSessionWorkflow({}).run({"instance_id": "instance"})
    assert events.count("opaque") == 1
    assert events.index("opaque") < events.index("agent.instance.checkpoint") < events.index("agent.instance.complete")


@pytest.mark.asyncio
@pytest.mark.parametrize("reused_call_id", [False, True])
async def test_native_invalid_calls_stop_at_three_and_persist_all_tool_receipts(monkeypatch, reused_call_id):
    import services.temporal.agent_workflow as module
    from tests.temporal.test_agent_workflow_pressure import _payload, _tool, _tool_turn
    tool = {**_tool("spawn_research", "taskManager", "manager"), "agent_operation": "spawn"}
    payload = _payload(tools=[tool], user_prompt="", agent_instance_id="instance", agent_run_id="run",
                       agent_transcript_revision=0, agent_delivery_ids=["delivery"], agent_input_messages=[{"role": "user", "content": "research"}])
    counts = {"model": 0, "tool": 0}
    checkpoints = []
    operation_ids = []
    async def execute(name, arg=None, *, args=None, **kwargs):
        data = arg if arg is not None else (args or [{}])[0]
        if name == "agent.prepare_payload": return payload
        if name == "agent.instance.drain": return {"messages": [], "deliveries": []}
        if name == "agent.instance.admit": return {"allowed": True}
        if name == "agent.execute_llm_step":
            counts["model"] += 1
            if reused_call_id:
                return _tool_turn(("provider-reused-id", "spawn_research"))
            # Five calls in one response must still execute only the first three.
            return _tool_turn(*[(f"call-{i}", "spawn_research") for i in range(5)])
        if name == "agent.instance.tool":
            counts["tool"] += 1
            operation_ids.append(data["agent_tool_config"]["operation_id"])
            if reused_call_id:
                assert data["tool_call_id"] == "provider-reused-id"
            return {"success": False, "error_type": "invalid_tool_input", "error": "instructions required"}
        if name == "agent.instance.checkpoint":
            checkpoints.append(deepcopy(data))
            return {"revision": data["expected_revision"] + 1}
        if name in {"agent.instance.halt", "agent.broadcast_progress", "agent.skill.clear"}: return {}
        raise AssertionError(name)
    monkeypatch.setattr(module.workflow, "execute_activity", execute)
    monkeypatch.setattr(module.workflow, "info", lambda: SimpleNamespace(workflow_id="workflow-run", run_id="run-id"))
    monkeypatch.setattr(module.workflow, "patched", lambda _: True)
    monkeypatch.setattr(module.workflow, "logger", MagicMock())
    monkeypatch.setattr(module, "get_node_class", lambda _: None)
    result = await module.AgentWorkflow().run({"node_id": "agent-1", "execution_id": "execution",
        "agent_instance_id": "instance", "agent_run_id": "run"})
    assert result["error_type"] == "agent_turn_halted"
    assert counts == {"model": 3 if reused_call_id else 1, "tool": 3}
    assert len(set(operation_ids)) == 3
    receipts = [item for item in checkpoints[-1]["messages"] if item["role"] == "tool"]
    assert len(receipts) == (3 if reused_call_id else 5)
    assert checkpoints[0]["delivery_ids"] == ["delivery"]
    if reused_call_id:
        assert all(item["tool_call_id"] == "provider-reused-id" for item in receipts)


@pytest.mark.asyncio
async def _editor_team(monkeypatch, db):
    """AI Employee -> Orchestrator -> Web Agent, built in the editor, with the
    lead's first turn claimed; only provider and configuration lookups are fake."""
    from models.database import AgentTeam, TeamMember
    from services.agent_instances.service import AgentInstanceService
    async with db.reserved_session() as session:
        session.add(AgentTeam(id="team", workflow_id="wf", team_lead_node_id="lead", execution_id="exec"))
        session.add(TeamMember(team_id="team", agent_node_id="lead", agent_type="ai_employee", role="team_lead"))
        for node, kind in (("orch", "orchestrator_agent"), ("web", "web_agent")):
            session.add(TeamMember(team_id="team", agent_node_id=node, agent_type=kind, role="teammate"))
        await session.commit()
    parameters = {"provider": "openai", "model": "test-model", "system_message": "Configured role"}
    nodes = [{"id": "lead", "type": "ai_employee", "data": {}}, {"id": "orch", "type": "orchestrator_agent", "data": {}},
             {"id": "web", "type": "web_agent", "data": {}}]
    edges = [{"source": "orch", "target": "lead", "targetHandle": "input-teammates"},
             {"source": "web", "target": "orch", "targetHandle": "input-teammates"}]
    runtime = {"nodes": nodes, "edges": edges, "user_id": "owner", "session_id": "session"}
    scope = {"workflow_id": "wf", "generation": 1, "team_id": "team", "job_id": "exec",
             "execution_id": "exec", "root_execution_id": "root", "lead_node_id": "lead"}
    store = AgentInstanceService(db)
    lead = await store.ensure_lead(scope=scope, template={"node_id": "lead", "node_type": "ai_employee",
        "parameters": parameters, "runtime_context": runtime, "initial_instructions": "Check SF weather"}, request_id="lead")
    lead_turn = await store.claim_run(lead["id"], request_id="initial")
    monkeypatch.setattr(db, "get_node_parameters", AsyncMock(return_value=parameters))
    monkeypatch.setattr(db, "get_user_settings", AsyncMock(return_value=None))
    monkeypatch.setattr("core.container.container", SimpleNamespace(database=lambda: db,
        auth_service=lambda: SimpleNamespace(get_api_key=AsyncMock(return_value=None), has_valid_key=AsyncMock(return_value=True)),
        ai_service=lambda: SimpleNamespace(), workflow_service=lambda: SimpleNamespace(
            _param_resolver=SimpleNamespace(resolve=AsyncMock(side_effect=lambda parameters, *args, **kwargs: parameters)))))
    monkeypatch.setattr("services.plugin.deps.get_database", lambda: db)
    monkeypatch.setattr("core.config.Settings", lambda: SimpleNamespace(max_concurrent_subagents=3,
        max_delegation_depth=2, agent_recursion_limit=20, tool_result_max_chars=100_000))
    monkeypatch.setattr("services.llm.config.is_model_valid_for_provider", lambda *_: True)
    monkeypatch.setattr("services.llm.config.resolve_max_tokens", lambda *_: 1000)
    monkeypatch.setattr("services.llm.config.resolve_temperature", lambda *_: 0.2)
    monkeypatch.setattr("services.compaction.get_compaction_service", lambda: None)
    monkeypatch.setattr("services.employees.permissions.assert_runtime_access", AsyncMock())
    monkeypatch.setattr("services.employees.team_runtime.employee_runtime_plan", AsyncMock(return_value=None))
    monkeypatch.setattr("services.employees.team_runtime.admit_employee_runtime_job", AsyncMock())
    monkeypatch.setattr("services.plugin.edge_walker.collect_agent_connections", AsyncMock(return_value=(None, [], [], {}, None)))
    teammates = {"lead": [{"node_id": "orch", "node_type": "orchestrator_agent", "label": "Orchestrator", "parameters": parameters}],
                 "orch": [{"node_id": "web", "node_type": "web_agent", "label": "Web Agent", "parameters": parameters}]}
    monkeypatch.setattr("services.plugin.edge_walker.collect_teammate_connections",
                        AsyncMock(side_effect=lambda node_id, *_: teammates.get(node_id, [])))
    return SimpleNamespace(store=store, scope=scope, runtime=runtime, parameters=parameters, lead=lead, lead_turn=lead_turn)


async def test_an_editor_team_lists_the_agents_on_each_teammates_team_handle(monkeypatch, real_database):
    from services.temporal.agent_activities import prepare_agent_payload
    team = await _editor_team(monkeypatch, real_database)
    teams = SimpleNamespace(get_or_create_execution_team=AsyncMock(return_value={"team_id": "team"}))
    monkeypatch.setattr("services.agent_team.get_agent_team_service", lambda: teams)
    instance_keys = {"agent_instance_id", "agent_run_id", "agent_instance_role", "agent_instance_scope"}
    bootstrap = {key: value for key, value in turn_context(team.lead_turn).items() if key not in instance_keys}
    await prepare_agent_payload({**bootstrap, "_agent_instance_bootstrap": True})
    members = teams.get_or_create_execution_team.await_args.kwargs["teammates"]
    assert [member["node_id"] for member in members] == ["orch", "web"]


async def test_a_spawned_orchestrator_manages_the_agents_on_its_own_team_handle(monkeypatch, real_database):
    """The Orchestrator the lead spawned gets spawn tools for its own agent and
    the manager text, not the worker sentence."""
    from nodes.agent.orchestrator_agent import OrchestratorAgentNode
    from services.agent_instances.tools import orchestration_prompt
    from services.agent_role import WORKER_PROMPT
    from services.temporal.agent_activities import prepare_agent_payload
    team = await _editor_team(monkeypatch, real_database)
    handed = await team.store.execute("spawn", scope={**team.scope, "agent_instance_id": team.lead["id"],
        "agent_run_id": team.lead_turn["run_id"], "runtime_context": team.runtime},
        arguments={"instructions": "Check SF weather"}, request_id="hand",
        template={"node_id": "orch", "node_type": "orchestrator_agent", "parameters": team.parameters})
    orch_turn = await team.store.claim_run(handed["agent"]["id"], request_id="orch")

    prepared = await prepare_agent_payload(turn_context(orch_turn))
    spawn = [item for item in prepared["tools"] if item.get("agent_operation") == "spawn"]
    assert [item["agent_template"]["node_id"] for item in spawn] == ["web"]
    assert prepared["system_message"].startswith(OrchestratorAgentNode.agent_role)
    assert orchestration_prompt() in prepared["system_message"]
    assert "Return the reviewed evidence to your assigning employee." in prepared["system_message"]
    assert WORKER_PROMPT not in prepared["system_message"]


async def test_real_store_prepare_manifest_spawn_completion_and_review(monkeypatch, real_database):
    """Exercise the real boundary chain; only provider/config discovery is fake."""
    from models.database import AgentTeam, TeamMember
    from services.agent_instances.service import AgentInstanceService
    from services.temporal.agent_activities import prepare_agent_payload
    from services.temporal.agent_instance_workflow import execute_instance_tool
    db = real_database
    async with db.reserved_session() as session:
        session.add(AgentTeam(id="team", workflow_id="wf", team_lead_node_id="lead", execution_id="exec"))
        session.add(TeamMember(team_id="team", agent_node_id="lead", agent_type="ai_employee", role="team_lead"))
        session.add(TeamMember(team_id="team", agent_node_id="worker", agent_type="aiAgent", role="teammate"))
        await session.commit()
    parameters = {"provider": "openai", "model": "test-model", "system_message": "Configured role"}
    nodes = [{"id": "lead", "type": "ai_employee", "data": {}}, {"id": "worker", "type": "aiAgent", "data": {}}]
    edges = [{"source": "worker", "target": "lead", "targetHandle": "input-teammates"}]
    runtime = {"nodes": nodes, "edges": edges, "user_id": "owner", "session_id": "session"}
    scope = {"workflow_id": "wf", "generation": 1, "team_id": "team", "job_id": "job",
             "execution_id": "exec", "root_execution_id": "root", "lead_node_id": "lead"}
    store = AgentInstanceService(db)
    lead = await store.ensure_lead(scope=scope, template={"node_id": "lead", "node_type": "ai_employee",
        "parameters": parameters, "runtime_context": runtime, "initial_instructions": "Research facts"}, request_id="lead")
    admitted = await store.claim_run(lead["id"], request_id="initial")
    lead_context = turn_context(admitted)

    monkeypatch.setattr(db, "get_node_parameters", AsyncMock(return_value=parameters))
    monkeypatch.setattr(db, "get_user_settings", AsyncMock(return_value=None))
    monkeypatch.setattr("core.container.container", SimpleNamespace(database=lambda: db,
        auth_service=lambda: SimpleNamespace(get_api_key=AsyncMock(return_value=None), has_valid_key=AsyncMock(return_value=True)),
        ai_service=lambda: SimpleNamespace(), workflow_service=lambda: SimpleNamespace(
            _param_resolver=SimpleNamespace(resolve=AsyncMock(side_effect=lambda parameters, *args, **kwargs: parameters)))))
    monkeypatch.setattr("services.plugin.deps.get_database", lambda: db)
    monkeypatch.setattr("core.config.Settings", lambda: SimpleNamespace(max_concurrent_subagents=3,
        max_delegation_depth=2, agent_recursion_limit=20, tool_result_max_chars=100_000))
    monkeypatch.setattr("services.llm.config.is_model_valid_for_provider", lambda *_: True)
    monkeypatch.setattr("services.llm.config.resolve_max_tokens", lambda *_: 1000)
    monkeypatch.setattr("services.llm.config.resolve_temperature", lambda *_: 0.2)
    monkeypatch.setattr("services.compaction.get_compaction_service", lambda: None)
    monkeypatch.setattr("services.employees.permissions.assert_runtime_access", AsyncMock())
    monkeypatch.setattr("services.employees.team_runtime.employee_runtime_plan", AsyncMock(return_value={"lead_node_id": "lead"}))
    monkeypatch.setattr("services.employees.team_runtime.admit_employee_runtime_job", AsyncMock())
    monkeypatch.setattr("services.plugin.edge_walker.collect_agent_connections", AsyncMock(return_value=(None, [], [], {}, None)))
    teammate = {"node_id": "worker", "node_type": "aiAgent", "label": "Research", "parameters": parameters}
    monkeypatch.setattr("services.plugin.edge_walker.collect_teammate_connections", AsyncMock(return_value=[teammate]))
    monkeypatch.setattr("services.agent_instances.runtime.wake_instances", AsyncMock())

    prepared = await prepare_agent_payload(lead_context)
    spawn = next(item for item in prepared["tools"] if item.get("agent_operation") == "spawn")
    assert spawn["definition"]["parameters"]["required"] == ["instructions"]
    assert spawn["agent_runtime"]["agent_instance_id"] == lead["id"]
    assert prepared["conversation_key"]["agent_instance_id"] == lead["id"]
    assert prepared["conversation"] == []
    assert prepared["memory_node_id"] == ""
    assert "Configured role" in prepared["system_message"]
    from services.agent_instances.tools import orchestration_prompt
    from services.agent_role import WORKER_PROMPT
    # The lead, which can assign work, reads how to; its teammates do not.
    assert orchestration_prompt() in prepared["system_message"]
    assert WORKER_PROMPT not in prepared["system_message"]
    assert prepared["employee_runtime_delivery"] is False

    result = await execute_instance_tool({"agent_tool_config": spawn, "tool_args": {"instructions": "Find cited facts"},
        "workflow_id": "wf", "execution_id": "exec", "root_execution_id": "root", "parent_node_id": "lead",
        "nodes": nodes, "edges": edges, "tool_call_id": "spawn-call"})
    assert result.get("success", True), result
    child_id, task_id = result["agent"]["id"], result["task"]["id"]
    assert child_id != lead["id"]
    await store.checkpoint(lead["id"], admitted["run_id"], messages=[*admitted["messages"],
        {"role": "assistant", "content": "Assigned research"}], expected_revision=0,
        delivery_ids=admitted["deliveries"], request_id="initial-response")
    await store.complete_run(lead["id"], admitted["run_id"], result={"response": "Assigned research"}, request_id="initial-done")
    worker = await store.claim_run(child_id, request_id="worker-run")
    worker_context = turn_context(worker)
    assert worker_context["node_id"] == "worker"
    assert worker_context["employee_job_id"] is None
    worker_prepared = await prepare_agent_payload(worker_context)
    assert worker_prepared["conversation"] == []
    assert any(item.get("agent_operation") == "send_message" for item in worker_prepared["tools"])
    # A teammate holds no spawn tool and reads where its result goes instead.
    assert not any(item.get("agent_operation") == "spawn" for item in worker_prepared["tools"])
    assert worker_prepared["system_message"].endswith(f"\n\n{WORKER_PROMPT}")
    assert orchestration_prompt() not in worker_prepared["system_message"]
    await store.checkpoint(child_id, worker["run_id"], messages=[*worker["messages"],
        {"role": "assistant", "content": "Facts with sources"}], expected_revision=0,
        delivery_ids=worker["deliveries"], request_id="worker-response")
    await store.complete_run(child_id, worker["run_id"], result={"response": "Facts with sources"}, request_id="worker-done")
    from services.temporal.agent_instance_workflow import bootstrap_instance
    from models.agent_instances import AgentDelivery, AgentInstance
    from sqlmodel import select
    prepare_again = AsyncMock(side_effect=AssertionError("Review events must not prepare another lead"))
    monkeypatch.setattr("services.temporal.agent_activities.prepare_agent_payload", prepare_again)
    event_context = {"node_id": "lead", "node_type": "ai_employee", "workflow_id": "wf", "generation": 1,
        "nodes": [*nodes, {"id": "task-event", "type": "taskTrigger"}],
        "edges": [{"source": "task-event", "target": "lead", "targetHandle": "input-task"}],
        "inputs": {"task-event": {"result": {"task_id": task_id, "status": "completed", "team_id": "team"}}}}
    for _ in range(2):
        routed = await bootstrap_instance(event_context)
        assert routed["review_event"]
        assert routed["result"]["agent_instance_id"] == lead["id"]
    stale = await bootstrap_instance({**event_context, "generation": 2})
    assert stale["result"]["status"] == "ignored_task_event"
    prepare_again.assert_not_awaited()
    async with db.get_session() as session:
        notices = (await session.execute(select(AgentDelivery).where(
            AgentDelivery.recipient_id == lead["id"], AgentDelivery.kind == "task_review"))).scalars().all()
        assert len(notices) == 1
        leads = (await session.execute(select(AgentInstance).where(AgentInstance.role == "lead"))).scalars().all()
        assert len(leads) == 1
    review = await store.claim_run(lead["id"], request_id="review")
    assert review["instance"]["id"] == lead["id"]
    assert any(task_id in message["content"] for message in review["messages"])
    assert any(message.get("content") == "Assigned research" for message in review["transcript"])
    assert not any(message.get("content") == "Facts with sources" for message in review["transcript"])


@pytest.mark.asyncio
async def test_session_programming_error_does_not_complete_or_clean_up_owner(monkeypatch):
    import services.temporal.agent_instance_workflow as module
    events = []
    async def execute(name, payload, **kwargs):
        events.append(name)
        if name == "agent.instance.claim": return claim(role="lead")
        if name == "agent.instance.admit": return {"allowed": True}
        raise AssertionError(name)
    async def start(*args, **kwargs):
        raise ValueError("workflow implementation bug")
    monkeypatch.setattr(module.workflow, "execute_activity", execute)
    monkeypatch.setattr(module.workflow, "start_child_workflow", start)
    monkeypatch.setattr(module.workflow, "info", lambda: SimpleNamespace(
        first_execution_run_id="chain", workflow_id="owner", run_id="physical"))
    owner = AgentInstanceSessionWorkflow({})
    monkeypatch.setattr(owner._control, "unregister_root", AsyncMock())
    with pytest.raises(ValueError, match="implementation bug"):
        await owner.run({"instance_id": "instance"})
    assert "agent.instance.complete" not in events
    owner._control.unregister_root.assert_not_awaited()


@pytest.mark.asyncio
@pytest.mark.parametrize("patched", [False, True])
async def test_halted_lead_uses_atomic_failure_gate(monkeypatch, patched):
    import services.temporal.agent_instance_workflow as module
    claimed = [claim(role="lead", job=True), None]
    events = []
    async def execute(name, payload, **kwargs):
        events.append((name, payload))
        if name == "agent.instance.claim": return claimed.pop(0)
        if name == "agent.instance.admit": return {"allowed": True}
        return {}
    async def start(*args, **kwargs):
        async def result():
            return {"success": False, "error": "Three invalid requests", "error_type": "agent_turn_halted"}
        return result()
    monkeypatch.setattr(module.workflow, "execute_activity", execute)
    monkeypatch.setattr(module.workflow, "start_child_workflow", start)
    monkeypatch.setattr(module.workflow, "patched", lambda _: patched)
    monkeypatch.setattr(module.workflow, "info", lambda: SimpleNamespace(
        first_execution_run_id="chain", workflow_id="owner", run_id="physical"))
    await AgentInstanceSessionWorkflow({}).run({"instance_id": "instance"})
    failed = next(payload for name, payload in events if name == "employee.job.failed")
    assert failed["failure_code"] == ("lead_turn_halted" if patched else "lead_no_assignments")
    assert failed["employee_job_id"] == "job"


@pytest.mark.asyncio
async def test_nested_payload_failure_keeps_safe_cause_and_never_claims_no_assignments(monkeypatch):
    from temporalio.exceptions import ApplicationError
    import services.temporal.agent_instance_workflow as module
    claimed = [claim(role="lead", job=True), None]
    events = []
    async def execute(name, payload, **kwargs):
        events.append((name, payload))
        if name == "agent.instance.claim": return claimed.pop(0)
        if name == "agent.instance.admit": return {"allowed": True}
        return {}
    async def start(*args, **kwargs):
        async def result():
            cause = ApplicationError("secret prompt must not leak", type="PayloadsTooLarge")
            raise ApplicationError("Child Workflow execution failed", type="Wrapper") from cause
        return result()
    monkeypatch.setattr(module.workflow, "execute_activity", execute)
    monkeypatch.setattr(module.workflow, "start_child_workflow", start)
    monkeypatch.setattr(module.workflow, "patched", lambda _: True)
    monkeypatch.setattr(module.workflow, "info", lambda: SimpleNamespace(first_execution_run_id="chain", workflow_id="owner", run_id="physical"))
    result = await AgentInstanceSessionWorkflow({}).run({"instance_id": "instance"})
    assert result["error_type"] == "lead_payload_too_large"
    completed = next(payload for name, payload in events if name == "agent.instance.complete")
    assert "size limit" in completed["error"] and "secret" not in completed["error"]
    failed = next(payload for name, payload in events if name == "employee.job.failed")
    assert failed["failure_code"] == "lead_payload_too_large"
    assert "correction_count" not in failed


@pytest.mark.asyncio
@pytest.mark.parametrize("role,job", [("teammate", False), ("lead", False)])
async def test_unmanaged_and_teammate_failures_are_not_misclassified_as_employee_lead(monkeypatch, role, job):
    from temporalio.exceptions import ApplicationError
    import services.temporal.agent_instance_workflow as module
    claimed = [claim(role=role, job=job), None]
    events = []
    async def execute(name, payload, **kwargs):
        events.append((name, payload))
        if name == "agent.instance.claim": return claimed.pop(0)
        if name == "agent.instance.admit": return {"allowed": True}
        return {}
    async def start(*args, **kwargs):
        async def result():
            raise ApplicationError("Specialist execution failed", type="PayloadsTooLarge")
        return result()
    monkeypatch.setattr(module.workflow, "execute_activity", execute)
    monkeypatch.setattr(module.workflow, "start_activity", lambda name, payload, **kwargs: __import__("asyncio").create_task(execute(name, payload, **kwargs)))
    monkeypatch.setattr(module.workflow, "start_child_workflow", start)
    monkeypatch.setattr(module.workflow, "patched", lambda _: pytest.fail("Unmanaged failures must not enter the employee failure patch"))
    monkeypatch.setattr(module.workflow, "info", lambda: SimpleNamespace(first_execution_run_id="chain", workflow_id="owner", run_id="physical"))
    result = await AgentInstanceSessionWorkflow({}).run({"instance_id": "instance"})
    assert "team lead" not in result["error"] and "error_type" not in result
    assert not any(name == "employee.job.failed" for name, _ in events)


WAIT_MARKER = "agent-instance-wait-signal-v1"


@pytest.mark.asyncio
@pytest.mark.parametrize("shape", ["signal", "timer", "wake-during-read", "polled"])
async def test_native_wait_releases_capacity_and_returns_fresh_state(monkeypatch, real_database, shape):
    """A wait on teammates holds no permit, and the model reads the teammates'
    state as it is after the wait. A run that took the marker waits once on a
    wake Signal or its timer and reads again; a history recorded without the
    marker keeps its one-second polls."""
    import asyncio
    from datetime import timedelta

    import services.temporal.agent_workflow as module
    from tests.temporal.test_agent_workflow_pressure import _payload, _tool, _tool_turn, _final
    tool = {**_tool("wait_for_agents", "taskManager", "manager"),
        "agent_operation": "wait_for_agents", "execution_traits": ["waits_for_child"]}
    payload = _payload(tools=[tool], user_prompt="", agent_instance_id="instance", agent_run_id="run", max_concurrent_subagents=1)
    state = {"permit": True, "model": 0, "wait": 0, "admit": 0, "timed_waits": 0, "polls": 0, "child_finished": False}
    agent = module.AgentWorkflow()
    assert await real_database.acquire_subagent_permit("execution", "only-permit", 1)
    async def execute(name, arg=None, *, args=None, **kwargs):
        data = arg if arg is not None else (args or [{}])[0]
        if name == "agent.prepare_payload": return payload
        if name == "agent.instance.drain": return {"messages": [], "deliveries": []}
        if name == "agent.instance.admit":
            state["admit"] += 1
            return {"allowed": True}
        if name == "agent.execute_llm_step":
            assert state["permit"], "Model resumed without its root permit"
            state["model"] += 1
            return _tool_turn((f"wait-call-{state['model']}", "wait_for_agents")) if state["model"] <= 2 else _final()
        if name == "agent.release_subagent_permit":
            await real_database.release_subagent_permit(data["root_execution_id"], data["permit_id"])
            state["permit"] = False
            return {}
        if name == "agent.acquire_subagent_permit":
            assert state["child_finished"]
            assert data["lease_version"] == 2
            lease_id = f"fresh-{kwargs['activity_id']}"
            assert await real_database.acquire_subagent_permit(data["root_execution_id"], lease_id, data["limit"]), "A released lease was reused or the previous lease leaked"
            state["permit"] = True
            return {"lease_id": lease_id}
        if name == "agent.instance.tool":
            assert not state["permit"], "Waiting parent retained the only root permit"
            state["wait"] += 1
            if shape == "wake-during-read" and state["wait"] == 1:
                # The teammate finishes after this read saw it running and
                # before the turn starts to wait.
                agent.wake()
            return {"status": "idle" if state["child_finished"] else "pending", "agents": [], "timeout_seconds": 30}
        if name == "agent.instance.checkpoint": return {"revision": data["expected_revision"] + 1}
        if name in {"agent.broadcast_progress", "agent.skill.clear", "agent.store_output"}: return {}
        raise AssertionError(name)
    async def sleep(*args):
        assert shape == "polled", "A run that took the marker does not poll"
        assert not state["permit"]
        state["polls"] += 1
        state["child_finished"] = True
    async def wait_condition(woken, *, timeout=None, **_):
        if timeout is None:
            return
        assert shape != "polled", "A history recorded with polls replays them"
        assert not state["permit"]
        assert timeout == timedelta(seconds=30)
        state["timed_waits"] += 1
        state["child_finished"] = True
        if shape == "wake-during-read":
            assert woken(), "A wake that arrived during the read was lost"
            return
        assert not woken()
        if shape == "timer":
            raise asyncio.TimeoutError
        agent.wake()
        assert woken()
    monkeypatch.setattr(module.workflow, "execute_activity", execute)
    monkeypatch.setattr(module.workflow, "sleep", sleep)
    monkeypatch.setattr(module.workflow, "wait_condition", wait_condition)
    monkeypatch.setattr(module.workflow, "info", lambda: SimpleNamespace(workflow_id="workflow-run", run_id="run-id"))
    monkeypatch.setattr(module.workflow, "patched", lambda patch: shape != "polled" or patch != WAIT_MARKER)
    monkeypatch.setattr(module.workflow, "logger", MagicMock())
    monkeypatch.setattr(module, "get_node_class", lambda _: None)
    result = await agent.run({"node_id": "agent-1", "execution_id": "execution",
        "agent_instance_id": "instance", "agent_run_id": "run", "team_permit_id": "only-permit"})
    assert result["success"]
    # First call: pending, the wait, then idle. Second call: idle at once.
    assert state["wait"] == 3
    assert state["model"] == 3
    if shape == "polled":
        assert (state["polls"], state["timed_waits"], state["admit"]) == (1, 0, 2)
    else:
        # Each read goes through admission again; the recorded loop did not.
        assert (state["polls"], state["timed_waits"], state["admit"]) == (0, 1, 3)
    assert await real_database.acquire_subagent_permit("execution", "after-completion", 1), "Final physical lease was not released"


@pytest.mark.asyncio
@pytest.mark.parametrize("answer", [
    {"status": "idle", "agents": [], "timeout_seconds": 30},
    {"status": "pending", "agents": [], "timeout_seconds": 0},
    {"status": "pending", "agents": []},
    {"success": False, "error_type": "invalid_tool_input", "error": "timeout_seconds"},
])
async def test_native_wait_reads_once_when_there_is_nothing_to_wait_for(monkeypatch, answer):
    """No timer and no second read for teammates that are already idle, a wait
    of zero seconds, an answer without a time, or a refused call."""
    import services.temporal.agent_workflow as module
    from tests.temporal.test_agent_workflow_pressure import _payload, _tool, _tool_turn, _final
    tool = {**_tool("wait_for_agents", "taskManager", "manager"),
        "agent_operation": "wait_for_agents", "execution_traits": ["waits_for_child"]}
    payload = _payload(tools=[tool], user_prompt="", agent_instance_id="instance", agent_run_id="run")
    reads = []
    async def execute(name, arg=None, *, args=None, **kwargs):
        data = arg if arg is not None else (args or [{}])[0]
        if name == "agent.prepare_payload": return payload
        if name == "agent.instance.drain": return {"messages": [], "deliveries": []}
        if name == "agent.instance.admit": return {"allowed": True}
        if name == "agent.execute_llm_step":
            return _final() if reads else _tool_turn(("wait-call", "wait_for_agents"))
        if name == "agent.instance.tool":
            reads.append(kwargs["activity_id"])
            return dict(answer)
        if name == "agent.instance.checkpoint": return {"revision": data["expected_revision"] + 1}
        if name in {"agent.broadcast_progress", "agent.skill.clear", "agent.store_output"}: return {}
        raise AssertionError(name)
    async def wait_condition(woken, *, timeout=None, **_):
        assert timeout is None, "Nothing to wait for"
    monkeypatch.setattr(module.workflow, "execute_activity", execute)
    monkeypatch.setattr(module.workflow, "wait_condition", wait_condition)
    monkeypatch.setattr(module.workflow, "info", lambda: SimpleNamespace(workflow_id="workflow-run", run_id="run-id"))
    monkeypatch.setattr(module.workflow, "patched", lambda _: True)
    monkeypatch.setattr(module.workflow, "logger", MagicMock())
    monkeypatch.setattr(module, "get_node_class", lambda _: None)
    result = await module.AgentWorkflow().run({"node_id": "agent-1", "execution_id": "execution",
        "agent_instance_id": "instance", "agent_run_id": "run"})
    assert result["success"]
    assert len(reads) == 1 and not reads[0].endswith("-wait-1")


@pytest.mark.asyncio
async def test_pi_parks_only_driver_slot_before_instance_wait():
    from services.temporal.pi_workflow import PiCodingAgentWorkflow
    value = PiCodingAgentWorkflow({})
    value._pi_ready = True
    value._stop_driver = AsyncMock()
    await value._before_runtime_tool_batch([{"name": "wait_for_agents", "id": "wait-call"}],
        [{"name": "wait_for_agents", "execution_traits": ["waits_for_child"]}])
    value._stop_driver.assert_awaited_once()
    assert value._pi_detached


@pytest.mark.asyncio
async def test_reconciler_only_releases_confirmed_terminal_owner():
    from services.agent_instances.runtime import _recover_missing_owner
    from temporalio.client import WorkflowExecutionStatus
    store = SimpleNamespace(database=object(), get_run=AsyncMock(return_value={
        "id": "run", "instance_id": "instance", "temporal_workflow_id": "agent-instance:instance", "temporal_run_id": "exact-run",
        "input_snapshot": {"instance": {"config": {"template": {"node_type": "rlm_agent"}}}}}),
        complete_run=AsyncMock(return_value={}), fence_orphan_run=AsyncMock())
    handle = SimpleNamespace(describe=AsyncMock(return_value=SimpleNamespace(status=WorkflowExecutionStatus.RUNNING)))
    client = SimpleNamespace(get_workflow_handle=MagicMock(return_value=handle))
    instance = {"id": "instance", "active_run_id": "run"}
    assert not await _recover_missing_owner(store, instance, client)
    store.complete_run.assert_not_awaited()
    store.fence_orphan_run.assert_not_awaited()
    handle.describe.return_value = SimpleNamespace(status=WorkflowExecutionStatus.TERMINATED)
    assert await _recover_missing_owner(store, instance, client)
    client.get_workflow_handle.assert_called_with("agent-instance:instance", run_id="exact-run")
    store.complete_run.assert_awaited_once_with("instance", "run", error="interrupted", request_id="reconciled-stop:run")
    store.fence_orphan_run.assert_awaited_once_with("instance", "run")


@pytest.mark.asyncio
async def test_unrelated_tool_errors_do_not_spend_orchestration_budget(monkeypatch):
    import services.temporal.agent_workflow as module
    from tests.temporal.test_agent_workflow_pressure import _payload, _tool, _tool_turn, _final
    payload = _payload(tools=[_tool("scrape", "tikhubAction", "scraper")], user_prompt="",
        agent_instance_id="instance", agent_run_id="run")
    model_requests = 0
    async def execute(name, arg=None, *, args=None, **kwargs):
        nonlocal model_requests
        data = arg if arg is not None else (args or [{}])[0]
        if name == "agent.prepare_payload": return payload
        if name == "agent.instance.drain": return {"messages": [], "deliveries": []}
        if name == "agent.instance.admit": return {"allowed": True}
        if name == "agent.execute_llm_step":
            model_requests += 1
            return _tool_turn(*[(f"call-{index}", "scrape") for index in range(4)]) if model_requests == 1 else _final()
        if name == "node.tikhubAction.v1":
            assert data["agent_instance_id"] == "instance"
            assert data["agent_run_id"] == "run"
            assert data["task_attempt"] == 4
            return {"success": False, "error_type": "invalid_tool_input", "error": "URL missing"}
        if name == "agent.instance.checkpoint": return {"revision": data["expected_revision"] + 1}
        if name in {"agent.broadcast_progress", "agent.skill.clear", "agent.store_output"}: return {}
        raise AssertionError(name)
    monkeypatch.setattr(module.workflow, "execute_activity", execute)
    monkeypatch.setattr(module.workflow, "info", lambda: SimpleNamespace(workflow_id="workflow-run", run_id="run-id"))
    monkeypatch.setattr(module.workflow, "patched", lambda _: True)
    monkeypatch.setattr(module.workflow, "logger", MagicMock())
    monkeypatch.setattr(module, "get_node_class", lambda _: None)
    result = await module.AgentWorkflow().run({"node_id": "agent-1", "execution_id": "execution",
        "agent_instance_id": "instance", "agent_run_id": "run", "task_attempt": 4})
    assert result["success"]
    assert model_requests == 2


@pytest.mark.asyncio
async def test_opaque_activity_forwards_scope_and_waits_for_cancelled_provider_drain(monkeypatch):
    import asyncio
    import services.temporal.agent_instance_workflow as module
    started, cancelled, drained = asyncio.Event(), asyncio.Event(), asyncio.Event()
    async def execute_node(**kwargs):
        assert kwargs["extras"]["agent_instance_id"] == "instance"
        assert kwargs["extras"]["agent_run_id"] == "r1"
        assert kwargs["extras"]["agent_delivery_ids"] == ["delivery-r1"]
        started.set()
        try:
            await asyncio.Event().wait()
        except asyncio.CancelledError:
            cancelled.set()
            await drained.wait()
            raise
    monkeypatch.setattr("core.container.container", SimpleNamespace(
        workflow_service=lambda: SimpleNamespace(execute_node=execute_node)))
    monkeypatch.setattr(module, "admit_instance_operation", AsyncMock(return_value={"allowed": True}))
    monkeypatch.setattr(module.activity, "heartbeat", lambda *args: None)
    task = asyncio.create_task(module.execute_instance_node(claim(node_type="rlm_agent")["context"]))
    await started.wait()
    task.cancel()
    await cancelled.wait()
    assert not task.done(), "Instance owner acknowledged stop before provider effects drained"
    task.cancel()  # repeated cancellation cannot detach the real executor
    await asyncio.sleep(0)
    assert not task.done()
    drained.set()
    with pytest.raises(asyncio.CancelledError):
        await task


@pytest.mark.asyncio
async def test_stop_hint_does_not_cancel_newer_or_still_admitted_run(monkeypatch):
    import asyncio
    import services.temporal.agent_instance_workflow as module
    owner = AgentInstanceSessionWorkflow({})
    owner._instance_id, owner._current_run_id = "instance", "new-run"
    handle = asyncio.get_running_loop().create_future()
    owner._current_handle = handle
    monkeypatch.setattr(module.workflow, "execute_activity", AsyncMock(return_value={"allowed": True}))
    await owner.stop_current({})
    assert not handle.cancelled()
    old_handle = handle
    async def replaced(*args, **kwargs):
        owner._current_run_id = "newer-run"
        owner._current_handle = asyncio.get_running_loop().create_future()
        return {"allowed": False}
    monkeypatch.setattr(module.workflow, "execute_activity", replaced)
    await owner.stop_current({})
    assert not old_handle.cancelled()
    assert not owner._current_handle.cancelled()
    monkeypatch.setattr(module.workflow, "execute_activity", AsyncMock(return_value={"allowed": False}))
    await owner.stop_current({})
    assert owner._current_handle.cancelled()


@pytest.mark.asyncio
async def test_admission_rejects_draining_or_fenced_executor(monkeypatch):
    import services.temporal.agent_instance_workflow as module
    store = SimpleNamespace(admission_state=AsyncMock(return_value={"reason": "stale_run"}))
    monkeypatch.setattr(module, "_store", lambda: store)
    assert not (await module.admit_instance_operation({"instance_id": "instance", "run_id": "run"}))["allowed"]
    assert (await module.drain_instance({"instance_id": "instance", "run_id": "run"}))["halted"]


@pytest.mark.asyncio
async def test_stop_agent_drains_pending_child_start_without_generation_resume(monkeypatch):
    import asyncio
    from contextlib import asynccontextmanager
    import services.temporal.agent_instance_workflow as module
    entered = asyncio.Event()
    never_resumed = asyncio.Event()
    claimed = [claim(), None]
    events = []
    allowed = True
    async def execute(name, payload, **kwargs):
        events.append((name, payload))
        if name == "agent.instance.claim": return claimed.pop(0)
        if name == "agent.instance.admit": return {"allowed": allowed}
        if name == "agent.acquire_subagent_permit": return {"lease_id": "initial-physical-lease"}
        return {}
    @asynccontextmanager
    async def stopped_child_gate():
        entered.set()
        await never_resumed.wait()
        yield
    monkeypatch.setattr(module.workflow, "execute_activity", execute)
    monkeypatch.setattr(module.workflow, "start_activity", lambda name, payload, **kwargs:
        asyncio.create_task(execute(name, payload, **kwargs)))
    child_start = AsyncMock()
    monkeypatch.setattr(module.workflow, "start_child_workflow", child_start)
    monkeypatch.setattr(module.workflow, "info", lambda: SimpleNamespace(
        first_execution_run_id="chain", workflow_id="owner", run_id="physical"))
    owner = AgentInstanceSessionWorkflow({})
    monkeypatch.setattr(owner._control, "child_start", stopped_child_gate)
    running = asyncio.create_task(owner.run({"instance_id": "instance"}))
    await entered.wait()
    allowed = False  # committed stop_agent fence
    await owner.stop_current({})
    result = await asyncio.wait_for(running, timeout=1)
    assert not result["success"]
    assert not never_resumed.is_set()
    child_start.assert_not_awaited()
    assert next(payload for name, payload in events if name == "agent.instance.complete")["error"] == "interrupted"
    assert next(payload for name, payload in events if name == "agent.release_subagent_permit")["permit_id"] == "initial-physical-lease"


@pytest.mark.asyncio
@pytest.mark.parametrize("completed_before_recovery", [False, True])
async def test_terminal_owner_permit_recovery_waits_for_child_and_fences_late_acquire(monkeypatch, real_database, completed_before_recovery):
    from models.database import AgentTeam, TeamMember
    from services.agent_instances.service import AgentInstanceService
    from services.agent_instances.runtime import _recover_missing_owner, _retire_terminal_run_permits
    from temporalio.client import WorkflowExecutionStatus as Status
    db = real_database
    async with db.reserved_session() as session:
        session.add(AgentTeam(id="permit-team", workflow_id="wf", team_lead_node_id="lead", execution_id="exec"))
        session.add(TeamMember(team_id="permit-team", agent_node_id="lead", agent_type="aiAgent", role="team_lead"))
        await session.commit()
    scope = {"workflow_id": "wf", "generation": 1, "team_id": "permit-team", "job_id": "job",
        "execution_id": "exec", "root_execution_id": "root", "lead_node_id": "lead"}
    store = AgentInstanceService(db)
    instance = await store.ensure_lead(scope=scope, template={"node_id": "lead", "node_type": "aiAgent",
        "parameters": {}, "initial_instructions": "Work"}, request_id="initial")
    admitted = await store.claim_run(instance["id"], request_id="run", workflow_id="session-owner", workflow_run_id="owner-physical")
    run_id = admitted["run_id"]
    child_id = f"agent-instance-run:{run_id}"
    import services.temporal.agent_activities as activities
    async def acquire_with_provenance(root_id, lease_id, limit):
        recorded = await store.get_run(instance["id"], run_id)
        assert any(lease["lease_id"] == lease_id for lease in recorded["permit_leases"]), "Capacity acquired before recovery provenance was durable"
        return await db.acquire_subagent_permit(root_id, lease_id, limit)
    monkeypatch.setattr("services.agent_team.get_agent_team_service", lambda: SimpleNamespace(
        database=db, acquire_subagent_permit=acquire_with_provenance, release_subagent_permit=db.release_subagent_permit))
    monkeypatch.setattr(activities.activity, "info", lambda: SimpleNamespace(
        workflow_id="session-owner", workflow_run_id="owner-physical", activity_id="acquire-first", attempt=1))
    acquired = await activities.acquire_subagent_permit({"agent_instance_id": instance["id"], "agent_run_id": run_id,
        "root_execution_id": "root", "permit_id": run_id, "lease_version": 2, "limit": 1})
    assert acquired["lease_id"].startswith("subagent-lease-v2-")
    # A process can fail after reserving provenance but before capacity is acquired.
    await store.record_run_permit(instance["id"], run_id, lease={"lease_id": "not-yet-acquired",
        "root_execution_id": "root", "workflow_id": child_id, "workflow_run_id": "child-physical"})
    if completed_before_recovery:
        await store.checkpoint(instance["id"], run_id, messages=[*admitted["messages"], {"role": "assistant", "content": "Done"}],
            expected_revision=0, delivery_ids=admitted["deliveries"], request_id="response")
        await store.complete_run(instance["id"], run_id, result={"response": "Done"}, request_id="completed-before-cleanup")
    states = {"session-owner": Status.RUNNING, child_id: Status.RUNNING}
    handles = {}
    def get_handle(identity, **kwargs):
        if identity == "session-owner": assert kwargs.get("run_id") == "owner-physical"
        if identity not in handles:
            async def describe(): return SimpleNamespace(status=states[identity])
            handles[identity] = SimpleNamespace(describe=describe, cancel=AsyncMock())
        return handles[identity]
    client = SimpleNamespace(get_workflow_handle=get_handle)
    async def recover():
        if completed_before_recovery:
            pending = await store.list_pending_permit_runs()
            assert len(pending) == 1
            return await _retire_terminal_run_permits(store, pending[0], client)
        return await _recover_missing_owner(store, await store.get_instance(instance["id"]), client)
    assert not await recover()  # exact session is still running
    states["session-owner"] = Status.TERMINATED
    assert not await recover()  # its independent native child is still running
    assert not await db.acquire_subagent_permit("root", "probe", 1)
    if not completed_before_recovery:
        handles[child_id].cancel.assert_awaited_once()
        assert instance["id"] in await store.list_stopping()
    states[child_id] = Status.COMPLETED
    assert await recover()
    assert not await store.list_pending_permit_runs()
    assert await db.acquire_subagent_permit("root", "probe", 1)
    await db.release_subagent_permit("root", "probe")
    assert not await db.acquire_subagent_permit("root", "not-yet-acquired", 1), "Late executor recreated an orphan reservation"


@pytest.mark.asyncio
async def test_permit_recovery_scan_rotates_without_rewriting_creation_time(real_database):
    from datetime import datetime, timezone
    from models.agent_instances import AgentRun
    from services.agent_instances.service import AgentInstanceService
    async with real_database.reserved_session() as session:
        for suffix in ("a", "b"):
            session.add(AgentRun(id=f"run-{suffix}", instance_id=f"instance-{suffix}", request_id="request",
                fence=1, status="completed", permits_pending=True, created_at=datetime(2000, 1, 1, tzinfo=timezone.utc)))
        await session.commit()
    store = AgentInstanceService(real_database)
    visits = [await store.list_pending_permit_runs(limit=1) for _ in range(3)]
    assert [batch[0]["id"] for batch in visits] == ["run-a", "run-b", "run-a"]
    assert all(batch[0]["created_at"].startswith("2000-01-01") for batch in visits)


async def test_a_claim_settled_by_review_auto_accept_runs_no_turn(monkeypatch):
    """agent_instances/auto_review.py settles a review inside the claim; the
    loop schedules no permit, admission, child or completion for it."""
    import services.temporal.agent_instance_workflow as module
    settled = {"run_id": "r1", "instance": claim()["instance"], "status": "completed",
               "result": {"response": "Gather evidence:\nThe retained evidence."}}
    claimed = [settled, None]
    names = []

    async def execute(name, payload, **kwargs):
        names.append(name)
        return claimed.pop(0) if name == "agent.instance.claim" else {}

    async def start(*args, **kwargs):
        raise AssertionError("a settled claim must start no child")

    monkeypatch.setattr(module.workflow, "execute_activity", execute)
    monkeypatch.setattr(module.workflow, "start_activity", lambda *args, **kwargs: (_ for _ in ()).throw(AssertionError("no permit")))
    monkeypatch.setattr(module.workflow, "start_child_workflow", start)
    monkeypatch.setattr(module.workflow, "info", lambda: SimpleNamespace(first_execution_run_id="owner-chain", workflow_id="owner", run_id="physical-run"))

    result = await AgentInstanceSessionWorkflow({}).run({"instance_id": "instance"})

    assert result == {"success": True, "result": settled["result"], "error": None}
    assert names == ["agent.instance.claim", "agent.instance.claim"]


@pytest.fixture
def claim_activity(monkeypatch):
    """The claim activity over a store that claims a fresh review, with the
    post-commit wake and task event recorded."""
    import services.agent_instances.runtime as runtime
    import services.temporal.agent_instance_workflow as module
    fresh = claim()
    fresh.pop("context")
    store = SimpleNamespace(claim_run=AsyncMock(return_value=fresh))
    monkeypatch.setattr(module, "_store", lambda: store)
    monkeypatch.setattr(module, "_notify_instance", AsyncMock())
    state = SimpleNamespace(module=module, store=store, claim=fresh, woke=AsyncMock(), published=AsyncMock())
    monkeypatch.setattr(runtime, "wake_instances", state.woke)
    monkeypatch.setattr(runtime, "publish_task_event", state.published)
    return state


async def test_the_claim_activity_hands_a_settled_review_on(monkeypatch, claim_activity):
    import services.agent_instances.auto_review as auto_review
    receipt = {"status": "completed", "result": {"response": "done"}, "instance_wake": ["chat"]}
    monkeypatch.setattr(auto_review, "settle", AsyncMock(return_value=receipt))

    result = await claim_activity.module.claim_instance({"instance_id": "instance", "request_id": "r"})

    assert result == {"run_id": "r1", "instance": claim_activity.claim["instance"], "status": "completed",
                      "result": {"response": "done"}}
    claim_activity.woke.assert_awaited_once_with(receipt)
    claim_activity.published.assert_awaited_once_with(claim_activity.store, receipt)


async def test_a_failed_auto_accept_leaves_the_turn_to_the_reviewer(monkeypatch, claim_activity):
    import services.agent_instances.auto_review as auto_review
    monkeypatch.setattr(auto_review, "settle", AsyncMock(side_effect=RuntimeError("a bug")))

    result = await claim_activity.module.claim_instance({"instance_id": "instance", "request_id": "r"})

    assert result["run_id"] == "r1" and "status" not in result and result["context"]
    claim_activity.woke.assert_not_awaited()


@pytest.mark.asyncio
async def test_each_firing_of_a_trigger_wired_into_a_lead_reaches_the_one_lead(monkeypatch, real_database):
    """The lead of a team with no employee job is found by its generation, so
    every chat message is the same row. The run that asks names the firing."""
    import dataclasses
    from temporalio.testing import ActivityEnvironment
    from sqlmodel import select
    from models.agent_instances import AgentDelivery, AgentInstance
    from models.database import AgentTeam, TeamMember
    from services.agent_instances.service import AgentInstanceService
    from services.temporal.agent_instance_workflow import (
        bootstrap_instance, checkpoint_instance, claim_instance, complete_instance)
    db = real_database
    store = AgentInstanceService(db)
    async with db.reserved_session() as session:
        session.add(AgentTeam(id="team", workflow_id="wf", team_lead_node_id="lead", execution_id="wf:execution:1"))
        session.add(TeamMember(team_id="team", agent_node_id="lead", agent_type="ai_employee", role="team_lead"))
        session.add(TeamMember(team_id="team", agent_node_id="worker", agent_type="aiAgent", role="teammate"))
        await session.commit()
    monkeypatch.setattr("core.container.container", SimpleNamespace(database=lambda: db))
    monkeypatch.setattr("services.agent_instances.runtime.wake_instances", AsyncMock())
    message = {"text": ""}
    async def prepared(context):
        return {"team_id": "team", "user_prompt": message["text"], "parameter_snapshot": {"lead": {"prompt": message["text"]}}}
    monkeypatch.setattr("services.temporal.agent_activities.prepare_agent_payload", prepared)
    # Every firing of a generation carries the generation's execution id.
    context = {"node_id": "lead", "node_type": "ai_employee", "workflow_id": "wf", "generation": 1,
               "execution_id": "wf:execution:1", "root_execution_id": "wf:execution:1", "user_id": "owner",
               "nodes": [{"id": "lead", "type": "ai_employee", "data": {}}], "edges": []}

    async def firing(run, text):
        message["text"] = text
        env = ActivityEnvironment()
        env.info = dataclasses.replace(env.info, workflow_id=f"{run}-agent-lead")
        return await env.run(bootstrap_instance, {**context, "outputs": {"chat": {"message": text}}})

    async def answer(instance_id, key, text):
        """The lead's turn: read the inbox, answer, and finish with no open task."""
        turn = await claim_instance({"instance_id": instance_id, "request_id": key})
        context = turn["context"]
        await checkpoint_instance({"instance_id": instance_id, "run_id": turn["run_id"], "request_id": "answer",
            "messages": [*context["agent_initial_transcript"], *context["agent_input_messages"], {"role": "assistant", "content": text}],
            "expected_revision": context["agent_transcript_revision"], "delivery_ids": context["agent_delivery_ids"]})
        async with db.reserved_session() as session:  # what agent.finalize_team records
            (await session.get(AgentTeam, "team")).status = "completed"
            await session.commit()
        await complete_instance({"instance_id": instance_id, "run_id": turn["run_id"], "result": {"response": text},
                                 "request_id": f"complete:{turn['run_id']}"})
        return context

    first = await firing("chat-r_1", "First message")
    retried = await firing("chat-r_1", "First message")
    lead = first["instance_id"]
    assert first["applicable"] and retried["instance_id"] == lead
    opening = await answer(lead, "session-1:0", "First answer")
    assert [item["content"] for item in opening["agent_input_messages"]] == ["[handoff]\nFirst message"]
    assert (await store.get_instance(lead))["halt_reason"] == "job_delivered"

    second = await firing("chat-r_2", "Second message")
    assert second["applicable"] and second["instance_id"] == lead
    # Each firing names its own input, which dispatch_wait follows to its answer.
    assert first["delivery_id"] == retried["delivery_id"] != second["delivery_id"]
    assert await store.input_outcome(first["delivery_id"]) == {"success": True, "result": {"response": "First answer"}}
    assert await store.input_outcome(second["delivery_id"]) is None
    following = await answer(lead, "session-2:0", "Second answer")

    # The same lead reads the second message with the first exchange behind it,
    # and works from the inputs of the firing it was last handed.
    assert [item["content"] for item in following["agent_input_messages"]] == ["[handoff]\nSecond message"]
    assert [item["content"] for item in following["agent_initial_transcript"]] == ["[handoff]\nFirst message", "First answer"]
    assert following["outputs"] == {"chat": {"message": "Second message"}}
    assert following["node_data"] == {"prompt": "Second message"}
    async with db.get_session() as session:
        assert len((await session.execute(select(AgentInstance))).scalars().all()) == 1
        rows = (await session.execute(select(AgentDelivery).order_by(AgentDelivery.sequence))).scalars().all()
    assert [(row.kind, row.content, row.state) for row in rows] == [
        ("handoff", "First message", "consumed"), ("handoff", "Second message", "consumed")]
    assert (await store.get_instance(lead))["state"] == "closed"


@pytest.mark.asyncio
async def test_two_firings_that_reach_a_busy_lead_are_answered_one_per_turn(monkeypatch, real_database):
    """Firings queued together are read one per turn. A turn reads its own
    firing's message, answers that firing's chat run, and reads no other
    firing's message while it runs, so no two firings share an answer."""
    import dataclasses
    from temporalio.testing import ActivityEnvironment
    from models.database import AgentTeam, TeamMember
    from services.agent_instances.service import AgentInstanceService
    from services.temporal.agent_instance_workflow import (
        bootstrap_instance, checkpoint_instance, claim_instance, complete_instance)
    db = real_database
    store = AgentInstanceService(db)
    async with db.reserved_session() as session:
        session.add(AgentTeam(id="team", workflow_id="wf", team_lead_node_id="lead", execution_id="wf:execution:1"))
        session.add(TeamMember(team_id="team", agent_node_id="lead", agent_type="ai_employee", role="team_lead"))
        await session.commit()
    monkeypatch.setattr("core.container.container", SimpleNamespace(database=lambda: db))
    monkeypatch.setattr("services.agent_instances.runtime.wake_instances", AsyncMock())

    async def prepared(context):
        return {"team_id": "team", "user_prompt": context["outputs"]["chat"]["message"], "parameter_snapshot": {"lead": {}}}
    monkeypatch.setattr("services.temporal.agent_activities.prepare_agent_payload", prepared)
    base = {"node_id": "lead", "node_type": "ai_employee", "workflow_id": "wf", "generation": 1,
            "execution_id": "wf:execution:1", "root_execution_id": "wf:execution:1", "user_id": "owner",
            "nodes": [{"id": "lead", "type": "ai_employee", "data": {}}], "edges": []}

    async def firing(run, text):
        env = ActivityEnvironment()
        env.info = dataclasses.replace(env.info, workflow_id=f"chat-{run}-agent-lead")
        return await env.run(bootstrap_instance, {**base, "outputs": {"chat": {"message": text}},
                                                  "run_scope": {"run_id": run, "session_id": "wf"}})

    async def answer(turn, text):
        context = turn["context"]
        await checkpoint_instance({"instance_id": lead, "run_id": turn["run_id"], "request_id": "answer",
            "messages": [*context["agent_initial_transcript"], *context["agent_input_messages"], {"role": "assistant", "content": text}],
            "expected_revision": context["agent_transcript_revision"], "delivery_ids": context["agent_delivery_ids"]})
        async with db.reserved_session() as session:  # what agent.finalize_team records
            (await session.get(AgentTeam, "team")).status = "completed"
            await session.commit()
        await complete_instance({"instance_id": lead, "run_id": turn["run_id"], "result": {"response": text},
                                 "request_id": f"complete:{turn['run_id']}"})

    first = await firing("r_1", "First message")
    second = await firing("r_2", "Second message")
    lead = first["instance_id"]

    opening = await claim_instance({"instance_id": lead, "request_id": "session:0"})
    assert [item["content"] for item in opening["context"]["agent_input_messages"]] == ["[handoff]\nFirst message"]
    assert opening["context"]["run_scope"] == {"run_id": "r_1", "session_id": "wf"}
    assert (await store.drain_messages(lead, opening["run_id"], request_id="boundary:1"))["messages"] == []
    await answer(opening, "First answer")

    # The queued firing keeps the lead working rather than retired.
    assert (await store.get_instance(lead))["state"] != "closed"
    following = await claim_instance({"instance_id": lead, "request_id": "session:1"})
    assert [item["content"] for item in following["context"]["agent_input_messages"]] == ["[handoff]\nSecond message"]
    assert following["context"]["run_scope"] == {"run_id": "r_2", "session_id": "wf"}
    await answer(following, "Second answer")

    assert await store.input_outcome(first["delivery_id"]) == {"success": True, "result": {"response": "First answer"}}
    assert await store.input_outcome(second["delivery_id"]) == {"success": True, "result": {"response": "Second answer"}}


@pytest.mark.asyncio
async def test_a_firing_is_answered_from_its_own_turn_not_the_sessions_last(monkeypatch):
    """The session runs every turn it can before it ends; a firing whose turn
    came first still gets its own answer."""
    from services.temporal import agent_instance_workflow as module

    class Session:
        async def result(self):
            return {"success": True, "result": {"response": "Second answer"}}

    looked = []
    async def firing_outcome(payload):
        # Unread when the firing starts waiting; read by the session's first turn.
        looked.append(payload["delivery_id"])
        if len(looked) == 1:
            return None
        return {"success": True, "result": {"response": "First answer"}, "instance_managed": True}
    wake = AsyncMock(return_value=Session())
    monkeypatch.setattr(module, "_firing_outcome", firing_outcome)
    monkeypatch.setattr("services.agent_instances.runtime.wake_instance", wake)
    monkeypatch.setattr(module.activity, "heartbeat", lambda *args: None)

    answered = await module.dispatch_wait({"instance_id": "lead", "delivery_id": "first"})

    assert answered == {"success": True, "result": {"response": "First answer"}, "instance_managed": True}
    assert looked == ["first", "first"] and wake.await_count == 1


@pytest.mark.asyncio
async def test_a_task_completed_run_reports_for_a_lead_that_answered_first(monkeypatch, real_database):
    """The AI Employee answers its Talk message after assigning the work. When
    the work is submitted its task event is published, and the run its Task
    Completed trigger starts is handed the review notice of that submission,
    which dispatch_wait follows to the turn that reads it. Each run holds only
    its own trigger's part of the graph, as a deployed run does."""
    import dataclasses
    from temporalio.testing import ActivityEnvironment
    from models.database import AgentTeam, TeamMember, WorkflowControlExecution
    from services.agent_instances.service import AgentInstanceService
    from services.temporal.agent_instance_workflow import (
        bootstrap_instance, checkpoint_instance, claim_instance, complete_instance, dispatch_wait)
    from services.temporal.trigger_listener_workflow import _build_run_graph
    db = real_database
    store = AgentInstanceService(db)
    nodes = [{"id": "lead", "type": "ai_employee", "data": {}}, {"id": "orch", "type": "orchestrator_agent", "data": {}},
             {"id": "talk", "type": "chatTrigger", "data": {}}, {"id": "done", "type": "taskTrigger", "data": {}},
             {"id": "reply", "type": "chatReply", "data": {}}]
    edges = [{"source": "talk", "target": "lead", "targetHandle": "input-main"},
             {"source": "done", "target": "lead", "targetHandle": "input-task"},
             {"source": "orch", "target": "lead", "targetHandle": "input-teammates"},
             {"source": "lead", "target": "reply", "targetHandle": "input-main"}]
    async with db.reserved_session() as session:
        session.add(AgentTeam(id="team", workflow_id="wf", team_lead_node_id="lead", execution_id="wf:execution:1"))
        session.add(TeamMember(team_id="team", agent_node_id="lead", agent_type="ai_employee", role="team_lead"))
        session.add(TeamMember(team_id="team", agent_node_id="orch", agent_type="orchestrator_agent", role="teammate"))
        # The whole graph the generation admitted, which no run carries.
        session.add(WorkflowControlExecution(id="control", workflow_id="wf", generation=1, execution_id="wf:execution:1",
            root_execution_id="wf:execution:1", status="running", idempotency_key="start", graph_hash="admitted",
            graph_snapshot={"nodes": nodes, "edges": edges, "parameters": {"done": {"parent_node_id": "lead", "status_filter": "all"}}}))
        await session.commit()
    monkeypatch.setattr("core.container.container", SimpleNamespace(database=lambda: db))
    woke = AsyncMock()
    monkeypatch.setattr("services.agent_instances.runtime.wake_instances", woke)
    events = []

    async def emit(envelope, **_):
        events.append(envelope.data)
    monkeypatch.setattr("services.events.dispatch.emit", emit)
    monkeypatch.setattr("services.status_broadcaster.get_status_broadcaster",
                        lambda: MagicMock(broadcast=AsyncMock(), broadcast_team_event=AsyncMock()))

    async def prepared(context):
        return {"team_id": "team", "user_prompt": context["outputs"]["talk"]["message"], "parameter_snapshot": {"lead": {}}}
    monkeypatch.setattr("services.temporal.agent_activities.prepare_agent_payload", prepared)
    base = {"node_id": "lead", "node_type": "ai_employee", "workflow_id": "wf", "generation": 1,
            "execution_id": "wf:execution:1", "root_execution_id": "wf:execution:1", "user_id": "owner",
            "lead_reply_version": 1}

    def run_of(trigger, output):
        """The context of a run ``trigger`` starts: its own part of the graph."""
        run_nodes, run_edges = _build_run_graph(trigger_node_id=trigger, trigger_output=output, nodes=nodes, edges=edges)
        return {**base, "nodes": run_nodes, "edges": run_edges}

    async def firing(run, context):
        env = ActivityEnvironment()
        env.info = dataclasses.replace(env.info, workflow_id=f"{run}-agent-lead")
        return await env.run(bootstrap_instance, context)

    async def talk(run, text):
        return await firing(f"chat-{run}", {**run_of("talk", {"message": text}), "outputs": {"talk": {"message": text}},
                                            "run_scope": {"run_id": run, "session_id": "wf"}})

    async def end_turn(instance_id, turn, text):
        context = turn["context"]
        await checkpoint_instance({"instance_id": instance_id, "run_id": turn["run_id"], "request_id": "answer",
            "messages": [*context["agent_initial_transcript"], *context["agent_input_messages"], {"role": "assistant", "content": text}],
            "expected_revision": context["agent_transcript_revision"], "delivery_ids": context["agent_delivery_ids"]})
        return await complete_instance({"instance_id": instance_id, "run_id": turn["run_id"], "result": {"response": text},
                                        "request_id": f"complete:{turn['run_id']}"})

    # The Talk message: the lead assigns the work, answers and ends its turn.
    chat = await talk("r_1", "Find the facts")
    lead = chat["instance_id"]
    recorded = (await store.get_instance(lead))["config"]["runtime_context"]
    assert recorded["lead_reply_first"] is True and {node["id"] for node in recorded["nodes"]} == {"talk", "lead", "reply", "orch"}
    opening = await claim_instance({"instance_id": lead, "request_id": "session-1:0"})
    assert opening["handoff"] is True and opening["context"]["run_scope"] == {"run_id": "r_1", "session_id": "wf"}
    manager = {"workflow_id": "wf", "generation": 1, "team_id": "team", "job_id": "wf:execution:1",
               "execution_id": "wf:execution:1", "root_execution_id": "wf:execution:1", "lead_node_id": "lead",
               "agent_instance_id": lead, "runtime_context": opening["context"]}
    handed = await store.execute("spawn", scope={**manager, "agent_run_id": opening["run_id"]},
        arguments={"instructions": "Find the facts"}, request_id="hand",
        template={"node_id": "orch", "node_type": "orchestrator_agent", "parameters": {}})
    await end_turn(lead, opening, "I have started on it.")
    assert await ActivityEnvironment().run(dispatch_wait, chat) == {
        "success": True, "result": {"response": "I have started on it."}, "instance_managed": True}
    assert events == [] and (await store.get_instance(lead))["state"] == "idle"

    # The Orchestrator submits: the event of the lead's own task is published.
    work = await claim_instance({"instance_id": handed["agent"]["id"], "request_id": "orch:0"})
    await end_turn(handed["agent"]["id"], work, "The facts")
    (event,) = events
    assert (event["task_id"], event["status"], event["parent_node_id"]) == (handed["task"]["id"], "completed", "lead")
    notice = AgentInstanceService.review_delivery_id(event["task_id"], event["attempt"], event["revision"], "submitted")

    # The Task Completed run is handed that notice, on a retried attempt too.
    review_context = {**run_of("done", event), "inputs": {"done": {"result": event}}}
    assert {node["id"] for node in review_context["nodes"]} == {"done", "lead", "reply", "orch"}
    woke.reset_mock()
    for _ in range(2):
        assert await firing("task-e_1", review_context) == {"applicable": True, "instance_id": lead, "delivery_id": notice}
    woke.assert_not_awaited()
    # A generation started before the flag keeps the hint it always was, with no text.
    unflagged = {key: value for key, value in review_context.items() if key != "lead_reply_version"}
    hinted = await firing("task-e_1", unflagged)
    assert hinted["review_event"] and hinted["result"]["status"] == "review_queued" and "review_delivery_id" not in hinted["result"]
    assert (await firing("task-e_1", {**review_context, "generation": 2}))["result"]["status"] == "ignored_task_event"
    assert await store.input_outcome(notice) is None

    # The review turn reads the notice alone, accepts the work and answers.
    review = await claim_instance({"instance_id": lead, "request_id": "session-2:0"})
    assert "handoff" not in review and "run_scope" not in review["context"]
    assert review["context"]["agent_delivery_ids"] == [notice] and review["context"]["lead_reply_first"] is True
    task = (await store.execute("get_task", scope=manager, arguments={"task": event["task_id"]}, request_id="read"))["task"]
    await store.execute("accept_task", scope={**manager, "agent_run_id": review["run_id"]},
                        arguments={"task_ref": task["task_ref"]}, request_id="accept")
    await end_turn(lead, review, "Here are the facts.")

    # An event that arrives after the review still finds the turn that read it.
    late = await firing("task-e_1", review_context)
    assert late == {"applicable": True, "instance_id": lead, "delivery_id": notice}
    assert await ActivityEnvironment().run(dispatch_wait, late) == {
        "success": True, "result": {"response": "Here are the facts."}, "instance_managed": True}
    assert len(events) == 1

    # The decision is each firing's: a graph whose Task Completed runs would
    # reach an approval gate Talk's runs stay out of makes the lead wait again.
    gated = {"nodes": [*nodes, {"id": "gate", "type": "approvalGate", "data": {}}],
             "edges": [*edges, {"source": "lead", "target": "gate", "targetHandle": "input-main"},
                       {"source": "talk", "target": "gate", "targetHandle": "input-main",
                        "data": {"condition": {"field": "result.not_triggered", "operator": "eq", "value": True}}}]}
    async with db.reserved_session() as session:
        (await session.get(WorkflowControlExecution, "control")).graph_snapshot = gated
        await session.commit()
    await talk("r_2", "And the sources?")
    assert (await store.get_instance(lead))["config"]["runtime_context"]["lead_reply_first"] is False
    assert (await firing("task-e_1", review_context))["review_event"]
