"""The editor's Resume (``resume_workflow`` with ``apply_saved``): the
generation resumes first, then what was saved while it was paused is applied
to it, and a change that cannot be applied never undoes the Resume."""

from __future__ import annotations

from types import SimpleNamespace

import pytest

import core.container as container_module
from services.deployment import handlers, restart
from services.employees import safe_apply


def _control(status: str, revision: int = 4, generation: int = 1):
    return SimpleNamespace(id=f"workflow-control:7:{generation}", workflow_id="7", generation=generation, status=status, revision=revision)


@pytest.fixture
def plane(monkeypatch):
    """A paused generation, the Resume it goes through, whether anything was
    saved since, and the apply."""
    state = SimpleNamespace(
        control=_control("paused"),
        workflow=SimpleNamespace(id="7", data={"nodes": [], "edges": []}),
        resumes=[],
        resume_reply={"success": True, "state": "running", "revision": 6},
        changed=True,
        applies=[],
        apply_reply={"success": True, "activation_state": "running"},
    )

    async def latest(_workflow_id):
        return state.control

    async def workflow(_workflow_id):
        return state.workflow

    async def resume(data, _websocket):
        state.resumes.append(dict(data))
        if state.resume_reply.get("success"):
            state.control = _control("running", revision=6, generation=state.control.generation)
        return dict(state.resume_reply)

    async def changed(_database, _workflow, control):
        assert control.status == "running"  # asked only once it runs again
        return state.changed

    async def apply(_database, workflow_id, *, owner_id, key):
        state.applies.append((workflow_id, owner_id, key))
        if isinstance(state.apply_reply, Exception):
            raise state.apply_reply
        if state.apply_reply.get("success") and state.apply_reply.get("activation_state") == "running":
            state.control = _control("running", revision=7, generation=state.control.generation)
        return dict(state.apply_reply)

    async def payload(control, **_extra):
        return {"state": control.status, "revision": control.revision}

    database = SimpleNamespace(get_latest_workflow_control=latest, get_workflow=workflow)
    monkeypatch.setattr(container_module, "container", SimpleNamespace(database=lambda: database))
    monkeypatch.setattr(handlers, "_resume_workflow", resume)
    monkeypatch.setattr(handlers, "_control_payload", payload)
    monkeypatch.setattr(restart, "saved_changes", changed)
    monkeypatch.setattr(safe_apply, "apply_saved_changes", apply)
    return state


async def resume(**extra):
    return await handlers.handle_resume_workflow({"workflow_id": "7", "expected_revision": 4, "idempotency_key": "k1", **extra}, None)


async def test_a_plain_resume_applies_nothing(plane):
    reply = await resume()
    assert reply == {"success": True, "state": "running", "revision": 6}
    assert len(plane.resumes) == 1 and plane.applies == []


async def test_the_editors_resume_applies_what_was_saved_while_paused(plane):
    reply = await resume(apply_saved=True)
    assert plane.resumes[0]["expected_revision"] == 4
    assert plane.applies == [("7", "owner", "resume-k1")]
    # The apply moved the revision on; the answer carries the control as it is now.
    assert reply == {"success": True, "state": "running", "revision": 7, "saved_changes": {"state": "applied"}}


async def test_nothing_saved_since_means_nothing_to_apply(plane):
    plane.changed = False
    reply = await resume(apply_saved=True)
    assert reply == {"success": True, "state": "running", "revision": 6}
    assert plane.applies == []


async def test_a_resume_that_did_not_happen_applies_nothing(plane):
    plane.resume_reply = {"success": False, "error": "monthly_budget_reached"}
    reply = await resume(apply_saved=True)
    assert reply == {"success": False, "error": "monthly_budget_reached"}
    assert plane.applies == []


async def test_a_workflow_that_was_not_paused_is_left_as_it_runs(plane):
    # An idempotent Resume of a running workflow is not the end of an edit.
    plane.control = _control("running")
    await resume(apply_saved=True)
    assert plane.applies == []


@pytest.mark.parametrize(
    "apply_reply, answer",
    [
        ({"success": True, "activation_state": "waiting"}, {"state": "waiting"}),
        ({"success": True, "activation_state": "starting"}, {"state": "waiting"}),
        ({"success": False, "error": "conflict"}, {"state": "failed", "error": "conflict"}),
        (
            {"success": False, "error": "invalid_changes", "validation_issues": [{"message": "No trigger"}]},
            {"state": "failed", "error": "invalid_changes", "validation_issues": [{"message": "No trigger"}]},
        ),
        (RuntimeError("engine away"), {"state": "failed", "error": "apply_failed"}),
    ],
)
async def test_the_answer_says_how_the_apply_went_and_the_resume_stands(plane, apply_reply, answer):
    plane.apply_reply = apply_reply
    reply = await resume(apply_saved=True)
    assert reply["success"] is True and reply["state"] == "running"
    assert reply["saved_changes"] == answer
