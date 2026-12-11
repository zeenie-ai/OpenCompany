"""A managed agent turn with a live progress-stream subscriber, on a real server.

The forwarder activity keeps one stream poll (an Update) open for the whole
turn. That poll ends only on a publish or on the stream's detach, so a wait
for all handlers has to come after the detach: at the history-pressure
rollover and when the run exits. Each scenario runs in its own subprocess, and
only when TEMPORAL_TEST_CLI names a native Temporal CLI binary.
"""

from __future__ import annotations

import asyncio
import os
import subprocess
import sys
from collections import Counter
from pathlib import Path
from types import SimpleNamespace
from typing import Any, Dict
from uuid import uuid4

import pytest
from temporalio import activity, workflow
from temporalio.api.enums.v1 import EventType
from temporalio.client import WorkflowExecutionStatus, WorkflowFailureError
from temporalio.contrib.workflow_streams import WorkflowStreamState
from temporalio.exceptions import CancelledError
from temporalio.service import RPCError
from temporalio.testing import WorkflowEnvironment
from temporalio.worker import Replayer, Worker

from services.llm.protocol import Message, ToolCall, message_to_wire
from services.temporal import agent_workflow as module
from services.temporal.agent_activities import forward_employee_progress_stream
from services.temporal.agent_workflow import AgentWorkflow
from services.temporal.patches import activate_patch


QUEUE = "agent-progress-stream-gate"
_DETACH = "managed-agent-progress-stream-detach-v1"
_STREAM = "managed-agent-progress-stream-v1"
_POLL = "__temporal_workflow_stream_poll"
_RESUME = {"state": "running", "revision": 1, "generation": 1, "producers_held": False}
_WAIT = 20

COUNTS: Counter = Counter()
CHECKPOINTS: list[str] = []
RELEASES: list[dict] = []
FORWARDED: list[dict] = []
ENDED: list[str] = []
STARTED: dict[str, asyncio.Event] = {}
RELEASE: dict[str, asyncio.Event] = {}


@workflow.defn(sandboxed=False, name="DeferringAgentWorkflow")
class DeferringAgentWorkflow(AgentWorkflow):
    """A run that keeps itself at every rollover, as Pi does while a child is live."""

    @workflow.run
    async def run(self, context: Dict[str, Any] = None, stream_state: WorkflowStreamState | None = None) -> Dict[str, Any]:
        return await super().run(context, stream_state)

    async def _before_runtime_rollover(self):
        return False


WORKFLOWS = [AgentWorkflow, DeferringAgentWorkflow]


def _event(name: str, events: dict[str, asyncio.Event]) -> asyncio.Event:
    return events.setdefault(name, asyncio.Event())


def _tool(name: str) -> dict:
    return {
        "name": name, "node_type": "control_test_tool", "version": 1, "tool_node_id": name,
        "parameters": {}, "tool_info": {},
        "definition": {"name": name, "description": name, "parameters": {"type": "object", "properties": {}}},
        "activity_policy": {
            "start_to_close_seconds": 60, "heartbeat_seconds": 10, "task_queue": QUEUE,
            "retry_policy": {"initial_interval_seconds": 1, "maximum_interval_seconds": 5,
                "backoff_coefficient": 2, "maximum_attempts": 1, "non_retryable_error_types": []},
        },
    }


@activity.defn(name="agent.prepare_payload")
async def _prepare(context: dict) -> dict:
    COUNTS["prepare"] += 1
    mode = context["mode"]
    return {
        "node_id": "agent", "node_type": "aiAgent", "provider": "openai",
        "model": "stub", "workflow_id": "graph", "session_id": "session",
        "system_message": ("s" * 450_000 if mode == "too-large" else "Keep working"), "user_prompt": mode,
        "tools": [_tool("A"), _tool("B")],
        "max_iterations": 4, "memory_node_id": "", "compaction_threshold": None,
    }


@activity.defn(name="agent.execute_llm_step")
async def _llm(payload: dict) -> dict:
    iteration = payload["iteration"]
    COUNTS["llm"] += 1
    if iteration >= 2:
        return {"kind": "final", "content": "done",
                "assistant_message": message_to_wire(Message(role="assistant", content="done")),
                "usage": {"total_tokens": 3}}
    name = "A" if iteration == 0 else "B"
    calls = [{"id": f"{iteration}-{name}", "name": name, "args": {}}]
    return {"kind": "tool_calls", "calls": calls,
            "assistant_message": message_to_wire(Message(role="assistant", tool_calls=[ToolCall(**call) for call in calls])),
            "usage": {"total_tokens": 3}}


