"""A turn that waits on its teammates (``wait_for_agents``), on a real server.

The wait is one durable timer that a ``wake`` Signal ends early, between two
reads of the teammates' state. It used to be up to 30 one-second timers, each
followed by a read that recorded the whole tool input again: 15 MB of history
for one wait. A read that finds a message or a report already in the turn's
inbox allows no time (the wake for it came before the wait began), so the turn
goes on at once. Each scenario runs in its own subprocess, and only when
TEMPORAL_TEST_CLI names a native Temporal CLI binary.
"""

from __future__ import annotations

import asyncio
import os
import subprocess
import sys
from pathlib import Path
from uuid import uuid4

import pytest
from temporalio import activity, workflow
from temporalio.api.enums.v1 import EventType
from temporalio.testing import WorkflowEnvironment
from temporalio.worker import Replayer, Worker

import services.agent_instances  # noqa: F401  (loaded before any workflow task; see below)
from services.llm.protocol import Message, ToolCall, message_to_wire
from services.temporal.agent_workflow import AgentWorkflow
from services.temporal.patches import activate_patch

# A turn imports services.agent_instances when it starts. The backend has it
# loaded long before any workflow task runs. A scenario's subprocess would
# import it cold inside its first task, and under load that import can outlast
# the SDK's two-second deadlock detector, which interrupts it halfway and
# leaves the task failing on every retry.

QUEUE = "agent-instance-wait-gate"
MARKER = "agent-instance-wait-signal-v1"
WORKFLOWS = [AgentWorkflow]
_WAIT = 20

# Counted in recorded inputs: one per copy of the settings an input carries.
SENTINEL = "one-copy-of-the-settings"
SNAPSHOT = {"manager": {"skills": "s" * 150_000 + SENTINEL}}
SNAPSHOT_BYTES = 150_000

# What the fake status read answers, in order, and the wait it allows.
ANSWERS: list[str] = []
SECONDS = [30]
READS: list[str] = []
ADMITS: list[dict] = []


def _tool(run_id: str) -> dict:
    identity = {"agent_instance_id": "instance-1", "agent_run_id": run_id, "role": "lead"}
    return {
        "name": "wait_for_agents", "node_type": "taskManager", "version": 1, "tool_node_id": "manager",
        "parameters": {}, "tool_info": {}, "needs_canvas": True,
        "definition": {"name": "wait_for_agents", "description": "wait", "parameters": {"type": "object", "properties": {}}},
        "agent_operation": "wait_for_agents", "execution_traits": ["waits_for_child"],
        "agent_runtime_ref": 1, "agent_runtime": identity,
    }


@activity.defn(name="agent.prepare_payload")
async def _prepare(context: dict) -> dict:
    return {
        "node_id": "agent", "node_type": "ai_employee", "provider": "openai", "model": "stub",
        "workflow_id": "graph", "session_id": "session", "system_message": "Coordinate", "user_prompt": "Wait",
        "tools": [_tool(context["agent_run_id"])], "max_iterations": 4, "memory_node_id": "", "compaction_threshold": None,
        # As production prepares it: the settings in the payload and again in
        # the context its lifecycle bindings share.
        "parameter_snapshot": SNAPSHOT,
        "agent_tool_runtime": {"parameter_snapshot": SNAPSHOT, "nodes": [], "edges": [], "session_id": "session"},
    }


@activity.defn(name="agent.execute_llm_step")
async def _llm(payload: dict) -> dict:
    if payload["iteration"] >= 1:
        return {"kind": "final", "content": "done",
                "assistant_message": message_to_wire(Message(role="assistant", content="done")),
                "usage": {"total_tokens": 3}}
    calls = [{"id": "call-1", "name": "wait_for_agents", "args": {}}]
    return {"kind": "tool_calls", "calls": calls,
            "assistant_message": message_to_wire(Message(role="assistant", tool_calls=[ToolCall(**call) for call in calls])),
            "usage": {"total_tokens": 3}}


@activity.defn(name="agent.instance.admit")
async def _admit(payload: dict) -> dict:
    ADMITS.append(payload)
    return {"allowed": True}


@activity.defn(name="agent.instance.drain")
async def _drain(payload: dict) -> dict:
    return {"halted": False, "messages": [], "deliveries": []}


@activity.defn(name="agent.instance.tool")
async def _status(payload: dict) -> dict:
    READS.append(activity.info().activity_id)
    status = ANSWERS[min(len(READS), len(ANSWERS)) - 1]
    return {"success": True, "status": status, "agents": [], "timeout_seconds": SECONDS[0]}


@activity.defn(name="agent.instance.checkpoint")
async def _checkpoint(payload: dict) -> dict:
    return {"revision": int(payload["expected_revision"]) + 1}


@activity.defn(name="agent.broadcast_progress")
async def _broadcast(payload: dict) -> dict:
    return {}


@activity.defn(name="agent.store_output")
async def _store(payload: dict) -> dict:
    return {}


@activity.defn(name="agent.skill.clear")
async def _clear(payload: dict) -> dict:
    return {}


