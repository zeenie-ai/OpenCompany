"""Real team graphs of a new hire, wired as the editor wires an AI Employee:
roles, isolation, private bindings, approvals and delivery."""
from __future__ import annotations

import pytest
import nodes  # noqa: F401

from constants import AI_AGENT_TYPES
from services.browser_agent_recipe import BROWSER_AGENT_ROLE
from services.employees.builder import (
    APPROVED_CONDITION, SEND_CONDITION, BuildError, BuildInputs, LibrarySkill, build_employee_graph,
)
from services.employees.apps import get_app
from services.employees.hire_request import HireEmployeeRequest
from services.employees.llm import LLMChoice
from services.employees.team_recipe import GENERAL, OPERATIONS, TRIGGER_NOT_FIRED, select_responsibilities, team_preview
from services.graph_build import label_key
from services.workflow_validator import validate_workflow

#: What every agent a hire adds runs on, and all that one bringing its own
#: role gets from the hire.
MODEL = {"provider": "openai", "model": "configured-model"}
SCHEDULE = {"kind": "schedule", "every": "weekday", "at": "08:15"}
TRIGGERS = [{"kind": "manual"}, SCHEDULE, {"kind": "app_event", "app": "WhatsApp"}]
TRIGGER_IDS = ["talk", "schedule", "app"]


def build(*, manual=True, trigger=None, allowed=lambda _: True, skills=(), job="Research customers and book appointments", memory=True, timezone="UTC", team=None):
    request = HireEmployeeRequest.model_validate({
        "idempotency_key": "team-test", "job": job, "name": "Maya", "role": "Receptionist",
        "apps": ["Google Calendar"] if manual else ["WhatsApp", "Google Calendar"],
        "steps": [{"title": "Research information"}, {"title": "Book appointments"}],
        "trigger": trigger or ({"kind": "manual"} if manual else {"kind": "app_event", "app": "WhatsApp"}), "team": team,
    })
    return build_employee_graph(BuildInputs(
        workflow_id="71", request=request, apps=[get_app("google_calendar")] if manual else [get_app("whatsapp"), get_app("google_calendar")],
        connected_app_ids={"google_calendar", "whatsapp"}, llm=LLMChoice(provider="openai", model="configured-model", local=False),
        team=True, allowed=allowed, skills=skills, memory=memory, timezone=timezone,
    ))


def node(built, role):
    return next(node for node in built.nodes if node["id"] == built.node_roles[role])


def type_of(built, node_id):
    return next(node["type"] for node in built.nodes if node["id"] == node_id)


def label(built, node_id):
    return next(node["data"]["label"] for node in built.nodes if node["id"] == node_id)


def specialists(built):
    """The reviewed team's members, in the order the owner reviewed them."""
    roles, found = built.node_roles, []
    while f"specialist_{len(found) + 1}" in roles:
        found.append(roles[f"specialist_{len(found) + 1}"])
    return found


def of_type(built, node_type):
    [member] = [member for member in specialists(built) if type_of(built, member) == node_type]
    return member


def team(built):
    """Every agent the hire made: the AI Employee, its Orchestrator, the specialists."""
    return [built.node_roles["talk_agent"], built.node_roles["orchestrator"], *specialists(built)]


def wired(built, agent, handle="input-tools"):
    """The nodes connected to ``agent``'s ``handle``."""
    return [edge["source"] for edge in built.edges if edge["target"] == agent and edge.get("targetHandle") == handle]


def lead_of(built, member):
    """The agent ``member`` reports to: where its team edge goes."""
    [lead] = [edge["target"] for edge in built.edges if edge["source"] == member and edge.get("targetHandle") == "input-teammates"]
    return lead


def inflows(built, *targets):
    """The main-flow edges into ``targets``: (source, target, condition)."""
    return sorted(((edge["source"], edge["target"], (edge.get("data") or {}).get("condition")) for edge in built.edges
                   if edge["target"] in targets and edge.get("targetHandle") == "input-main"), key=lambda flow: flow[:2])


def no_teammate_delivers(built):
    teammates = set(team(built)) - {built.node_roles["talk_agent"]}
    return not any(edge["source"] in teammates and edge.get("targetHandle") == "input-main" for edge in built.edges)


