"""PollingTriggerNode -- template-method polling-trigger base class.

Wave 11.I, milestone L. Subclass owns the four divergence points
(``setup_service``, ``fetch_ids``, ``fetch_detail``, optional
``post_emit``); the base owns the loop body, the seen-id baseline,
the cancellation surface, and per-cycle error isolation.

Auto-registers a poll-coroutine factory in
:mod:`services.deployment.poll_registry` so
``DeploymentManager._setup_event_trigger`` looks the plugin up by
node type instead of branching on a hardcoded list.

Design choice (over lift-and-shift): the gmail and email pollers in
``services/deployment/manager.py`` had identical structure -- 80 LOC
vs 37 LOC, only the four seams differed. Pulling the loop into a
mixin collapses ~120 LOC of duplicated polling control flow into one
~40 LOC body, plus ~15 LOC per concrete poller.

Cancellation contract
---------------------
Mirrors the existing ``setup_polling_trigger`` consumer in
``services/deployment/triggers.py``:

- The deployment manager passes ``is_running_fn``; the loop checks
  it before every sleep and after wake.
- ``asyncio.CancelledError`` is re-raised, never swallowed (per
  https://docs.python.org/3/library/asyncio-task.html#task-cancellation).

Per-cycle error isolation: a transient ``Exception`` from
``fetch_ids`` or ``fetch_detail`` logs at ERROR and the loop sleeps
to the next interval. In this in-process loop, permanent errors (auth
revoked, account deleted) keep retrying every cycle with the same log
line. The Temporal poll activity (``as_poll_activity``) instead turns a
credential ``PermissionError`` that names its provider into a
non-retryable ``NodeUserError``, caps one cycle's results by bytes
and by time (1b.17, 1b.18), and leaves an id whose ``fetch_detail``
failed new, so the next cycle fetches it again (RFC-0005 M3).

Out of scope (commit-stage)
---------------------------
- ``WorkflowEvent.message(...)`` envelope wrapping: ``setup_polling_trigger``
  consumes raw dicts today; envelope adoption is the U milestone test pass.
- Persistent watermark cursor: ``seen_ids`` is in-memory and resets
  on restart. Backlog dropped on restart -- existing behaviour.
- Twitter polling: ``twitterReceive`` declares ``mode="polling"`` but
  has no concrete subclass. Subclassing this base is the conversion path.
"""

from __future__ import annotations

import asyncio
import json
import time
from typing import Any, Callable, ClassVar, Dict, Optional, Set, Tuple

from core.logging import get_logger
from services.plugin.base import NodeUserError
from services.plugin.trigger import TriggerNode

logger = get_logger(__name__)

#: One poll cycle's events add up to at most this many bytes of JSON (1b.18):
#: the bound controller_queue.event_batches puts on a queue page, under the
#: SDK's 524,288-byte payload warning. The first event is always admitted, so a
#: single event over the payload limit still fails its cycle (RFC-0006 12.3)
#: on an install that keeps payloads in Event History; one that stores large
#: payloads beside its own Temporal database does not meet that limit.
POLL_RESULT_MAX_BYTES = 512_000

#: Most one polled item may encode to. A run's first node input carries the
#: item four times: the trigger output and the envelope beside it
#: (services/temporal/trigger_listener_workflow.py), once in the node's inputs
#: and once in the trigger node of the graph (services/temporal/workflow.py).
#: Four copies of this bound, 1,536,000 bytes, leave room for the graph under
#: Temporal's 2 MiB payload limit. A bigger item would fail that input's
#: workflow task on every retry, and the employee would start nothing more.
POLL_ITEM_MAX_BYTES = 384_000

_SHORTENED_NOTE = "\n\n[Shortened to fit the workflow engine: the first {shown:,} of {total:,} characters.]"


def _encoded_bytes(value: Any) -> int:
    """Bytes of ``value`` as Temporal's JSON payload converter writes it
    (escaped JSON, so a non-ASCII character costs 6 bytes). ``default=str``
    measures a value plain JSON cannot encode (a datetime) instead of failing
    every cycle on it."""
    return len(json.dumps(value, separators=(",", ":"), default=str))


