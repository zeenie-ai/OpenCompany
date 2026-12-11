"""The retry alert (1b.30): a quieter retry log, and stuck work on Home.
An activity the server no longer has ends without a failure."""

import asyncio
from dataclasses import replace
from unittest.mock import AsyncMock, MagicMock

import pytest
from temporalio.activity import ActivityCancellationDetails
from temporalio.exceptions import ApplicationError, ApplicationErrorCategory
from temporalio.testing import ActivityEnvironment
from temporalio.worker import ExecuteActivityInput

from services import attention
from services.temporal import _interceptors
from services.temporal._interceptors import ActivityObservabilityInterceptor, retry_warns


@pytest.mark.parametrize(("limit", "warned"), [(10, [2, 10, 20, 30]), (8, [2, 8, 10, 20, 30])])
def test_retries_warn_at_the_first_the_limit_and_every_tenth(limit, warned):
    assert [attempt for attempt in range(2, 35) if retry_warns(attempt, limit)] == warned


class _Next:
    def __init__(self, failure=None):
        self.failure = failure

    async def execute_activity(self, input):
        if self.failure is not None:
            raise self.failure
        return "done"


@pytest.fixture
def store(monkeypatch):
    monkeypatch.setattr(attention, "touch", AsyncMock())
    monkeypatch.setattr(attention, "resolve", AsyncMock())
    monkeypatch.setattr(_interceptors, "logger", MagicMock())
    return attention


async def _attempt(activity_type, number, failure=None):
    env = ActivityEnvironment()
    env.info = replace(env.info, activity_type=activity_type, attempt=number, workflow_id="wf", activity_id="act-1")
    interceptor = ActivityObservabilityInterceptor(_Next(failure))

    async def call():
        return await interceptor.execute_activity(ExecuteActivityInput(fn=None, args=[], executor=None, headers={}))

    return await env.run(call)


async def test_an_llm_step_past_its_limit_opens_the_item_and_its_success_resolves_it(store):
    assert await _attempt("agent.execute_llm_step", 9) == "done"
    store.touch.assert_awaited_once_with("stuck_retry", "wf:act-1")
    store.resolve.assert_awaited_once_with("stuck_retry", "wf:act-1")


async def test_a_failed_attempt_leaves_the_item_open(store):
    with pytest.raises(RuntimeError):
        await _attempt("agent.execute_llm_step", 9, RuntimeError("still down"))
    store.touch.assert_awaited_once()
    store.resolve.assert_not_awaited()


@pytest.mark.parametrize(
    ("activity_type", "number"),
    [
        ("agent.execute_llm_step", 8),  # at its limit, not past it
        ("node.httpRequest.v1", 10),
        ("agent.acquire_subagent_permit", 50),
        ("node.approvalGate.v1", 50),
        ("coding.pi_drive_turn", 50),
    ],
)
async def test_no_item_up_to_the_limit_or_for_a_planned_wait(store, activity_type, number):
    await _attempt(activity_type, number)
    store.touch.assert_not_awaited()
    store.resolve.assert_not_awaited()


@pytest.mark.parametrize("activity_type", ["controller.queue.read", "controller.queue.spill"])
async def test_controller_paging_past_its_limit_is_counted_not_a_planned_wait(store, activity_type):
    # 1b.16: paging retries without limit, so a stuck outage must show on Home.
    await _attempt(activity_type, 11)
    store.touch.assert_awaited_once_with("stuck_retry", "wf:act-1")


async def test_the_retry_log_is_quiet_between_its_warnings(store):
    await _attempt("node.httpRequest.v1", 2)
    _interceptors.logger.warning.assert_called_once()
    _interceptors.logger.warning.reset_mock()
    await _attempt("node.httpRequest.v1", 3)
    await _attempt("agent.acquire_subagent_permit", 2)
    _interceptors.logger.warning.assert_not_called()


async def test_a_benign_failure_ends_at_debug_and_keeps_the_retry_alert(store):
    # RFC-0006 §9.2 rec 4: a planned retry (a retryable LLM error, 1b.28) is no failure.
    benign = ApplicationError("rate limited", category=ApplicationErrorCategory.BENIGN)
    with pytest.raises(ApplicationError):
        await _attempt("agent.execute_llm_step", 10, benign)
    extra = {"activity_name": "agent.execute_llm_step", "activity_id": "act-1", "workflow_id": "wf", "attempt": 10}
    _interceptors.logger.debug.assert_called_once_with("activity_end", outcome="failure", error="ApplicationError", **extra)
    _interceptors.logger.warning.assert_called_once_with("activity_retry", limit=8, **extra)
    store.touch.assert_awaited_once_with("stuck_retry", "wf:act-1")
    store.resolve.assert_not_awaited()


@pytest.mark.parametrize("failure", [ApplicationError("bad request", non_retryable=True), RuntimeError("boom")])
async def test_any_other_failure_still_warns(store, failure):
    with pytest.raises(type(failure)):
        await _attempt("agent.execute_llm_step", 1, failure)
    _interceptors.logger.warning.assert_called_once_with(
        "activity_end", outcome="failure", error=type(failure).__name__,
        activity_name="agent.execute_llm_step", activity_id="act-1", workflow_id="wf", attempt=1,
    )


class _Waits:
    """An activity body that waits until it is cancelled."""

    def __init__(self):
        self.started = asyncio.Event()

    async def execute_activity(self, input):
        self.started.set()
        await asyncio.Event().wait()


async def _cancelled_with(details):
    env = ActivityEnvironment()
    env.info = replace(env.info, activity_type="agent.execute_llm_step", attempt=1, workflow_id="wf", activity_id="act-1")
    body = _Waits()
    interceptor = ActivityObservabilityInterceptor(body)

    async def call():
        return await interceptor.execute_activity(ExecuteActivityInput(fn=None, args=[], executor=None, headers={}))

    task = asyncio.ensure_future(env.run(call))
    await asyncio.wait_for(body.started.wait(), 5)
    env.cancel(details)
    return task


async def test_an_activity_whose_run_has_closed_ends_without_a_failure(store):
    # A Reset terminates the run, and its next heartbeat answers NotFound
    # (errors.md #46). Raised on, the SDK logs a failed activity and a traceback.
    task = await _cancelled_with(ActivityCancellationDetails(not_found=True))
    assert await asyncio.wait_for(task, 5) is None
    _interceptors.logger.info.assert_called_once_with(
        "activity_end", outcome="not_found",
        activity_name="agent.execute_llm_step", activity_id="act-1", workflow_id="wf", attempt=1,
    )
    _interceptors.logger.warning.assert_not_called()


@pytest.mark.parametrize("details", [
    ActivityCancellationDetails(cancel_requested=True),
    ActivityCancellationDetails(not_found=True, timed_out=True),  # A local timeout also reports NotFound.
    ActivityCancellationDetails(worker_shutdown=True),
])
async def test_any_other_cancel_stays_a_cancel(store, details):
    task = await _cancelled_with(details)
    with pytest.raises(asyncio.CancelledError):
        await asyncio.wait_for(task, 5)
