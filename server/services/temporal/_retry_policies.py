"""Wave 12 D1: shared Temporal RetryPolicy constants.

Replaces the duplicated inline ``RetryPolicy(1s, 30s, 3 attempts)``
declarations that lived in ``services/temporal/workflow.py:246`` and
``services/temporal/agent_workflow.py:76`` (identical knobs, hand-typed
twice). Adds the missing ``non_retryable_error_types`` declaration so
``NodeUserError`` (user-correctable failures: missing required field,
unknown enum value, bad regex) fails fast instead of burning all three
retry attempts.

Why these specific error types are non-retryable
------------------------------------------------

- ``NodeUserError``: every plugin raises this for user-correctable
  failures (see ``services/plugin/__init__.py``). Retrying just spends
  retry budget — the input won't be different next time. The plugin
  ``cls.retry_policy`` default already lists it as non-retryable
  (Wave 12 A2, ``services/plugin/scaling.py``), but the WORKFLOW-side
  ``workflow.execute_activity(..., retry_policy=...)`` override
  silently lost that contract when the workflow author hand-typed a
  fresh ``RetryPolicy(...)``. This module re-imposes it at the
  workflow callsite.

- ``InvalidEvent``: when ``services/events/dispatch.py:emit`` raises
  on a malformed envelope (missing ``id``, bad ``source``), the
  activity's input is structurally broken and retries can't fix it.

Keep this list short. Adding error types here is a runtime contract
change — every workflow that uses these policies inherits the
non-retryability. Use ``cls.retry_policy.non_retryable_error_types``
on a specific plugin class when only ONE plugin's failure should be
non-retryable.

Refs
----
- https://docs.temporal.io/encyclopedia/retry-policies
- https://python.temporal.io/temporalio.common.RetryPolicy.html
"""

from __future__ import annotations

from datetime import timedelta
from typing import Any, Mapping

from temporalio.common import RetryPolicy


# Error types that surface user mistakes / structural payload bugs —
# retrying makes no difference. Plugin classes that raise their own
# domain-specific non-retryable errors should override
# ``cls.retry_policy`` rather than expand this list.
NON_RETRYABLE_ERROR_TYPES: tuple[str, ...] = (
    "NodeUserError",
    "InvalidEvent",
    # A result over the server's payload limit (the SDK core's failure type)
    # is as big on the next attempt, which would pay for it again.
    "PayloadsTooLarge",
)


# Default activity policy for the orchestrator (MachinaWorkflow,
# AgentWorkflow, PollingTriggerWorkflow). 3 attempts with 1s→30s
# exponential backoff covers transient API blips (DNS, rate limits,
# brief upstream outages) without holding the whole graph hostage to a
# persistent failure.
DEFAULT_ACTIVITY_RETRY: RetryPolicy = RetryPolicy(
    initial_interval=timedelta(seconds=1),
    maximum_interval=timedelta(seconds=30),
    maximum_attempts=3,
    non_retryable_error_types=list(NON_RETRYABLE_ERROR_TYPES),
)


# Tighter policy for activities that are themselves cheap operations
# (e.g. ``emit_event_activity``, ``broadcast_progress``). Failing fast
# here surfaces wiring bugs in tests + ops without retry-budget noise.
QUICK_ACTIVITY_RETRY: RetryPolicy = RetryPolicy(
    initial_interval=timedelta(milliseconds=250),
    maximum_interval=timedelta(seconds=5),
    maximum_attempts=2,
    non_retryable_error_types=list(NON_RETRYABLE_ERROR_TYPES),
)


# LLM-step policy: retry transient provider failures indefinitely with
# exponential backoff. A clean provider rejection (429 rate limit, 5xx,
# network refusal) bills nothing and MUST be retried — the previous
# one-shot policy (Wave 17.2) killed the whole run on the first 429 and
# then tripped the deployment circuit breaker. Terminal outcomes still
# fail fast: ``_as_temporal_llm_error`` marks non-retryable categories
# (invalid_request, authentication, ...) with ``non_retryable=True``,
# which overrides this policy, and provider ``retry_after`` hints ride
# ``ApplicationError.next_retry_delay``. Known trade-off, accepted: an
# AMBIGUOUS loss (worker crash / timeout where the call may have
# completed server-side) now also retries and can re-bill a prompt —
# resilience of long-running deployments wins over billing paranoia.
LLM_STEP_RETRY: RetryPolicy = RetryPolicy(
    initial_interval=timedelta(seconds=5),
    backoff_coefficient=2.0,
    maximum_interval=timedelta(minutes=5),
    maximum_attempts=0,  # unlimited — liveness comes from heartbeats
    non_retryable_error_types=list(NON_RETRYABLE_ERROR_TYPES),
)


# Terminal-cleanup policy for delegated-task teardown (persisting a
# cancellation, releasing a subagent permit). These run while the workflow
# is already unwinding, so giving up leaks a permit or leaves a task row
# stuck in a non-terminal state, a durable defect that a later attempt can
# fix. The activities are idempotent, so they retry until they land.
# Deliberately NOT carrying ``non_retryable_error_types``: a NodeUserError
# here means the cleanup itself is broken, which is still retried while the
# worker is alive. A cleanup that keeps failing holds its workflow (and,
# inside an admitted action, Stop's drain); the ``activity_retry``
# interceptor shows it as an attention item after attempt 10, and a Reset
# terminates it and closes its rows (RFC-0006 §10.2).
DELEGATION_CLEANUP_RETRY: RetryPolicy = RetryPolicy(
    initial_interval=timedelta(seconds=1),
    maximum_interval=timedelta(seconds=30),
    maximum_attempts=0,
)


