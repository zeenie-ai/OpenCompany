"""Large Temporal payloads are kept beside the database, not in Event History.

This is Temporal's External Storage (the Claim Check pattern). The SDK hands
every payload of 256 KiB or more to a storage driver, records a small
reference in its place, and gives readers the full value back. Workflow and
activity code does not change, and replay does not compare how a payload was
encoded. The SDK ships only an S3 driver, so this module holds the one
OpenCompany runs on: files in the folder beside the Temporal database
(:func:`services.temporal._install.payloads_path`), each named by the SHA-256
of its bytes.

Only a backend whose Temporal server is its own child stores: the server it
started on this install's database, once that child has stayed up
(:func:`services.temporal._runtime.runs_own_server`). That process is then the
one writer and the one sweeper of the folder. An install that points at an
external server keeps every payload inline, because its workers share no
folder, and so does a second install that found the port already served by
another one's server.

Nothing in Temporal deletes a stored payload, so :func:`sweep_payload_store`
does: a file is kept while a history or a Schedule the server still has names
it, and for a day after it was last stored.
"""

from __future__ import annotations

import asyncio
import dataclasses
import hashlib
import os
import re
import threading
import time
import uuid
from pathlib import Path
from typing import Any, Sequence

from temporalio.api.common.v1 import Payload
from temporalio.client import Client
from temporalio.converter import (
    DataConverter,
    ExternalStorage,
    StorageDriver,
    StorageDriverClaim,
    StorageDriverRetrieveContext,
    StorageDriverSelectContext,
    StorageDriverStoreContext,
)
from temporalio.service import RPCError, RPCStatusCode

from core.logging import get_logger
from services.temporal._install import payloads_path
from services.temporal._runtime import database_path, runs_own_server

logger = get_logger(__name__)

# Recorded in every reference as the driver's name. It must never change: the
# payloads stored under it could no longer be read.
_DRIVER = "opencompany.local"
_CLAIM_KEY = "sha256"
_DIGEST = re.compile(r"[0-9a-f]{64}")
# A reference holds its claim as plain JSON text, so a history or a Schedule
# that refers to a file contains the file's name.
_NAMED = re.compile(rb"(?<![0-9a-f])[0-9a-f]{64}(?![0-9a-f])")
# A file younger than this is kept whatever names it: a start, a Signal or an
# Update can carry a reference that no history holds yet.
_KEEP_SECONDS = 24 * 3600.0
_RUNNING = 'ExecutionStatus="Running"'
# Storing a payload again and deleting a file nothing names must not
# interleave, or a new reference could point at a file deleted a moment later.
_FILES = threading.Lock()


class PayloadStoreError(RuntimeError):
    """A stored payload is missing, damaged, or was never one of this store's.

    Deliberately not an ``ApplicationError``. Raised while a workflow task is
    decoded, a non-retryable one would end the whole run; this fails only the
    task, which the server retries and reports as a stuck run. Raised while an
    activity's input is decoded, the SDK fails that attempt, which counts
    against the activity's own retry policy.
    """


class LocalPayloadStore(StorageDriver):
    """Payloads as files in one folder, each named by the SHA-256 of its bytes.

    The workflow or activity the SDK says a payload is stored for is not used.
    One payload is often read by another workflow than that one (a child's
    result by its parent, a Schedule's argument by the run it starts), so a
    file belongs to whatever still names it. Identical payloads share a file.
    """

    def __init__(self, folder: Path) -> None:
        self._folder = folder

    def name(self) -> str:
        return _DRIVER

    def type(self) -> str:
        return _DRIVER

    async def store(self, context: StorageDriverStoreContext, payloads: Sequence[Payload]) -> list[StorageDriverClaim]:
        return await asyncio.to_thread(
            lambda: [StorageDriverClaim(claim_data={_CLAIM_KEY: self._write(payload.SerializeToString())}) for payload in payloads]
        )

    async def retrieve(self, context: StorageDriverRetrieveContext, claims: Sequence[StorageDriverClaim]) -> list[Payload]:
        return await asyncio.to_thread(lambda: [self._read(claim.claim_data.get(_CLAIM_KEY, "")) for claim in claims])

    def _path(self, digest: str) -> Path:
        return self._folder / digest[:2] / digest

    def _write(self, data: bytes) -> str:
        digest = hashlib.sha256(data).hexdigest()
        target = self._path(digest)
        with _FILES:
            try:
                os.utime(target)  # already stored: this counts as storing it again
                return digest
            except FileNotFoundError:
                pass
        target.parent.mkdir(parents=True, exist_ok=True)
        partial = target.with_name(f"{digest}.{uuid.uuid4().hex}.part")
        try:
            with partial.open("wb") as file:
                file.write(data)
                file.flush()
                os.fsync(file.fileno())
            try:
                partial.replace(target)
            except PermissionError:
                # Windows refuses to replace a file that is open, and this one
                # can only be open because another writer already stored it.
                if not target.exists():
                    raise
        finally:
            partial.unlink(missing_ok=True)
        return digest

    def _read(self, digest: str) -> Payload:
        # The claim comes from Event History, which the dev server's HTTP API
        # also writes, so it is checked before it becomes part of a path.
        if not _DIGEST.fullmatch(digest):
            raise PayloadStoreError(f"Not the name of a stored Temporal payload: {digest[:80]!r}")
        try:
            data = self._path(digest).read_bytes()
        except FileNotFoundError:
            raise PayloadStoreError(f"Stored Temporal payload {digest} is missing from {self._folder}") from None
        if hashlib.sha256(data).hexdigest() != digest:
            raise PayloadStoreError(f"Stored Temporal payload {digest} is damaged in {self._folder}")
        payload = Payload()
        payload.ParseFromString(data)
        return payload


