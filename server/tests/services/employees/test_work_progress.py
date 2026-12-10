"""Public work snapshots preserve task scope and never expose execution data."""
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
import asyncio
import json

import pytest

from models.agent_instances import AgentInstance, AgentRun
from models.chat import ChatRun
from models.database import AgentTeam, TeamMember, TeamTask
from models.employees import Employee, EmployeeJob
from services.employees.work_progress import MAX_STEPS, team_tasks, work_progress
from services.chat.hub import ChatRunHub, reset_chat_hub_for_tests

NOW = datetime.now(timezone.utc)


def workflow(workflow_id="employee", nodes=None):
    return SimpleNamespace(id=workflow_id, data={"nodes": nodes or [
        {"id": "lead", "type": "aiAgent", "data": {"label": "Maya"}},
        {"id": "research", "type": "aiAgent", "data": {"label": "Research assistant"}},
    ], "edges": []})


@pytest.fixture(autouse=True)
def phase_cache(monkeypatch):
    import services.status_broadcaster as statuses
    cache = {}
    monkeypatch.setattr(statuses, "get_status_broadcaster", lambda: SimpleNamespace(get_node_status=cache.get))
    old = reset_chat_hub_for_tests(ChatRunHub(queue_size=10))
    yield cache
    reset_chat_hub_for_tests(old)


async def add(database, *rows):
    async with database.get_session() as session:
        for row in rows:
            session.add(row)
        await session.commit()


def job(job_id="job", team_id="team", **kwargs):
    return EmployeeJob(id=job_id, workflow_id="employee", origin_execution_id=job_id, lead_node_id="lead", team_id=team_id,
                       state=kwargs.pop("state", "working"), **kwargs)


def task(task_id="task", team_id="team", **kwargs):
    return TeamTask(id=task_id, team_id=team_id, title="Research available options", created_by="lead", assigned_to="research",
                    workflow_id="employee", status=kwargs.pop("status", "running"), **kwargs)


async def test_current_job_tasks_and_labels_are_scoped_and_redacted(real_database):
    await add(real_database,
        AgentTeam(id="team", workflow_id="employee", team_lead_node_id="lead", created_at=NOW - timedelta(minutes=5)),
        AgentTeam(id="old", workflow_id="employee", team_lead_node_id="lead"),
        job(mission="PRIVATE PROMPT", source={"secret": "RAW ARGS"}, result="HIDDEN REASONING"),
        task(started_at=NOW - timedelta(minutes=3), mission="PRIVATE PROMPT", context={"tool_args": "RAW ARGS"}, error="PRIVATE FAILURE"),
        task("old-task", "old"),
    )
    result = await work_progress(real_database, workflow())
    assert result["state"] == "running"
    assert [step["id"] for step in result["steps"]] == ["task:task"]
    assert result["steps"][0]["member"] == "Research assistant"
    assert result["steps"][0]["node_id"] == "research"
    assert datetime.fromisoformat(result["started_at"]) == NOW - timedelta(minutes=5)
    assert datetime.fromisoformat(result["steps"][0]["started_at"]) == NOW - timedelta(minutes=3)
    wire = json.dumps(result)
    assert not any(secret in wire for secret in ["PRIVATE", "RAW ARGS", "HIDDEN REASONING", "old-task"])


async def test_active_job_wins_over_newer_completed_job_and_new_job_never_reuses_old_team(real_database):
    await add(real_database, AgentTeam(id="old", workflow_id="employee", team_lead_node_id="lead"),
              job("working", None, updated_at=NOW - timedelta(minutes=10)),
              job("done", "old", state="delivered", delivery={"work_blocked": True}, updated_at=NOW), task("old-task", "old"))
    from services.employees.jobs import job_progress
    result = await work_progress(real_database, workflow(), job_status=await job_progress(real_database, "employee"))
    assert result["request_id"] == "working"
    assert result["state"] == "running"
    assert result["steps"] == []


async def test_blocked_review_identifies_the_assigner_decision_and_closed_children(real_database):
    from services.employees.jobs import job_progress
    await add(real_database, AgentTeam(id="team", workflow_id="employee", team_lead_node_id="lead"),
              job(state="delivered", delivery={"work_blocked": True}, result="PRIVATE final answer"),
              task("outer", status="cancelled", assigning_run_id="chat-run", current_attempt=2,
                   cancellation_reason="PRIVATE reason", context={"reviewed_blocker_attempt": 2}),
              task("child", status="cancelled", cancellation_reason="parent_attempt_closed"),
              task("stopped", status="cancelled", assigning_run_id="chat-run", current_attempt=3,
                   context={"reviewed_blocker_attempt": 2}))
    result = await work_progress(real_database, workflow(), job_status=await job_progress(real_database, "employee"))
    assert result["state"] == "failed"
    assert {step["id"]: step.get("outcome") for step in result["steps"]} == {
        "task:outer": "reviewed_blocker", "task:child": "parent_closed", "task:stopped": None}
    assert "PRIVATE" not in json.dumps(result)