def _fit_item(detail: Dict[str, Any]) -> Dict[str, Any]:
    """Shorten an item's longest text until it encodes under the item bound.

    Halves the longest top-level string, always cutting from the original
    text, until the item fits or no text is left. ``id`` is never cut: it
    de-duplicates the item. Returns ``detail`` itself when it already fits.
    """
    if _encoded_bytes(detail) <= POLL_ITEM_MAX_BYTES:
        return detail
    kept = {key: len(value) for key, value in detail.items() if isinstance(value, str) and key != "id"}
    fitted = dict(detail)
    while kept and _encoded_bytes(fitted) > POLL_ITEM_MAX_BYTES:
        key = max(kept, key=kept.get)
        if not kept[key]:
            break
        kept[key] //= 2
        fitted[key] = detail[key][: kept[key]] + _SHORTENED_NOTE.format(shown=kept[key], total=len(detail[key]))
    return fitted


def _oldest_first(msg_id: Any) -> tuple:
    """Order ids numeric-as-number (IMAP uids), the rest as text after them."""
    text = str(msg_id)
    return (0, int(text)) if text.isdecimal() else (1, text)


def _detail_budget_s() -> Optional[float]:
    """Two thirds of this attempt's deadline for fetching details (1b.18): a
    burst of new messages (one provider call each) defers its tail to the next
    cycle instead of timing every attempt out. None outside an activity."""
    from temporalio import activity

    if not activity.in_activity():
        return None
    deadline = activity.info().start_to_close_timeout
    return deadline.total_seconds() * 2 / 3 if deadline else None


