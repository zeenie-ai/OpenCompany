"""The MCP server's tools (services/mcp_server/tools.py): a connected product
reaches its owner's employees whose Talk is on and no one else's; a message
goes into the employee's Talk thread as the owner's, labelled with the
product; the answer comes back when it is ready, or the run to ask about
again; and a busy, paused or stopped employee is said plainly."""

from __future__ import annotations

import asyncio

import pytest

from services.chat import ledger
from services.mcp_server.tools import Caller, ToolRefused
from tests.services.mcp_server._helpers import answer, employee, live_run

CLAUDE = Caller(owner_id="alice", product="Claude")


async def test_a_product_lists_its_owners_employees_that_talk(tools, chat):
    await employee(chat.database, "w1", "Maya")
    await employee(chat.database, "w2", "Sam", reply=False)
    await employee(chat.database, "w3", "Bob's Ada", owner="bob")
    listed = await tools.list_employees(CLAUDE)
    assert [(card["id"], card["name"], card["status"]) for card in listed["employees"]] == [("w1", "Maya", "working")]
    assert set(listed["employees"][0]) == {"id", "name", "role", "status", "doing"}
    assert listed["note"] == "1 more employee has Talk turned off and can't be reached here."
    # Another owner's product sees only theirs.
    theirs = await tools.list_employees(Caller(owner_id="bob", product="Cursor"))
    assert [card["id"] for card in theirs["employees"]] == ["w3"] and "note" not in theirs


async def test_a_message_lands_in_the_talk_thread_and_the_answer_comes_back(tools, chat):
    await employee(chat.database, "w1", "Maya")
    sending = asyncio.create_task(tools.send_message(CLAUDE, "w1", "  Book Saturday  "))
    run = await live_run(chat.database, "w1")
    await answer(chat.database, run.run_id)
    result = await sending
    assert result == {
        "employee": {"id": "w1", "name": "Maya"},
        "run_id": run.run_id,
        "status": "answered",
        "reply": "Booked for Saturday.",
    }
    owner_row, reply_row = await chat.database.read_chat_messages("w1")
    assert (owner_row["role"], owner_row["message"]) == ("user", "Book Saturday")
    assert owner_row["meta"]["via"] == {"kind": "mcp", "name": "Claude"}
    assert reply_row["role"] == "assistant"
    # The employee is sent the owner's words, with nothing about the product.
    [dispatched] = chat.dispatched
    assert dispatched["workflow_id"] == "w1" and dispatched["data"]["message"] == "Book Saturday"


async def test_a_slow_answer_returns_the_run_to_ask_about_again(tools, chat, tool_settings):
    tool_settings(reply_wait_s=0.05)
    await employee(chat.database, "w1", "Maya")
    waiting = await tools.send_message(CLAUDE, "Maya", "Book Saturday")
    assert waiting["status"] == "working" and waiting["run_id"]
    assert "get_reply" in waiting["note"]

    await ledger.record_step(chat.database, waiting["run_id"], {"step_id": "c1", "state": "done", "name": "Checked Google Calendar"})
    still = await tools.get_reply(CLAUDE, waiting["run_id"])
    assert (still["status"], still["steps_so_far"]) == ("working", ["Checked Google Calendar"])

    await answer(chat.database, waiting["run_id"])
    done = await tools.get_reply(CLAUDE, waiting["run_id"])
    assert (done["status"], done["reply"], done["employee"]) == ("answered", "Booked for Saturday.", {"id": "w1", "name": "Maya"})


async def test_a_busy_employee_takes_no_second_message(tools, chat, tool_settings):
    tool_settings(reply_wait_s=0.05)
    await employee(chat.database, "w1", "Maya")
    first = await tools.send_message(CLAUDE, "w1", "Book Saturday")
    second = await tools.send_message(CLAUDE, "w1", "And Sunday?")
    assert (second["status"], second["run_id"]) == ("busy", first["run_id"])
    assert [row["message"] for row in await chat.database.read_chat_messages("w1")] == ["Book Saturday"]
    assert len(chat.dispatched) == 1


async def test_a_paused_employee_keeps_the_message_for_later(tools, chat):
    await employee(chat.database, "w1", "Maya", status="paused")
    result = await tools.send_message(CLAUDE, "w1", "Book Saturday")
    assert result["status"] == "queued" and "paused" in result["note"]
    assert (await ledger.get_run(chat.database, result["run_id"])).state == "queued"
    # Asking again says the same at once: the run starts only on Resume.
    again = await tools.get_reply(CLAUDE, result["run_id"])
    assert (again["status"], again["note"], again["run_id"]) == ("queued", result["note"], result["run_id"])


