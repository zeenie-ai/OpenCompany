"""Regression tests for taskTrigger runtime data entering Temporal agents."""

import pytest
from types import SimpleNamespace
from unittest.mock import AsyncMock

from services.temporal.workflow import MachinaWorkflow


def test_task_trigger_input_task_is_runtime_dependency() -> None:
    trigger = {"id": "task-trigger", "type": "taskTrigger", "_pre_executed": True}
    agent = {"id": "lead", "type": "orchestrator_agent"}
    edge = {
        "id": "task-to-lead",
        "source": "task-trigger",
        "target": "lead",
        "targetHandle": "input-task",
    }

    nodes, edges = MachinaWorkflow()._filter_executable_graph([trigger, agent], [edge])

    assert nodes == [trigger, agent]
    assert edges == [edge]
    dependencies, _ = MachinaWorkflow()._build_dependency_maps(nodes, edges)
    assert dependencies["lead"] == {"task-trigger"}


def test_non_trigger_input_task_remains_configuration() -> None:
    task_config = {"id": "task-config", "type": "taskManager"}
    agent = {"id": "lead", "type": "orchestrator_agent"}
    edge = {
        "id": "config-to-lead",
        "source": "task-config",
        "target": "lead",
        "targetHandle": "input-task",
    }

    nodes, edges = MachinaWorkflow()._filter_executable_graph([task_config, agent], [edge])

    assert nodes == [agent]
    assert edges == []


@pytest.mark.asyncio
async def test_agent_connection_collection_accepts_legacy_todo_handle() -> None:
    from services.plugin.edge_walker import collect_agent_connections

    class Database:
        async def get_node_parameters(self, _node_id):
            return {}

    nodes = [
        {"id": "lead", "type": "orchestrator_agent", "data": {}},
        {"id": "todos", "type": "writeTodos", "data": {"label": "Todos"}},
    ]
    edges = [{"source": "todos", "target": "lead", "target_handle": "input-tools"}]

    _memory, _skills, tools, _input, _task = await collect_agent_connections(
        "lead", {"nodes": nodes, "edges": edges, "workflow_id": "workflow-1"}, Database(),
    )

    assert any(tool["node_id"] == "todos" and tool["node_type"] == "writeTodos" for tool in tools)


@pytest.mark.asyncio
async def test_job_instance_reads_review_from_inbox_and_ignores_canvas_events(monkeypatch) -> None:
    from services.employees.team_runtime import employee_review_input
    from services.plugin.edge_walker import collect_agent_connections

    monkeypatch.setattr("services.employees.job_source.authorize_employee_job_source", AsyncMock())
    lookup = AsyncMock(return_value={"task_id": "old-task", "status": "submitted"})
    context = {
        "agent_instance_id": "reviewer", "employee_job_id": "job", "employee_team_plan": {"version": 3},
        "nodes": [{"id": "chat", "type": "ai_employee"},
                  {"id": "completed", "type": "taskTrigger"}, {"id": "failed", "type": "taskTrigger"}],
        "edges": [{"source": "completed", "target": "chat", "targetHandle": "input-task"},
                  {"source": "failed", "target": "chat", "targetHandle": "input-main"}],
        "inputs": {"completed": {"task_id": "other-task", "status": "submitted"}},
        "outputs": {"failed": {"task_id": "older-task", "status": "failed"}},
        "get_output_fn": lookup,
    }

    assert employee_review_input(context) is None
    _, _, tools, graph_input, task_input = await collect_agent_connections("chat", context, AsyncMock())
    assert graph_input is None
    assert task_input is None
    assert any(tool["node_type"] == "taskManager" for tool in tools)
    lookup.assert_not_awaited()


