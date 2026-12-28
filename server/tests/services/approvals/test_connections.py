"""A call that fails for lack of a connection asks the owner for it: one
card per app however many calls hit it, words the agent can act on, and
nothing for a failure that has another cause. The card turns connected once
the app is (a refused sign-in once something newer is saved), takes only a
dismissal, ends with its generation, and is never counted as a draft."""

from __future__ import annotations

import asyncio
import json
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest
from temporalio.testing import ActivityEnvironment

import nodes  # noqa: F401 -- populate plugin registry
from services.approvals import connections, queries, reconcile, store
from services.approvals.handlers import handle_decide_approval, handle_get_approvals, handle_list_approvals
from services.node_registry import get_node_class

pytestmark = pytest.mark.asyncio

SOCKET = SimpleNamespace(scope={"path": "/ws/status"}, state=SimpleNamespace(user_id="owner"))
SEARCH = {"operation": "search", "query": "invoice"}


class Auth:
    """What is stored: keys and OAuth sign-ins, and when one last changed."""

    distributed_credentials = False

    def __init__(self):
        self.keys, self.tokens, self.changed = set(), {}, None
        self.asked_when = []

    async def has_valid_key(self, key, **_):
        return key in self.keys

    async def get_oauth_tokens(self, provider, *_, **__):
        return self.tokens.get(provider)

    async def credential_changed_at(self, providers):
        self.asked_when.append(tuple(providers))
        return self.changed


@pytest.fixture
def apps(harness, monkeypatch):
    import core.container as container_module

    auth = Auth()
    service = MagicMock()
    monkeypatch.setattr(
        container_module,
        "container",
        SimpleNamespace(database=lambda: harness.database, temporal_client=lambda: None, auth_service=lambda: auth, workflow_service=lambda: service),
    )
    harness.broadcaster.update_node_output = AsyncMock()
    auth.service = service
    # The employee runs: a card is only asked for in a generation that lives.
    auth.control = SimpleNamespace(generation=1, status="running")

    async def latest(workflow_id):
        return auth.control

    monkeypatch.setattr(harness.database, "get_latest_workflow_control", latest)
    return auth


def call(node_type="googleGmail", agent="wf:aiAgent:1", call_id="call_1", **extra):
    return {
        "node_id": f"wf:{node_type}:1",
        "workflow_id": "wf",
        "execution_id": "wf:execution:1",
        "user_id": "owner",
        "generation": 1,
        "parent_node_id": agent,
        "tool_call_id": call_id,
        "node_data": dict(SEARCH),
        "tool_args": dict(SEARCH),
        **extra,
    }


def graph(node_type="googleGmail", **extra):
    """A node of the employee's own graph: no agent made the call."""
    context = call(node_type, **extra)
    for key in ("parent_node_id", "tool_call_id", "tool_args"):
        context.pop(key)
    return context


def failed(provider=None, reason="missing", **extra):
    said = {"credential": {"provider": provider, "reason": reason, "remediation": "add_key" if reason == "missing" else "reconnect"}} if provider else {}
    return {"success": False, "error": "It did not work.", "error_type": "PermissionDeniedError", **said, **extra}


async def ask(context, result, node_type="googleGmail"):
    return await connections.ask(context, get_node_class(node_type), result)


async def told(harness, run_id="r_next"):
    """The ``[update]`` lines the employee's next turn in the chat reads."""
    from services.chat import notes

    lines = [note.text for note in await notes.claim_notes(harness.database, session_id="wf", run_id=run_id)]
    return [json.loads(line.removeprefix("[update]").removesuffix("[/update]")) for line in lines]


async def cards(harness, **filters):
    return await store.list_approvals(harness.database, kind="connection", **filters)


async def decide(row_id, decision, key):
    return await handle_decide_approval({"approval_id": row_id, "decision": decision, "decision_key": key}, SOCKET)


def stages(harness):
    return [frame["data"]["type"].rsplit(".", 1)[-1] for frame in harness.broadcaster.frames if frame["type"] == "approval_lifecycle"]


# ----- asking -----