@pytest.mark.parametrize("manual", [True, False])
async def test_reviewed_empty_roster_creates_only_the_two_permanent_roles(manual):
    from services.node_registry import get_node_class

    built = build(manual=manual, team=[])
    roles = built.node_roles
    assert built.team_plan is None and specialists(built) == []
    assert {item["id"] for item in built.nodes if item["type"] in AI_AGENT_TYPES} == {roles["talk_agent"], roles["orchestrator"]}
    assert lead_of(built, roles["orchestrator"]) == roles["talk_agent"]
    # With no worker, the Orchestrator's own role says which ability is missing.
    assert built.parameters[roles["orchestrator"]] == MODEL
    assert "which ability is missing" in get_node_class("orchestrator_agent").agent_role
    report = await validate_workflow(built.nodes, built.edges, parameters_by_id=built.parameters)
    assert report["errors"] == []


@pytest.mark.parametrize("manual", [True, False])
@pytest.mark.parametrize("memory", [True, False])
def test_each_tool_node_has_one_owner_and_private_clock(manual, memory):
    built = build(manual=manual, memory=memory, timezone="Asia/Kolkata")
    owners = {}
    for edge in built.edges:
        if edge.get("targetHandle") == "input-tools":
            owners.setdefault(edge["source"], set()).add(edge["target"])
    assert all(len(targets) == 1 for targets in owners.values()), owners
    for agent in team(built):
        tools = [tool for tool, targets in owners.items() if targets == {agent}]
        [clock] = [tool for tool in tools if type_of(built, tool) == "currentTimeTool"]
        assert built.parameters[clock] == {"timezone": "Asia/Kolkata"}
        assert sum(type_of(built, tool) == "simpleMemory" for tool in tools) == int(memory)


def test_selection_is_bounded_and_job_specific():
    assert team_preview("Research competitors") == [{"key": "research", "name": "Research", "kind": "specialist",
                                                     "reports_to": "orchestrator", "responsibility": "Researches information"}]
    assert [role.key for role in select_responsibilities("Manage meetings and Gmail", ["Google Calendar"])] == ["calendar", "operations"]
    assert 1 <= len(select_responsibilities("Do a task")) <= 3
    assert len(select_responsibilities("Research software and social posts and email appointments")) == 3


def web_search_owners(built):
    searches = {item["id"] for item in built.nodes if item["type"] == "duckduckgoSearch"}
    assert searches
    return {edge["target"] for edge in built.edges if edge["source"] in searches and edge.get("targetHandle") == "input-tools"}


WEATHER = {"key": "weather", "name": "SF Weather Specialist", "responsibility": "Checks the weather in San Francisco"}


def test_work_no_specialty_covers_gets_a_general_agent():
    assert select_responsibilities("Do a task") == [GENERAL]
    assert (GENERAL.key, GENERAL.node_type) == ("general", "aiAgent")
    assert select_responsibilities("Do a task", default=OPERATIONS) == [OPERATIONS]
    assert team_preview("Check the weather in San Francisco") == [{
        "key": "general", "name": "General tasks", "kind": "specialist", "reports_to": "orchestrator",
        "responsibility": "Handles work no specialist covers"}]


async def test_a_custom_role_is_a_general_agent_that_takes_web_search():
    built = build(job="Check the weather in San Francisco", team=[WEATHER])
    [member] = specialists(built)
    assert type_of(built, member) == "aiAgent"
    assert label(built, member) == "SF Weather Specialist"
    # An AI Agent brings no role of its own: its responsibility is its System Message.
    assert built.parameters[member] == {**MODEL, "system_message": "Your responsibility is: Checks the weather in San Francisco."}
    assert web_search_owners(built) == {member}
    report = await validate_workflow(nodes=built.nodes, edges=built.edges, parameters_by_id=built.parameters)
    assert report["errors"] == [], report["errors"]


def test_web_search_goes_to_the_research_member_else_to_the_general_one():
    built = build(team=[{"key": "calendar", "name": "Appointments", "responsibility": "Checks your calendar and appointments"}, WEATHER])
    calendar, weather = specialists(built)
    assert type_of(built, calendar) == "productivity_agent"
    assert web_search_owners(built) == {weather}
    built = build(team=[WEATHER, {"key": "research", "name": "Research", "responsibility": "Researches information"}])
    weather, research = specialists(built)
    assert type_of(built, research) == "web_agent"
    assert web_search_owners(built) == {research}


