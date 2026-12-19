"""``lead_reply_version`` is frozen at Start, carried to every firing's run and
kept in an instance's stored runtime context (RFC-0005 section 24.1 rule 2).

With it, an AI Employee that hands work to a team lead answers the owner's
chat message right after assigning, and its Task Completed run posts the
reviewed result. A generation started before the flag keeps its lead waiting
for its team in the turn that reads the message.
"""
from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest

pytestmark = pytest.mark.unit

FLAG = "lead_reply_version"


async def test_start_writes_the_flag_into_the_generation_manifest():
    from services.deployment.control import WorkflowControlService
    from services.temporal.workflow import GENERATION_FLAGS

    database = MagicMock()
    database.get_workflow_control_by_idempotency_key = AsyncMock(return_value=None)
    database.get_latest_workflow_control = AsyncMock(return_value=None)
    database.allocate_execution_id = AsyncMock(return_value="exec-1")
    database.get_workflow = AsyncMock(return_value=SimpleNamespace(slug="Team_1"))
    database.create_workflow_control = AsyncMock(side_effect=lambda control: control)

    control, created = await WorkflowControlService(database).begin_generation(
        workflow_id="wf", nodes=[], edges=[], session_id="sess", idempotency_key="start-1")

    assert created and control.resource_manifest[FLAG] == 1
    assert FLAG in GENERATION_FLAGS


def test_the_flag_rides_from_the_manifest_to_a_firing_and_an_instance():
    from services.agent_instances.protocol import capture_runtime_context
    from services.coding_agent_runtime import LEAD_REPLY_KEY, freeze_generation_harness
    from services.temporal.workflow import TEMPORAL_ROUTING_INPUT_KEY, TEMPORAL_ROUTING_INPUT_VERSION, _frozen_routing_from_input

    assert LEAD_REPLY_KEY == FLAG
    payload = {TEMPORAL_ROUTING_INPUT_KEY: {"version": TEMPORAL_ROUTING_INPUT_VERSION}}

    freeze_generation_harness(payload, {"execution_control_version": 1, FLAG: 1})

    assert _frozen_routing_from_input(payload)[FLAG] == 1
    assert capture_runtime_context({FLAG: 1, "workflow_id": "wf"})[FLAG] == 1


def test_a_generation_started_before_the_flag_keeps_none():
    from services.agent_instances.protocol import capture_runtime_context
    from services.coding_agent_runtime import freeze_generation_harness
    from services.temporal.workflow import TEMPORAL_ROUTING_INPUT_KEY, TEMPORAL_ROUTING_INPUT_VERSION, _frozen_routing_from_input

    payload = {TEMPORAL_ROUTING_INPUT_KEY: {"version": TEMPORAL_ROUTING_INPUT_VERSION, FLAG: 1}, FLAG: 1}

    freeze_generation_harness(payload, {"execution_control_version": 1})

    assert FLAG not in payload and FLAG not in _frozen_routing_from_input(payload)
    assert FLAG not in capture_runtime_context({"workflow_id": "wf"})