@pytest.mark.asyncio
@pytest.mark.parametrize("sibling", [{}, {"not_triggered": True}, {"result": {"not_triggered": True}}])
@pytest.mark.parametrize("order", [("completed", "failed"), ("failed", "completed")])
async def test_graph_turn_keeps_the_firing_task_trigger_with_an_inactive_sibling(sibling, order) -> None:
    from services.plugin.edge_walker import collect_agent_connections

    event = {"task_id": "submitted-task", "status": "submitted"}
    context = {
        "nodes": [{"id": "lead", "type": "orchestrator_agent"},
                  {"id": "completed", "type": "taskTrigger"}, {"id": "failed", "type": "taskTrigger"}],
        "edges": [{"source": trigger, "target": "lead", "targetHandle": "input-task"}
                  for trigger in order],
        "outputs": {"completed": {"data": event}, **({"failed": sibling} if sibling else {})},
        "employee_team_plan": {"version": 3},
        "get_output_fn": AsyncMock(return_value={"task_id": "another-job", "status": "failed"}),
    }

    _, _, _, _, task_input = await collect_agent_connections("lead", context, AsyncMock())
    assert task_input == event
    context["get_output_fn"].assert_not_awaited()
    context["outputs"] = {"chat-trigger": {"message": "Hello"}}
    _, _, _, _, task_input = await collect_agent_connections("lead", context, AsyncMock())
    assert task_input is None
    context["get_output_fn"].assert_not_awaited()


@pytest.mark.asyncio
async def test_latest_graph_activity_returns_canonical_saved_tool_edge(monkeypatch) -> None:
    from core.container import container
    from services.temporal.activities import load_persisted_workflow_graph_activity

    saved = SimpleNamespace(data={
        "nodes": [
            {"id": "lead", "type": "orchestrator_agent"},
            {"id": "todos", "type": "writeTodos"},
        ],
        "edges": [{"source": "todos", "target": "lead", "target_handle": "input-tools"}],
    })

    class Database:
        async def get_workflow(self, workflow_id):
            assert workflow_id == "workflow-1"
            return saved

    monkeypatch.setattr(container, "database", lambda: Database())
    result = await load_persisted_workflow_graph_activity({"workflow_id": "workflow-1"})

    assert result["found"] is True
    assert result["edges"] == [{"source": "todos", "target": "lead", "targetHandle": "input-tools"}]


def review_graph(*, review_handle="input-task", app=False, review_stops=(), reviews=1, team_lead="orchestrator_agent"):
    """The whole graph of an AI Employee with Talk, a Task Completed trigger,
    a team lead on its team handle and Reply in Chat. An app hire also has an
    approval gate, which stays out of Talk's runs, while Reply in Chat stays
    out of the app's."""
    from services.task_trigger_routing import TRIGGER_NOT_FIRED

    def stop(trigger, target):
        return {"source": trigger, "target": target, "targetHandle": "input-main", "data": {"condition": dict(TRIGGER_NOT_FIRED)}}

    nodes = [{"id": "lead", "type": "ai_employee"}, {"id": "talk", "type": "chatTrigger"},
             {"id": "reply", "type": "chatReply"}, {"id": "mate", "type": team_lead}]
    edges = [{"source": "talk", "target": "lead", "targetHandle": "input-main"},
             {"source": "lead", "target": "reply", "targetHandle": "input-main"},
             {"source": "mate", "target": "lead", "targetHandle": "input-teammates"}]
    for index in range(reviews):
        trigger = "done" if not index else f"done-{index}"
        nodes.append({"id": trigger, "type": "taskTrigger"})
        edges.append({"source": trigger, "target": "lead", "targetHandle": review_handle})
    if app:
        nodes += [{"id": "app", "type": "telegramReceive"}, {"id": "gate", "type": "approvalGate"}]
        edges += [{"source": "app", "target": "lead", "targetHandle": "input-main"},
                  {"source": "lead", "target": "gate", "targetHandle": "input-main"},
                  stop("talk", "gate"), stop("app", "reply")]
    edges += [stop("done", target) for target in review_stops]
    return nodes, edges