async def test_a_missing_app_is_asked_for_and_the_agent_can_say_so(harness, apps):
    answer = await ask(call(), failed("google", requires_user_action=True, retryable=False))
    # Left on, the marker would end the agent's turn before it could speak.
    assert "requires_user_action" not in answer and "retryable" not in answer
    assert answer["error"] == "It did not work." and answer["credential"]["provider"] == "google"
    assert answer["hint"].startswith("Gmail is not connected")
    (row,) = await cards(harness)
    # The app as the owner knows it, and the connection that opens it.
    assert (row.status, row.channel, row.args) == ("pending", "Gmail", {"provider_id": "google", "reason": "missing"})
    assert (row.workflow_id, row.generation, row.agent_node_id, row.tool_call_id) == ("wf", 1, "wf:aiAgent:1", "call_1")
    # It holds nothing: not what the call ran with, and nothing to edit.
    assert row.details == [] and row.draft_text == ""
    shown = store.summary(row)
    assert shown["connection"] == {"provider_id": "google", "reason": "missing"}
    assert shown["kind"] == "connection" and shown["editable"] is False
    assert stages(harness) == ["requested"]


async def test_however_many_specialists_need_an_app_there_is_one_card(harness, apps, monkeypatch):
    from services.chat import parts

    shown = []

    async def show_approval(database, stream, *, approval_id, tool_call_id):
        shown.append((stream["run_id"], approval_id))

    monkeypatch.setattr(parts, "show_approval", show_approval)
    stream = {"run_id": "r_1", "session_id": "wf", "workflow_id": "wf"}
    # At once, from two agents and two apps of one Google sign-in.
    answers = await asyncio.gather(
        ask(call(agent="wf:aiAgent:1", call_id="a", chat_stream=stream), failed("google")),
        ask(call("googleCalendar", agent="wf:aiAgent:2", call_id="b"), failed("google"), "googleCalendar"),
    )
    assert all("hint" in answer for answer in answers)
    await ask(call(call_id="c", chat_stream={**stream, "run_id": "r_2"}), failed("google"))
    (row,) = await cards(harness)
    assert stages(harness) == ["requested"]
    # Each answer that ran into it shows the same card.
    assert shown == [("r_1", row.id), ("r_2", row.id)]
    # Another app, and another employee, have their own.
    await ask(call("perplexitySearch"), failed("perplexity"), "perplexitySearch")
    await ask(call(workflow_id="other"), failed("google"))
    assert len(await cards(harness)) == 3


async def test_a_failure_that_names_no_connection_asks_the_catalogue(harness, apps):
    # A plugin that only says "not connected" in words.
    answer = await ask(call("perplexitySearch"), failed(), "perplexitySearch")
    assert answer["hint"].startswith("Perplexity is not connected")
    (row,) = await cards(harness)
    assert row.args == {"provider_id": "perplexity", "reason": "missing"}
    # Connected, the failure has another cause, and stays as it was.
    apps.keys.add("perplexity")
    other = failed(requires_user_action=True)
    assert await ask(call("perplexitySearch", workflow_id="other"), other, "perplexitySearch") is other
    assert len(await cards(harness)) == 1


async def test_a_refused_sign_in_is_asked_for_although_it_is_stored(harness, apps):
    apps.tokens["google"] = {"access_token": "old", "email": "a@example.com"}
    # "Missing" from the plugin while the catalogue has it: not a connection.
    stored = failed("google")
    assert await ask(call(), stored) is stored
    answer = await ask(call(), failed("google", "invalid"))
    assert answer["hint"].startswith("Gmail no longer takes the saved sign-in")
    (row,) = await cards(harness)
    assert row.args["reason"] == "invalid"


@pytest.mark.parametrize(
    ("context", "result"),
    [
        (call(), {"success": True, "result": {"messages": []}}),
        (call(), {"messages": []}),
        (call(), "text"),
        (call(workflow_id=None), failed("google")),
        # A canvas Run: its author is looking at the node.
        (graph(generation=0), failed("google")),
        # Nothing in the catalogue the owner could open.
        (call(), failed("no_such_provider")),
    ],
    ids=["worked", "plain result", "not a dict", "no workflow", "manual run", "unknown provider"],
)
async def test_other_results_are_left_alone(harness, apps, context, result):
    assert await ask(context, result) is result
    assert await cards(harness) == []


async def test_a_node_of_the_running_graph_asks_and_keeps_its_answer(harness, apps):
    # Its app reply or a report: the run still stops for the owner.
    result = failed("google", requires_user_action=True)
    assert await ask(graph(), result) is result
    (row,) = await cards(harness)
    assert (row.agent_node_id, row.tool_call_id, row.args["provider_id"]) == ("", "", "google")