def test_specialists_bring_their_own_roles_and_others_get_only_their_responsibility():
    built = build(team=[{"key": "research", "name": "Research", "responsibility": "Researches information"},
                        {"key": "books", "name": "Bookkeeper", "responsibility": "Reconcile {{ledger.total}} invoices"}])
    roles = built.node_roles
    research, books = specialists(built)
    assert (type_of(built, research), type_of(built, books)) == ("web_agent", "aiAgent")
    # The hire writes nothing for an agent that brings its own role.
    assert built.parameters[research] == built.parameters[roles["orchestrator"]] == MODEL
    # Words from the review are never read as a template.
    assert built.parameters[books] == {**MODEL, "system_message": "Your responsibility is: Reconcile { {ledger.total} } invoices."}
    # With no library skill matching it, a member has no Skills node.
    for index, member in enumerate(specialists(built), 1):
        assert wired(built, member, "input-skill") == [] and f"specialist_{index}_skills" not in roles


def test_new_browser_employee_gets_complete_private_capability():
    built = build(job="Use the browser to read website accounts")
    member = of_type(built, "browser_agent")
    tools = [item for item in built.nodes if item["id"] in wired(built, member)]
    assert {item["type"] for item in tools} >= {"browser", "visionAnalyze"}
    browser = next(item for item in tools if item["type"] == "browser")
    assert [edge["target"] for edge in built.edges if edge.get("source") == browser["id"] and edge.get("targetHandle") == "input-tools"] == [member]
    # With no library skill for it, the browser bundle's own Skills node, as the editor creates it.
    [skills] = wired(built, member, "input-skill")
    assert built.node_roles[f"specialist_{specialists(built).index(member) + 1}_skills"] == skills
    assert label(built, skills) == "Browser instructions"
    config = built.parameters[skills]["skills_config"]
    assert set(config) == {"browser-skill", "skill"} and config["browser-skill"]["enabled"]
    assert len(wired(built, member, "input-context")) == 1
    # The editor's Browser Agent role, with nothing from the hire after it.
    assert built.parameters[member] == {**MODEL, "system_message": BROWSER_AGENT_ROLE}


def test_a_matching_library_skill_joins_the_browser_skills_on_one_node():
    notes = LibrarySkill("site-notes", "Website research notes", "Write down each page's address.")
    built = build(job="Use the browser to read website accounts", skills=[notes])
    member = of_type(built, "browser_agent")
    [skills] = wired(built, member, "input-skill")
    assert built.node_roles[f"specialist_{specialists(built).index(member) + 1}_skills"] == skills
    assert label(built, skills) == "Browser Agent instructions"
    config = built.parameters[skills]["skills_config"]
    assert set(config) == {"skill", "site-notes", "browser-skill"}
    assert config["site-notes"]["instructions"] == notes.instructions


def test_browser_employee_respects_companion_node_policy():
    with pytest.raises(BuildError, match="Browser tools"):
        build(job="Use the browser to read website accounts", allowed=lambda kind: kind != "visionAnalyze")
    with pytest.raises(BuildError, match="Browser Agent"):
        build(job="Use the browser to read website accounts", allowed=lambda kind: kind != "browser_agent")


def test_reviewed_browser_specialist_keeps_the_browser_when_a_researcher_is_listed_first():
    built = build(job="Use the browser to verify balances", team=[
        {"key": "research", "name": "Research", "responsibility": "Research public records"},
        {"key": "checks", "name": "Browser AI Agent", "responsibility": "Verify balances"},
    ])
    research, checks = specialists(built)
    assert (type_of(built, research), type_of(built, checks)) == ("web_agent", "browser_agent")
    [browser] = [item for item in built.nodes if item["type"] == "browser"]
    assert [edge["target"] for edge in built.edges if edge["source"] == browser["id"]] == [checks]


