"""Helpers for the MCP server tests: an employee the owner can talk to, and
the employee answering a run as its workflow would."""

from __future__ import annotations

import asyncio

from models.database import WorkflowControlExecution
from services.chat import ledger


def talk_graph(workflow_id: str, *, owner: str, reply: bool = True) -> dict:
    """A graph the owner can talk to: chat trigger, agent, Reply in Chat."""
    trigger, agent, answer_node = (f"{workflow_id}:chatTrigger:1", f"{workflow_id}:aiAgent:1", f"{workflow_id}:chatReply:1")

    def node(node_id, node_type, label):
        return {"id": node_id, "type": node_type, "position": {"x": 0, "y": 0}, "data": {"label": label}}

    nodes = [node(trigger, "chatTrigger", "Chat"), node(agent, "aiAgent", "Agent")]
    edges = [{"id": "e1", "source": trigger, "target": agent}]
    if reply:
        nodes.append(node(answer_node, "chatReply", "Reply in Chat"))
        edges.append({"id": "e2", "source": agent, "target": answer_node})
    return {"nodes": nodes, "edges": edges, "owner_id": owner}


async def employee(database, workflow_id: str, name: str, *, owner: str = "alice", status: str | None = "running", reply: bool = True) -> None:
    """A saved employee, with a live generation unless ``status`` is None."""
    data = talk_graph(workflow_id, owner=owner, reply=reply)
    assert await database.save_workflow(workflow_id, name, f"{name.replace(' ', '_')}_{workflow_id}", data)
    if status is None:
        return
    async with database.get_session() as session:
        session.add(
            WorkflowControlExecution(
                id=f"{workflow_id}-1",
                workflow_id=workflow_id,
                generation=1,
                execution_id=f"gen-{workflow_id}",
                root_execution_id=f"gen-{workflow_id}",
                graph_hash="0" * 64,
                graph_snapshot=data,
                status=status,
                idempotency_key=f"k-{workflow_id}",
            )
        )
        await session.commit()


async def live_run(database, workflow_id: str):
    """The run a message just started, once it is admitted."""
    for _ in range(500):
        run = await ledger.lane_run(database, workflow_id)
        if run is not None:
            return run
        await asyncio.sleep(0.01)
    raise AssertionError("no run was admitted")


async def answer(database, run_id: str, text: str | None = "Booked for Saturday.", **finish) -> None:
    """The employee answers the run, as its workflow would."""
    run = await ledger.start_run(database, run_id=run_id, temporal_workflow_id="tw", temporal_run_id="tr")
    if text is not None:
        await ledger.post_reply(database, run=run, node_id="n", text=text, execution_id=run.run_key)
    await ledger.finish_run(database, run_id=run_id, temporal_workflow_id="tw", temporal_run_id="tr", **({"success": True} | finish))