@activity.defn(name="node.control_test_tool.v1")
async def _tool_activity(payload: dict) -> dict:
    COUNTS[payload["node_id"]] += 1
    return {"result": payload["node_id"]}


@activity.defn(name="agent.instance.admit")
async def _admit(payload: dict) -> dict:
    return {"allowed": True}


@activity.defn(name="agent.instance.drain")
async def _drain(payload: dict) -> dict:
    COUNTS["drain"] += 1
    return {"halted": False, "messages": [], "deliveries": []}


@activity.defn(name="agent.instance.checkpoint")
async def _checkpoint(payload: dict) -> dict:
    CHECKPOINTS.append(payload["request_id"])
    return {"revision": int(payload["expected_revision"]) + 1}


@activity.defn(name="agent.release_subagent_permit")
async def _release_permit(payload: dict) -> dict:
    RELEASES.append(payload)
    _event("release", STARTED).set()
    await _event("release", RELEASE).wait()
    return {}


@activity.defn(name="agent.broadcast_progress")
async def _broadcast(payload: dict) -> dict:
    return {}


@activity.defn(name="agent.store_output")
async def _store(payload: dict) -> dict:
    return {}


@activity.defn(name="agent.skill.clear")
async def _clear(payload: dict) -> dict:
    return {}


@activity.defn(name="agent.progress.stream_forward")
async def _forward(payload: dict) -> dict:
    """The production forwarder, with its end recorded."""
    try:
        return await forward_employee_progress_stream(payload)
    finally:
        ENDED.append(payload["agent_run_id"])


ACTIVITIES = [_prepare, _llm, _tool_activity, _admit, _drain, _checkpoint, _release_permit,
              _broadcast, _store, _clear, _forward]


def _input(mode: str, run_id: str, **extra) -> dict:
    # Started paused: the test resumes it once the subscriber's poll is open.
    return {"node_id": "agent", "mode": mode, "workflow_id": "graph",
            "agent_instance_id": "instance-1", "agent_run_id": run_id,
            "employee_team_plan": {"delegation_runtime_version": 1},
            "execution_control_version": 1, "controller_workflow_id": "controller", "generation": 1,
            "execution_control_state": "paused", "execution_control_revision": 0, **extra}


def _events(history, event_type) -> list:
    return [event for event in history.events if event.event_type == event_type]


def _polls(history) -> tuple[set[str], set[str]]:
    """Ids of the stream polls a run accepted, and of those it completed."""
    accepted = {event.workflow_execution_update_accepted_event_attributes.accepted_request.meta.update_id
        for event in _events(history, EventType.EVENT_TYPE_WORKFLOW_EXECUTION_UPDATE_ACCEPTED)
        if event.workflow_execution_update_accepted_event_attributes.accepted_request.input.name == _POLL}
    completed = {event.workflow_execution_update_completed_event_attributes.meta.update_id
        for event in _events(history, EventType.EVENT_TYPE_WORKFLOW_EXECUTION_UPDATE_COMPLETED)}
    return accepted, accepted & completed


def _open_polls(history) -> set[str]:
    accepted, completed = _polls(history)
    return accepted - completed


def _subscribed(history) -> bool:
    # The first poll returned "running" and the next one is waiting.
    return bool(_polls(history)[1]) and len(_open_polls(history)) == 1


def _has_patch(history, patch: str) -> bool:
    return any(patch.encode() in payload.data
        for event in _events(history, EventType.EVENT_TYPE_MARKER_RECORDED)
        for payloads in event.marker_recorded_event_attributes.details.values()
        for payload in payloads.payloads)


def _scheduled(history) -> list[str]:
    return [event.activity_task_scheduled_event_attributes.activity_type.name
        for event in _events(history, EventType.EVENT_TYPE_ACTIVITY_TASK_SCHEDULED)]


def _tail(history) -> list[str]:
    return [f"{event.event_id}:{EventType.Name(event.event_type).removeprefix('EVENT_TYPE_')}"
        for event in (history.events[-14:] if history else [])]


def _milestones(run_id: str) -> dict[int, str]:
    return {item["stream_offset"]: item["milestone"] for item in FORWARDED if item.get("agent_run_id") == run_id}


