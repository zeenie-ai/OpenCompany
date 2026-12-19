"""The Settings panel's commands for access keys
(services/mcp_server/handlers.py): each acts for the socket's principal, a
key is readable only in the answer that made it, and the endpoint's path is
public to the cookie gate because it checks each request itself."""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from services.mcp_server import MCP_PATH, handlers
from services.mcp_server.keys import KEY_PREFIX
from tests.services.chat._helpers import FakeSocket


@pytest.fixture(autouse=True)
def on_the_test_database(monkeypatch, database):
    import core.container as container_module

    monkeypatch.setattr(container_module, "container", SimpleNamespace(database=lambda: database))


async def test_the_owner_makes_lists_and_removes_their_keys():
    alice, bob = FakeSocket(user_id="alice"), FakeSocket(user_id="bob")
    made = await handlers.handle_create_mcp_access_key({"name": "Claude"}, alice)
    assert made["success"] is True and made["key"].startswith(KEY_PREFIX)
    entry = made["entry"]
    assert entry["name"] == "Claude" and made["key"] not in str(entry)

    listed = await handlers.handle_list_mcp_access_keys({}, alice)
    assert listed == {"success": True, "keys": [entry], "path": MCP_PATH}
    # Another person sees and removes only their own.
    assert (await handlers.handle_list_mcp_access_keys({}, bob))["keys"] == []
    assert await handlers.handle_delete_mcp_access_key({"id": entry["id"]}, bob) == {"success": False, "error": "not_found"}

    assert await handlers.handle_delete_mcp_access_key({"id": entry["id"]}, alice) == {"success": True}
    assert (await handlers.handle_list_mcp_access_keys({}, alice))["keys"] == []
    assert await handlers.handle_delete_mcp_access_key({"id": entry["id"]}, alice) == {"success": False, "error": "not_found"}
    assert await handlers.handle_delete_mcp_access_key({}, alice) == {"success": False, "error": "not_found"}


async def test_a_key_that_cannot_be_made_says_why():
    socket = FakeSocket(user_id="alice")
    refused = await handlers.handle_create_mcp_access_key({"name": "  "}, socket)
    assert refused["success"] is False and refused["error"] == "refused"
    assert refused["detail"].startswith("Give the key a name")
    assert "key" not in refused


def test_the_commands_and_the_endpoint_are_registered():
    from services.ws_handler_registry import get_ws_handlers, is_public_ingress_path

    registered = get_ws_handlers()
    for name, handler in handlers.WS_HANDLERS.items():
        assert registered[name] is handler
    assert is_public_ingress_path(MCP_PATH)
    # The internal worker socket reaches none of them.
    from services.authz.ws_surface import INTERNAL_SOCKET_HANDLERS

    assert not INTERNAL_SOCKET_HANDLERS & set(handlers.WS_HANDLERS)
