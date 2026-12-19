"""The MCP endpoint (services/mcp_server/app.py), in process, through the
SDK's own client: nothing connects without an access key, a page of another
origin is refused, a key reaches its owner's employees in the newest
revision of the protocol and in the earlier ones, and a message is answered
over the wire."""

from __future__ import annotations

import asyncio
import contextlib
from types import SimpleNamespace

import httpx2
import pytest
from mcp import Client
from mcp.client.streamable_http import streamable_http_client
from mcp.types.version import HANDSHAKE_PROTOCOL_VERSIONS, MODERN_PROTOCOL_VERSIONS

from services.mcp_server import MCP_PATH
from services.mcp_server.keys import AccessKeyStore
from tests.services.mcp_server._helpers import answer, employee, live_run
from tests.services.mcp_server.conftest import FakeAuth

# A reverse proxy may name the server anything.
SERVER = "http://opencompany.example"
URL = f"{SERVER}{MCP_PATH}"
PING = {"jsonrpc": "2.0", "id": 1, "method": "tools/list"}


@pytest.fixture
def served(chat, monkeypatch, tool_settings):
    """The endpoint on the test database. A test opens it with ``up``."""
    import core.container as container_module
    from services.mcp_server import app as app_module

    settings = SimpleNamespace(cors_origins=[], vite_auth_enabled="true")
    accounts = Accounts()
    monkeypatch.setattr(
        container_module,
        "container",
        SimpleNamespace(
            database=lambda: chat.database, auth_service=lambda: FakeAuth(), settings=lambda: settings, user_auth_service=lambda: accounts
        ),
    )
    app_module._reset_for_tests()
    yield SimpleNamespace(app=app_module.get_app(), database=chat.database, settings=settings, accounts=accounts)
    app_module._reset_for_tests()


class Accounts:
    """The accounts that can sign in (``UserAuthService.get_active_user``)."""

    def __init__(self) -> None:
        self.active = {"alice", "bob"}

    async def get_active_user(self, subject):
        return SimpleNamespace(id=subject) if subject in self.active else None


@contextlib.asynccontextmanager
async def up(served):
    """The endpoint serving: its lifespan is entered and left in the test's
    own task, as the SDK's session manager requires."""
    async with served.app.router.lifespan_context(served.app):
        yield


def http(served, key: str | None = None, **headers: str) -> httpx2.AsyncClient:
    auth = {"Authorization": f"Bearer {key}"} if key else {}
    return httpx2.AsyncClient(transport=httpx2.ASGITransport(app=served.app), headers={**auth, **headers})


def connected(client: httpx2.AsyncClient, **options) -> Client:
    return Client(streamable_http_client(URL, http_client=client), validate_tool_results=False, cache=None, **options)


async def key_for(database, owner: str, product: str = "Claude") -> str:
    _, key = await AccessKeyStore(database).create(owner, product)
    return key


async def test_nothing_connects_without_a_key(served):
    async with up(served):
        key = await key_for(served.database, "alice")
        async with http(served) as nobody:
            refused = await nobody.post(URL, json=PING)
            assert refused.status_code == 401
            assert refused.headers["www-authenticate"] == 'Bearer realm="OpenCompany"'
            assert refused.json()["error"] == "invalid_token" and "access key" in refused.json()["error_description"]
            # A key in the URL is never read.
            assert (await nobody.post(URL, params={"access_token": key, "key": key}, json=PING)).status_code == 401
            assert (await nobody.get(URL)).status_code == 401
        async with http(served, key + "x") as wrong:
            refused = await wrong.post(URL, json=PING)
            assert refused.status_code == 401 and 'error="invalid_token"' in refused.headers["www-authenticate"]
        # A removed key is refused from its next request.
        [listed] = await AccessKeyStore(served.database).list("alice")
        await AccessKeyStore(served.database).remove("alice", listed["id"])
        async with http(served, key) as removed:
            assert (await removed.post(URL, json=PING)).status_code == 401


async def test_a_page_of_another_origin_is_refused(served):
    async with up(served):
        key = await key_for(served.database, "alice")
        async with http(served, key, Origin="https://elsewhere.example") as page:
            refused = await page.post(URL, json=PING)
            assert (refused.status_code, refused.json()) == (403, {"error": "origin_not_allowed"})
        # The app's own pages, and origins the operator lists, are let through to the key check.
        served.settings.cors_origins = ["https://elsewhere.example"]
        for origin in ("https://elsewhere.example", SERVER):
            async with http(served, key, Origin=origin) as page:
                assert (await page.post(URL, json=PING)).status_code not in (401, 403)