async def test_work_accepted_automatically_says_so(real_database):
    """A review auto-accept settled (agent_instances/auto_review.py), on the
    task's current attempt only."""
    from services.employees.jobs import job_progress
    await add(real_database, AgentTeam(id="team", workflow_id="employee", team_lead_node_id="lead"),
              job(state="running"),
              task("auto", status="accepted", context={"auto_accepted": {"attempt": 0, "confidence": 0.95}}),
              task("earlier", status="accepted", current_attempt=1, context={"auto_accepted": {"attempt": 0, "confidence": 0.95}}),
              task("reviewed", status="accepted"))
    result = await work_progress(real_database, workflow(), job_status=await job_progress(real_database, "employee"))
    assert {step["id"]: step.get("outcome") for step in result["steps"]} == {
        "task:auto": "auto_accepted", "task:earlier": None, "task:reviewed": None}


async def test_legacy_team_without_job_uses_existing_task_manager(real_database):
    await add(real_database, AgentTeam(id="team", workflow_id="employee", team_lead_node_id="lead"),
              task(status="blocked"))
    result = await work_progress(real_database, workflow())
    assert result["state"] == "waiting"
    assert result["steps"][0]["status"] == "waiting"


async def test_task_results_bounded_active_first_and_submitted_is_reviewing(real_database):
    await add(real_database, AgentTeam(id="team", workflow_id="employee", team_lead_node_id="lead"), job(),
              *(task(f"done-{i}", status="accepted", created_at=NOW - timedelta(minutes=10)) for i in range(30)),
              task("review", status="submitted", created_at=NOW))
    result = await work_progress(real_database, workflow())
    assert len(result["steps"]) == MAX_STEPS
    assert result["truncated"]
    assert result["state"] == "reviewing"
    assert result["steps"][0]["id"] == "task:review"
    assert result["steps"][0]["status"] == "reviewing"


async def test_foreign_team_cannot_supply_tasks_even_when_job_has_wrong_team(real_database):
    await add(real_database, AgentTeam(id="foreign", workflow_id="other", team_lead_node_id="lead"),
              job(team_id="foreign"), task("foreign-task", "foreign"))
    assert (await work_progress(real_database, workflow()))["steps"] == []


async def test_scheduled_legacy_work_reads_safe_live_phase_and_monotonic_time(real_database, phase_cache):
    phase_cache["lead"] = {"workflow_id": "employee", "status": "executing", "timestamp": asyncio.get_running_loop().time() - 75,
                           "data": {"phase": "invoking_llm", "message": "PRIVATE THOUGHT", "prompt": "PRIVATE PROMPT", "tool_args": "RAW ARGS"}}
    phase_cache["research"] = {"workflow_id": "other", "status": "executing", "data": {"phase": "executing_tool"}}
    result = await work_progress(real_database, workflow())
    assert result["state"] == "running"
    assert len(result["steps"]) == 1
    assert result["steps"][0]["label"] == "Thinking through the next step"
    age = (datetime.now(timezone.utc) - datetime.fromisoformat(result["updated_at"])).total_seconds()
    assert 74 <= age <= 80
    assert "PRIVATE" not in json.dumps(result) and "RAW ARGS" not in json.dumps(result)


async def test_running_generation_nodes_survive_pending_graph_changes(real_database, phase_cache):
    phase_cache["lead"] = {"workflow_id": "employee", "status": "executing", "timestamp": asyncio.get_running_loop().time(), "data": {}}
    control = SimpleNamespace(status="running", graph_snapshot=workflow().data)
    changed = workflow(nodes=[{"id": "new", "type": "aiAgent", "data": {"label": "Replacement"}}])
    result = await work_progress(real_database, changed, control=control)
    assert result["steps"][0]["node_id"] == "lead"
    assert result["steps"][0]["member"] == "Maya"