@pytest.mark.parametrize("job", ["Develop software", "Create a dynamic interactive weather report site", "Build a web app"])
async def test_new_coding_employee_gets_its_own_connected_pi_tools(job):
    from services.coding_agent_recipe import default_pi_tool_types
    from services.node_registry import get_node_class

    built = build(job=job)
    member = of_type(built, "coding_agent")
    tools = [item for item in built.nodes if item["type"] in default_pi_tool_types()]
    assert {item["type"] for item in tools} == set(default_pi_tool_types())
    assert len(tools) == len(default_pi_tool_types())
    for tool in tools:
        assert tool["id"] in wired(built, member)
        assert tool["data"]["label"] == get_node_class(tool["type"]).display_name
        assert [edge["target"] for edge in built.edges if edge["source"] == tool["id"]
                and edge.get("targetHandle") == "input-tools"] == [member]
    # Its own role on the configured model, and no Skills node with no library skill for it.
    assert built.parameters[member] == MODEL
    assert wired(built, member, "input-skill") == []
    assert len(wired(built, member, "input-context")) == 1
    report = await validate_workflow(nodes=built.nodes, edges=built.edges, parameters_by_id=built.parameters)
    assert report["errors"] == [], report["errors"]


def test_coding_employee_respects_companion_node_policy():
    with pytest.raises(BuildError, match="Pi coding tools"):
        build(job="Develop software", allowed=lambda kind: kind != "piBash")
    with pytest.raises(BuildError, match="coding specialist"):
        build(job="Build a website", allowed=lambda kind: kind != "coding_agent")


def test_researching_an_existing_website_does_not_grant_coding_tools():
    roles = select_responsibilities("Read a website and create a report about that website", ["Web browser"])
    assert [role.key for role in roles] == ["research"]


@pytest.mark.parametrize("trigger", TRIGGERS, ids=TRIGGER_IDS)
def test_role_prompts_describe_the_tools_the_ai_employee_and_orchestrator_own(trigger):
    built = build(manual=trigger["kind"] == "manual", trigger=trigger)
    roles = built.node_roles
    employee, lead = roles["talk_agent"], roles["orchestrator"]
    instructions = built.parameters[employee]["system_message"]
    # The AI Employee keeps the employee's instructions: who they are, the job, the routine, the rules.
    assert instructions.startswith("You are Maya, receptionist for the owner.")
    assert "Research customers and book appointments" in instructions and "2. Book appointments" in instructions
    assert "Ground rules:" in instructions
    # It owns the Agent Builder and the team; the Checklist and Canvas are the Orchestrator's.
    assert {"agentBuilder", "taskManager"} <= {type_of(built, tool) for tool in wired(built, employee)}
    assert {"writeTodos", "canvas", "taskManager"} <= {type_of(built, tool) for tool in wired(built, lead)}
    assert "agent_builder" in instructions and "submit_job" not in instructions
    assert "write_todos" not in instructions and "canvas tool" not in instructions
    # The Orchestrator's type brings its role: the hire writes it no words.
    assert built.parameters[lead] == MODEL


def test_a_report_that_waits_at_the_gate_is_written_as_a_draft():
    built = build(manual=False, trigger={"kind": "schedule", "every": "weekday", "at": "08:15"})
    assert "gate" in built.node_roles
    instructions = built.parameters[built.node_roles["talk_agent"]]["system_message"]
    assert "it is shown to them as a draft" in instructions
    assert "go out as you write them" not in instructions


def test_shipped_hire_allowlist_allows_the_complete_coding_bundle():
    from services.coding_agent_recipe import default_pi_tool_types
    from services.node_allowlist import get_node_allowlist_service

    built = build(job="Develop software", allowed=get_node_allowlist_service().is_hire_allowed)
    member = of_type(built, "coding_agent")
    assert set(default_pi_tool_types()) <= {type_of(built, tool) for tool in wired(built, member)}


def test_hire_refuses_a_recipe_that_reintroduces_shared_tools(monkeypatch):
    from services.employees import team_recipe
    from services.graph_build import tool_edge

    compose = team_recipe.build_team

    def broken_recipe(built, inputs):
        team = compose(built, inputs)
        tool = next(edge["source"] for edge in team.edges if edge.get("targetHandle") == "input-tools"
                    and edge.get("target") == team.node_roles["talk_agent"])
        team.edges.append(tool_edge(tool, team.node_roles["orchestrator"]).to_dict())
        return team

    monkeypatch.setattr(team_recipe, "build_team", broken_recipe)
    with pytest.raises(BuildError) as error:
        build()
    assert error.value.code == "invalid_tool_ownership"