async def test_a_key_opens_nothing_once_its_owner_could_not_sign_in(served):
    from constants import OWNER_PRINCIPAL_ID

    async with up(served):
        key = await key_for(served.database, "alice")
        async with http(served, key) as client:
            assert (await client.post(URL, json=PING)).status_code != 401
            # The account is switched off: its key goes with it.
            served.accounts.active.discard("alice")
            assert (await client.post(URL, json=PING)).status_code == 401
        # A key made while login was off acts as the one owner there was. With
        # login on, nobody who signs in would see it in Settings to remove it.
        open_key = await key_for(served.database, OWNER_PRINCIPAL_ID, "Cursor")
        async with http(served, open_key) as client:
            assert (await client.post(URL, json=PING)).status_code == 401
            served.settings.vite_auth_enabled = "false"
            assert (await client.post(URL, json=PING)).status_code != 401
        # And with login off, an account's key waits until login is back on.
        served.accounts.active.add("alice")
        async with http(served, key) as client:
            assert (await client.post(URL, json=PING)).status_code == 401


async def test_keys_that_open_nothing_are_logged_once_a_while(served, monkeypatch):
    from unittest.mock import Mock

    from services.mcp_server import app as app_module

    log = Mock()
    monkeypatch.setattr(app_module, "logger", log)
    async with up(served):
        async with http(served, "ock_not-one-of-ours") as stranger:
            for _ in range(5):
                assert (await stranger.post(URL, json=PING)).status_code == 401
    # Anyone can send them: one line per address, not one per request.
    assert log.warning.call_count == 1


async def test_two_keys_at_once_each_reach_their_own_owner(served):
    async with up(served):
        await employee(served.database, "w1", "Maya")
        await employee(served.database, "w4", "Ada", owner="bob")
        alice, bob = await key_for(served.database, "alice"), await key_for(served.database, "bob", "Cursor")

        async def names(key: str):
            async with http(served, key) as client, connected(client) as product:
                seen = []
                for _ in range(5):
                    listed = await product.call_tool("list_employees", {})
                    seen.append([card["name"] for card in listed.structured_content["employees"]])
                return seen

        first, second = await asyncio.gather(names(alice), names(bob))
        assert first == [["Maya"]] * 5 and second == [["Ada"]] * 5


async def test_a_key_reaches_its_owners_employees(served):
    async with up(served):
        await employee(served.database, "w1", "Maya")
        await employee(served.database, "w4", "Ada", owner="bob")
        alice, bob = await key_for(served.database, "alice"), await key_for(served.database, "bob", "Cursor")

        async with http(served, alice) as client, connected(client) as claude:
            # The SDK's client settles on the newest revision, which has no session.
            assert claude.protocol_version in MODERN_PROTOCOL_VERSIONS
            assert claude.instructions.startswith("OpenCompany is where the owner's AI employees work.")
            tools = {tool.name: tool for tool in (await claude.list_tools()).tools}
            assert list(tools) == ["list_employees", "send_message", "get_reply", "get_conversation"]
            assert all(tool.title and tool.description for tool in tools.values())
            # A product treats a tool that does not say it only reads as one that writes.
            assert [name for name, tool in tools.items() if tool.annotations.read_only_hint] == ["list_employees", "get_reply", "get_conversation"]
            assert tools["send_message"].annotations.open_world_hint is True
            assert tools["send_message"].input_schema["required"] == ["employee", "message"]

            listed = await claude.call_tool("list_employees", {})
            assert listed.is_error is False
            assert [(card["id"], card["name"]) for card in listed.structured_content["employees"]] == [("w1", "Maya")]

        async with http(served, bob) as client, connected(client) as cursor:
            listed = await cursor.call_tool("list_employees", {})
            assert [(card["id"], card["name"]) for card in listed.structured_content["employees"]] == [("w4", "Ada")]
            # Another owner's employee is no different from one that does not exist.
            refused = await cursor.call_tool("get_conversation", {"employee": "w1"})
            assert refused.is_error is True and "No employee called w1 can be reached here" in refused.content[0].text


