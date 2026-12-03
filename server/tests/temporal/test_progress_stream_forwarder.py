"""The progress forwarder ends without a failure once its run has closed.

Temporal answers a heartbeat with NotFound when the activity's run has closed
or continued as new. That is the normal end of an observer, so the forwarder
returns. Every other cancellation still raises.
"""

import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from temporalio.activity import ActivityCancellationDetails
from temporalio.contrib import workflow_streams
from temporalio.testing import ActivityEnvironment

import services.status_broadcaster as status_module
from services.temporal.agent_activities import forward_employee_progress_stream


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

    monkeypatch.setattr(workflow_streams.WorkflowStreamClient, "from_within_activity",
        staticmethod(lambda **_: SimpleNamespace(topic=lambda *args, **kwargs: Topic())))
    monkeypatch.setattr(status_module, "get_status_broadcaster",
        lambda: SimpleNamespace(broadcast_employee_work_progress=AsyncMock()))
    environment = ActivityEnvironment()
    task = asyncio.create_task(environment.run(forward_employee_progress_stream, {"agent_run_id": "run-1"}))
    await asyncio.wait_for(subscribed.wait(), 5)
    environment.cancel(details)
    if ends_quietly:
        assert await asyncio.wait_for(task, 5) == {"forwarded": 0}
    else:
        with pytest.raises(asyncio.CancelledError):
            await asyncio.wait_for(task, 5)
