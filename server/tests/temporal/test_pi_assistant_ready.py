"""The coordinator's ``assistant_ready`` Update when it gets ahead of the model step.

The driver sends it after reading the model receipt through a query, and a
query can be answered from a step result that no workflow task has handled.
The Update can then share a workflow task with that result, where the SDK
starts Update handlers before it resolves Activities.
"""

from __future__ import annotations

import asyncio

import pytest
from temporalio.exceptions import ApplicationError

from services.temporal import pi_workflow
from services.temporal.pi_protocol import canonical_digest

MODEL = "turn:0:model"
CALL = {"id": "call-0", "name": "A", "args": {}}


async def until(predicate):
    async with asyncio.timeout(2):
        while not predicate():
            await asyncio.sleep(0)


def coordinator():
    """A turn whose model operation the driver has submitted, with its step still unrecorded."""
    value = pi_workflow.PiCodingAgentWorkflow({"execution_control_revision": 0})
    value._pi_request = {"scope": {"workflow_id": "agent", "generation_id": "0", "node_id": "coding"}, "turn": 0,
        "messages": [], "context_digest": canonical_digest([]), "config_digest": "config", "binding_digest": "bindings"}
    payload = value._operation_payload(purpose="assistant")
    value._pi.begin(0, {MODEL: {"kind": "model", "payload": payload}})
    epoch = value._pi.register(0)
    value._pi.submit({"id": MODEL, "kind": "model", "payload": {**payload, "epoch": epoch}})
    request = {"turn": 0, "epoch": epoch, "context_digest": value._pi_request["context_digest"],
        "binding_digest": "bindings", "calls": [{"call_index": 0, "call_id": "call-0", "receipt_only": False}]}
    return value, request


def record_model_step(value):
    # What _execute_model_step does once the step's Activity result resolves.
    value._pi_calls = [CALL]
    value._pi.complete(MODEL, {"kind": "tool_calls", "calls": [CALL]})


@pytest.fixture
def marker(monkeypatch):
    """The workflow functions the handler uses, with the marker's answers recorded."""
    asked: list[str] = []
    state = {"patched": True, "cancelled": None}

    def patched(patch_id):
        asked.append(patch_id)
        return state["patched"]

    monkeypatch.setattr(pi_workflow.workflow, "patched", patched)
    monkeypatch.setattr(pi_workflow.workflow, "cancellation_reason", lambda: state["cancelled"])
    monkeypatch.setattr(pi_workflow.workflow, "wait_condition", until)
    state["asked"] = asked
    return state


@pytest.mark.asyncio
async def test_assistant_ready_waits_for_the_model_step_it_follows(marker):
    value, request = coordinator()
    ready = asyncio.create_task(value.assistant_ready(request))
    for _ in range(5):
        await asyncio.sleep(0)
    assert not ready.done(), "the calls are compared only once the model step has recorded them"
    record_model_step(value)
    assert await ready == {"ready": True}
    assert value._pi_ready and value._pi_validations == {"0": {"receipt_only": False, "error": None}}
    assert marker["asked"] == ["pi-ready-awaits-model-receipt-v1"]


@pytest.mark.asyncio
async def test_a_recorded_model_step_is_compared_at_once_without_the_marker(marker):
    """Replay: a history in which the handler never waited must not meet the marker."""
    value, request = coordinator()
    record_model_step(value)
    assert await value.assistant_ready(request) == {"ready": True}
    assert marker["asked"] == []


@pytest.mark.asyncio
async def test_a_history_without_the_marker_rejects_as_it_was_recorded(marker):
    marker["patched"] = False
    value, request = coordinator()
    with pytest.raises(ApplicationError, match="omitted a recorded call") as rejected:
        await value.assistant_ready(request)
    assert rejected.value.type == "PiProtocolConflict" and rejected.value.non_retryable


@pytest.mark.asyncio
async def test_the_wait_ends_when_a_newer_driver_fences_the_request(marker):
    value, request = coordinator()
    ready = asyncio.create_task(value.assistant_ready(request))
    for _ in range(5):
        await asyncio.sleep(0)
    value._pi.register(0)
    with pytest.raises(ApplicationError, match="different turn or driver"):
        await ready


@pytest.mark.asyncio
async def test_the_wait_ends_when_the_workflow_is_cancelled(marker):
    """A cancelled run never records the step, so the handler must not outlive it."""
    value, request = coordinator()
    ready = asyncio.create_task(value.assistant_ready(request))
    for _ in range(5):
        await asyncio.sleep(0)
    marker["cancelled"] = "stop"
    with pytest.raises(ApplicationError, match="omitted a recorded call"):
        await ready
    assert not value._pi_ready
