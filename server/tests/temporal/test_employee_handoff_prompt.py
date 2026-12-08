"""An AI Employee built in the editor is told to hand every request to the
team lead wired beneath it (services/agent_role.py).

The text is added by ``prepare_agent_payload`` after a personality skill has
replaced the System Message, so the personality cannot erase it, and only an
AI Employee lead with a team-lead teammate and no hired plan reads it. The
lead's tools and the assignment runtime are not involved: the test checks
the prepared system message only.
"""
from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from services.agent_role import employee_handoff_prompt, job_mission_note

pytestmark = pytest.mark.unit

PARAMETERS = {"provider": "openai", "model": "test-model", "system_message": "You are a helpful assistant"}
PERSONALITY = "# Assistant Personality\n\nYou are a helpful, harmless, and honest AI assistant."


def test_one_team_lead_is_named_with_its_spawn_tool():
    text = employee_handoff_prompt([("Orchestrator Agent", "spawn_orchestrator_agent_7fb35e08")])

    assert text.startswith("Your team: Orchestrator Agent runs it. ")
    assert "call spawn_orchestrator_agent_7fb35e08(instructions)" in text
    assert "Do not judge Orchestrator Agent by the tools listed on spawn_orchestrator_agent_7fb35e08" in text
    assert "Do not name a specialist or say who should do the work: Orchestrator Agent chooses." in text
    assert "wait_for_agents(agents=[its agent ID], timeout_seconds=300)" in text
    assert "- Call spawn_orchestrator_agent_7fb35e08 for each new request." in text


def test_several_team_leads_are_each_named():
    text = employee_handoff_prompt([("Research lead", "spawn_a"), ("Ops lead", "spawn_b")])

    assert text.startswith("Your teams: Research lead (spawn_a) and Ops lead (spawn_b) each run one; ")
    assert "call that team lead's spawn tool with the instructions" in text
    assert "who should do the work: it chooses." in text


def test_no_team_lead_gives_no_text():
    assert employee_handoff_prompt([]) == ""


@pytest.mark.parametrize(("plan", "lead"), [
    ({"orchestrator_node_id": "orchestrator"}, "the Orchestrator"), ({}, "your team lead"), (None, "your team lead")])
def test_the_job_note_says_who_chooses_the_specialist(plan, lead):
    assert f"do not tell {lead} who should do the work: it chooses." in job_mission_note(plan)


@pytest.fixture
def prepare_lead(monkeypatch, real_database):
    """The prepared payload of an instance lead whose one teammate is
    ``teammate_type``, on the real instance store."""
    from models.database import AgentTeam, TeamMember
    from services.agent_instances.service import AgentInstanceService
    from services.temporal.agent_activities import prepare_agent_payload
    from services.temporal.agent_instance_workflow import turn_context

    db = real_database

    async def run(*, lead_type="ai_employee", teammate_type="orchestrator_agent", label="Orchestrator Agent",
                  plan=None, skills=()):
        async with db.reserved_session() as session:
            session.add(AgentTeam(id="team", workflow_id="wf", team_lead_node_id="lead", execution_id="exec"))
            session.add(TeamMember(team_id="team", agent_node_id="lead", agent_type=lead_type, role="team_lead"))
            session.add(TeamMember(team_id="team", agent_node_id="mate", agent_type=teammate_type, role="teammate"))
            await session.commit()
        nodes = [{"id": "lead", "type": lead_type, "data": {}}, {"id": "mate", "type": teammate_type, "data": {}}]
        edges = [{"source": "mate", "target": "lead", "targetHandle": "input-teammates"}]
        runtime = {"nodes": nodes, "edges": edges, "user_id": "owner", "session_id": "session"}
        scope = {"workflow_id": "wf", "generation": 1, "team_id": "team", "job_id": "job",
                 "execution_id": "exec", "root_execution_id": "root", "lead_node_id": "lead"}
        store = AgentInstanceService(db)
        lead = await store.ensure_lead(scope=scope, template={"node_id": "lead", "node_type": lead_type,
            "parameters": PARAMETERS, "runtime_context": runtime, "initial_instructions": "check sf weather"},
            request_id="lead")
        admitted = await store.claim_run(lead["id"], request_id="initial")

        monkeypatch.setattr(db, "get_node_parameters", AsyncMock(return_value=PARAMETERS))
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
        monkeypatch.setattr("services.employees.team_runtime.employee_runtime_plan", AsyncMock(return_value=plan))
        monkeypatch.setattr("services.employees.team_runtime.admit_employee_runtime_job", AsyncMock())
        monkeypatch.setattr("services.plugin.edge_walker.collect_agent_connections",
                            AsyncMock(return_value=(None, list(skills), [], {}, None)))
        teammate = {"node_id": "mate", "node_type": teammate_type, "label": label, "parameters": PARAMETERS}
        monkeypatch.setattr("services.plugin.edge_walker.collect_teammate_connections", AsyncMock(return_value=[teammate]))
        return await prepare_agent_payload(turn_context(admitted))

    return run


def _spawn_name(prepared):
    return next(tool["name"] for tool in prepared["tools"] if tool.get("agent_operation") == "spawn")


async def test_an_ai_employee_lead_hands_requests_to_its_orchestrator(prepare_lead):
    from services.agent_instances.tools import orchestration_prompt

    prepared = await prepare_lead()

    handoff = employee_handoff_prompt([("Orchestrator Agent", _spawn_name(prepared))])
    assert prepared["system_message"].endswith(f"{orchestration_prompt()}\n\n{handoff}")


async def test_a_personality_does_not_erase_the_handoff(prepare_lead):
    personality = {"node_id": "master_assistant-personality", "master_skill_node_id": "master",
                   "node_type": "masterSkill", "skill_name": "assistant-personality",
                   "parameters": {"instructions": PERSONALITY}}

    prepared = await prepare_lead(skills=[personality])

    assert prepared["system_message"].startswith(PERSONALITY)
    assert employee_handoff_prompt([("Orchestrator Agent", _spawn_name(prepared))]) in prepared["system_message"]


async def test_an_ai_employee_with_specialists_wired_to_it_keeps_its_prompt(prepare_lead):
    from services.agent_instances.tools import orchestration_prompt

    prepared = await prepare_lead(teammate_type="web_agent", label="Web Agent")

    assert "Your team" not in prepared["system_message"]
    assert prepared["system_message"].endswith(orchestration_prompt())


@pytest.mark.parametrize(("lead_type", "teammate_type", "plan"), [
    ("orchestrator_agent", "ai_employee", None),
    ("ai_employee", "orchestrator_agent", {"lead_node_id": "lead"}),
])
async def test_only_an_editor_ai_employee_lead_reads_the_handoff(prepare_lead, lead_type, teammate_type, plan):
    prepared = await prepare_lead(lead_type=lead_type, teammate_type=teammate_type, plan=plan)

    assert "Your team" not in prepared["system_message"]