async def test_live_chat_tool_steps_survive_reload_without_exposing_details(real_database):
    await add(real_database, ChatRun(run_id="run", session_id="session", workflow_id="employee", state="running",
              started_at=NOW - timedelta(minutes=2), steps=[{"step_id": "search", "name": "Searched the web", "state": "done",
                  "detail": "PRIVATE OUTPUT", "narration": "PRIVATE THOUGHT", "duration_ms": 20}], options={"prompt": "PRIVATE PROMPT"}))
    result = await work_progress(real_database, workflow())
    assert result["state"] == "running"
    assert [step["label"] for step in result["steps"]] == ["Answering your message", "Searched the web"]
    assert result["steps"][1]["status"] == "done"
    assert "PRIVATE" not in json.dumps(result)


async def test_approval_and_browser_blockers_are_plain_and_idle_has_no_progress(real_database):
    assert await work_progress(real_database, workflow()) is None
    approval = await work_progress(real_database, workflow(), pending_approvals=1)
    assert approval["state"] == "waiting"
    assert approval["steps"][0]["label"] == "Waiting for your approval"
    browser = await work_progress(real_database, workflow(), browser_request={"node_id": "browser", "reason": "RAW URL"})
    assert browser["steps"][0]["node_id"] == "browser"
    assert "RAW URL" not in json.dumps(browser)


async def test_queued_job_has_persisted_elapsed_timestamp_without_team(real_database):
    await add(real_database, job(team_id=None, state="queued", updated_at=NOW - timedelta(minutes=2)))
    result = await work_progress(real_database, workflow())
    assert result["state"] == "queued"
    assert datetime.fromisoformat(result["started_at"]) == NOW - timedelta(minutes=2)


async def test_paused_work_does_not_look_like_a_slow_active_employee(real_database, phase_cache):
    phase_cache["lead"] = {"workflow_id": "employee", "status": "executing", "data": {"phase": "invoking_llm"}}
    result = await work_progress(real_database, workflow(), control=SimpleNamespace(status="paused"))
    assert result["state"] == "waiting"
    assert result["message"] == "Work is paused. Resume when you are ready."
    assert result["steps"][0]["status"] == "waiting"


async def test_listening_triggers_do_not_count_as_current_work(real_database, phase_cache):
    nodes = [{"id": "clock", "type": "cronScheduler", "data": {"label": "Schedule"}}]
    phase_cache["clock"] = {"workflow_id": "employee", "status": "waiting", "data": {}}
    assert await work_progress(real_database, workflow(nodes=nodes)) is None
    phase_cache["clock"]["status"] = "executing"
    assert await work_progress(real_database, workflow(nodes=nodes)) is None


@pytest.mark.parametrize("job_state", ["failed", "cancelled", "delivered"])
async def test_terminal_job_is_not_overwritten_by_stale_live_cache(real_database, phase_cache, job_state):
    await add(real_database, job(state=job_state, team_id=None))
    phase_cache["lead"] = {"workflow_id": "employee", "status": "executing", "data": {"phase": "invoking_llm"}}
    result = await work_progress(real_database, workflow())
    assert result["state"] == {"delivered": "done"}.get(job_state, job_state)
    assert result["steps"] == []


async def test_uncertain_delivery_remains_waiting_despite_cached_activity(real_database, phase_cache):
    await add(real_database, job(state="delivering", team_id=None))
    phase_cache["lead"] = {"workflow_id": "employee", "status": "executing", "data": {}}
    result = await work_progress(real_database, workflow(), job_status={"request_id": "job", "state": "delivery_needs_review", "message": "Check whether the result arrived."})
    assert result["state"] == "waiting"
    assert result["message"] == "Check whether the result arrived."


async def test_callable_alias_resolves_only_unique_registered_tool(real_database, phase_cache, monkeypatch):
    import services.node_registry as registry
    tool = SimpleNamespace(tool_name="search_connected_app", display_name="Calendar")
    monkeypatch.setattr(registry, "registered_node_classes", lambda: {"calendar": tool})
    phase_cache["lead"] = {"workflow_id": "employee", "status": "executing", "data": {"phase": "executing_tool", "tool_name": "search_connected_app"}}
    result = await work_progress(real_database, workflow())
    assert result["steps"][0]["label"] == "Using Calendar"
    monkeypatch.setattr(registry, "registered_node_classes", lambda: {"calendar": tool, "other": tool})
    result = await work_progress(real_database, workflow())
    assert result["steps"][0]["label"] == "Using a connected app"