async def test_a_send_the_owner_approved_asks_too(harness, apps):
    context = call(parent_node_id=None, generation=0, approval_execution={"approval_id": "a1", "claim_token": "t1"})
    assert "hint" in await ask(context, failed("google"))
    assert len(await cards(harness)) == 1


async def test_a_custom_connector_is_asked_for_by_its_own_entry(harness, apps, monkeypatch):
    connector = get_node_class("mcpConnector")
    entry = {"id": "mcp:orders", "name": "Orders", "connected": True}
    monkeypatch.setattr(connector.credentials[0], "catalogue_entries", AsyncMock(return_value=[{"id": "mcp:other"}, entry]))
    answer = await ask(call("mcpConnector"), failed("mcp:orders", "invalid"), "mcpConnector")
    assert answer["hint"].startswith("Orders no longer takes the saved sign-in")
    (row,) = await cards(harness)
    assert (row.channel, row.args["provider_id"]) == ("Orders", "mcp:orders")
    apps.changed = datetime.now(timezone.utc) + timedelta(seconds=5)
    assert (await connections.settle_if_connected(harness.database, row)).status == "approved"
    # One the owner removed has nothing to open.
    assert await connections._connection("mcp:gone", connector) is None


async def test_a_state_that_cannot_be_read_leaves_the_answer_alone(harness, apps, monkeypatch):
    monkeypatch.setattr(apps, "get_oauth_tokens", AsyncMock(side_effect=RuntimeError("database is locked")))
    result = failed("google")
    assert await ask(call(), result) is result
    assert await cards(harness) == []


async def test_a_card_that_cannot_be_kept_still_tells_the_agent(harness, apps, monkeypatch):
    monkeypatch.setattr(store, "get_or_create", AsyncMock(side_effect=RuntimeError("database is locked")))
    assert "hint" in await ask(call(), failed("google", requires_user_action=True))


async def test_a_mail_trigger_asks_for_a_refused_sign_in(harness, apps):
    trigger = get_node_class("googleGmailReceive")
    poll = {"node_id": "wf:googleGmailReceive:1", "workflow_id": "wf", "generation": 1, "user_id": "owner", "params": {}}
    await connections.ask_for_trigger({**poll, "generation": 0}, trigger, "google")
    assert await cards(harness) == []
    apps.tokens["google"] = {"access_token": "old"}
    # Every check meets it again.
    await connections.ask_for_trigger(poll, trigger, "google")
    await connections.ask_for_trigger(poll, trigger, "google")
    (row,) = await cards(harness)
    assert (row.channel, row.args, row.owner_id) == ("Google Workspace", {"provider_id": "google", "reason": "invalid"}, "owner")
    # An agent that then meets the same refusal shows that card.
    await ask(call(), failed("google", "invalid"))
    assert len(await cards(harness)) == 1


# ----- through the two ways an agent's call runs -----


async def test_a_call_through_its_activity_asks(harness, apps):
    apps.service.execute_node = AsyncMock(return_value=failed("google", requires_user_action=True))
    result = await ActivityEnvironment().run(get_node_class("googleGmail").as_activity(), call())
    assert result["success"] is False and "hint" in result and "requires_user_action" not in result
    assert ("wf:googleGmail:1", "error") in [(node_id, status) for node_id, status, *_ in harness.broadcaster.statuses]
    assert len(await cards(harness)) == 1


async def test_a_call_outside_agentworkflow_asks(harness, apps, monkeypatch):
    from services.handlers.tools import _dispatch_tool

    monkeypatch.setattr(get_node_class("googleGmail"), "execute_as_tool", AsyncMock(return_value=failed("google")))
    config = {"node_type": "googleGmail", "node_id": "wf:googleGmail:1", "workflow_id": "wf", "parent_node_id": "wf:claudeCodeAgent:1", "parameters": {}}
    answer = await _dispatch_tool("googleGmail", dict(SEARCH), config)
    assert "hint" in answer
    (row,) = await cards(harness)
    assert (row.node_id, row.agent_node_id) == ("wf:googleGmail:1", "wf:claudeCodeAgent:1")


# ----- once it is connected -----