def test_manual_team_has_one_ai_employee_its_orchestrator_and_scoped_specialists():
    built = build(skills=[LibrarySkill("calendar-care", "Book appointments", "Check for conflicts."), LibrarySkill("software-style", "Write software", "Prefer clear code.")])
    roles = built.node_roles
    employee, lead = roles["talk_agent"], roles["orchestrator"]
    assert roles["agent"] == employee != lead
    assert node(built, "talk_agent")["type"] == "ai_employee"
    assert node(built, "orchestrator")["type"] == "orchestrator_agent"
    assert built.team_plan is None
    members = specialists(built)
    assert 1 <= len(members) <= 3
    assert {type_of(built, member) for member in members} >= {"web_agent", "productivity_agent"}
    for agent in team(built):
        assert built.parameters[agent]["model"] == "configured-model"
        assert len(wired(built, agent, "input-context")) == 1
    # Only the AI Employee reads its trigger's message; no teammate gets a prompt.
    assert built.parameters[employee]["prompt"] == "{{chat.message}}"
    assert not any("prompt" in built.parameters[agent] for agent in team(built)[1:])
    all_contexts = [edge["source"] for edge in built.edges if edge["targetHandle"] == "input-context"]
    assert len(set(all_contexts)) == len(all_contexts)
    # A library skill goes only to the specialist whose role it matches.
    calendar = of_type(built, "productivity_agent")
    [holder] = wired(built, calendar, "input-skill")
    assert holder == roles[f"specialist_{members.index(calendar) + 1}_skills"]
    assert label(built, holder) == "Appointments instructions"
    assert set(built.parameters[holder]["skills_config"]) == {"skill", "calendar-care"}
    assert wired(built, of_type(built, "web_agent"), "input-skill") == []
    # Each specialist reports to the Orchestrator, which reports to the AI Employee.
    assert {lead_of(built, member) for member in members} == {lead}
    assert lead_of(built, lead) == employee
    assert built.parameters[roles["task_trigger"]]["parent_node_id"] == employee
    assert built.parameters[roles["orchestrator_task_trigger"]]["parent_node_id"] == lead


def test_only_the_ai_employee_answers_and_no_teammate_reaches_a_delivery_node():
    built = build()
    roles = built.node_roles
    employee, talk_reply = roles["talk_agent"], roles["talk_reply"]
    assert [item["id"] for item in built.nodes if item["type"] == "chatReply"] == [talk_reply]
    assert "job_reply" not in roles and not any(item["type"] == "employeeJob" for item in built.nodes)
    assert built.parameters[talk_reply]["message"] == "{{" + label_key(node(built, "talk_agent")["data"]["label"]) + ".response}}"
    assert inflows(built, talk_reply) == [(employee, talk_reply, SEND_CONDITION)]
    assert inflows(built, employee) == [(roles["trigger"], employee, None)]
    assert no_teammate_delivers(built)


def test_an_app_hire_takes_recipients_from_its_trigger_and_answers_each_trigger_in_its_own_place():
    built = build(manual=False)
    roles = built.node_roles
    employee, trigger, talk = roles["talk_agent"], roles["trigger"], roles["talk_trigger"]
    gate, reply, talk_reply = roles["gate"], roles["reply"], roles["talk_reply"]
    trigger_key, gate_key, employee_key = (label_key(node(built, role)["data"]["label"]) for role in ("trigger", "gate", "talk_agent"))
    # One AI Employee takes both triggers: no separate Talk agent.
    assert roles["agent"] == employee and type_of(built, employee) == "ai_employee"
    assert not any(item["data"]["label"].startswith("Talk with") for item in built.nodes)
    assert built.parameters[employee]["prompt"] == ""
    assert wired(built, employee, "input-context") == [roles["context"]]
    # The recipient is this run's sender, through the gate; the draft is the AI Employee's answer.
    assert built.parameters[gate]["recipient"] == "{{" + trigger_key + ".sender_phone}}"
    assert built.parameters[gate]["draft"] == "{{" + employee_key + ".response}}"
    assert built.parameters[reply]["phone"] == "{{" + gate_key + ".recipient}}"
    assert built.parameters[talk_reply]["message"] == "{{" + employee_key + ".response}}"
    assert inflows(built, employee, gate, reply, talk_reply) == sorted([
        (trigger, employee, None), (talk, employee, None),
        # The gate answers the app's runs: it stops in Talk's, and in the runs
        # the AI Employee's Task Completed trigger starts, which report in Talk.
        (trigger, gate, None), (employee, gate, None), (talk, gate, TRIGGER_NOT_FIRED),
        (roles["task_trigger"], gate, TRIGGER_NOT_FIRED),
        (gate, reply, APPROVED_CONDITION), (trigger, reply, None),
        # Reply in Chat answers Talk: it stops in the app's runs.
        (employee, talk_reply, None), (trigger, talk_reply, TRIGGER_NOT_FIRED),
    ], key=lambda flow: flow[:2])
    assert no_teammate_delivers(built)