async def test_ledger_failure_reports_unavailable_without_breaking_controls():
    def unavailable():
        raise RuntimeError("PRIVATE DATABASE ERROR")
    result = await work_progress(SimpleNamespace(get_session=unavailable), workflow())
    assert result["state"] == "unavailable"
    assert "could not be loaded" in result["message"]
    assert "PRIVATE" not in json.dumps(result)


async def test_employee_detail_preserves_job_progress_and_adds_work_progress(real_database, monkeypatch):
    from unittest.mock import AsyncMock
    from models.employees import Employee
    from services.employees import summaries
    from services.employees.jobs import job_progress

    wf = workflow()
    await real_database.save_workflow(workflow_id=wf.id, name="Maya", slug="progress-maya", data=wf.data)
    await add(real_database, Employee(id="employee-row", workflow_id=wf.id, owner_id="owner", team_plan={"version": 1}), job(team_id=None, state="queued"))
    monkeypatch.setattr(summaries, "_summary", AsyncMock(return_value={"workflow_id": wf.id, "pending_approvals": 0, "browser_request": None}))
    monkeypatch.setattr(summaries, "Connections", lambda _, **kwargs: SimpleNamespace(has_ai=AsyncMock(return_value=True)))
    result = await summaries.get_employee_summary(real_database, wf.id, auth_service=None)
    assert result["job_progress"] == await job_progress(real_database, wf.id)
    assert result["work_progress"]["state"] == "queued"


async def test_live_chat_in_progress_tool_is_visible_before_it_finishes(real_database):
    from services.chat.hub import get_chat_hub
    await add(real_database, ChatRun(run_id="run", session_id="session", workflow_id="employee", state="running", started_at=NOW))
    get_chat_hub().publish(run_id="run", session_id="session", workflow_id="employee", suffix="step.started",
                           fields={"step_id": "search", "step_name": "Checking your calendar"})
    result = await work_progress(real_database, workflow())
    assert result["steps"][-1]["label"] == "Checking your calendar"
    assert result["steps"][-1]["status"] == "running"


async def test_native_member_label_and_requested_cancellation_are_preserved(real_database):
    from models.database import TeamMember
    await add(real_database, AgentTeam(id="team", workflow_id="employee", team_lead_node_id="lead"),
              TeamMember(team_id="team", agent_node_id="research", agent_type="aiAgent", agent_label="Research assistant"),
              task(cancellation_requested=True))
    result = await work_progress(real_database, workflow(nodes=[{"id": "lead", "type": "aiAgent", "data": {"label": "Maya"}}]))
    assert result["state"] == "stopping"
    assert result["steps"][0]["status"] == "stopping"
    assert result["steps"][0]["member"] == "Research assistant"


async def test_old_generation_cache_is_not_current_activity(real_database, phase_cache):
    phase_cache["lead"] = {"workflow_id": "employee", "status": "executing", "data": {"generation": 1}}
    assert await work_progress(real_database, workflow(), control=SimpleNamespace(status="running", generation=2)) is None


@pytest.mark.parametrize(("phase", "label", "status"), [
    ("retry_wait", "Waiting to try again", "waiting"),
    ("building_tools", "Getting ready", "running"),
    ("loading_memory", "Loading saved context", "running"),
    ("compacting_context", "Organizing saved context", "running"),
])
async def test_known_slow_phases_explain_work_without_runtime_internals(real_database, phase_cache, phase, label, status):
    phase_cache["lead"] = {"workflow_id": "employee", "status": "executing", "data": {"phase": phase, "error": "PRIVATE ERROR"}}
    result = await work_progress(real_database, workflow())
    assert result["state"] == status
    assert result["steps"][0]["label"] == label
    assert "PRIVATE" not in json.dumps(result)


# ----- an editor-team hire's task board (team_tasks) -----

TEAM_GRAPH = {"nodes": [
    {"id": "lead", "type": "ai_employee", "data": {"label": "Maya"}},
    {"id": "orch", "type": "orchestrator_agent", "data": {"label": "Orchestrator"}},
    {"id": "research", "type": "aiAgent", "data": {"label": "Research assistant"}},
], "edges": []}


def live(generation=2, status="running", snapshot=TEAM_GRAPH):
    return SimpleNamespace(generation=generation, status=status, graph_snapshot=snapshot)


def member(instance_id, node_id, generation=2, workflow_id="employee"):
    return AgentInstance(id=instance_id, workflow_id=workflow_id, generation=generation, team_id="team", job_id="exec",
                         template_node_id=node_id)