async def test_a_stopped_employee_is_said_plainly(tools, chat):
    await employee(chat.database, "w1", "Maya", status=None)
    with pytest.raises(ToolRefused, match="Maya isn't running"):
        await tools.send_message(CLAUDE, "w1", "Book Saturday")
    assert await chat.database.read_chat_messages("w1") == []
    chat.engine.is_connected = False
    await employee(chat.database, "w2", "Sam")
    with pytest.raises(ToolRefused, match="can't deliver messages right now"):
        await tools.send_message(CLAUDE, "w2", "Hello")


async def test_a_failed_run_says_why(tools, chat):
    await employee(chat.database, "w1", "Maya")
    sending = asyncio.create_task(tools.send_message(CLAUDE, "w1", "Book Saturday"))
    run = await live_run(chat.database, "w1")
    await answer(chat.database, run.run_id, text=None, success=False, error="Calendar said no", hint="Reconnect Google")
    result = await sending
    assert (result["status"], result["error"], result["hint"]) == ("failed", "Calendar said no", "Reconnect Google")
    assert "reply" not in result


async def test_an_employee_is_named_by_id_or_by_name(tools, chat, tool_settings):
    tool_settings(reply_wait_s=0.05)
    await employee(chat.database, "w1", "Maya")
    await employee(chat.database, "w2", "Sam")
    await employee(chat.database, "w3", "sam")
    await employee(chat.database, "w4", "Ada", owner="bob")
    assert (await tools.send_message(CLAUDE, "maya", "Hello"))["employee"] == {"id": "w1", "name": "Maya"}
    with pytest.raises(ToolRefused, match="More than one employee is called Sam. Use an id instead: w2, w3."):
        await tools.send_message(CLAUDE, "Sam", "Hello")
    # Another owner's employee is no different from one that does not exist.
    for missing in ("Ada", "w4", "nobody"):
        with pytest.raises(ToolRefused, match=f"No employee called {missing} can be reached here"):
            await tools.send_message(CLAUDE, missing, "Hello")
    with pytest.raises(ToolRefused, match="Say which employee"):
        await tools.send_message(CLAUDE, "  ", "Hello")


async def test_an_empty_or_oversized_message_is_refused(tools, chat, tool_settings):
    tool_settings(message_max_chars=10)
    await employee(chat.database, "w1", "Maya")
    for bad in ("", "   ", None, 7, "x" * 11):
        with pytest.raises(ToolRefused):
            await tools.send_message(CLAUDE, "w1", bad)
    assert chat.dispatched == []


async def test_a_run_of_someone_elses_employee_is_no_run(tools, chat, tool_settings):
    tool_settings(reply_wait_s=0.05)
    await employee(chat.database, "w1", "Maya")
    await employee(chat.database, "w4", "Ada", owner="bob")
    theirs = await tools.send_message(Caller(owner_id="bob", product="Cursor"), "w4", "Hello")
    for wrong in (theirs["run_id"], "r_unknown", "", None):
        with pytest.raises(ToolRefused, match="No such run"):
            await tools.get_reply(CLAUDE, wrong)


async def test_the_conversation_is_read_newest_last(tools, chat, tool_settings):
    tool_settings(conversation_text_max_chars=12, conversation_default=2, conversation_max=3)
    await employee(chat.database, "w1", "Maya")
    for text, reply in (("Book Saturday", "Booked for Saturday."), ("And Sunday?", "Sunday is full.")):
        sending = asyncio.create_task(tools.send_message(CLAUDE, "w1", text))
        run = await live_run(chat.database, "w1")
        await answer(chat.database, run.run_id, text=reply)
        await sending

    read = await tools.get_conversation(CLAUDE, "w1")
    assert read["employee"] == {"id": "w1", "name": "Maya"} and read["earlier_messages"] == 2
    owner_message, reply_message = read["messages"]
    assert (owner_message["from"], owner_message["text"], owner_message["sent_through"]) == ("owner", "And Sunday?", "Claude")
    assert (reply_message["from"], reply_message["text"], reply_message["cut_short"]) == ("employee", "Sunday is fu", True)
    assert "sent_through" not in reply_message and owner_message["sent_at"]

    # A number above the most is capped; one that is no number is the default.
    assert len((await tools.get_conversation(CLAUDE, "w1", 50))["messages"]) == 3
    assert len((await tools.get_conversation(CLAUDE, "w1", "all"))["messages"]) == 2
    with pytest.raises(ToolRefused, match="No employee called w9"):
        await tools.get_conversation(CLAUDE, "w9")
