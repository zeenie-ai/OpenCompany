"""The Agent Builder on a hire wired as the editor wires an AI Employee
(builder.editor_team): no team plan, so the saved graph's team handles say
who reports to whom, and a new member is created as the editor creates one
(employee_team_connection.agent_additions)."""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from nodes.tool import agent_builder as ab
from services.chat.ledger import admit_message
from services.employees import store
from services.employees.apps import get_app
from services.employees.builder import EDITOR_TEAM_BUILDER_VERSION, BuildInputs, build_employee_graph
from services.employees.handlers import handle_decide_employee_access
from services.employees.hire_request import HireEmployeeRequest
from services.employees.llm import LLMChoice
from services.employees.permissions import assert_runtime_access, decide_access, finish_approved_change, list_access
from services.graph_build import Edge
from services.workflow_migrations import normalize_workflow_graph
from services.workflow_sanitizer import sanitize_workflow_graph
from tests.nodes._agent_builder_harness import (
    WORKFLOW_ID,
    builder_fixture,  # noqa: F401 - the ``builder`` fixture
    call,
    ctx,
    database_fixture,  # noqa: F401 - the ``database`` fixture
    edges_into,
    node,
    save_graph,
    saved,
)

pytestmark = pytest.mark.node_contract

TEAM_INPUT = "input-teammates"


def editor_built_hire():
    request = HireEmployeeRequest.model_validate({
        "idempotency_key": "editor-team", "job": "Research customers and book appointments", "name": "Maya",
        "role": "Receptionist", "apps": ["Google Calendar"], "trigger": {"kind": "manual"},
        "steps": [{"title": "Research information"}, {"title": "Book appointments"}],
    })
    return build_employee_graph(BuildInputs(
        workflow_id=WORKFLOW_ID, request=request, apps=[get_app("google_calendar")], connected_app_ids={"google_calendar"},
        llm=LLMChoice(provider="openai", model="configured-model", local=False), effort="high", team=True,
    ))


@pytest.fixture
async def hire(builder, database):
    """Maya, saved as Hire saves her, with an owner's Talk message in flight
    (the trust boundary for team changes) and Ask first on."""
    built = editor_built_hire()
    roles = built.node_roles
    assert not built.team_plan and roles["talk_agent"] == roles["agent"]
    normalized = normalize_workflow_graph(WORKFLOW_ID, built.nodes, built.edges, built.parameters)
    await save_graph(database, sanitize_workflow_graph({**normalized.graph_data(), "owner_id": "owner"}), normalized.node_parameters)
    row, _ = await store.reserve(database, owner_id="owner", idempotency_key="editor-team", payload_hash="hash", fields={
        "role": "Receptionist", "team_plan": {}, "builder_version": EDITOR_TEAM_BUILDER_VERSION,
        "rules": {"ask_first": True, "items": []}})
    await store.mark_ready(database, row.id, workflow_id=WORKFLOW_ID, node_roles=roles)
    admission = await admit_message(database, session_id=WORKFLOW_ID, workflow_id=WORKFLOW_ID, execution_id="generation-1",
                                    text="Grow my team.", track=True)
    graph = await saved(database)
    types = {item["id"]: item["type"] for item in graph["nodes"]}
    root, orchestrator = roles["talk_agent"], roles["orchestrator"]
    assert (types[root], types[orchestrator]) == ("ai_employee", "orchestrator_agent")
    assert [edge["source"] for edge in edges_into(graph, root, TEAM_INPUT)] == [orchestrator]

    def talk(**fields):
        """A call from Maya's AI Employee, through her Agent Builder."""
        context = ctx(root, run_scope={"run_id": admission.run.run_id}, **fields)
        context.node_id = roles["builder"]
        return context

    return SimpleNamespace(root=root, orchestrator=orchestrator, talk=talk,
                           specialists=[edge["source"] for edge in edges_into(graph, orchestrator, TEAM_INPUT)],
                           socket=SimpleNamespace(scope={"path": "/ws/status"}, state=SimpleNamespace(user_id="owner")))