async def test_the_card_turns_connected_when_the_owner_looks(harness, apps):
    await ask(call(), failed("google"))
    waiting = await handle_list_approvals({"workflow_id": "wf", "status": "open"}, SOCKET)
    assert [item["status"] for item in waiting["approvals"]] == ["pending"]
    apps.tokens["google"] = {"access_token": "new"}
    connected = await handle_list_approvals({"workflow_id": "wf", "status": "open"}, SOCKET)
    (card,) = connected["approvals"]
    # It stays, waiting for the owner to say go on: nothing resumes by itself.
    assert card["status"] == "approved" and "consumed_at" not in card
    assert stages(harness) == ["requested", "decided"]
    again = await handle_get_approvals({"approval_ids": [card["approval_id"]]}, SOCKET)
    assert again["approvals"][0]["status"] == "approved" and stages(harness) == ["requested", "decided"]


async def test_the_watchdog_round_settles_what_was_connected(harness, apps):
    await ask(call(), failed("google"))
    await ask(call("perplexitySearch"), failed("perplexity"), "perplexitySearch")
    draft, _ = await store.get_or_create(harness.database, idempotency_key="g:1", fields={"owner_id": "owner", "workflow_id": "wf", "node_id": "wf:approvalGate:1"})
    apps.keys.add("perplexity")
    settled = await connections.settle_connected(harness.database)
    assert [(await store.get(harness.database, row_id)).channel for row_id in settled] == ["Perplexity"]
    # A draft is the owner's to decide, whatever is connected.
    assert (await store.get(harness.database, draft.id)).status == "pending"


async def test_a_refused_sign_in_counts_once_a_newer_one_is_saved(harness, apps):
    apps.tokens["google"] = {"access_token": "old"}
    await ask(call(), failed("google", "invalid"))
    (row,) = await cards(harness)
    asked = store.aware(row.created_at)
    for changed in (None, asked - timedelta(days=30), asked):
        apps.changed = changed
        assert (await connections.settle_if_connected(harness.database, row)).status == "pending"
    # The databases give the moment back without its zone.
    apps.changed = (asked + timedelta(seconds=1)).replace(tzinfo=None)
    # Signing out is not signing in again.
    signed_in = apps.tokens.pop("google")
    assert (await connections.settle_if_connected(harness.database, row)).status == "pending"
    apps.tokens["google"] = signed_in
    assert (await connections.settle_if_connected(harness.database, row)).status == "approved"
    assert set(apps.asked_when) == {("google",)}


async def test_an_app_kept_under_several_keys_is_read_by_all_of_them(harness, apps):
    apps.keys.update({"email_address", "email_password"})
    connection = await connections._connection("email_himalaya", get_node_class("emailSend"))
    assert connection.connected is True and set(connection.keys) == {"email_himalaya", "email_address", "email_password"}


async def test_an_app_needed_again_after_its_card_closed_is_asked_for_again(harness, apps):
    await ask(call(), failed("google"))
    (first,) = await cards(harness)
    assert (await decide(first.id, "dismiss", "d1"))["success"] is True
    await ask(call(call_id="call_2"), failed("google"))
    (second,) = await cards(harness, status="pending")
    assert second.id != first.id
    # Connected, not picked up yet, and refused since: the new card replaces it.
    apps.tokens["google"] = {"access_token": "new"}
    assert (await connections.settle_if_connected(harness.database, second)).status == "approved"
    await ask(call(call_id="call_3"), failed("google", "invalid"))
    (third,) = await store.list_open(harness.database, workflow_id="wf")
    assert third.args["reason"] == "invalid"
    assert (await store.get(harness.database, second.id)).status == "cancelled"


# ----- what the owner can do with it -----


@pytest.mark.parametrize("connected", [False, True], ids=["waiting", "connected"])
async def test_it_takes_only_a_dismissal(harness, apps, connected):
    await ask(call(), failed("google"))
    if connected:
        apps.tokens["google"] = {"access_token": "new"}
        await connections.settle_connected(harness.database)
    (row,) = await cards(harness)
    assert row.status == ("approved" if connected else "pending")
    for number, decision in enumerate(("send", "undo", "discard", "restore", "retry")):
        refused = await decide(row.id, decision, f"k{number}")
        assert (refused["success"], refused["error"]) == (False, "invalid_request"), decision
    assert (await store.get(harness.database, row.id)).status == row.status
    closed = await decide(row.id, "dismiss", "d1")
    assert closed["success"] is True and closed["approval"]["status"] == "cancelled"
    assert closed["will_send_on_resume"] is False
    # Whether it was connected first is still told apart.
    assert closed["approval"].get("approved_by") == ("owner" if connected else None)
    # The same press again, then another one.
    assert (await decide(row.id, "dismiss", "d1"))["idempotent"] is True
    assert (await decide(row.id, "dismiss", "d2"))["error"] == "cancelled"
    assert stages(harness)[-1] == "cancelled"