def temporal_data_converter(settings: Any) -> DataConverter:
    """The data converter of every Temporal client OpenCompany connects.

    The store is always registered, so a payload stored earlier stays readable
    whatever the settings say now. A new payload is stored only when
    ``TEMPORAL_EXTERNAL_STORAGE_ENABLED`` is true and, at that moment, the
    Temporal server is this process's own child; otherwise it stays in
    history. The size threshold is the SDK's own (256 KiB).
    """
    store = LocalPayloadStore(payloads_path(database_path(settings)))
    enabled = bool(settings.temporal_external_storage_enabled)

    def select(context: StorageDriverSelectContext, payload: Payload) -> StorageDriver | None:
        return store if enabled and runs_own_server() else None

    return dataclasses.replace(DataConverter.default, external_storage=ExternalStorage(drivers=[store], driver_selector=select))


async def sweep_payload_store(client: Client, folder: Path) -> int:
    """Delete the stored payloads nothing refers to any more; returns how many.

    A file is kept while a history or a Schedule the server still has names
    it, and for a day after it was last stored. Reading everything the server
    has can fail halfway, and a sweep that could not read all of it deletes
    nothing. Nor does one whose server is no longer this process's own child
    when the reading is done: what it read may have come from another server
    on the same port.
    """
    before = time.time() - _KEEP_SECONDS
    old = await asyncio.to_thread(_stored_before, folder, before)
    if not old:
        return 0
    try:
        named = await _named(client, {path.name for path in old})
    except Exception as exc:  # noqa: BLE001 — a partial read must delete nothing
        logger.warning("Stored Temporal payloads were not swept: reading what still names them failed", error=str(exc))
        return 0
    if not runs_own_server():
        logger.warning("Stored Temporal payloads were not swept: the Temporal server changed while it was read")
        return 0
    deleted = await asyncio.to_thread(_delete, [path for path in old if path.name not in named], before)
    if deleted:
        logger.info("Deleted stored Temporal payloads that nothing names any more", deleted=deleted, kept=len(old) - deleted)
    return deleted


def _stored_before(folder: Path, before: float) -> list[Path]:
    """The files last stored before ``before``, a writer's abandoned partial file among them."""
    old = []
    for path in folder.glob("*/*"):
        try:
            if path.stat().st_mtime < before:
                old.append(path)
        except OSError:  # gone since it was listed
            continue
    return old


async def _named(client: Client, names: set[str]) -> set[str]:
    """The names among ``names`` that a Schedule or a history still holds."""
    found: set[str] = set()

    def read(data: bytes) -> None:
        found.update(names.intersection(name.decode() for name in _NAMED.findall(data)))

    # Schedules first. A run a Schedule starts gets the Schedule's reference
    # copied into its history without being stored again, so the Schedule is
    # read before it can be deleted during this sweep.
    async for listed in await client.list_schedules():
        try:
            read((await client.get_schedule_handle(listed.id).describe()).raw_description.SerializeToString())
        except RPCError as exc:
            _unless_gone(exc)
    # Then running executions, then all of them: one that closes while the
    # listing is paged can move in it, and must not be passed over. Running
    # ones once more at the end, for a run a Schedule started meanwhile.
    read_runs: set[tuple[str, str]] = set()
    for query in (_RUNNING, None, _RUNNING):
        async for execution in client.list_workflows(query):
            if (execution.id, execution.run_id) in read_runs:
                continue
            read_runs.add((execution.id, execution.run_id))
            try:
                async for event in client.get_workflow_handle(execution.id, run_id=execution.run_id).fetch_history_events():
                    read(event.SerializeToString())
            except RPCError as exc:
                _unless_gone(exc)
    return found


def _unless_gone(exc: RPCError) -> None:
    """Pass over what retention or a delete removed since it was listed; raise anything else."""
    if exc.status != RPCStatusCode.NOT_FOUND:
        raise exc


def _delete(paths: list[Path], before: float) -> int:
    deleted = 0
    for path in paths:
        with _FILES:
            try:
                if path.stat().st_mtime < before:  # not stored again since the sweep began
                    path.unlink()
                    deleted += 1
            except OSError:  # already gone, or open in a reader: the next sweep tries again
                continue
    return deleted


__all__ = ["LocalPayloadStore", "PayloadStoreError", "sweep_payload_store", "temporal_data_converter"]
