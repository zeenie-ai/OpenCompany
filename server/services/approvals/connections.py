"""A connection an employee needs, asked of the owner when the work needs it.

An employee runs with some of its apps unconnected, and a connected app can
stop taking its sign-in. When a call fails for that reason (:func:`ask`), the
owner gets one card per app: a row of kind ``connection``, which like an
``effect`` row holds nothing to send. It names the app and its catalogue
provider (``args.provider_id``); the agent reads that the app needs
connecting, so it can say so instead of trying again.

What counts. The failure itself says so (``BaseNode``'s ``credential``
block), or it names no reason and the credential catalogue says the node's
app is not connected (``provider_connection_state``). The catalogue is only
asked after a call failed, never before one: it can read "not connected" for
an app a call would have woken (the WhatsApp bridge). When the catalogue says
connected, only a refused sign-in is asked about.

Who asks: a tool call an agent made, however deep in a team, and a node of a
running employee's own graph (its app reply, a report). A mail trigger whose
sign-in is refused asks too (:func:`ask_for_trigger`): no call would.

How a row moves: ``pending`` until the app is connected, and for a refused
sign-in until its stored credential is newer than the card
(:func:`settle_if_connected`, when the owner's cards are listed and every
round of the chat watchdog); then ``approved`` with ``consumed_at`` unset,
connected and waiting for the owner to say go on; then ``cancelled``, once
they did or dismissed it. Nothing resumes by itself. A Reset ends the
workflow's cards with its other ones (``reconcile.cancel_for_reset``), and a
call that outlived its generation asks for nothing.

What a specialist reads stops at its lead, so the employee who answers the
owner hears it from the chat's ``[update]`` note too (``execution.tell_employee``):
which app, how the owner connects it, and later that it is connected.

Never imports ``nodes/``.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any, List, Mapping, Optional

from core.logging import get_logger
from services.approvals import store
from services.approvals.contract import CONNECTION, DEFAULT_TIMEOUT_HOURS
from services.approvals.listeners import change_of, notify_approval_changed

logger = get_logger(__name__)

#: The failure's own word for a sign-in the app no longer takes.
REFUSED = "invalid"

_SAY = (
    " Say in a sentence or two what needed {app} and that the card is there; explain the steps only if they ask. "
    "Anyone but the owner hears only that it can't be done right now."
)
HINT = {
    "missing": "{app} is not connected, so another try cannot work until the owner connects it. A card in their chat lets them." + _SAY,
    REFUSED: "{app} no longer takes the saved sign-in, so another try cannot work until the owner signs in again. A card in their chat lets them." + _SAY,
}


@dataclass(frozen=True)
class Connection:
    """One entry of the credential catalogue, as it is now."""

    provider_id: str
    name: str
    connected: bool
    #: The stored rows that hold its sign-in.
    keys: tuple


def _container() -> Any:
    from core.container import container

    return container


def _node_class(node_type: Any) -> Any:
    from services.node_registry import get_node_class

    return get_node_class(str(node_type)) if node_type else None


async def _connection(provider_id: str, node_cls: Any) -> Optional[Connection]:
    """The catalogue's entry for ``provider_id``, or None when it has none
    (nothing the owner could open) or its state cannot be read."""
    from services.credential_registry import get_credential_registry, provider_connection_state

    try:
        provider = get_credential_registry().get_provider(provider_id)
        if provider is not None:
            state = await provider_connection_state({"id": provider_id, **provider}, _container().auth_service())
            check, stored = provider.get("connected_check") or {}, provider.get("stored_check") or {}
            keys = (provider_id, provider.get("status_hook"), stored.get("key"), *(check.get("keys") or ()))
            return Connection(provider_id, str(provider.get("name") or provider_id), bool(state.get("connected")),
                              tuple(dict.fromkeys(str(key) for key in keys if key)))
        # An item the owner saved has a card of its own (a custom connector).
        for credential in getattr(node_cls, "credentials", ()):
            for entry in await credential.catalogue_entries():
                if entry.get("id") == provider_id:
                    return Connection(provider_id, str(entry.get("name") or provider_id), bool(entry.get("connected")), (provider_id,))
    except Exception:  # noqa: BLE001 - the call's own failure stands
        logger.warning("Could not read whether an app is connected", provider_id=provider_id, exc_info=True)
    return None


def _needed(node_cls: Any, result: Mapping[str, Any]) -> tuple[Optional[str], Optional[str]]:
    """``(provider_id, reason)`` of a failed call: what the failure says,
    else the node's one declared credential with no reason."""
    said = result.get("credential")
    if isinstance(said, Mapping) and said.get("provider"):
        return str(said["provider"]), str(said.get("reason") or "")
    declared = getattr(node_cls, "credentials", ())
    return (declared[0].id if len(declared) == 1 else None), None


def _app_name(connection: Connection, node_cls: Any) -> str:
    """The app as the owner knows it: "Gmail" for a Gmail call, though its
    connection is Google Workspace's."""
    from services.credential_registry import get_credential_registry
    from services.plugin.approval import approval_spec

    spec = approval_spec(node_cls)
    if spec is not None and get_credential_registry().get_provider(connection.provider_id) is not None:
        return spec.channel
    return connection.name