def board_task(task_id, instance_id, node_id, *, run=None, **kwargs):
    return TeamTask(id=task_id, team_id="team", title=kwargs.pop("title", f"Task {task_id}"), created_by="lead",
                    assigned_to=node_id, assigned_instance_id=instance_id, assigning_run_id=run,
                    workflow_id=kwargs.pop("workflow_id", "employee"), protocol_version=kwargs.pop("protocol_version", 1),
                    status=kwargs.pop("status", "running"), **kwargs)


async def test_team_tasks_nest_under_their_assignment_and_keep_to_the_live_generation(real_database):
    await add(real_database,
        member("orch-2", "orch"), member("research-2", "research"), member("orch-1", "orch", generation=1),
        member("elsewhere", "orch", workflow_id="other"),
        AgentRun(id="orch-run", instance_id="orch-2", request_id="assign", fence=1, task_id="outer", attempt=0),
        board_task("outer", "orch-2", "orch", title="Plan the weather app", mission="PRIVATE MISSION",
                   result={"answer": "PRIVATE RESULT"}, usage={"note": "PRIVATE USAGE"}, context={"note": "PRIVATE CONTEXT"},
                   created_at=NOW - timedelta(minutes=3)),
        board_task("child", "research-2", "research", run="orch-run", status="accepted",
                   context={"auto_accepted": {"attempt": 0}}, created_at=NOW - timedelta(minutes=2)),
        board_task("old", "orch-1", "orch"),
        board_task("foreign", "elsewhere", "orch", workflow_id="other"),
        board_task("legacy", "orch-2", "orch", protocol_version=0),
    )
    board = await team_tasks(real_database, workflow(), live())
    assert (board["generation"], board["truncated"]) == (2, False)
    assert [(step["id"], step["parent_id"]) for step in board["steps"]] == [("task:outer", None), ("task:child", "task:outer")]
    outer, child = board["steps"]
    assert (outer["label"], outer["member"], outer["node_id"], outer["status"]) == ("Plan the weather app", "Orchestrator", "orch", "running")
    assert (child["member"], child["status"], child["outcome"]) == ("Research assistant", "done", "auto_accepted")
    assert "PRIVATE" not in json.dumps(board)


async def test_team_tasks_are_bounded_open_first_then_newest(real_database):
    await add(real_database, member("orch-2", "orch"),
              *(board_task(f"done-{i}", "orch-2", "orch", status="accepted", created_at=NOW - timedelta(minutes=30 - i)) for i in range(25)),
              board_task("open", "orch-2", "orch", status="submitted", created_at=NOW - timedelta(hours=1)))
    board = await team_tasks(real_database, workflow(), live())
    assert len(board["steps"]) == MAX_STEPS
    assert board["truncated"]
    assert (board["steps"][0]["id"], board["steps"][0]["status"]) == ("task:open", "reviewing")
    assert [step["id"] for step in board["steps"][1:4]] == ["task:done-24", "task:done-23", "task:done-22"]


async def test_a_paused_generations_tasks_wait_and_no_generation_shows_none(real_database):
    await add(real_database, member("orch-2", "orch"), board_task("outer", "orch-2", "orch"))
    assert (await team_tasks(real_database, workflow(), live(status="paused")))["steps"][0]["status"] == "waiting"
    nothing = {"generation": None, "steps": [], "truncated": False}
    assert await team_tasks(real_database, workflow(), None) == nothing
    assert await team_tasks(real_database, workflow(), live(status="reset")) == nothing


async def test_who_has_a_task_falls_back_to_the_teams_members(real_database):
    await add(real_database, member("orch-2", "orch"), member("gone-2", "gone"),
              TeamMember(team_id="team", agent_node_id="orch", agent_type="orchestrator_agent", agent_label="Planner"),
              board_task("a", "orch-2", "orch"), board_task("b", "gone-2", "gone"))
    # Without a snapshot the saved graph names its agents; neither is in it.
    board = await team_tasks(real_database, workflow(), live(snapshot={}))
    assert {step["id"]: step["member"] for step in board["steps"]} == {"task:a": "Planner", "task:b": "Team member"}