async def _returned_offsets(client, history) -> set[int]:
    """Offsets of the stream items this run's completed polls returned."""
    offsets: set[int] = set()
    for event in _events(history, EventType.EVENT_TYPE_WORKFLOW_EXECUTION_UPDATE_COMPLETED):
        outcome = event.workflow_execution_update_completed_event_attributes.outcome
        if outcome.HasField("success"):
            for value in await client.data_converter.decode(outcome.success.payloads):
                if isinstance(value, dict):
                    offsets.update(item["offset"] for item in value.get("items") or [])
    return offsets


async def _until(predicate, what: str) -> None:
    deadline = asyncio.get_running_loop().time() + _WAIT
    while not predicate():
        if asyncio.get_running_loop().time() > deadline:
            raise AssertionError(f"Timed out waiting for {what}: counts={dict(COUNTS)} forwarded={FORWARDED} ended={ENDED}")
        await asyncio.sleep(0.05)


async def _until_history(handle, predicate, what: str):
    deadline = asyncio.get_running_loop().time() + _WAIT
    while True:
        history = await handle.fetch_history()
        if predicate(history):
            return history
        if asyncio.get_running_loop().time() > deadline:
            raise AssertionError(f"Timed out waiting for {what}: tail={_tail(history)} scheduled={Counter(_scheduled(history))} "
                f"counts={dict(COUNTS)} forwarded={FORWARDED} ended={ENDED}")
        await asyncio.sleep(0.1)


async def _result(handle):
    try:
        return await asyncio.wait_for(handle.result(), _WAIT)
    except asyncio.TimeoutError:
        history = await handle.fetch_history()
        raise AssertionError(f"The run did not close: tail={_tail(history)} open_polls={len(_open_polls(history))} "
            f"counts={dict(COUNTS)} ended={ENDED}") from None


def _worker(client, patch_activation_callback=activate_patch) -> Worker:
    # No cache: every task replays the run, so a nondeterministic branch fails a task.
    return Worker(client, task_queue=QUEUE, workflows=WORKFLOWS, activities=ACTIVITIES,
        max_cached_workflows=0, patch_activation_callback=patch_activation_callback)


async def _start(client, mode: str, *, workflow_type: str = "AgentWorkflow", **extra):
    run_id = f"run-{mode}-{uuid4().hex}"
    handle = await client.start_workflow(workflow_type, _input(mode, run_id, **extra), id=f"{mode}-{uuid4().hex}", task_queue=QUEUE)
    return handle, run_id


async def _resume_subscribed(handle) -> None:
    await _until_history(handle, _subscribed, "the subscriber's open poll")
    await asyncio.wait_for(handle.execute_update("set_control_state", _RESUME), 10)


async def _close(client, handle) -> None:
    try:
        await asyncio.wait_for(client.get_workflow_handle(handle.id).terminate(), 10)
    except (RPCError, asyncio.TimeoutError):
        pass  # already closed


async def _replays(history) -> None:
    replay = await Replayer(workflows=WORKFLOWS).replay_workflow(history, raise_on_replay_failure=False)
    assert replay.replay_failure is None, replay.replay_failure


async def _rollover(client) -> None:
    from tests.temporal.test_controller_messaging_integration import _chain_histories

    module._AGENT_HISTORY_SOFT_CAP = 1
    async with _worker(client):
        handle, run_id = await _start(client, "rollover")
        try:
            await _resume_subscribed(handle)
            result = await _result(handle)
            histories = await _chain_histories(client, handle)
            offset = await client.get_workflow_handle(handle.id).query("__temporal_workflow_stream_offset", result_type=int)
            await _until(lambda: {0, 1, 2} <= set(_milestones(run_id)), "each run's first milestone")
            # A forwarder ends with its own run. It is not the worker's shutdown that ends it.
            await _until(lambda: len(ENDED) == 3, "each run's forwarder to end")
        finally:
            await _close(client, handle)
    assert result["success"], result
    assert len(histories) == 3  # Two server-side continue-as-new transitions.
    assert COUNTS["prepare"] == 1 and COUNTS["llm"] == 3 and COUNTS["A"] == COUNTS["B"] == 1, COUNTS
    assert CHECKPOINTS == ["round:0", "round:1", "round:2"], CHECKPOINTS
    assert offset == 4  # One "running" per run, then "submitted".
    assert all(_milestones(run_id)[index] == "running" for index in range(3))
    for index, history in enumerate(histories):
        assert _has_patch(history, _STREAM) and _has_patch(history, _DETACH), index
        assert not _open_polls(history), index
        # Only its own forwarder reads a run: one poll that returned at once and one that waited.
        # A forwarder that followed the rollover would add its polls to the next run.
        assert len(_polls(history)[0]) <= 2, (index, len(_polls(history)[0]))
        if index:
            [started] = _events(history, EventType.EVENT_TYPE_WORKFLOW_EXECUTION_STARTED)
            context, state = await client.data_converter.decode(started.workflow_execution_started_event_attributes.input.payloads)
            assert context["_agent_resume"]["iteration"] == index
            assert state["base_offset"] == 0 and len(state["log"]) == index, state
        await _replays(history)


