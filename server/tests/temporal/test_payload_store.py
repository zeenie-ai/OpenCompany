"""Temporal External Storage on local disk (services/temporal/payload_store.py).

The driver, the converter every OpenCompany client connects with, the sweep
that deletes what nothing names any more, and the watchdog that runs it. The
same against the pinned server: test_payload_store_integration.py.
"""

from __future__ import annotations

import asyncio
import hashlib
import os
import re
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from temporalio.api.common.v1 import Payload, Payloads
from temporalio.api.history.v1 import HistoryEvent, WorkflowExecutionStartedEventAttributes
from temporalio.api.schedule.v1 import Schedule, ScheduleAction
from temporalio.api.workflow.v1 import NewWorkflowExecutionInfo
from temporalio.api.workflowservice.v1 import DescribeScheduleResponse
from temporalio.converter import DataConverter, StorageDriverClaim, StorageDriverRetrieveContext, StorageDriverStoreContext
from temporalio.exceptions import ApplicationError
from temporalio.service import RPCError, RPCStatusCode

from services.temporal import _runtime, lifecycle, payload_store
from services.temporal.payload_store import LocalPayloadStore, PayloadStoreError, sweep_payload_store, temporal_data_converter

DAY = 24 * 3600
STORE, READ = StorageDriverStoreContext(), StorageDriverRetrieveContext()


@pytest.fixture(autouse=True)
def own_server(monkeypatch):
    """The Temporal server is this process's own child, unless a test changes the answer."""
    answer = {"own": True}
    monkeypatch.setattr(payload_store, "runs_own_server", lambda: answer["own"])
    return answer


def _settings(tmp_path, *, enabled=True):
    return SimpleNamespace(temporal_external_storage_enabled=enabled, temporal_sqlite_path="temporal.db",
        _resolve_under_data=lambda path: str(tmp_path / path))


def _folder(tmp_path) -> Path:
    return tmp_path / "temporal.db.payloads"


def _files(folder: Path) -> list[Path]:
    return sorted(folder.glob("*/*"))