@pytest.fixture
def approved(monkeypatch):
    """The owner allowed the change; the grant path has its own tests below."""
    async def allow(*_args, **_kwargs):
        return None

    monkeypatch.setattr(ab, "_permission", allow)


async def add_member(database, member: str, manager: str, node_type: str = "aiAgent", label: str = "Late analyst") -> None:
    """Wire an agent into ``manager``'s Team input after the hire."""
    graph = await saved(database)
    graph["nodes"].append(node(member, node_type, label))
    graph["edges"].append(Edge(member, "output-top", manager, TEAM_INPUT).to_dict())
    await save_graph(database, graph)


def holders(graph, agent):
    return [edge["source"] for edge in edges_into(graph, agent, "input-skill")]


# ============================================================================
# inspect_canvas
# ============================================================================


async def test_inspect_lists_the_team_and_its_reporting_lines_from_the_graph(builder, database, hire):
    late = "7:aiAgent:9"
    await add_member(database, late, hire.orchestrator)

    result = await call("inspect_canvas", hire.talk())

    assert result.employee["agents"] == [hire.root, hire.orchestrator, *hire.specialists, late]
    lines = {line["node_id"]: line for line in result.employee["reporting_lines"]}
    assert lines[hire.orchestrator] == {"node_id": hire.orchestrator, "parent_node_id": hire.root, "label": "Orchestrator"}
    assert {lines[member]["parent_node_id"] for member in [*hire.specialists, late]} == {hire.orchestrator}
    assert lines[late]["label"] == "Late analyst"
    offered = {entry["type"] for entry in result.available_agents}
    assert {"aiAgent", "ai_employee", "coding_agent"} <= offered
    assert "orchestrator_agent" not in offered


# ============================================================================
# add_tool
# ============================================================================


async def test_add_tool_goes_to_the_orchestrator_or_a_later_member(builder, database, hire, approved):
    late = "7:aiAgent:9"
    await add_member(database, late, hire.orchestrator)

    for call_id, member in (("orchestrator", hire.orchestrator), ("late", late)):
        result = await call("add_tool", hire.talk(call=call_id), node_type="duckduckgoSearch", target_member_id=member)
        assert result.activation_state == "saved", result.summary

    graph = await saved(database)
    types = {item["id"]: item["type"] for item in graph["nodes"]}
    for member in (hire.orchestrator, late):
        [search] = [edge["source"] for edge in edges_into(graph, member, "input-tools") if types[edge["source"]] == "duckduckgoSearch"]
        assert [edge["target"] for edge in graph["edges"] if edge["source"] == search] == [member]
    stranger = await call("add_tool", hire.talk(call="stranger"), node_type="duckduckgoSearch", target_member_id="7:aiAgent:99")
    assert stranger.summary == "Choose a member of this employee’s team."


async def test_add_tool_checks_the_member_again_inside_the_save(builder, database, hire, approved, monkeypatch):
    member = hire.specialists[0]
    save = ab._save

    async def detach_then_save(*args, **kwargs):
        graph = await saved(database)
        graph["edges"] = [edge for edge in graph["edges"] if not (edge["source"] == member and edge["targetHandle"] == TEAM_INPUT)]
        await save_graph(database, graph)
        return await save(*args, **kwargs)

    monkeypatch.setattr(ab, "_save", detach_then_save)
    detached = await saved(database)

    result = await call("add_tool", hire.talk(), node_type="writeTodos", target_member_id=member)

    assert result.summary == "The workflow changed while I was adding to it. Try again."
    assert len((await saved(database))["nodes"]) == len(detached["nodes"])


# ============================================================================
# add_skill
# ============================================================================