async def _pre_fix_park(client) -> None:
    """A run recorded without the marker keeps the order it recorded."""
    module._AGENT_HISTORY_SOFT_CAP = 1

    def parked(history) -> bool:
        closed = sum(len(_events(history, kind)) for kind in (EventType.EVENT_TYPE_ACTIVITY_TASK_COMPLETED,
            EventType.EVENT_TYPE_ACTIVITY_TASK_FAILED, EventType.EVENT_TYPE_ACTIVITY_TASK_CANCELED))
        return ("agent.instance.checkpoint" in _scheduled(history) and len(_scheduled(history)) - closed == 1
            and history.events[-1].event_type == EventType.EVENT_TYPE_WORKFLOW_TASK_COMPLETED)

    async with _worker(client, lambda patch: patch.patch_id != _DETACH and activate_patch(patch)):
        handle, _ = await _start(client, "pre-fix-park")
        try:
            await _resume_subscribed(handle)
            before = await _until_history(handle, parked, "the run to stop at the rollover gate")
            await asyncio.sleep(1.5)  # A run that is not stopped there continues as new within milliseconds.
            history = await handle.fetch_history()
            assert len(history.events) == len(before.events), _tail(history)
            assert not _events(history, EventType.EVENT_TYPE_WORKFLOW_EXECUTION_CONTINUED_AS_NEW)
            assert len(_open_polls(history)) == 1
            assert _has_patch(history, _STREAM) and not _has_patch(history, _DETACH)
            assert COUNTS["llm"] == 1 and CHECKPOINTS == ["round:0"], (COUNTS, CHECKPOINTS)
            # Control Updates still answer on the stopped run; this also records events after the stop.
            status = await asyncio.wait_for(handle.execute_update("set_control_state", {**_RESUME, "revision": 2}), 10)
            assert status["state"] == "running" and status["checkpoint"], status
        finally:
            await _close(client, handle)
        history = await handle.fetch_history()
    assert history.events[-1].event_type == EventType.EVENT_TYPE_WORKFLOW_EXECUTION_TERMINATED
    assert len(_open_polls(history)) == 1
    await _replays(history)
    # The same history cannot replay in the new order, which is why the order sits behind a marker.
    original = workflow.patched
    workflow.patched = lambda patch: True if patch == _DETACH else original(patch)
    try:
        forced = await Replayer(workflows=WORKFLOWS).replay_workflow(history, raise_on_replay_failure=False)
    finally:
        workflow.patched = original
    assert forced.replay_failure is not None


async def _cancel(client) -> None:
    async with _worker(client):
        handle, _ = await _start(client, "cancel")
        try:
            await _until_history(handle, _subscribed, "the subscriber's open poll")
            assert COUNTS["prepare"] == 0  # Still stopped before its first action.
            await handle.cancel()
            try:
                await _result(handle)
            except WorkflowFailureError as error:
                assert isinstance(error.cause, CancelledError), error.cause
            else:
                raise AssertionError("A cancelled run must not return a result")
            history = await handle.fetch_history()
            description = await handle.describe()
        finally:
            await _close(client, handle)
    assert description.status == WorkflowExecutionStatus.CANCELED
    assert history.events[-1].event_type == EventType.EVENT_TYPE_WORKFLOW_EXECUTION_CANCELED
    assert not _open_polls(history) and _has_patch(history, _DETACH)
    assert COUNTS["llm"] == 0
    await _replays(history)