# Idempotent bookkeeping that records an outcome (an approved call's record,
# a job's failure record): the row must not stay "sending" or "running", so
# it retries until it lands. No non-retryable list, for the same reason as
# above; the same alert and the same Reset backstop apply.
BOOKKEEPING_RETRY: RetryPolicy = RetryPolicy(
    initial_interval=timedelta(seconds=1),
    maximum_interval=timedelta(seconds=30),
    maximum_attempts=0,
)


# Indefinite wait for a subagent-admission permit. The acquire activity
# is a heartbeating poll-until-admitted loop whose single attempt is
# bounded by its start_to_close timeout; with the previous 3-attempt
# default a delegation queued behind long-running siblings (or a paused
# deployment) for more than ~3h failed permanently instead of waiting.
# ``maximum_attempts=0`` is Temporal's "unlimited" — liveness stays
# guaranteed by the activity's heartbeat, and cancellation still
# propagates normally when the parent is cancelled.
PERMIT_WAIT_RETRY: RetryPolicy = RetryPolicy(
    initial_interval=timedelta(seconds=1),
    maximum_interval=timedelta(seconds=30),
    maximum_attempts=0,
    non_retryable_error_types=list(NON_RETRYABLE_ERROR_TYPES),
)


# Reviewed delivery (``employee.job.deliver`` from EmployeeJobWorkflow and
# from the lead itself, and ``employee.job.resolve_delivery``) waits inside
# its activity for the owner's approval, possibly for days, and a worker
# restart ends that attempt. The next attempt re-attaches to the same
# delivery under its lease (``services/employees/jobs.deliver_job``), and the
# write-ahead ``inflight`` mark keeps an external send at most once, so the
# retries are unlimited; one that keeps failing shows as an attention item
# (the ``activity_retry`` interceptor, limit 10).
REVIEWED_DELIVERY_RETRY: RetryPolicy = RetryPolicy(
    initial_interval=timedelta(seconds=2),
    maximum_interval=timedelta(minutes=1),
    maximum_attempts=0,
    non_retryable_error_types=list(NON_RETRYABLE_ERROR_TYPES),
)


# Controller queue paging (``controller.queue.read`` and
# ``controller.queue.spill``) is awaited by WorkflowControlWorkflow outside any
# try. An exhausted policy fails the controller, and a version 1 generation
# cannot rebuild one (``handlers._rebuild_missing_controller``), so a short
# database outage would end the deployment. Both are idempotent (a read is
# keyed by its mutation id, a spill by the event's hash), so they retry until
# the database answers; one that keeps failing shows as an attention item
# (the ``activity_retry`` interceptor, limit 10).
QUEUE_PAGING_RETRY: RetryPolicy = RetryPolicy(
    initial_interval=timedelta(seconds=1),
    maximum_interval=timedelta(seconds=30),
    maximum_attempts=0,
    non_retryable_error_types=list(NON_RETRYABLE_ERROR_TYPES),
)


# The circuit breaker (``workflow_control.pause_on_failure``) runs once: its
# failure streak is not keyed by run, so a retry could count one failed run
# twice, while a lost attempt only misses a count.
BREAKER_COUNT_RETRY: RetryPolicy = RetryPolicy(maximum_attempts=1)


# The Browser task policies, as they were. Replay does not compare a retry
# policy (CLAUDE.md, the durability contract), so they may change; they are
# kept for their behaviour: a busy claim fails immediately, and cleanup must
# wait for its owner to return.
BROWSER_TASK_CLAIM_RETRY: RetryPolicy = RetryPolicy(maximum_attempts=1)
BROWSER_TASK_CLEANUP_RETRY: RetryPolicy = RetryPolicy(maximum_attempts=0)


# The employee progress forwarder (``agent.progress.stream_forward``) only
# relays an active managed turn's milestones to the status socket; it never
# decides the work's outcome, and the database progress projection stays the
# durable view. A failed attempt is therefore not repeated.
PROGRESS_FORWARD_RETRY: RetryPolicy = RetryPolicy(maximum_attempts=1)


def frozen_retry_policy(retry: Mapping[str, Any]) -> RetryPolicy:
    """Rebuild a tool plugin's retry policy from the values frozen into history.

    ``agent_activities._tool_activity_policy`` records the plugin's declared
    policy as plain numbers when the payload is prepared, so a replay never
    consults plugin code that may have changed since. Workflow code turns
    those numbers back into a ``RetryPolicy`` here instead of constructing
    one inline, which keeps every policy a workflow schedules in this module.
    """
    return RetryPolicy(
        initial_interval=timedelta(seconds=retry["initial_interval_seconds"]),
        backoff_coefficient=retry["backoff_coefficient"],
        maximum_interval=timedelta(seconds=retry["maximum_interval_seconds"]),
        maximum_attempts=retry["maximum_attempts"],
        non_retryable_error_types=retry["non_retryable_error_types"],
    )


__all__ = [
    "NON_RETRYABLE_ERROR_TYPES",
    "DEFAULT_ACTIVITY_RETRY",
    "QUICK_ACTIVITY_RETRY",
    "LLM_STEP_RETRY",
    "DELEGATION_CLEANUP_RETRY",
    "BOOKKEEPING_RETRY",
    "PERMIT_WAIT_RETRY",
    "REVIEWED_DELIVERY_RETRY",
    "QUEUE_PAGING_RETRY",
    "BREAKER_COUNT_RETRY",
    "BROWSER_TASK_CLAIM_RETRY",
    "BROWSER_TASK_CLEANUP_RETRY",
    "PROGRESS_FORWARD_RETRY",
    "frozen_retry_policy",
]