async def test_a_reset_ends_it_with_no_gate_in_the_graph(harness, apps):
    await ask(call(), failed("google"))
    await ask(call("perplexitySearch"), failed("perplexity"), "perplexitySearch")
    apps.keys.add("perplexity")
    await connections.settle_connected(harness.database)
    assert await reconcile.cancel_for_reset(harness.database, "wf") == 2
    assert {row.status for row in await cards(harness)} == {"cancelled"}
    # The next generation asks for itself.
    apps.control.generation = 2
    await ask(call(generation=2), failed("google"))
    (row,) = await cards(harness, status="pending")
    assert row.generation == 2


@pytest.mark.parametrize("ended", [{"status": "resetting"}, {"status": "reset"}, {"generation": 2}], ids=["resetting", "reset", "newer generation"])
async def test_a_call_that_outlived_its_generation_asks_nothing(harness, apps, ended):
    # A Reset while the call was on its way has already ended its cards.
    vars(apps.control).update(ended)
    result = failed("google")
    assert await ask(call(), result) is result
    await connections.ask_for_trigger(call(), get_node_class("googleGmail"), "google")
    assert await cards(harness) == []


async def test_the_employee_hears_which_app_and_how_to_connect_it(harness, apps):
    # What a specialist reads stops at its lead: the note reaches the one
    # who answers the owner.
    await ask(call(), failed("google"))
    await ask(call(call_id="call_2"), failed("google"))
    (needed,) = await told(harness, "r1")
    assert (needed["app"], needed["result"]) == ("Gmail", "needs the owner to connect it, with the card in this chat")
    steps = needed["steps_if_the_owner_asks"]
    assert steps.startswith("Open Google Workspace in Connectors. ") and steps.endswith("It asks for: Client ID, Client Secret.")

    apps.tokens["google"] = {"access_token": "new"}
    await connections.settle_connected(harness.database)
    (row,) = await cards(harness)
    # Going on closes the card and takes nothing back.
    assert (await decide(row.id, "dismiss", "d1"))["success"] is True
    assert await told(harness, "r2") == [{"app": "Gmail", "result": "connected"}]

    # One note per app: a sign-in refused later replaces it.
    await ask(call(call_id="call_3"), failed("google", "invalid"))
    assert [note["result"] for note in await told(harness, "r3")] == ["needs the owner to sign in to it again, with the card in this chat"]
    (row,) = await cards(harness, status="pending")
    await decide(row.id, "dismiss", "d2")
    assert await told(harness, "r4") == [{"app": "Gmail", "result": "still needs the owner to sign in again"}]


async def test_it_expires_and_leaves_the_sends_alone(harness, apps):
    await ask(call(), failed("google"))
    await ask(call("perplexitySearch"), failed("perplexity"), "perplexitySearch")
    apps.keys.add("perplexity")
    await connections.settle_connected(harness.database)
    later = datetime.now(timezone.utc) + timedelta(days=8)
    # Connected is not a send that never started, and no turn waits on it.
    assert await reconcile.recover_sends(harness.database, now=later) == []
    assert await store.list_unread_waits(harness.database) == []
    (expired,) = await reconcile.expire_due(harness.database, now=later)
    assert (await store.get(harness.database, expired)).channel == "Gmail"
    assert await told(harness) == [{"app": "Perplexity", "result": "connected"}, {"app": "Gmail", "result": "still not connected"}]


async def test_it_is_not_counted_as_a_draft(harness, apps):
    await store.get_or_create(harness.database, idempotency_key="g:1", fields={"owner_id": "owner", "workflow_id": "wf", "node_id": "wf:approvalGate:1"})
    await ask(call(), failed("google"))
    await ask(call("perplexitySearch"), failed("perplexity"), "perplexitySearch")
    assert await queries.pending_approvals_by_workflow(harness.database, ["wf"]) == {"wf": 1}
    assert await queries.needed_connections_by_workflow(harness.database, ["wf"]) == {"wf": 2}
    apps.keys.add("perplexity")
    await connections.settle_connected(harness.database)
    assert await queries.needed_connections_by_workflow(harness.database, ["wf"]) == {"wf": 1}
