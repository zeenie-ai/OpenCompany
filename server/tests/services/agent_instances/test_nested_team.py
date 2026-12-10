"""An agent with agents on its own team handle manages them, on any team:
AI Employee -> Orchestrator -> Web Agent, wired as in the editor."""
import pytest
from sqlmodel import select

from models.agent_instances import AgentDelivery
from models.database import AgentTeam, TeamMember, TeamTask
from services.agent_instances import AgentInstanceService, InstanceError

GRAPH = {"nodes": [{"id": "lead", "type": "ai_employee"}, {"id": "orch", "type": "orchestrator_agent"},
                   {"id": "web", "type": "web_agent"}],
         "edges": [{"source": "orch", "sourceHandle": "output-top", "target": "lead", "targetHandle": "input-teammates"},
                   {"source": "web", "sourceHandle": "output-top", "target": "orch", "targetHandle": "input-teammates"}]}


@pytest.fixture
async def team(real_database):
    db = real_database
    async with db.reserved_session() as session:
        session.add(AgentTeam(id="team", workflow_id="wf", team_lead_node_id="lead", execution_id="exec"))
        session.add(TeamMember(team_id="team", agent_node_id="lead", agent_type="ai_employee", role="team_lead"))
        for node, kind in (("orch", "orchestrator_agent"), ("web", "web_agent")):
            session.add(TeamMember(team_id="team", agent_node_id=node, agent_type=kind, role="teammate"))
        await session.commit()
    service = AgentInstanceService(db)
    scope = dict(workflow_id="wf", generation=1, team_id="team", job_id="exec", execution_id="exec",
                 lead_node_id="lead", runtime_context=GRAPH)
    lead = await service.ensure_lead(scope=scope, template={"node_id": "lead"}, request_id="firing")
    return db, service, {**scope, "agent_instance_id": lead["id"]}


def acting(scope, turn):
    return {**scope, "agent_instance_id": turn["instance"]["id"], "agent_run_id": turn["run_id"]}


async def finish(service, turn, text):
    instance, run = turn["instance"]["id"], turn["run_id"]
    await service.checkpoint(instance, run, expected_revision=turn["transcript_revision"], request_id="checkpoint",
        messages=[*turn["transcript"], *turn["messages"], {"role": "assistant", "content": text}],
        delivery_ids=turn["deliveries"])
    return await service.complete_run(instance, run, result={"response": text}, request_id="done")


async def reviews_for(db, recipient):
    async with db.get_session() as session:
        rows = (await session.execute(select(AgentDelivery).where(
            AgentDelivery.recipient_id == recipient, AgentDelivery.kind == "task_review"))).scalars().all()
    return [row.payload["task_id"] for row in rows]


async def stored(db, task_id):
    async with db.get_session() as session:
        return await session.get(TeamTask, task_id)


async def test_the_orchestrator_assigns_reviews_and_reports_its_own_team(team):
    db, service, lead = team
    handed = await service.execute("spawn", scope=lead, arguments={"instructions": "Check the weather in SF"},
                                   request_id="hand", template={"node_id": "orch", "node_type": "orchestrator_agent"})
    orch, outer = handed["agent"]["id"], handed["task"]["id"]
    assign = await service.claim_run(orch, request_id="assign")
    child = await service.execute("spawn", scope=acting(lead, assign), arguments={"instructions": "Fetch the SF forecast"},
                                  request_id="delegate", template={"node_id": "web", "node_type": "web_agent"})
    child_task = await stored(db, child["task"]["id"])
    assert (child_task.parent_agent_id, child_task.assigning_run_id) == ("orch", assign["run_id"])

    # Its turn ends before its team reports: its own task waits, and the lead
    # waiting for it keeps waiting.
    await finish(service, assign, "Assigned the forecast to the Web Agent.")
    assert (await stored(db, outer)).status == "running"
    waited = await service.execute("wait_for_agents", scope=lead, arguments={"agents": [orch]}, request_id="wait")
    assert waited["status"] == "pending"

    # The Web Agent's result goes to the Orchestrator, not to the lead.
    work = await service.claim_run(child["agent"]["id"], request_id="work")
    await finish(service, work, "62F and sunny.")
    assert await reviews_for(db, orch) == [child["task"]["id"]]
    assert await reviews_for(db, lead["agent_instance_id"]) == []

    # Woken by it, the Orchestrator accepts it and its own task goes to the lead.
    review = await service.claim_run(orch, request_id="review")
    read = await service.execute("get_task", scope=acting(lead, review), arguments={"task": child["task"]["id"]},
                                 request_id="read")
    await service.execute("accept_task", scope=acting(lead, review), arguments={"task_ref": read["task"]["task_ref"]},
                          request_id="accept")
    await finish(service, review, "SF: 62F and sunny.")
    assert (await stored(db, outer)).status == "submitted"
    assert await reviews_for(db, lead["agent_instance_id"]) == [outer]


async def test_an_agent_with_no_team_of_its_own_cannot_assign(team):
    _, service, lead = team
    handed = await service.execute("spawn", scope=lead, arguments={"instructions": "Check the weather in SF"},
                                   request_id="hand", template={"node_id": "orch", "node_type": "orchestrator_agent"})
    assign = await service.claim_run(handed["agent"]["id"], request_id="assign")
    child = await service.execute("spawn", scope=acting(lead, assign), arguments={"instructions": "Fetch the SF forecast"},
                                  request_id="delegate", template={"node_id": "web", "node_type": "web_agent"})
    work = await service.claim_run(child["agent"]["id"], request_id="work")
    with pytest.raises(InstanceError, match="lead_required"):
        await service.execute("spawn", scope=acting(lead, work), arguments={"instructions": "Anything"},
                              request_id="nested", template={"node_id": "orch", "node_type": "orchestrator_agent"})