async def test_a_client_of_the_earlier_revisions_connects_too(served):
    async with up(served):
        await employee(served.database, "w1", "Maya")
        key = await key_for(served.database, "alice")
        async with http(served, key) as client, connected(client, mode="legacy") as older:
            assert older.protocol_version in HANDSHAKE_PROTOCOL_VERSIONS
            assert (older.server_info.name, older.server_info.title) == ("opencompany", "OpenCompany")
            assert len((await older.list_tools()).tools) == 4
            listed = await older.call_tool("list_employees", {})
            assert [card["name"] for card in listed.structured_content["employees"]] == ["Maya"]


async def test_a_message_is_answered_over_the_wire(served):
    async with up(served):
        await employee(served.database, "w1", "Maya")
        key = await key_for(served.database, "alice", "Claude Desktop")
        async with http(served, key) as client, connected(client) as claude:
            sending = asyncio.create_task(claude.call_tool("send_message", {"employee": "Maya", "message": "Book Saturday"}))
            run = await live_run(served.database, "w1")
            await answer(served.database, run.run_id)
            result = await sending
            assert result.is_error is False
            assert result.structured_content == {
                "employee": {"id": "w1", "name": "Maya"},
                "run_id": run.run_id,
                "status": "answered",
                "reply": "Booked for Saturday.",
            }
            # The same answer as text, for a product that reads only that.
            assert "Booked for Saturday." in result.content[0].text

            read = await claude.call_tool("get_conversation", {"employee": "w1", "limit": 5})
            assert [(message["from"], message["text"]) for message in read.structured_content["messages"]] == [
                ("owner", "Book Saturday"),
                ("employee", "Booked for Saturday."),
            ]
        # The thread names the product by its key's name.
        owner_row = (await served.database.read_chat_messages("w1"))[0]
        assert owner_row["meta"]["via"] == {"kind": "mcp", "name": "Claude Desktop"}


async def test_a_refusal_reads_as_an_error_that_says_why(served):
    async with up(served):
        await employee(served.database, "w1", "Maya", status=None)
        key = await key_for(served.database, "alice")
        async with http(served, key) as client, connected(client) as claude:
            refused = await claude.call_tool("send_message", {"employee": "w1", "message": "Hello"})
            assert refused.is_error is True
            assert refused.content[0].text == "Error executing tool send_message: Maya isn't running. The owner can start them in OpenCompany."
            # Arguments that do not fit a tool are the model's to correct.
            wrong = await claude.call_tool("send_message", {"employee": "w1"})
            assert wrong.is_error is True and "message" in wrong.content[0].text


async def test_it_is_served_as_one_route_beside_the_apps_own(served):
    # main.py serves it as an exact route of the FastAPI app, past the cookie
    # gate (the path is one that checks each request itself).
    from fastapi import FastAPI
    from starlette.routing import Route

    from middleware.auth import AuthMiddleware
    from services.ws_handler_registry import is_public_ingress_path

    assert is_public_ingress_path(MCP_PATH) and not is_public_ingress_path(f"{MCP_PATH}x")
    assert AuthMiddleware(None)._is_public_path(MCP_PATH)

    whole = FastAPI()
    whole.router.routes.append(Route(MCP_PATH, endpoint=served.app))

    @whole.get("/{full_path:path}")
    async def spa(full_path: str):
        return {"spa": full_path}

    await employee(served.database, "w1", "Maya")
    key = await key_for(served.database, "alice")
    async with up(served):
        async with httpx2.AsyncClient(transport=httpx2.ASGITransport(app=whole)) as nobody:
            refused = await nobody.post(URL, json=PING)
            assert refused.status_code == 401 and refused.headers["www-authenticate"] == 'Bearer realm="OpenCompany"'
            # Only the exact path is the endpoint.
            assert (await nobody.get(f"{SERVER}/elsewhere")).json() == {"spa": "elsewhere"}
        headers = {"Authorization": f"Bearer {key}"}
        async with httpx2.AsyncClient(transport=httpx2.ASGITransport(app=whole), headers=headers) as client, connected(client) as claude:
            listed = await claude.call_tool("list_employees", {})
            assert [card["name"] for card in listed.structured_content["employees"]] == ["Maya"]
