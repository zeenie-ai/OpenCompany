"""External Storage against the pinned Temporal server (services/temporal/payload_store.py).

Large payloads leave Event History as references, read back in full, replay,
and are deleted by the sweep once no history or Schedule names them. One
subprocess per scenario, as test_agent_instance_wait_integration.py does.
"""

from __future__ import annotations

import asyncio
import hashlib
import os
import re
import subprocess
import sys
import time
from datetime import timedelta
from pathlib import Path
from types import SimpleNamespace

import pytest
from temporalio import activity, workflow
from temporalio.api.common.v1 import WorkflowExecution
from temporalio.api.enums.v1 import EventType
from temporalio.api.workflowservice.v1 import DeleteWorkflowExecutionRequest
from temporalio.client import Schedule, ScheduleActionStartWorkflow, ScheduleSpec, ScheduleState
from temporalio.service import RPCError, RPCStatusCode
from temporalio.testing import WorkflowEnvironment
from temporalio.worker import Replayer, Worker

from services.temporal import payload_store
from services.temporal._install import payloads_path
from services.temporal._runtime import database_path
from services.temporal.payload_store import sweep_payload_store, temporal_data_converter
from tests.temporal.test_controller_messaging_integration import _chain_histories

QUEUE = "payload-store"
LARGE = 300 * 1024  # over the SDK's 256 KiB threshold
OVER_THE_LIMIT = 3 * 1024 * 1024  # over the server's 2 MiB limit for one payload
_WAIT = 20