@activity.defn(name="execution_control.register")
async def _register(payload: dict) -> dict:
    return {"participant_state": "running", "participant_revision": 0}


@activity.defn(name="execution_control.unregister")
async def _unregister(payload: dict) -> dict:
    return {}


ACTIVITIES = [_prepare, _llm, _admit, _drain, _status, _checkpoint, _broadcast, _store, _clear, _register, _unregister]


def _input(run_id: str) -> dict:
    """A team lead's turn in a team with no hire plan: it waits, it does not park."""
    return {"node_id": "agent", "node_type": "ai_employee", "workflow_id": "graph",
            "agent_lifecycle_version": 1, "agent_instance_id": "instance-1", "agent_run_id": run_id,
            "execution_control_version": 1, "controller_workflow_id": "controller", "generation": 1,
            "execution_control_revision": 0}


def _events(history, event_type) -> list:
    return [event for event in history.events if event.event_type == event_type]


def _scheduled(history, name: str) -> list:
    return [event.activity_task_scheduled_event_attributes
        for event in _events(history, EventType.EVENT_TYPE_ACTIVITY_TASK_SCHEDULED)
        if event.activity_task_scheduled_event_attributes.activity_type.name == name]


def _has_marker(history) -> bool:
    return any(MARKER.encode() in payload.data
        for event in _events(history, EventType.EVENT_TYPE_MARKER_RECORDED)
        for payloads in event.marker_recorded_event_attributes.details.values()
        for payload in payloads.payloads)


def _tail(history) -> list[str]:
    return [f"{event.event_id}:{EventType.Name(event.event_type).removeprefix('EVENT_TYPE_')}" for event in history.events[-14:]]


async def _until_history(handle, predicate, what: str):
    deadline = asyncio.get_running_loop().time() + _WAIT
    while True:
        history = await handle.fetch_history()
        if predicate(history):
            return history
        if asyncio.get_running_loop().time() > deadline:
            raise AssertionError(f"Timed out waiting for {what}: tail={_tail(history)} reads={READS}")
        await asyncio.sleep(0.1)


def _waiting(history) -> bool:
    return bool(_events(history, EventType.EVENT_TYPE_TIMER_STARTED))


def _worker(client, patch_activation_callback=activate_patch) -> Worker:
    # No cache: every task replays the run, so the wake count is rebuilt from
    # the recorded Signals and a nondeterministic branch fails a task.
    return Worker(client, task_queue=QUEUE, workflows=WORKFLOWS, activities=ACTIVITIES,
        max_cached_workflows=0, patch_activation_callback=patch_activation_callback)


async def _start(client, mode: str):
    run_id = f"run-{mode}-{uuid4().hex}"
    return await client.start_workflow("AgentWorkflow", _input(run_id), id=f"agent-instance-run:{run_id}", task_queue=QUEUE)


async def _replays(history) -> None:
    replay = await Replayer(workflows=WORKFLOWS).replay_workflow(history, raise_on_replay_failure=False)
    assert replay.replay_failure is None, replay.replay_failure


def _one_wait(history) -> None:
    """One timer between two admitted reads, behind the marker."""
    assert _has_marker(history)
    assert len(_events(history, EventType.EVENT_TYPE_TIMER_STARTED)) == 1, _tail(history)
    reads = _scheduled(history, "agent.instance.tool")
    assert len(reads) == 2 and reads[1].activity_id == f"{reads[0].activity_id}-wait-1", [read.activity_id for read in reads]
    assert len(_scheduled(history, "agent.instance.admit")) == 2
    assert READS == [read.activity_id for read in reads]


async def _signal(client) -> None:
    """A teammate's result wakes the turn: the timer never fires."""
    ANSWERS[:] = ["pending", "idle"]
    async with _worker(client):
        handle = await _start(client, "signal")
        await _until_history(handle, _waiting, "the turn to wait")
        # No admitted action is held while it waits, so Stop would complete.
        status = await handle.query("execution_control_status")
        assert status["active_actions"] == 0 and status["checkpoint"], status
        await handle.signal("wake", {})
        result = await asyncio.wait_for(handle.result(), _WAIT)
        history = await handle.fetch_history()
    assert result["success"], result
    _one_wait(history)
    assert len(_events(history, EventType.EVENT_TYPE_WORKFLOW_EXECUTION_SIGNALED)) == 1
    assert not _events(history, EventType.EVENT_TYPE_TIMER_FIRED)
    await _replays(history)


async def _timer(client) -> None:
    """Nothing wakes the turn: the timer ends the wait, and the wait is small."""
    ANSWERS[:] = ["pending", "pending"]
    SECONDS[0] = 1
    async with _worker(client):
        handle = await _start(client, "timer")
        result = await asyncio.wait_for(handle.result(), _WAIT)
        history = await handle.fetch_history()
    assert result["success"], result
    _one_wait(history)
    assert len(_events(history, EventType.EVENT_TYPE_TIMER_FIRED)) == 1
    # Each read carries the settings once, and nothing but the two reads is
    # recorded for the wait. The polled wait recorded 31 inputs of three copies.
    inputs = [read.input.payloads[0] for read in _scheduled(history, "agent.instance.tool")]
    for recorded in inputs:
        assert recorded.data.count(SENTINEL.encode()) == 1
        assert recorded.ByteSize() < SNAPSHOT_BYTES + 64_000, recorded.ByteSize()
    assert sum(event.ByteSize() for event in history.events) < 1_000_000
    await _replays(history)