def _large(seed: str) -> str:
    """Text over the SDK's 256 KiB threshold; one file per seed."""
    return seed * (300_000 // len(seed) + 1)


def _is_reference(payload: Payload) -> bool:
    return payload.metadata.get("messageType") == b"temporal.api.sdk.v1.ExternalStorageReference"


def _age(path: Path, days: float) -> None:
    stamp = time.time() - days * DAY
    os.utime(path, (stamp, stamp))


async def _stored(tmp_path, seed: str, *, days: float = 2.0) -> tuple[Payload, Path]:
    """Store a large value as an owned install does: its reference, and its file aged ``days``."""
    [reference] = await temporal_data_converter(_settings(tmp_path)).encode([_large(seed)])
    name = re.search(rb"[0-9a-f]{64}", reference.data).group().decode()
    path = _folder(tmp_path) / name[:2] / name
    _age(path, days)
    return reference, path


# ---- the driver --------------------------------------------------------------


async def test_a_payload_is_stored_once_under_its_hash_and_reads_back(tmp_path):
    store = LocalPayloadStore(tmp_path)
    first = Payload(metadata={"encoding": b"json/plain"}, data=b'"first"')
    second = Payload(metadata={"encoding": b"json/plain"}, data=b'"second"')

    claims = await store.store(STORE, [first, second, first])

    digest = hashlib.sha256(first.SerializeToString()).hexdigest()
    assert claims[0] == claims[2] == StorageDriverClaim(claim_data={"sha256": digest})
    assert sorted(path.name for path in _files(tmp_path)) == sorted({claim.claim_data["sha256"] for claim in claims})
    assert (tmp_path / digest[:2] / digest).read_bytes() == first.SerializeToString()
    assert await store.retrieve(READ, claims) == [first, second, first]


def test_the_drivers_name_is_the_one_every_stored_reference_holds():
    # A reference records the name of the driver that can read it. Another
    # name here would leave every payload stored so far unreadable.
    store = LocalPayloadStore(Path("unused"))
    assert store.name() == store.type() == "opencompany.local"


async def test_storing_a_payload_again_marks_its_file_as_new_even_while_it_is_read(tmp_path):
    store = LocalPayloadStore(tmp_path)
    payload = Payload(data=b"stored twice")
    [claim] = await store.store(STORE, [payload])
    [path] = _files(tmp_path)
    _age(path, 3)

    with path.open("rb"):  # a reader holds it, as a worker decoding a task does
        assert await store.store(STORE, [payload]) == [claim]

    assert time.time() - path.stat().st_mtime < 3600
    assert _files(tmp_path) == [path]
    assert await store.retrieve(READ, [claim]) == [payload]


@pytest.mark.parametrize("claim_data", [{}, {"sha256": "../../credentials.db"}, {"sha256": "A" * 64}, {"sha256": "a" * 63},
                                        {"key": "a" * 64}])
async def test_a_claim_that_is_not_a_stored_name_never_becomes_a_path(tmp_path, claim_data):
    with pytest.raises(PayloadStoreError, match="Not the name of a stored Temporal payload"):
        await LocalPayloadStore(tmp_path).retrieve(READ, [StorageDriverClaim(claim_data=claim_data)])


async def test_a_damaged_or_missing_file_is_a_plain_error_that_names_it(tmp_path):
    store = LocalPayloadStore(tmp_path)
    [claim] = await store.store(STORE, [Payload(data=b"kept")])
    [path] = _files(tmp_path)

    path.write_bytes(b"changed on disk")
    with pytest.raises(PayloadStoreError, match=f"{path.name} is damaged") as damaged:
        await store.retrieve(READ, [claim])
    path.unlink()
    with pytest.raises(PayloadStoreError, match=f"{path.name} is missing"):
        await store.retrieve(READ, [claim])

    # Raised while a workflow task is decoded, a non-retryable ApplicationError
    # would end the whole run, and a plain error fails only the task. (For an
    # activity's input the SDK fails the attempt, whatever the error's type.)
    assert isinstance(damaged.value, RuntimeError)
    assert not issubclass(PayloadStoreError, ApplicationError)


# ---- the converter -----------------------------------------------------------


async def test_a_backend_whose_server_is_its_own_stores_large_payloads_only(tmp_path):
    converter = temporal_data_converter(_settings(tmp_path))
    large = _large("large")

    small_payload, large_payload = await converter.encode(["small", large])

    assert not _is_reference(small_payload) and small_payload.data == b'"small"'
    assert _is_reference(large_payload) and large_payload.ByteSize() < 1_000
    [path] = _files(_folder(tmp_path))
    # The file's name is plain text in the reference. The sweep relies on it.
    assert path.name.encode() in large_payload.data
    assert await converter.decode([small_payload, large_payload]) == ["small", large]


@pytest.mark.parametrize("enabled, own", [(False, True), (True, False)])
async def test_a_backend_that_does_not_store_keeps_payloads_inline_and_still_reads_stored_ones(tmp_path, own_server, enabled, own):
    """The setting is off, or the server on the port is not this process's own
    child: an external server, or another install's that already held the port."""
    large = _large("inline")
    stored, path = await _stored(tmp_path, "inline")
    converter = temporal_data_converter(_settings(tmp_path, enabled=enabled))
    own_server["own"] = own

    [inline] = await converter.encode([large])

    assert not _is_reference(inline) and inline.ByteSize() > 300_000
    assert _files(_folder(tmp_path)) == [path]
    assert await converter.decode([stored, inline]) == [large, large]


async def test_storing_follows_whose_server_it_is_at_that_moment(tmp_path, own_server):
    # One client lives through server restarts: a port another install's
    # server held at connect time can be this backend's own server later.
    converter = temporal_data_converter(_settings(tmp_path))
    own_server["own"] = False
    [before] = await converter.encode([_large("moment")])
    own_server["own"] = True
    [after] = await converter.encode([_large("moment")])

    assert not _is_reference(before) and _is_reference(after)


async def test_a_child_counts_as_this_backends_server_only_once_it_has_stayed_up(monkeypatch):
    # A dev server that finds its port taken exits about 0.2 s after its
    # spawn. Until it does, the server that answers on the port is another
    # install's, and neither storing nor sweeping may take it for this one's.
    runtime = _runtime.TemporalServerRuntime(SimpleNamespace(temporal_graceful_shutdown_seconds=1))
    monkeypatch.setattr(_runtime, "get_temporal_server_runtime", lambda: runtime)
    assert not _runtime.runs_own_server()  # no child of this process

    runtime._proc = SimpleNamespace(returncode=None)
    runtime._started_at = datetime.now(timezone.utc)
    assert runtime.is_running() and not _runtime.runs_own_server()  # spawned a moment ago

    runtime._started_at -= timedelta(seconds=_runtime._SETTLED_AFTER_SECONDS)
    assert _runtime.runs_own_server()

    runtime._proc.returncode = 1
    assert not _runtime.runs_own_server()  # it exited


async def test_a_client_without_the_converter_cannot_read_a_stored_payload(tmp_path):
    # Why every client that decodes payloads connects with this converter.
    stored, _ = await _stored(tmp_path, "unreadable")
    with pytest.raises(RuntimeError, match="TMPRL1105"):
        await DataConverter.default.decode([stored])


def test_external_storage_is_on_by_default():
    """Source checks, as test_task_queue_coverage.py locks the worker pool:
    conftest stubs ``Settings``, so the default is read from the file."""
    server = Path(__file__).parents[2]
    config = (server / "core" / "config.py").read_text(encoding="utf-8")
    assert re.search(r'default=True[\s,]+env="TEMPORAL_EXTERNAL_STORAGE_ENABLED"', config)
    assert not re.search(r'default=False[\s,]+env="TEMPORAL_EXTERNAL_STORAGE_ENABLED"', config)
    template = (server.parent / ".env.template").read_text(encoding="utf-8")
    assert re.search(r"^TEMPORAL_EXTERNAL_STORAGE_ENABLED=true$", template, re.MULTILINE)


# ---- the sweep ---------------------------------------------------------------


def _event(reference: Payload) -> HistoryEvent:
    return HistoryEvent(event_id=1, workflow_execution_started_event_attributes=WorkflowExecutionStartedEventAttributes(
        input=Payloads(payloads=[reference])))


def _schedule(reference: Payload) -> DescribeScheduleResponse:
    return DescribeScheduleResponse(schedule=Schedule(action=ScheduleAction(
        start_workflow=NewWorkflowExecutionInfo(input=Payloads(payloads=[reference])))))


def _gone() -> RPCError:
    return RPCError("not found", RPCStatusCode.NOT_FOUND, b"")


def _client(*, runs=(), schedules=(), listing: Exception | None = None, schedule_listing: Exception | None = None, on_list=None):
    """A client of a server that has ``runs`` ((id, run id, running, events or
    an error)) and ``schedules`` ((id, description or an error))."""
    listings, histories = [], []

    def list_workflows(query=None):
        listings.append(query)

        async def listed():
            if on_list:
                on_list()
            if listing:
                raise listing
            for workflow_id, run_id, running, _ in runs:
                if query is None or running:
                    yield SimpleNamespace(id=workflow_id, run_id=run_id)

        return listed()

    def get_workflow_handle(workflow_id, *, run_id):
        histories.append((workflow_id, run_id))
        events = next(events for known, known_run, _, events in runs if (known, known_run) == (workflow_id, run_id))

        async def history():
            if isinstance(events, Exception):
                raise events
            for event in events:
                yield event

        return SimpleNamespace(fetch_history_events=history)

    async def list_schedules():
        listings.append("schedules")
        if schedule_listing:
            raise schedule_listing

        async def listed():
            for schedule_id, _ in schedules:
                yield SimpleNamespace(id=schedule_id)

        return listed()

    def get_schedule_handle(schedule_id):
        description = dict(schedules)[schedule_id]

        async def describe():
            if isinstance(description, Exception):
                raise description
            return SimpleNamespace(raw_description=description)

        return SimpleNamespace(describe=describe)

    return SimpleNamespace(list_workflows=list_workflows, get_workflow_handle=get_workflow_handle,
        list_schedules=list_schedules, get_schedule_handle=get_schedule_handle, listings=listings, histories=histories)


async def test_the_sweep_keeps_what_a_history_or_a_schedule_names_and_what_is_new(tmp_path):
    running, running_file = await _stored(tmp_path, "running")
    closed, closed_file = await _stored(tmp_path, "closed")
    scheduled, scheduled_file = await _stored(tmp_path, "scheduled")
    _, unnamed_file = await _stored(tmp_path, "unnamed")
    _, new_file = await _stored(tmp_path, "new", days=0.5)
    abandoned = unnamed_file.with_name(f"{unnamed_file.name}.0123abcd.part")
    abandoned.write_bytes(b"a writer that died")
    _age(abandoned, 2)
    client = _client(runs=[("open", "run-1", True, [_event(running)]), ("done", "run-2", False, [_event(closed)])],
                     schedules=[("cron", _schedule(scheduled))])

    assert await sweep_payload_store(client, _folder(tmp_path)) == 2

    assert _files(_folder(tmp_path)) == sorted([running_file, closed_file, scheduled_file, new_file])
    # Schedules first: a run a Schedule starts gets its reference without a
    # store, so the Schedule must be read before it can be deleted. Then
    # running executions, all of them, and running ones once more for a run
    # started meanwhile. Each history is read once.
    assert client.listings == ["schedules", 'ExecutionStatus="Running"', None, 'ExecutionStatus="Running"']
    assert client.histories == [("open", "run-1"), ("done", "run-2")]


@pytest.mark.parametrize("server", [
    {"listing": RuntimeError("Visibility is down")},
    {"schedule_listing": RuntimeError("Schedules are unavailable")},
    {"runs": [("open", "run-1", True, RuntimeError("history unavailable"))]},
    {"runs": [("open", "run-1", True, RPCError("unavailable", RPCStatusCode.UNAVAILABLE, b""))]},
    {"schedules": [("cron", RPCError("unavailable", RPCStatusCode.UNAVAILABLE, b""))]},
])
async def test_a_sweep_that_could_not_read_everything_deletes_nothing(tmp_path, server):
    _, unnamed_file = await _stored(tmp_path, "unnamed")

    assert await sweep_payload_store(_client(**server), _folder(tmp_path)) == 0

    assert unnamed_file.exists()


async def test_what_was_deleted_since_it_was_listed_is_passed_over(tmp_path):
    _, unnamed_file = await _stored(tmp_path, "unnamed")
    client = _client(runs=[("expired", "run-1", False, _gone())], schedules=[("removed", _gone())])

    assert await sweep_payload_store(client, _folder(tmp_path)) == 1

    assert not unnamed_file.exists()


async def test_the_server_is_not_read_while_no_file_is_a_day_old(tmp_path):
    client = _client()
    assert await sweep_payload_store(client, _folder(tmp_path)) == 0  # no folder yet
    _, new_file = await _stored(tmp_path, "new", days=0.9)

    assert await sweep_payload_store(client, _folder(tmp_path)) == 0

    assert client.listings == [] and new_file.exists()


async def test_a_file_stored_again_while_the_sweep_reads_is_kept(tmp_path):
    # A reference written after the sweep read a history is to a file that
    # was stored for it, which makes the file new again.
    _, restored_file = await _stored(tmp_path, "stored again")

    assert await sweep_payload_store(_client(on_list=lambda: os.utime(restored_file)), _folder(tmp_path)) == 0

    assert restored_file.exists()


async def test_a_sweep_whose_server_changed_while_it_read_deletes_nothing(tmp_path, own_server):
    # The child died while the sweep was reading, so what the rest of the
    # reading returned may be another install's server on the same port.
    _, unnamed_file = await _stored(tmp_path, "unnamed")

    assert await sweep_payload_store(_client(on_list=lambda: own_server.update(own=False)), _folder(tmp_path)) == 0

    assert unnamed_file.exists()


# ---- the watchdog that runs it ----------------------------------------------


async def _ticks(count: int = 30) -> None:
    for _ in range(count):
        await asyncio.sleep(0)


async def test_the_watchdog_runs_one_sweep_at_a_time_and_stops_it_at_shutdown(monkeypatch):
    started, stopped, release = [], [], asyncio.Event()

    async def sweep(wrapper, settings):
        started.append(len(started) + 1)
        try:
            await release.wait()
        except asyncio.CancelledError:
            stopped.append(started[-1])
            raise

    wrapper = SimpleNamespace(check_health=AsyncMock(return_value=True))
    own = {"spawned": False, "child": False}
    monkeypatch.setattr(lifecycle, "_PAYLOAD_SWEEP_SECONDS", 0.0)  # due at every probe
    monkeypatch.setattr(lifecycle, "_sweep_payloads", sweep)
    monkeypatch.setattr(lifecycle, "_check_stuck_runs", AsyncMock())
    monkeypatch.setattr("services.temporal._runtime.get_temporal_server_runtime", lambda: SimpleNamespace(
        ensure_started=AsyncMock(), is_running=lambda: own["spawned"], settled=lambda: own["child"]))
    watchdog = asyncio.create_task(lifecycle._watch_dev_server(wrapper, SimpleNamespace(temporal_health_monitor_interval_seconds=0)))

    # The port is served by a server this process did not start (another
    # install's, on the same machine). Its histories are not ours: no sweep.
    await _ticks()
    assert wrapper.check_health.await_count > 3 and started == []

    # Nor while a child of this process has only just been spawned: with the
    # port taken it exits in a moment, and until then the other server answers.
    own["spawned"] = True
    await _ticks()
    assert started == []

    own["child"] = True
    await _ticks()
    assert started == [1]  # due at every probe, started once: the first still runs

    release.set()
    await _ticks()
    release.clear()
    await _ticks()
    assert len(started) > 1 and stopped == []  # a finished sweep is followed by the next

    watchdog.cancel()
    with pytest.raises(asyncio.CancelledError):
        await watchdog
    await _ticks(3)
    assert stopped == [started[-1]]  # the sweep is a task of its own, so the watchdog ends it


async def test_a_failed_sweep_is_left_for_the_next_one(monkeypatch, tmp_path):
    sweep = AsyncMock(side_effect=OSError("disk unavailable"))
    monkeypatch.setattr(payload_store, "sweep_payload_store", sweep)
    client = object()

    await lifecycle._sweep_payloads(SimpleNamespace(client=client), _settings(tmp_path))

    sweep.assert_awaited_once_with(client, _folder(tmp_path))
