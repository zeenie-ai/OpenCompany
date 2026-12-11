"""The progress forwarder reads its own run, and ends without a failure once that run has closed.

Each run of a managed turn starts its own forwarder, so a forwarder does not
follow a rollover. Its stream client is built from a handle to the run that
started it and without the Temporal client, because the client is what makes
the SDK's stream client follow continue-as-new.

Temporal answers a heartbeat with NotFound when the activity's run has closed
or continued as new. That is the normal end of an observer, so the forwarder
returns. Every other cancellation still raises.
"""

import asyncio
import dataclasses
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from temporalio.activity import ActivityCancellationDetails
from temporalio.contrib import workflow_streams
from temporalio.testing import ActivityEnvironment

import services.status_broadcaster as status_module
from services.temporal.agent_activities import forward_employee_progress_stream


def _environment(monkeypatch, topic) -> tuple[ActivityEnvironment, list]:
    """An activity of run "run-1" of workflow "turn-1"; also returns what its stream client was built from."""
    built: list = []

    def stream_client(handle, **options):
        built.append((handle, options))
        return SimpleNamespace(topic=lambda *args, **kwargs: topic)

    monkeypatch.setattr(workflow_streams, "WorkflowStreamClient", stream_client)
    monkeypatch.setattr(status_module, "get_status_broadcaster",
        lambda: SimpleNamespace(broadcast_employee_work_progress=AsyncMock()))
    environment = ActivityEnvironment(client=SimpleNamespace(
        get_workflow_handle=lambda workflow_id, *, run_id=None: (workflow_id, run_id)))
    environment.info = dataclasses.replace(ActivityEnvironment.default_info(),
        workflow_id="turn-1", workflow_run_id="run-1")
    return environment, built


@pytest.mark.asyncio
async def test_forwarder_reads_the_run_that_started_it(monkeypatch):
    class Topic:
        async def subscribe(self):
            return
            yield

    environment, built = _environment(monkeypatch, Topic())
    result = await asyncio.wait_for(environment.run(forward_employee_progress_stream, {"agent_run_id": "run-1"}), 5)
    assert result == {"forwarded": 0}
    # A handle to its own run and nothing else: given the Temporal client, the stream client follows continue-as-new.
    assert built == [(("turn-1", "run-1"), {})]


@pytest.mark.asyncio
@pytest.mark.parametrize(("details", "ends_quietly"), [
    (ActivityCancellationDetails(not_found=True), True),
    (ActivityCancellationDetails(cancel_requested=True), False),
    (ActivityCancellationDetails(not_found=True, timed_out=True), False),  # A local timeout also reports NotFound.
    (ActivityCancellationDetails(worker_shutdown=True), False),
])
async def test_forwarder_returns_only_when_its_run_has_closed(monkeypatch, details, ends_quietly):
    subscribed = asyncio.Event()

    class Topic:
        async def subscribe(self):
            subscribed.set()
            await asyncio.Event().wait()
            yield

    environment, _ = _environment(monkeypatch, Topic())
    task = asyncio.create_task(environment.run(forward_employee_progress_stream, {"agent_run_id": "run-1"}))
    await asyncio.wait_for(subscribed.wait(), 5)
    environment.cancel(details)
    if ends_quietly:
        assert await asyncio.wait_for(task, 5) == {"forwarded": 0}
    else:
        with pytest.raises(asyncio.CancelledError):
            await asyncio.wait_for(task, 5)