async def _parked_exit(client) -> None:
    waiting = [{"task_id": "task-1", "attempt": 0}]
    async with _worker(client):
        handle, run_id = await _start(client, "parked-exit", managed_waiting_task_ids=waiting,
            agent_instance_permit_leases=["lease-1"])
        try:
            await _resume_subscribed(handle)
            await asyncio.wait_for(_event("release", STARTED).wait(), _WAIT)
            # The subscriber does not stop on "waiting": it polls again while the release runs.
            await _until_history(handle, lambda history: (len(_polls(history)[1]) >= 2 and len(_open_polls(history)) == 1)
                or run_id in ENDED, "the subscriber's poll after the park")
            _event("release", RELEASE).set()
            result = await _result(handle)
            history = await handle.fetch_history()
        finally:
            _event("release", RELEASE).set()
            await _close(client, handle)
    assert result == {"success": True, "disposition": "parked", "reason": "child_work",
        "waiting_task_ids": waiting, "decision_ids": []}, result
    assert [release["permit_id"] for release in RELEASES] == ["lease-1"]
    assert COUNTS["llm"] == COUNTS["A"] == 1 and COUNTS["B"] == 0 and CHECKPOINTS == ["round:0"], (COUNTS, CHECKPOINTS)
    assert not _open_polls(history) and _has_patch(history, _DETACH)
    assert _milestones(run_id) == {0: "running", 1: "waiting"}
    await _replays(history)


async def _deferred(client) -> None:
    module._AGENT_HISTORY_SOFT_CAP = 1
    async with _worker(client):
        handle, run_id = await _start(client, "deferred", workflow_type="DeferringAgentWorkflow")
        try:
            await _resume_subscribed(handle)
            result = await _result(handle)
            # A detach before the decision would refuse every later poll.
            await _until(lambda: _milestones(run_id).get(1) == "submitted", "the milestone published after the kept rollovers")
            history = await handle.fetch_history()
        finally:
            await _close(client, handle)
    assert result["success"], result
    assert not _events(history, EventType.EVENT_TYPE_WORKFLOW_EXECUTION_CONTINUED_AS_NEW)
    assert COUNTS["llm"] == 3 and CHECKPOINTS == ["round:0", "round:1", "round:2"], (COUNTS, CHECKPOINTS)
    assert _milestones(run_id) == {0: "running", 1: "submitted"}
    assert not _open_polls(history)
    await _replays(history)


async def _too_large(client) -> None:
    module._AGENT_HISTORY_SOFT_CAP = 1
    async with _worker(client):
        handle, _ = await _start(client, "too-large", graph_data="g" * 1_100_000)
        try:
            await _resume_subscribed(handle)
            try:
                await _result(handle)
            except WorkflowFailureError as error:
                assert error.cause.type == "AgentContinuationTooLarge", error.cause
            else:
                raise AssertionError("An oversized continuation must fail explicitly")
            history = await handle.fetch_history()
            returned = await _returned_offsets(client, history)
        finally:
            await _close(client, handle)
    assert not _events(history, EventType.EVENT_TYPE_WORKFLOW_EXECUTION_CONTINUED_AS_NEW)
    assert not _open_polls(history)
    # "failed" (offset 1) left through the poll that was open at the gate: the size is checked before the detach.
    assert 1 in returned, returned
    await _replays(history)


_SCENARIOS = {"rollover": _rollover, "pre-fix-park": _pre_fix_park, "cancel": _cancel,
              "parked-exit": _parked_exit, "deferred": _deferred, "too-large": _too_large}


async def _main(cli: str, scenario: str) -> None:
    import services.status_broadcaster as status_module

    async def record(data: dict) -> None:
        FORWARDED.append(dict(data))

    status_module.get_status_broadcaster = lambda: SimpleNamespace(broadcast_employee_work_progress=record)
    async with await WorkflowEnvironment.start_local(dev_server_existing_path=cli, ip="127.0.0.1", port=None,
            ui=False, dev_server_log_level="error") as environment:
        await _SCENARIOS[scenario](environment.client)


@pytest.mark.parametrize("scenario", list(_SCENARIOS))
def test_managed_progress_stream_on_the_real_server(scenario, tmp_path):
    cli = os.environ.get("TEMPORAL_TEST_CLI", "")
    if not Path(cli).is_file():
        assert os.environ.get("TEMPORAL_REQUIRE_NATIVE_REPLAY") != "1", "Native replay CI requires TEMPORAL_TEST_CLI; skipping is forbidden"
        pytest.skip("Set TEMPORAL_TEST_CLI to a native Temporal CLI binary to run this test")
    completed = subprocess.run(
        [sys.executable, "-X", "utf8", "-m", "tests.temporal.test_agent_progress_stream_integration", cli, scenario],
        cwd=Path(__file__).parents[2], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
        timeout=120, check=False, env={**os.environ, "DEBUG": "false", "DATA_DIR": str(tmp_path)})
    assert completed.returncode == 0, completed.stdout.decode(errors="replace")[-12000:]


if __name__ == "__main__":
    asyncio.run(asyncio.wait_for(_main(sys.argv[1], sys.argv[2]), 100))