async def test_the_board_follows_the_orchestrator_assigning_from_its_own_task(real_database):
    """AI Employee -> Orchestrator -> Web Agent through the instance service,
    wired as in the editor: the Web Agent's task sits under the Orchestrator's."""
    from services.agent_instances import AgentInstanceService

    graph = {"nodes": [*TEAM_GRAPH["nodes"][:2], {"id": "web", "type": "web_agent", "data": {"label": "Web Agent"}}],
             "edges": [{"source": "orch", "sourceHandle": "output-top", "target": "lead", "targetHandle": "input-teammates"},
                       {"source": "web", "sourceHandle": "output-top", "target": "orch", "targetHandle": "input-teammates"}]}
    await add(real_database, AgentTeam(id="team", workflow_id="employee", team_lead_node_id="lead", execution_id="exec"),
              TeamMember(team_id="team", agent_node_id="lead", agent_type="ai_employee", role="team_lead"),
              TeamMember(team_id="team", agent_node_id="orch", agent_type="orchestrator_agent", role="teammate"),
              TeamMember(team_id="team", agent_node_id="web", agent_type="web_agent", role="teammate"))
    service = AgentInstanceService(real_database)
    scope = dict(workflow_id="employee", generation=1, team_id="team", job_id="exec", execution_id="exec",
                 lead_node_id="lead", runtime_context=graph)
    lead = {**scope, "agent_instance_id": (await service.ensure_lead(scope=scope, template={"node_id": "lead"}, request_id="firing"))["id"]}
    handed = await service.execute("spawn", scope=lead, arguments={"instructions": "Build a weather app"},
                                   request_id="hand", template={"node_id": "orch", "node_type": "orchestrator_agent"})
    assign = await service.claim_run(handed["agent"]["id"], request_id="assign")
    await service.execute("spawn", scope={**lead, "agent_instance_id": assign["instance"]["id"], "agent_run_id": assign["run_id"]},
                          arguments={"instructions": "Find a forecast API"}, request_id="delegate",
                          template={"node_id": "web", "node_type": "web_agent"})
    board = await team_tasks(real_database, workflow(), live(generation=1, snapshot=graph))
    assert {step["label"]: (step["member"], step["parent_id"]) for step in board["steps"]} == {
        "Build a weather app": ("Orchestrator", None),
        "Find a forecast API": ("Web Agent", f"task:{handed['task']['id']}"),
    }


@pytest.mark.parametrize(("builder_version", "listed"), [(11, []), (10, ["task:task"])])
async def test_an_editor_team_hire_lists_its_tasks_apart_from_its_work(real_database, builder_version, listed):
    """Its tasks are on its own board (team_tasks); an older hire with no
    plan keeps them in its work snapshot."""
    await add(real_database, AgentTeam(id="team", workflow_id="employee", team_lead_node_id="lead"), task(),
              Employee(id="row", workflow_id="employee", owner_id="owner", builder_version=builder_version))
    result = await work_progress(real_database, workflow())
    assert [step["id"] for step in (result or {}).get("steps", [])] == listed


async def test_the_board_answers_its_owner_only(real_database, monkeypatch):
    import core.container as container_module
    import services.employees  # noqa: F401 - registers the handlers
    from models.database import WorkflowControlExecution
    from services.employees.work_progress import handle_get_employee_team_tasks
    from services.ws_handler_registry import get_ws_handlers

    assert get_ws_handlers()["get_employee_team_tasks"] is handle_get_employee_team_tasks
    monkeypatch.setattr(container_module, "container", SimpleNamespace(database=lambda: real_database))
    assert await real_database.save_workflow(workflow_id="employee", name="Maya", slug="maya", data={"owner_id": "owner", **TEAM_GRAPH})
    await add(real_database, member("orch-2", "orch"), board_task("outer", "orch-2", "orch"),
              WorkflowControlExecution(id="g2", workflow_id="employee", generation=2, execution_id="g2", root_execution_id="g2",
                                       graph_hash="h", idempotency_key="g2", status="running", graph_snapshot=TEAM_GRAPH))

    def socket(user, path="/ws/status"):
        return SimpleNamespace(scope={"path": path}, state=SimpleNamespace(user_id=user))

    got = await handle_get_employee_team_tasks({"workflow_id": "employee"}, socket("owner"))
    assert (got["success"], got["generation"], got["truncated"]) == (True, 2, False)
    assert [(step["id"], step["member"]) for step in got["steps"]] == [("task:outer", "Orchestrator")]
    refused = {"success": False, "error": "not_found", "workflow_id": "employee"}
    assert await handle_get_employee_team_tasks({"workflow_id": "employee"}, socket("someone")) == refused
    assert await handle_get_employee_team_tasks({"workflow_id": "employee"}, socket("owner", "/ws/internal")) == refused
    assert await handle_get_employee_team_tasks({}, socket("owner")) == {"success": False, "error": "invalid_request"}