class PollingTriggerNode(TriggerNode, abstract=True):
    """Polling trigger with a unified loop body.

    Subclass MUST override:

    - :meth:`setup_service` -- build the auth client / SDK handle.
    - :meth:`fetch_ids` -- return the current visible IDs (set[str]).
    - :meth:`fetch_detail` -- return the event payload for one ID.

    Subclass MAY override:

    - :meth:`post_emit` -- side effect after enqueue (e.g. mark-as-read).
    - :attr:`poll_interval_clamp` -- (min, max) seconds for the
      ``poll_interval`` param. Default (10, 3600).
    - :attr:`type_alias` -- a second registration key for plugins
      that want to be reachable by a legacy type name without
      changing the plugin's primary ``type``. Currently unused after
      Wave 11.I milestone P retired the gmail alias; kept on the base
      class as a documented escape hatch for future renames.
    """

    mode: ClassVar[str] = "polling"

    # (min_seconds, max_seconds) for the user-supplied poll_interval.
    poll_interval_clamp: ClassVar[Tuple[int, int]] = (10, 3600)

    # Optional secondary registration key. Registers under both
    # ``cls.type`` and ``cls.type_alias`` for plugins with a legacy
    # alias.
    type_alias: ClassVar[str] = ""

    # ---- subclass hooks ------------------------------------------------

    async def setup_service(self, params: Dict[str, Any]) -> Any:
        """Build the auth client / service handle that ``fetch_ids`` and
        ``fetch_detail`` will close over.

        Plugins that don't need a long-lived handle can return any
        opaque value (or the ``params`` dict itself). The returned
        value is passed unchanged to the other hooks.
        """
        raise NotImplementedError

    async def fetch_ids(self, service: Any, params: Dict[str, Any]) -> Set[str]:
        """Return the current set of visible IDs for one poll cycle.

        Called once for the baseline pass at loop start, then once per
        ``poll_interval`` thereafter. The diff against the previous
        ``seen`` set is the source of truth for "what's new".
        """
        raise NotImplementedError

    async def fetch_detail(self, service: Any, msg_id: str, params: Dict[str, Any]) -> Dict[str, Any]:
        """Fetch the full event payload for one ID.

        Called once per new ID per cycle. The returned dict goes
        directly onto the deployment manager's queue (no envelope
        wrapping in this commit -- see milestone U / module docstring).
        """
        raise NotImplementedError

    async def post_emit(self, service: Any, msg_id: str, params: Dict[str, Any]) -> None:
        """Optional side effect AFTER the payload was enqueued.

        Default no-op. Override for "mark-as-read" or similar
        post-processing that should not block the emit and whose
        failure shouldn't kill the loop.
        """
        return None

    # ---- registration --------------------------------------------------

    def __init_subclass__(cls, abstract: bool = False, **kwargs):
        super().__init_subclass__(abstract=abstract, **kwargs)
        if abstract or not cls.type:
            return

        # Auto-register a poll-coroutine factory for the deployment
        # manager (the in-process Run-button path uses :meth:`execute`
        # which we override below). Idempotent on re-import via
        # IdempotentRegistry.
        from services.deployment.poll_registry import (
            register_poll_coroutine_factory,
        )

        def factory(node_id: str, params: Dict[str, Any]) -> Callable:
            instance = cls()
            return instance._build_poll_coroutine(node_id, params)

        register_poll_coroutine_factory(cls.type, factory)
        if cls.type_alias:
            # Same factory under the legacy alias so consumers that
            # key by the alias (manager.py POLLING_TRIGGER_TYPES) still
            # find the factory until the rename lands.
            register_poll_coroutine_factory(cls.type_alias, factory)

    # ---- shared loop ---------------------------------------------------

    def _clamp_interval(self, raw: Any) -> int:
        lo, hi = self.poll_interval_clamp
        try:
            value = int(raw)
        except (TypeError, ValueError):
            value = self.default_poll_interval
        return max(lo, min(hi, value))

    # ---- Wave 12 C2: per-cycle Temporal activity --------------------------
    #
    # The asyncio coroutine version above feeds the legacy
    # ``setup_polling_trigger`` collector/processor task pair (dies on
    # FastAPI restart). The Temporal-durable version below — yielded by
    # :meth:`as_poll_activity` — does ONE cycle and returns events,
    # called per ``workflow.sleep`` tick in
    # :class:`services.temporal.polling_trigger_workflow.PollingTriggerWorkflow`.
    # The seen-id baseline survives via workflow state (carried across
    # ``continueAsNew``) rather than living inside the asyncio task.

    @classmethod
    def as_poll_activity(cls):
        """Return a ``@activity.defn`` wrapping one poll cycle.

        Stable activity name: ``poll.{type}.v{version}``.

        Activity payload (in)::

            {
                "node_id": str,
                "params": Dict[str, Any],
                "seen_ids": List[str],   # provider-side IDs from prior cycle
                "baseline_only": bool,    # True until a check has succeeded
                "workflow_id": str, "generation": int, "user_id": str,  # whose trigger it is
            }

        Activity result (out)::

            {
                "events": List[Dict],     # new event payloads, oldest first, at most
                                          # POLL_RESULT_MAX_BYTES of JSON (the first
                                          # always included) and fetched within two
                                          # thirds of the attempt's deadline (failed
                                          # fetches count against it too)
                "seen_ids": List[str],    # the provider's current ids minus the new
                                          # ids this cycle did not emit: an id whose
                                          # fetch_detail failed, that did not fit,
                                          # or that the cycle did not reach stays
                                          # new and is fetched again next cycle
                                          # while the provider still lists it
            }

        Determinism: every operation runs inside the activity (network
        I/O, mutable state) — the workflow body only sees the serialised
        result so replay stays deterministic. Per-cycle errors raise
        out of the activity; the workflow's ``RetryPolicy`` / try-except
        owns retry semantics. A credential failure annotated at its
        source (a ``PermissionError`` with ``provider``) is raised as a
        ``NodeUserError`` application error, which the policy does not
        retry; a refused sign-in also asks the owner to sign in again
        (``workflow_id`` and ``generation`` in the payload say whose).
        """
        from temporalio import activity
        from temporalio.exceptions import ApplicationError, ApplicationErrorCategory

        activity_name = f"poll.{cls.type}.v{cls.version}"

        @activity.defn(name=activity_name)
        async def _poll_cycle_activity(payload: Dict[str, Any]) -> Dict[str, Any]:
            started = time.monotonic()
            node_id = payload.get("node_id", "")
            params = payload.get("params", {}) or {}
            prior_seen: Set[str] = set(payload.get("seen_ids") or [])
            baseline_only = bool(payload.get("baseline_only"))

            instance = cls()
            try:
                service = await instance.setup_service(params)
                current = await instance.fetch_ids(service, params)
            except Exception as exc:  # noqa: BLE001
                if isinstance(exc, PermissionError) and getattr(exc, "provider", None):
                    # A missing or rejected credential, annotated at its
                    # source with .provider: reconnecting fixes it, a retry
                    # cannot. A bare PermissionError (the OS refusing a
                    # file) stays retryable.
                    logger.warning(
                        "Polling activity credential failure",
                        node_id=node_id,
                        node_type=cls.type,
                        error=str(exc),
                    )
                    if getattr(exc, "reason", None) == "invalid":
                        # The mailbox was connected and no longer lets us in:
                        # no call would tell the owner that mail stopped.
                        from services.approvals.connections import ask_for_trigger

                        await ask_for_trigger(payload, cls, exc.provider)
                    # Expected until the owner connects the app, and met again
                    # at every check: benign, so the SDK logs no traceback.
                    raise ApplicationError(
                        str(exc), type=NodeUserError.__name__, non_retryable=True, category=ApplicationErrorCategory.BENIGN
                    ) from exc
                logger.error(
                    "Polling activity setup or fetch_ids failed",
                    node_id=node_id,
                    node_type=cls.type,
                    error=str(exc),
                )
                raise

            if baseline_only:
                # First call after workflow start: establish the seen
                # baseline without emitting anything. Matches the
                # pre-Temporal collector's baseline pass.
                return {"events": [], "seen_ids": list(current)}

            new_ids = current - prior_seen
            events: list[Dict[str, Any]] = []
            emitted: Set[str] = set()
            size = 0
            budget = _detail_budget_s()
            # Oldest first, so a cycle that stops early leaves the newest
            # ids for the next one, and a retried cycle picks the same ids.
            # The first id is always fetched; each later one only within
            # the time budget, which a failed fetch uses up too.
            for index, msg_id in enumerate(sorted(new_ids, key=_oldest_first)):
                if budget is not None and index and time.monotonic() - started > budget:
                    break  # out of time: the rest stays new for the next cycle
                try:
                    detail = await instance.fetch_detail(service, msg_id, params)
                except Exception as exc:  # noqa: BLE001
                    # A transient error, or a token that expired after
                    # fetch_ids: the id is not emitted, so it stays new and
                    # the next cycle fetches it again.
                    logger.warning(
                        "Polling activity fetch_detail failed; the id stays new",
                        node_id=node_id,
                        node_type=cls.type,
                        msg_id=msg_id,
                        error=str(exc),
                    )
                    continue
                # The workflow needs a stable event.id for cross-cycle
                # dedup. Fall back to the provider id when fetch_detail
                # doesn't supply one.
                if "id" not in detail:
                    detail["id"] = msg_id
                fitted = _fit_item(detail)
                if fitted is not detail:
                    logger.info(
                        "Polling activity shortened an oversized item",
                        node_id=node_id,
                        node_type=cls.type,
                        msg_id=msg_id,
                        bytes_before=_encoded_bytes(detail),
                        bytes_after=_encoded_bytes(fitted),
                    )
                    detail = fitted
                # The first event always fits the cycle.
                item_bytes = _encoded_bytes(detail)
                if events and size + item_bytes > POLL_RESULT_MAX_BYTES:
                    break  # this id and the ones after it stay new for the next cycle
                emitted.add(msg_id)
                events.append(detail)
                size += item_bytes
                # post_emit side effect (e.g. mark-as-read), only for an
                # event in the result. Failures MUST NOT block the next
                # emit or kill the cycle — mirror the legacy coroutine.
                try:
                    await instance.post_emit(service, msg_id, params)
                except Exception:
                    pass

            # OOM fix: bound ``seen_ids`` to what the provider currently
            # reports as visible — old IDs that have dropped off the
            # provider's window (archived / deleted / aged out) fall
            # out of seen too. Pre-fix this was ``prior_seen | current``
            # which grew forever (every poll appended new IDs; nothing
            # ever got evicted). At Gmail's ~100 msgs/day cadence the
            # set hit ~36K entries in a year — ~1.4MB just for IDs,
            # serialised through Temporal payload on every cycle. Now
            # bounded by the provider's natural window size, minus the
            # new ids this cycle did not emit (failed, did not fit or not
            # reached), which stay new for the next one.
            deferred = new_ids - emitted
            if deferred:
                logger.info(
                    "Polling activity deferred ids to the next cycle",
                    node_id=node_id,
                    node_type=cls.type,
                    deferred=len(deferred),
                    result_bytes=size,
                )
            return {"events": events, "seen_ids": list(current - deferred)}

        return _poll_cycle_activity

    def _build_poll_coroutine(self, node_id: str, params: Dict[str, Any]) -> Callable[[asyncio.Queue, Callable[[], bool]], Any]:
        """Return the bound poll coroutine the deployment manager
        consumes. Closes over ``self``, ``node_id``, and ``params``.
        """

        async def poll(queue: asyncio.Queue, is_running_fn: Callable[[], bool]) -> None:
            try:
                service = await self.setup_service(params)
            except Exception as exc:  # noqa: BLE001 -- single setup failure
                logger.error(
                    "Polling trigger setup failed",
                    node_id=node_id,
                    node_type=self.type,
                    error=str(exc),
                )
                return

            interval = self._clamp_interval(params.get("poll_interval"))

            # Baseline -- avoid re-emitting items the user has had since
            # before the deployment was live. On baseline failure, fall
            # through with an empty set: the next cycle will emit
            # everything currently visible (matches pre-migration gmail
            # behaviour at line 728-736 of services/deployment/manager.py).
            seen: Set[str] = set()
            try:
                seen = await self.fetch_ids(service, params)
                logger.info(
                    "Polling trigger baseline established",
                    node_id=node_id,
                    node_type=self.type,
                    seen=len(seen),
                )
            except Exception as exc:  # noqa: BLE001
                logger.warning(
                    "Polling trigger baseline failed; treating all as new",
                    node_id=node_id,
                    node_type=self.type,
                    error=str(exc),
                )

            cycle = 0
            while is_running_fn():
                await asyncio.sleep(interval)
                if not is_running_fn():
                    break
                cycle += 1
                try:
                    current = await self.fetch_ids(service, params)
                    new_ids = current - seen
                    if not new_ids:
                        # OOM fix: even when nothing new arrives we
                        # still rebase ``seen`` to ``current`` so old
                        # IDs that dropped off the provider's window
                        # don't linger forever.
                        seen = set(current)
                        continue
                    logger.debug(
                        "Polling trigger cycle",
                        node_id=node_id,
                        node_type=self.type,
                        cycle=cycle,
                        current=len(current),
                        seen=len(seen),
                        new=len(new_ids),
                    )
                    for msg_id in new_ids:
                        payload = await self.fetch_detail(service, msg_id, params)
                        await queue.put(payload)
                        # post_emit failure must NOT block the next emit
                        # nor kill the loop; mirrors pre-migration
                        # try/except at gmail :760-763 / email :799-806.
                        try:
                            await self.post_emit(service, msg_id, params)
                        except Exception:
                            pass
                    # OOM fix: rebase ``seen`` to the provider's current
                    # window. Pre-fix this added every new ID to ``seen``
                    # forever (``seen.add(msg_id)`` inside the loop, no
                    # eviction). Long-running pollers (Gmail with the
                    # default 60s interval) accumulated tens of thousands
                    # of entries over weeks/months. Now bounded by the
                    # provider's natural window size — items that have
                    # been emitted are still in ``current`` until they
                    # age/archive out, at which point dropping them is
                    # correct (the provider will never re-surface them
                    # under the same filter).
                    seen = set(current)
                except asyncio.CancelledError:
                    raise
                except Exception as exc:  # noqa: BLE001 -- per-cycle isolation
                    logger.error(
                        "Polling trigger cycle error; retrying next interval",
                        node_id=node_id,
                        node_type=self.type,
                        error=str(exc),
                    )

        return poll