def test_a_schedule_hire_reports_in_talk_and_through_its_gate_only_in_its_own_runs():
    built = build(manual=False, trigger=SCHEDULE)
    roles = built.node_roles
    employee, trigger, talk = roles["talk_agent"], roles["trigger"], roles["talk_trigger"]
    gate, notify, talk_reply = roles["gate"], roles["notify"], roles["talk_reply"]
    gate_key, employee_key = (label_key(node(built, role)["data"]["label"]) for role in ("gate", "talk_agent"))
    # Reply in Chat posts the reports too, so there is no Post to Talk.
    assert "report_post" not in roles and [item["id"] for item in built.nodes if item["type"] == "chatReply"] == [talk_reply]
    assert built.parameters[employee]["prompt"] == ""
    assert built.parameters[gate]["draft"] == "{{" + employee_key + ".response}}"
    assert built.parameters[notify]["message"] == "{{" + gate_key + ".text}}"
    assert inflows(built, employee, gate, notify, talk_reply) == sorted([
        (trigger, employee, None), (talk, employee, None),
        # The report gate stops in Talk's runs and in the Task Completed trigger's.
        (trigger, gate, None), (employee, gate, None), (talk, gate, TRIGGER_NOT_FIRED),
        (roles["task_trigger"], gate, TRIGGER_NOT_FIRED),
        (gate, notify, APPROVED_CONDITION),
        (employee, talk_reply, SEND_CONDITION),
    ], key=lambda flow: flow[:2])
    assert no_teammate_delivers(built)


@pytest.mark.parametrize("trigger", TRIGGERS, ids=TRIGGER_IDS)
def test_every_new_hire_can_answer_first_and_report_through_task_completed(trigger):
    """A new Start lets the AI Employee answer a Talk message once the work is
    assigned when the run its Task Completed trigger starts can report the
    result: one trigger with no filter, out of whatever Talk's runs stay out
    of, with a team lead to hand the work to."""
    from services.agent_instances.protocol import decide_reply_first
    from services.task_trigger_routing import lead_reports_later, missing_review_stops

    built = build(manual=trigger["kind"] == "manual", trigger=trigger)
    employee = built.node_roles["talk_agent"]
    graph = {"nodes": built.nodes, "edges": built.edges, "parameters": built.parameters}

    assert missing_review_stops(employee, built.nodes, built.edges) == {}
    assert lead_reports_later(employee, built.nodes, built.edges, built.parameters)
    assert decide_reply_first(employee, "ai_employee", {"lead_reply_version": 1}, graph)
    # Without the edge an app or schedule hire's Task Completed run would reach its gate.
    older = [edge for edge in built.edges if edge["source"] != built.node_roles["task_trigger"] or edge["targetHandle"] == "input-task"]
    assert bool(missing_review_stops(employee, built.nodes, older)) is ("gate" in built.node_roles)
    assert decide_reply_first(employee, "ai_employee", {"lead_reply_version": 1}, {**graph, "edges": older}) is ("gate" not in built.node_roles)


def test_unavailable_registered_specialist_uses_configured_custom_agent():
    built = build(allowed=lambda kind: kind != "web_agent")
    [researcher] = [member for member in specialists(built) if label(built, member) == "Research"]
    assert type_of(built, researcher) == "aiAgent"
    # The stand-in brings no role of its own, so the hire writes its responsibility.
    assert built.parameters[researcher] == {**MODEL, "system_message": "Your responsibility is: Researches information."}