async def test_add_skill_asks_for_one_member_and_teaches_only_that_member(builder, database, hire):
    await database.create_user_skill(name="refund-policy", display_name="Refund policy", description="Refunds.",
                                     instructions="Refund within 30 days.")
    member = hire.specialists[0]

    review = await call("add_skill", hire.talk(call="skill"), skill_name="refund-policy", target_member_id=member)

    [access] = review.required_access
    assert access["member_id"] == member
    assert next(row for row in await list_access(database, WORKFLOW_ID, "owner") if row["id"] == access["request_id"])["change_pending"]
    decision = {"access_request_id": access["request_id"], "allow": True}
    assert await handle_decide_employee_access(decision, hire.socket) == {"success": True, "activation_state": "saved"}
    graph = await saved(database)
    [holder] = holders(graph, member)
    assert (await database.get_node_parameters(holder))["skills_config"]["refund-policy"]["instructions"] == "Refund within 30 days."
    assert [edge["target"] for edge in graph["edges"] if edge["source"] == holder] == [member]
    for agent in [hire.root, hire.orchestrator, *hire.specialists[1:]]:
        for other in holders(graph, agent):
            assert "refund-policy" not in ((await database.get_node_parameters(other)) or {}).get("skills_config", {})


# ============================================================================
# add_subagent
# ============================================================================


async def test_a_new_specialist_joins_the_orchestrator_as_the_editor_creates_one(builder, database, hire, approved):
    from services.coding_agent_recipe import default_pi_tool_types

    result = await call("add_subagent", hire.talk(call="coder"), agent_type="coding_agent", purpose="Build the booking page")

    assert result.activation_state == "saved", result.summary
    assert result.purpose == "Build the booking page"
    graph = await saved(database)
    coder = result.member_id
    [team_edge] = [edge for edge in graph["edges"] if edge["source"] == coder and edge["targetHandle"] == TEAM_INPUT]
    assert (team_edge["sourceHandle"], team_edge["target"]) == ("output-top", hire.orchestrator)
    labels = {item["id"]: item["data"]["label"] for item in graph["nodes"]}
    types = {item["id"]: item["type"] for item in graph["nodes"]}
    [context] = [edge["source"] for edge in edges_into(graph, coder, "input-context")]
    assert labels[context] == "Coding context"
    assert {types[edge["source"]] for edge in edges_into(graph, coder, "input-tools")} == set(default_pi_tool_types())
    params = await database.get_node_parameters(coder)
    # The Orchestrator's model and effort; its own role, so no System Message.
    assert {key: params.get(key) for key in ("provider", "model", "effort")} == {
        "provider": "openai", "model": "configured-model", "effort": "high"}
    assert "system_message" not in params


async def test_a_manager_under_the_orchestrator_then_a_worker_under_the_manager(builder, database, hire, approved):
    manager = await call("add_subagent", hire.talk(call="manager"), agent_type="ai_employee", purpose="Review financial data",
                         skill_names=["book-appointments"])

    assert manager.activation_state == "saved", manager.summary
    graph = await saved(database)
    lead = manager.member_id
    assert [edge["target"] for edge in graph["edges"] if edge["source"] == lead and edge["targetHandle"] == TEAM_INPUT] == [hire.orchestrator]
    assert (await database.get_node_parameters(lead))["system_message"] == "Review financial data"
    # A lead as the editor creates one: its own Task Manager, Task Completed
    # and Lead instructions, which also hold the skills asked for.
    labels = {item["id"]: item["data"]["label"] for item in graph["nodes"]}
    types = {item["id"]: item["type"] for item in graph["nodes"]}
    assert [types[edge["source"]] for edge in edges_into(graph, lead, "input-tools")] == ["taskManager"]
    [review] = [edge["source"] for edge in edges_into(graph, lead, "input-task")]
    assert (await database.get_node_parameters(review))["parent_node_id"] == lead
    [instructions] = holders(graph, lead)
    assert labels[instructions].startswith("Lead instructions")
    assert {"team-delegation", "book-appointments"} <= set((await database.get_node_parameters(instructions))["skills_config"])
    assert "Manager instructions" not in labels.values()

    worker = await call("add_subagent", hire.talk(call="worker"), agent_type="aiAgent", target_member_id=lead, purpose="Check arithmetic")

    assert worker.activation_state == "saved", worker.summary
    graph = await saved(database)
    assert [edge["target"] for edge in graph["edges"] if edge["source"] == worker.member_id and edge["targetHandle"] == TEAM_INPUT] == [lead]
    assert (await database.get_node_parameters(worker.member_id))["system_message"] == "Check arithmetic"
    deeper = await call("add_subagent", hire.talk(call="deeper"), agent_type="ai_employee", target_member_id=lead)
    assert deeper.summary == "A new AI Employee manager reports to the Orchestrator. Select the Orchestrator for it."


