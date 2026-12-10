"""An agent with no prompt reads the event that started its run in the words
its trigger declares (``TriggerNode.event_message``)."""
from __future__ import annotations

import nodes  # noqa: F401

from services.plugin.trigger import event_message


def _graph(trigger_type: str):
    nodes = [{"id": "trigger", "type": trigger_type}, {"id": "agent", "type": "ai_employee"}]
    edges = [{"source": "trigger", "target": "agent", "targetHandle": "input-main"}]
    return nodes, edges


def test_a_whatsapp_event_reads_as_its_trigger_words_it():
    nodes, edges = _graph("whatsappReceive")
    outputs = {"trigger": {"success": True, "result": {
        "message_type": "text", "sender_phone": "15550001", "text": "Is the shop open?", "push_name": None}}}

    assert event_message("agent", nodes, edges, outputs) == "New WhatsApp message (text) from +15550001:\nIs the shop open?"


def test_a_field_the_event_lacks_reads_as_nothing():
    nodes, edges = _graph("googleGmailReceive")
    outputs = {"trigger": {"from": "ana@example.com", "subject": "Invoice"}}

    assert event_message("agent", nodes, edges, outputs) == "New email from ana@example.com\nSubject: Invoice"


def test_an_input_from_a_trigger_that_declares_no_words_reads_as_before():
    nodes, edges = _graph("chatTrigger")

    assert event_message("agent", nodes, edges, {"trigger": {"message": "hello"}}) == ""


def test_a_trigger_that_did_not_start_the_run_has_no_output_and_says_nothing():
    nodes, edges = _graph("telegramReceive")

    assert event_message("agent", nodes, edges, {}) == ""