async def _stop(client) -> None:
    """Stop completes while the turn waits, and the second read waits for Resume."""
    ANSWERS[:] = ["pending", "idle"]
    async with _worker(client):
        handle = await _start(client, "stop")
        await _until_history(handle, _waiting, "the turn to wait")
        stop = {"state": "paused", "revision": 1, "generation": 1}
        assert (await handle.execute_update("set_control_state", stop))["state"] == "paused"
        drained = await asyncio.wait_for(handle.execute_update("wait_for_checkpoint", stop), 10)
        assert drained["checkpoint"] and drained["active_actions"] == 0, drained
        await handle.signal("wake", {})
        await asyncio.sleep(1.0)
        assert len(READS) == 1, READS
        await handle.execute_update("set_control_state", {"state": "running", "revision": 2, "generation": 1, "producers_held": False})
        result = await asyncio.wait_for(handle.result(), _WAIT)
        history = await handle.fetch_history()
    assert result["success"], result
    _one_wait(history)
    await _replays(history)


async def _polled(client) -> None:
    """A history recorded without the marker keeps its one-second polls."""
    ANSWERS[:] = ["pending", "pending", "idle"]
    async with _worker(client, lambda patch: patch.patch_id != MARKER and activate_patch(patch)):
        handle = await _start(client, "polled")
        result = await asyncio.wait_for(handle.result(), _WAIT)
        history = await handle.fetch_history()
    assert result["success"], result
    assert not _has_marker(history)
    reads = [read.activity_id for read in _scheduled(history, "agent.instance.tool")]
    assert reads == [reads[0], f"{reads[0]}-wait-1", f"{reads[0]}-wait-2"], reads
    assert len(_events(history, EventType.EVENT_TYPE_TIMER_FIRED)) == 2
    assert len(_scheduled(history, "agent.instance.admit")) == 1
    await _replays(history)
    # It cannot replay as the Signal-woken wait, which is why that sits behind a marker.
    original = workflow.patched
    workflow.patched = lambda patch: True if patch == MARKER else original(patch)
    try:
        forced = await Replayer(workflows=WORKFLOWS).replay_workflow(history, raise_on_replay_failure=False)
    finally:
        workflow.patched = original
    assert forced.replay_failure is not None


async def _inbox(client) -> None:
    """Input already waits for the turn, so the read allows no time: no timer
    and no second read."""
    ANSWERS[:] = ["pending"]
    SECONDS[0] = 0
    async with _worker(client):
        handle = await _start(client, "inbox")
        result = await asyncio.wait_for(handle.result(), _WAIT)
        history = await handle.fetch_history()
    assert result["success"], result
    assert _has_marker(history)
    assert not _events(history, EventType.EVENT_TYPE_TIMER_STARTED), _tail(history)
    reads = _scheduled(history, "agent.instance.tool")
    assert len(reads) == 1 and READS == [reads[0].activity_id], [read.activity_id for read in reads]
    assert len(_scheduled(history, "agent.instance.admit")) == 1
    await _replays(history)


_SCENARIOS = {"signal": _signal, "timer": _timer, "stop": _stop, "polled": _polled, "inbox": _inbox}


async def _main(cli: str, scenario: str) -> None:
    async with await WorkflowEnvironment.start_local(dev_server_existing_path=cli, ip="127.0.0.1", port=None,
            ui=False, dev_server_log_level="error") as environment:
        await _SCENARIOS[scenario](environment.client)


@pytest.mark.parametrize("scenario", list(_SCENARIOS))
def test_wait_on_teammates_on_the_real_server(scenario, tmp_path):
    cli = os.environ.get("TEMPORAL_TEST_CLI", "")
    if not Path(cli).is_file():
        assert os.environ.get("TEMPORAL_REQUIRE_NATIVE_REPLAY") != "1", "Native replay CI requires TEMPORAL_TEST_CLI; skipping is forbidden"
        pytest.skip("Set TEMPORAL_TEST_CLI to a native Temporal CLI binary to run this test")
    completed = subprocess.run(
        [sys.executable, "-X", "utf8", "-m", "tests.temporal.test_agent_instance_wait_integration", cli, scenario],
        cwd=Path(__file__).parents[2], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
        timeout=120, check=False, env={**os.environ, "DEBUG": "false", "DATA_DIR": str(tmp_path)})
    assert completed.returncode == 0, completed.stdout.decode(errors="replace")[-12000:]


if __name__ == "__main__":
    asyncio.run(asyncio.wait_for(_main(sys.argv[1], sys.argv[2]), 100))