async def ask(context: Mapping[str, Any], node_cls: Any, result: Any) -> Any:
    """What a failed call answers. When it needs a connection the owner gets
    the card, and an agent reads which app and not to try again; the answer
    no longer ends its turn (``requires_user_action``), so it can say so.
    Any other result comes back as it is."""
    if not isinstance(result, dict) or result.get("success") is not False:
        return result
    from services.approvals.tool_calls import outlived_generation

    by_agent = bool(context.get("parent_node_id") or context.get("approval_execution"))
    if not context.get("workflow_id") or not (by_agent or int(context.get("generation") or 0) > 0):
        return result
    provider_id, reason = _needed(node_cls, result)
    connection = await _connection(provider_id, node_cls) if provider_id else None
    if connection is None or (connection.connected and reason != REFUSED) or await outlived_generation(context):
        return result
    reason = REFUSED if reason == REFUSED else "missing"
    app = _app_name(connection, node_cls)
    try:
        await _raise_card(context, node_cls, connection, reason, app)
    except Exception:  # noqa: BLE001 - the answer says it either way
        logger.warning("Could not ask the owner for a connection", provider_id=provider_id, exc_info=True)
    if not by_agent:
        return result
    answer = {key: value for key, value in result.items() if key not in ("requires_user_action", "retryable")}
    answer["hint"] = HINT[reason].format(app=app)
    return answer


async def ask_for_trigger(context: Mapping[str, Any], node_cls: Any, provider_id: str) -> None:
    """A trigger that checks an app itself (mail) had its sign-in refused:
    no call would tell the owner that nothing arrives any more."""
    if not context.get("workflow_id") or int(context.get("generation") or 0) <= 0:
        return
    from services.approvals.tool_calls import outlived_generation

    connection = await _connection(provider_id, node_cls)
    if connection is None or await outlived_generation(context):
        return
    try:
        await _raise_card(context, node_cls, connection, REFUSED, connection.name)
    except Exception:  # noqa: BLE001 - the next check asks again
        logger.warning("Could not ask the owner for a connection", provider_id=provider_id, exc_info=True)


async def _raise_card(context: Mapping[str, Any], node_cls: Any, connection: Connection, reason: str, app: str) -> None:
    """The app's card: the one still waiting, or a new one."""
    from services.approvals.tool_calls import effect_fields, show_in_chat

    database = _container().database()
    fields = effect_fields(context, node_cls, context.get("node_data") or {})
    earlier = [
        row
        for row in await store.list_approvals(database, workflow_id=fields["workflow_id"], kind=CONNECTION, limit=100)
        if (row.args or {}).get("provider_id") == connection.provider_id and row.generation == fields["generation"]
    ]
    row = next((row for row in earlier if row.status == "pending"), None)
    if row is None:
        for stale in earlier:
            # Connected, not picked up yet, and refused since: this replaces it.
            if stale.status == "approved":
                await _close(database, stale)
        fields.update(
            kind=CONNECTION,
            channel=app[:60],
            details=[],
            args={"provider_id": connection.provider_id, "reason": reason},
            expires_at=datetime.now(timezone.utc) + timedelta(hours=DEFAULT_TIMEOUT_HOURS),
        )
        # Numbered, so two calls that fail at once make one card.
        key = f"n:{fields['workflow_id']}:{fields['generation']}:{connection.provider_id}:{len(earlier)}"
        row, created = await store.get_or_create(database, idempotency_key=key, fields=fields)
        if created:
            logger.info("Asked the owner for a connection", approval_id=row.id, workflow_id=row.workflow_id, provider_id=connection.provider_id, reason=reason)
            await notify_approval_changed(change_of(row, "requested"))
            await _tell(database, row)
    await show_in_chat(database, context, row)


async def _tell(database: Any, row: Any) -> None:
    from services.approvals.execution import tell_employee

    await tell_employee(database, row)


async def _close(database: Any, row: Any) -> None:
    try:
        closed = await store.transition(database, row.id, expected_revision=row.revision, from_statuses=(row.status,), status="cancelled")
    except store.ApprovalConflict:
        return
    await notify_approval_changed(change_of(closed, "cancelled"))


async def settle_if_connected(database: Any, row: Any) -> Any:
    """The row, connected when its app now is. A refused sign-in still reads
    as stored, so it counts once something newer than the card is saved."""
    if row.kind != CONNECTION or row.status != "pending":
        return row
    args = row.args or {}
    connection = await _connection(str(args.get("provider_id") or ""), _node_class(row.node_type))
    if connection is None or not connection.connected:
        return row
    if args.get("reason") == REFUSED:
        changed = store.aware(await _container().auth_service().credential_changed_at(connection.keys))
        if changed is None or changed <= store.aware(row.created_at):
            return row
    try:
        settled = await store.transition(
            database,
            row.id,
            expected_revision=row.revision,
            from_statuses=("pending",),
            status="approved",
            values={"approved_by": "owner", "decided_at": datetime.now(timezone.utc)},
        )
    except store.ApprovalConflict:
        return await store.get(database, row.id) or row
    logger.info("A connection an employee asked for is there", approval_id=row.id, workflow_id=row.workflow_id, provider_id=connection.provider_id)
    await notify_approval_changed(change_of(settled, "decided"))
    await _tell(database, settled)
    return settled


async def settle_connected(database: Any) -> List[str]:
    """Every waiting card whose app was connected since (the chat watchdog's
    round), for an owner who is not looking at the chat."""
    settled = [await settle_if_connected(database, row) for row in await store.list_pending(database) if row.kind == CONNECTION]
    return [row.id for row in settled if row.status == "approved"]


__all__ = ["Connection", "HINT", "REFUSED", "ask", "ask_for_trigger", "settle_connected", "settle_if_connected"]