@pytest.mark.parametrize("trigger", TRIGGERS, ids=TRIGGER_IDS)
@pytest.mark.parametrize("library", [False, True])
def test_each_lead_owns_its_task_board_and_instructions_under_default_hire_policy(trigger, library):
    from services.graph_build import skill_edge, tool_edge
    from services.node_allowlist import get_node_allowlist_service

    selected = [LibrarySkill("report-style", "Custom format", "Use the owner's saved report format.")] if library else []
    built = build(manual=trigger["kind"] == "manual", trigger=trigger, skills=selected,
                  allowed=get_node_allowlist_service().is_hire_allowed)
    roles = built.node_roles
    employee, lead = roles["talk_agent"], roles["orchestrator"]
    assert built.trigger["kind"] == trigger["kind"] and built.team_plan is None
    assert roles["agent"] == employee
    assert not {"talk_task_manager", "talk_skills", "job_reply"} & set(roles)
    assert {item["id"] for item in built.nodes if item["type"] == "taskManager"} == {roles["task_manager"], roles["orchestrator_task_manager"]}
    assert {item["id"] for item in built.nodes if item["type"] == "taskTrigger"} == {roles["task_trigger"], roles["orchestrator_task_trigger"]}
    for owner, manager, review, holder in (
        (employee, roles["task_manager"], roles["task_trigger"], roles["lead_skills"]),
        (lead, roles["orchestrator_task_manager"], roles["orchestrator_task_trigger"], roles["orchestrator_skills"]),
    ):
        assert [edge for edge in built.edges if edge["source"] == manager] == [tool_edge(manager, owner).to_dict()]
        assert [edge for edge in built.edges if edge["source"] == holder] == [skill_edge(holder, owner).to_dict()]
        assert wired(built, owner, "input-skill") == [holder]
        # The AI Employee's trigger also stops the gate its Talk trigger stops.
        stopped = [roles["gate"]] if owner == employee and "gate" in roles else []
        assert [edge["target"] for edge in built.edges if edge["source"] == review] == [owner, *stopped]
        assert wired(built, owner, "input-task") == [review]
        assert built.parameters[manager] == {}
        assert built.parameters[review]["parent_node_id"] == owner
        assert built.parameters[holder]["skill_folder"] == "assistant"
    lead_skills = built.parameters[roles["orchestrator_skills"]]["skills_config"]
    assert set(lead_skills) == {"skill", "team-delegation"} and lead_skills["team-delegation"]["instructions"]
    employee_skills = built.parameters[roles["lead_skills"]]["skills_config"]
    assert employee_skills["team-delegation"]["instructions"]
    if library:
        assert roles["skills"] == roles["lead_skills"]
        assert set(employee_skills) == {"skill", "report-style", "team-delegation"}
        assert employee_skills["report-style"]["instructions"] == selected[0].instructions
    else:
        assert "skills" not in roles
        assert set(employee_skills) == {"skill", "team-delegation"}


@pytest.mark.parametrize("kind", ["ai_employee", "orchestrator_agent", "taskManager", "taskTrigger", "masterSkill"])
def test_required_team_capabilities_fail_closed(kind):
    with pytest.raises(BuildError):
        build(allowed=lambda candidate: candidate != kind)


async def test_team_passes_real_live_contract_validation():
    built = build()
    report = await validate_workflow(nodes=built.nodes, edges=built.edges, parameters_by_id=built.parameters)
    assert report["errors"] == [], report["errors"]


async def test_reviewed_hierarchy_is_the_saved_graph_even_when_worker_precedes_manager():
    built = build(team=[
        {"key": "research", "name": "Researcher", "responsibility": "Collect evidence", "reports_to": "editor"},
        {"key": "editor", "name": "Editor", "kind": "employee", "responsibility": "Review evidence"},
    ])
    roles = built.node_roles
    research, editor = specialists(built)
    assert (type_of(built, research), type_of(built, editor)) == ("web_agent", "ai_employee")
    # The reviewed reporting lines are the graph's team edges; there is no plan beside them.
    assert built.team_plan is None
    assert lead_of(built, research) == editor
    assert lead_of(built, editor) == roles["orchestrator"]
    assert lead_of(built, roles["orchestrator"]) == roles["talk_agent"]
    # The member AI Employee leads its worker with its own Task Manager and Task Completed.
    assert built.parameters[editor] == {**MODEL, "system_message": "Your responsibility is: Review evidence."}
    assert [type_of(built, tool) for tool in wired(built, editor)].count("taskManager") == 1
    [review] = wired(built, editor, "input-task")
    assert built.parameters[review]["parent_node_id"] == editor
    report = await validate_workflow(built.nodes, built.edges, parameters_by_id=built.parameters)
    assert report["errors"] == [], report["errors"]