def _text(seed: str, size: int = LARGE) -> str:
    """``size`` characters; one stored file per seed."""
    return (seed * (size // len(seed) + 1))[:size]


def _digest(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


@activity.defn(name="payload.reverse")
async def _reverse(text: str) -> str:
    return text[::-1]


@activity.defn(name="payload.grow")
async def _grow(size: int) -> str:
    return _text("over-the-limit", size)


@workflow.defn(name="PayloadChild", sandboxed=False)
class _Child:
    @workflow.run
    async def run(self) -> str:
        return _text("child-result")


@workflow.defn(name="PayloadProbe", sandboxed=False)
class _Probe:
    """Sends and receives something large every way a run can, then says what it read."""

    @workflow.run
    async def run(self, carried: dict | None = None) -> dict:
        if carried is None:
            options = {"start_to_close_timeout": timedelta(seconds=30)}
            reversed_text = await workflow.execute_activity("payload.reverse", _text("activity-input"), **options)
            grown = await workflow.execute_activity("payload.grow", OVER_THE_LIMIT, **options)
            child = await workflow.execute_child_workflow("PayloadChild", id=f"{workflow.info().workflow_id}-child")
            workflow.continue_as_new({"text": _text("carried"), "read": {
                "activity": _digest(reversed_text), "grown": _digest(grown), "child": _digest(child)}})
        return {**carried["read"], "carried": _digest(carried["text"])}


WORKFLOWS = [_Probe, _Child]


def _events(history, event_type) -> list:
    return [event for event in history.events if event.event_type == event_type]


def _is_reference(payload) -> bool:
    return payload.metadata.get("messageType") == b"temporal.api.sdk.v1.ExternalStorageReference"


def _name(reference) -> str:
    return re.search(rb"[0-9a-f]{64}", reference.data).group().decode()


def _files(folder: Path) -> list[Path]:
    return sorted(folder.glob("*/*"))


def _age(folder: Path) -> None:
    stamp = time.time() - 2 * 24 * 3600
    for path in _files(folder):
        os.utime(path, (stamp, stamp))


async def _until_gone(describe) -> None:
    """Deleting is asynchronous on the server: wait until it no longer answers for the thing."""
    deadline = asyncio.get_running_loop().time() + _WAIT
    while True:
        try:
            await describe()
        except RPCError as exc:
            if exc.status == RPCStatusCode.NOT_FOUND:
                return
            raise
        assert asyncio.get_running_loop().time() < deadline, "the server still has it"
        await asyncio.sleep(0.1)


async def _run_histories(client, folder: Path) -> None:
    async with Worker(client, task_queue=QUEUE, workflows=WORKFLOWS, activities=[_reverse, _grow], max_cached_workflows=0):
        handle = await client.start_workflow("PayloadProbe", id="payload-probe", task_queue=QUEUE)
        result = await asyncio.wait_for(handle.result(), _WAIT)

    # Each reader got the whole value, the one over the server's blob limit included.
    assert result == {
        "activity": _digest(_text("activity-input")[::-1]), "grown": _digest(_text("over-the-limit", OVER_THE_LIMIT)),
        "child": _digest(_text("child-result")), "carried": _digest(_text("carried")),
    }

    first, second = await _chain_histories(client, handle)
    child_handle = client.get_workflow_handle("payload-probe-child")
    child = await child_handle.fetch_history()
    inputs = {event.activity_task_scheduled_event_attributes.activity_type.name: event.activity_task_scheduled_event_attributes.input.payloads[0]
              for event in _events(first, EventType.EVENT_TYPE_ACTIVITY_TASK_SCHEDULED)}
    [reversed_result, grown_result] = [event.activity_task_completed_event_attributes.result.payloads[0]
                                       for event in _events(first, EventType.EVENT_TYPE_ACTIVITY_TASK_COMPLETED)]
    [child_done] = _events(first, EventType.EVENT_TYPE_CHILD_WORKFLOW_EXECUTION_COMPLETED)
    [continued] = _events(first, EventType.EVENT_TYPE_WORKFLOW_EXECUTION_CONTINUED_AS_NEW)
    [restarted] = _events(second, EventType.EVENT_TYPE_WORKFLOW_EXECUTION_STARTED)
    [child_closed] = _events(child, EventType.EVENT_TYPE_WORKFLOW_EXECUTION_COMPLETED)
    stored = [
        inputs["payload.reverse"], reversed_result, grown_result,
        child_done.child_workflow_execution_completed_event_attributes.result.payloads[0],
        child_closed.workflow_execution_completed_event_attributes.result.payloads[0],
        continued.workflow_execution_continued_as_new_event_attributes.input.payloads[0],
        restarted.workflow_execution_started_event_attributes.input.payloads[0],
    ]
    assert all(_is_reference(payload) and payload.ByteSize() < 1_000 for payload in stored), [payload.ByteSize() for payload in stored]
    assert not _is_reference(inputs["payload.grow"])  # a small payload stays in history
    histories = (first, second, child)
    assert sum(event.ByteSize() for history in histories for event in history.events) < 30_000
    # Five payloads, five files: the child's result and the carried input are each named by two histories.
    names = {_name(payload) for payload in stored}
    assert len(names) == 5 and [path.name for path in _files(folder)] == sorted(names)

    for history in histories:
        replay = await Replayer(workflows=WORKFLOWS, data_converter=client.data_converter).replay_workflow(
            history, raise_on_replay_failure=False)
        assert replay.replay_failure is None, replay.replay_failure

    # Old enough to delete, but every file is named by a history the server still has.
    _age(folder)
    assert await sweep_payload_store(client, folder) == 0
    assert len(_files(folder)) == 5

    child_run = (await child_handle.describe()).run_id
    for workflow_id, run_id in (("payload-probe", first.run_id), ("payload-probe", second.run_id), ("payload-probe-child", child_run)):
        await client.workflow_service.delete_workflow_execution(DeleteWorkflowExecutionRequest(
            namespace=client.namespace, workflow_execution=WorkflowExecution(workflow_id=workflow_id, run_id=run_id)))
        await _until_gone(client.get_workflow_handle(workflow_id, run_id=run_id).describe)
    assert await sweep_payload_store(client, folder) == 5
    assert _files(folder) == []


async def _run_schedule(client, folder: Path) -> None:
    handle = await client.create_schedule("payload-schedule", Schedule(
        action=ScheduleActionStartWorkflow("PayloadProbe", args=[{"text": _text("schedule-argument"), "read": {}}],
                                           id="payload-scheduled", task_queue=QUEUE),
        spec=ScheduleSpec(), state=ScheduleState(paused=True)))
    [path] = _files(folder)
    assert path.name.encode() in (await handle.describe()).raw_description.SerializeToString()

    _age(folder)
    assert await sweep_payload_store(client, folder) == 0  # no history names it; the Schedule does
    assert path.exists()

    await handle.delete()
    await _until_gone(handle.describe)
    assert await sweep_payload_store(client, folder) == 1
    assert not path.exists()


_SCENARIOS = {"histories": _run_histories, "schedule": _run_schedule}


async def _main(cli: str, scenario: str) -> None:
    # The settings of an install with its database under DATA_DIR. The SDK's
    # test server stands for the server that install's backend starts itself.
    settings = SimpleNamespace(temporal_external_storage_enabled=True, temporal_sqlite_path="temporal.db",
        _resolve_under_data=lambda path: str(Path(os.environ["DATA_DIR"]) / path))
    payload_store.runs_own_server = lambda: True
    # The server deletes a closed execution only after its transfer queue's
    # next checkpoint, 30 s apart by default (measured: 32 s; 5 s with this).
    quick_delete = ["--dynamic-config-value", 'history.transferProcessorUpdateAckInterval="1s"']
    async with await WorkflowEnvironment.start_local(dev_server_existing_path=cli, ip="127.0.0.1", port=None, ui=False,
            dev_server_log_level="error", dev_server_extra_args=quick_delete,
            data_converter=temporal_data_converter(settings)) as environment:
        await _SCENARIOS[scenario](environment.client, payloads_path(database_path(settings)))


@pytest.mark.parametrize("scenario", list(_SCENARIOS))
def test_large_payloads_leave_event_history_on_the_real_server(scenario, tmp_path):
    cli = os.environ.get("TEMPORAL_TEST_CLI", "")
    if not Path(cli).is_file():
        assert os.environ.get("TEMPORAL_REQUIRE_NATIVE_REPLAY") != "1", "Native replay CI requires TEMPORAL_TEST_CLI; skipping is forbidden"
        pytest.skip("Set TEMPORAL_TEST_CLI to a native Temporal CLI binary to run this test")
    completed = subprocess.run(
        [sys.executable, "-X", "utf8", "-m", "tests.temporal.test_payload_store_integration", cli, scenario],
        cwd=Path(__file__).parents[2], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
        timeout=120, check=False, env={**os.environ, "DEBUG": "false", "DATA_DIR": str(tmp_path)})
    assert completed.returncode == 0, completed.stdout.decode(errors="replace")[-12000:]


if __name__ == "__main__":
    asyncio.run(asyncio.wait_for(_main(sys.argv[1], sys.argv[2]), 100))