@pytest.mark.parametrize("graph,parameters,reports,missing", [
    (dict(), None, True, {}),
    (dict(review_handle="input-main"), None, True, {}),
    (dict(review_handle=None), None, True, {}),
    (dict(), {"done": {"status_filter": "all", "parent_node_id": "lead"}}, True, {}),
    # No Task Completed trigger, or one that is only a tool of the lead.
    (dict(reviews=0), None, False, {}),
    (dict(review_handle="input-tools"), None, False, {}),
    # Two would report one result twice.
    (dict(reviews=2), None, False, {}),
    # A filter would leave some outcome unreported.
    (dict(), {"done": {"status_filter": "completed"}}, False, {}),
    (dict(), {"done": {"agent_name": "Orchestrator"}}, False, {}),
    (dict(), {"done": {"parent_node_id": "another"}}, False, {}),
    # An app reply's gate would run on the answer of a review turn.
    (dict(app=True), None, False, {"done": ["gate"]}),
    (dict(app=True, review_stops=("gate",)), None, True, {}),
    # A trigger kept from Reply in Chat has nowhere to report.
    (dict(review_stops=("reply",)), None, False, {}),
])
def test_a_task_completed_run_reports_only_where_talks_runs_may_go(graph, parameters, reports, missing) -> None:
    from services.task_trigger_routing import lead_reports_later, missing_review_stops
    nodes, edges = review_graph(**graph)

    assert missing_review_stops("lead", nodes, edges) == missing
    assert lead_reports_later("lead", nodes, edges, parameters) is reports


@pytest.mark.parametrize("node_type,flag,graph,expected", [
    ("ai_employee", 1, dict(), True),
    ("ai_employee", 1, dict(team_lead="ai_employee"), True),
    # Started before the flag, or as another version of it.
    ("ai_employee", None, dict(), False),
    ("ai_employee", 2, dict(), False),
    # Only the AI Employee, and only one that hands its work to a team lead.
    ("orchestrator_agent", 1, dict(), False),
    ("ai_employee", 1, dict(team_lead="web_agent"), False),
    # No Task Completed trigger to report through.
    ("ai_employee", 1, dict(reviews=0), False),
])
def test_an_ai_employee_answers_first_when_its_whole_graph_lets_it_report_later(node_type, flag, graph, expected) -> None:
    from services.agent_instances.protocol import decide_reply_first
    from services.temporal.trigger_listener_workflow import _build_run_graph
    nodes, edges = review_graph(**graph)
    context = {"lead_reply_version": flag} if flag else {}

    assert decide_reply_first("lead", node_type, context, {"nodes": nodes, "edges": edges}) is expected
    # A run holds only the trigger that started it, so no run's own graph can
    # answer this: Talk's run has no Task Completed trigger in it.
    run_nodes, run_edges = _build_run_graph(
        trigger_node_id="talk", trigger_output={"message": "Hello"}, nodes=nodes, edges=edges)
    assert {node["id"] for node in run_nodes} == {"talk", "lead", "reply", "mate"}
    assert decide_reply_first("lead", node_type, context, {"nodes": run_nodes, "edges": run_edges}) is False
    assert decide_reply_first("lead", node_type, context, None) is False


@pytest.mark.parametrize("role,node_type,recorded,expected", [
    ("lead", "ai_employee", True, True), ("lead", "ai_employee", False, False), ("lead", "ai_employee", None, False),
    # A teammate carries its lead's context, and so does an AI Employee below the lead.
    ("teammate", "orchestrator_agent", True, False), ("teammate", "ai_employee", True, False),
    ("lead", "orchestrator_agent", True, False),
])
def test_only_the_leading_ai_employee_reads_the_recorded_decision(role, node_type, recorded, expected) -> None:
    from services.agent_instances.protocol import replies_first

    assert replies_first(role, node_type, {"lead_reply_first": recorded}) is expected
    assert replies_first(role, node_type, None) is False