@pytest.mark.parametrize("parent", ["root", "specialist", "outsider"])
async def test_the_parent_is_a_manager_on_the_team(builder, database, hire, approved, parent):
    outsider = "7:orchestrator_agent:9"
    graph = await saved(database)
    graph["nodes"].append(node(outsider, "orchestrator_agent", "Another Orchestrator"))
    await save_graph(database, graph)
    target = {"root": hire.root, "specialist": hire.specialists[0], "outsider": outsider}[parent]

    result = await call("add_subagent", hire.talk(), agent_type="aiAgent", target_member_id=target, purpose="Help")

    assert result.summary == "Select the Orchestrator or a connected team manager."
    assert await saved(database) == graph


async def test_ask_first_asks_for_the_orchestrator(builder, database, hire):
    result = await call("add_subagent", hire.talk(), agent_type="coding_agent", purpose="Build the booking page")

    assert result.activation_state == "blocked"
    [access] = result.required_access
    assert access["member_id"] == hire.orchestrator
    [grant] = [row for row in await list_access(database, WORKFLOW_ID, "owner") if row["id"] == access["request_id"]]
    assert grant["action"] == "Build the booking page" and grant["change_pending"]
    assert not any(item["type"] == "coding_agent" for item in (await saved(database))["nodes"])


async def test_ask_first_off_saves_directly_and_revoking_the_grant_stops_the_member(builder, database, hire):
    from services.approvals.rules import set_ask_first
    from services.plugin.base import NodeUserError

    await set_ask_first(database, WORKFLOW_ID, False)

    result = await call("add_subagent", hire.talk(call="coder"), agent_type="coding_agent", purpose="Build the booking page")

    assert result.activation_state == "saved" and not result.required_access, result.summary
    coder = result.member_id
    grants = await list_access(database, WORKFLOW_ID, "owner")
    [parent] = [grant for grant in grants if grant["capability"] == "coding_agent" and grant["member_id"] == hire.orchestrator]
    assert parent["approved"] and not parent["change_pending"]
    graph = await saved(database)
    types = {item["id"]: item["type"] for item in graph["nodes"]}
    tools = [edge["source"] for edge in edges_into(graph, coder, "input-tools")]
    # The member and each of its tools are bound to that grant.
    assert {grant["member_id"] for grant in grants if grant["parent_grant_id"] == parent["id"]} == {coder}
    assert len([grant for grant in grants if grant["parent_grant_id"] == parent["id"]]) == len(tools) + 1
    await assert_runtime_access(database, WORKFLOW_ID, tools[0], types[tools[0]], {"parent_node_id": coder})
    assert await decide_access(database, parent["id"], "owner", False)
    with pytest.raises(NodeUserError, match="owner removed permission"):
        await assert_runtime_access(database, WORKFLOW_ID, tools[0], types[tools[0]], {"parent_node_id": coder})
    with pytest.raises(NodeUserError, match="owner removed permission"):
        await assert_runtime_access(database, WORKFLOW_ID, coder, "coding_agent", {"parent_node_id": hire.orchestrator})


async def test_a_second_approval_for_the_same_specialist_acknowledges_it(builder, database, hire):
    requests = []
    for call_id, purpose in (("first", "Build the booking page"), ("second", "Build the price page")):
        review = await call("add_subagent", hire.talk(call=call_id), agent_type="coding_agent", purpose=purpose)
        [access] = review.required_access
        requests.append(access["request_id"])

    for request_id in requests:
        assert await decide_access(database, request_id, "owner", True)
        assert (await finish_approved_change(database, request_id, "owner"))["activation_state"] == "saved"

    graph = await saved(database)
    assert len([item for item in graph["nodes"] if item["type"] == "coding_agent"]) == 1
    assert not any(row["change_pending"] for row in await list_access(database, WORKFLOW_ID, "owner"))
