"""The OpenCompany account sign-in (services/account): the PKCE request the
card's Login sends the browser off with, the callback that turns the one-time
code into the install's app token, what status and sign-out do with that
token, and the card listed only while the setting is on.

The accounts service is faked with respx on the contract its CONTRACT.md
gives for ``/auth/app/*`` (the zeenie-services repository).
"""

from __future__ import annotations

import json
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock
from urllib.parse import parse_qs, urlsplit

import httpx
import pytest
import respx

from services.plugin.oauth import OAuthStateStore

pytestmark = pytest.mark.credentials

BASE = "https://accounts.example"
PROVIDER = "opencompany_account"
CALLBACK = "http://127.0.0.1:5678/api/account/callback"
USER = {"name": "Ada", "email": "ada@example.com", "picture": ""}
LINK = {"id": "lnk_1", "device": "OpenCompany desktop (Windows)", "created_at": 1797680000}


class _FakeWebSocket:
    """What the handlers read off a connection: the address the app is open at."""

    def __init__(self, base_url: str = "ws://127.0.0.1:5678/ws/status"):
        self.base_url = base_url
        self.client_state = SimpleNamespace(name="CONNECTED")


@pytest.fixture
def account(monkeypatch, auth_service):
    """The account package on the real auth service, a recording broadcaster,
    a test accounts address and a state store of this test's own."""
    from core.container import container
    from services.account import handlers, link, router

    monkeypatch.setattr(container, "auth_service", lambda: auth_service)
    monkeypatch.setattr(container, "settings", lambda: SimpleNamespace(account_url=BASE, account_enabled=True))
    broadcaster = MagicMock()
    broadcaster.broadcast = AsyncMock()
    broadcaster.broadcast_credential_event = AsyncMock()
    monkeypatch.setattr("services.status_broadcaster.get_status_broadcaster", lambda: broadcaster)
    monkeypatch.setattr(link.AccountLink, "state_store", OAuthStateStore())
    monkeypatch.setattr(link, "device_label", lambda: LINK["device"])
    callback = next(route.endpoint for route in router.router.routes if route.path == link.CALLBACK_PATH)
    return SimpleNamespace(
        auth=auth_service,
        broadcaster=broadcaster,
        link=link,
        login=handlers.WS_HANDLERS[f"{PROVIDER}_oauth_login"],
        status=handlers.WS_HANDLERS[f"{PROVIDER}_oauth_status"],
        logout=handlers.WS_HANDLERS[f"{PROVIDER}_logout"],
        callback=callback,
        ws=_FakeWebSocket(),
    )


async def _start(account) -> SimpleNamespace:
    """Press Login; the request the browser is sent off with."""
    result = await account.login({}, account.ws)
    assert result["success"] is True
    url = urlsplit(result["url"])
    query = {key: values[0] for key, values in parse_qs(url.query).items()}
    record = account.link.AccountLink.state_store.peek(result["state"])
    return SimpleNamespace(result=result, url=url, query=query, verifier=record["code_verifier"])


async def _land(account, **query):
    """The browser arriving at the callback."""
    params = {"code": None, "state": None, "error": None, "error_description": None, **query}
    return await account.callback(MagicMock(), **params)


def _disconnected(account) -> bool:
    return any(
        call.args[:1] == ("credential.oauth.disconnected",) and call.kwargs.get("provider") == PROVIDER
        for call in account.broadcaster.broadcast_credential_event.await_args_list
    )


class TestLogin:
    async def test_login_sends_the_browser_to_the_approval_page_with_a_pkce_challenge(self, account):
        start = await _start(account)

        assert f"{start.url.scheme}://{start.url.netloc}{start.url.path}" == f"{BASE}/auth/app/start"
        assert set(start.query) == {"code_challenge", "code_challenge_method", "state", "redirect_uri", "device"}
        assert start.query["code_challenge_method"] == "S256"
        assert start.query["state"] == start.result["state"]
        assert start.query["device"] == LINK["device"]
        # The verifier stays here; only its S256 hash travels.
        assert start.query["code_challenge"] == account.link.pkce_challenge(start.verifier)
        assert len(start.query["code_challenge"]) == 43
        assert 43 <= len(start.verifier) <= 128
        assert start.verifier not in start.result["url"]

    async def test_the_code_comes_back_to_the_address_the_app_is_open_at(self, account):
        from services.oauth_utils import get_redirect_uri
        from services.ws_handler_registry import get_oauth_callback_path

        assert get_oauth_callback_path(PROVIDER) == "/api/account/callback"
        assert (await _start(account)).query["redirect_uri"] == CALLBACK
        hosted = _FakeWebSocket("wss://vm-1a2b3c4d.opencompany.sh/ws/status")
        assert get_redirect_uri(hosted, PROVIDER) == "https://vm-1a2b3c4d.opencompany.sh/api/account/callback"

    async def test_login_needs_no_stored_client_id(self, account):
        assert await account.auth.get_api_key(f"{PROVIDER}_client_id") is None
        assert (await account.login({}, account.ws))["success"] is True

    async def test_two_logins_never_share_a_state_or_a_verifier(self, account):
        first, second = await _start(account), await _start(account)
        assert first.query["state"] != second.query["state"]
        assert first.verifier != second.verifier


class TestCallback:
    @respx.mock
    async def test_the_code_becomes_the_stored_app_token(self, account):
        from services.credential_registry import provider_connection_state

        start = await _start(account)
        token_route = respx.post(f"{BASE}/auth/app/token").mock(
            return_value=httpx.Response(200, json={"token": "oca_test", "link": LINK, "user": USER})
        )
        me_route = respx.get(f"{BASE}/auth/app/me").mock(return_value=httpx.Response(200, json={"user": USER, "link": LINK}))

        response = await _land(account, code="one-time", state=start.query["state"])

        assert response.status_code == 200
        page = response.body.decode()
        assert "OpenCompany Connected" in page and "ada@example.com" in page
        assert json.loads(token_route.calls.last.request.content) == {"code": "one-time", "code_verifier": start.verifier}
        assert me_route.calls.last.request.headers["authorization"] == "Bearer oca_test"

        tokens = await account.auth.get_oauth_tokens(PROVIDER)
        assert tokens["access_token"] == "oca_test"
        assert (tokens["email"], tokens["name"]) == ("ada@example.com", "Ada")
        account.broadcaster.broadcast_credential_event.assert_any_await(
            "credential.oauth.connected", provider=PROVIDER, customer_id="owner"
        )
        state = await provider_connection_state({"id": PROVIDER, "kind": "oauth"}, account.auth)
        assert (state["stored"], state["connected"], state["account_label"]) == (True, True, "ada@example.com")

    @respx.mock
    async def test_a_state_is_spent_by_its_first_use(self, account):
        start = await _start(account)
        token_route = respx.post(f"{BASE}/auth/app/token").mock(
            return_value=httpx.Response(200, json={"token": "oca_test", "link": LINK, "user": USER})
        )
        respx.get(f"{BASE}/auth/app/me").mock(return_value=httpx.Response(200, json={"user": USER, "link": LINK}))

        assert (await _land(account, code="one-time", state=start.query["state"])).status_code == 200
        again = await _land(account, code="one-time", state=start.query["state"])

        assert again.status_code == 400
        assert "expired" in again.body.decode()
        assert token_route.call_count == 1

    @respx.mock
    async def test_a_code_the_service_refuses_stores_nothing(self, account):
        start = await _start(account)
        respx.post(f"{BASE}/auth/app/token").mock(return_value=httpx.Response(400, json={"detail": "invalid_grant"}))

        response = await _land(account, code="wrong", state=start.query["state"])

        assert response.status_code == 400
        assert "not accepted" in response.body.decode()
        assert await account.auth.get_oauth_tokens(PROVIDER) is None
        assert start.query["state"] not in account.link.AccountLink.state_store

    @respx.mock
    async def test_a_state_this_install_did_not_issue_never_reaches_the_service(self, account):
        token_route = respx.post(f"{BASE}/auth/app/token").mock(return_value=httpx.Response(200, json={"token": "oca_other"}))

        response = await _land(account, code="someone-elses", state="not-ours")

        assert response.status_code == 400
        assert account.link.SIGN_IN_EXPIRED in response.body.decode()
        assert token_route.call_count == 0
        assert await account.auth.get_oauth_tokens(PROVIDER) is None

    @respx.mock
    async def test_an_unreachable_service_says_so_and_stores_nothing(self, account):
        start = await _start(account)
        respx.post(f"{BASE}/auth/app/token").mock(side_effect=httpx.ConnectError("down"))

        response = await _land(account, code="one-time", state=start.query["state"])

        assert response.status_code == 400
        assert "reach accounts.example" in response.body.decode()
        assert await account.auth.get_oauth_tokens(PROVIDER) is None

    async def test_cancel_on_the_site_stores_nothing(self, account):
        start = await _start(account)

        response = await _land(account, error="access_denied", state=start.query["state"])

        assert "Connection Failed" in response.body.decode()
        assert await account.auth.get_oauth_tokens(PROVIDER) is None


class TestStoredToken:
    @respx.mock
    async def test_status_reads_the_account_with_the_stored_token(self, account):
        await account.auth.store_oauth_tokens(PROVIDER, "oca_test", "", email="ada@example.com", name="Ada")
        me_route = respx.get(f"{BASE}/auth/app/me").mock(return_value=httpx.Response(200, json={"user": USER, "link": LINK}))

        result = await account.status({}, account.ws)

        assert (result["connected"], result["email"], result["name"]) == (True, "ada@example.com", "Ada")
        assert me_route.calls.last.request.headers["authorization"] == "Bearer oca_test"

    async def test_status_without_a_token_asks_nobody(self, account):
        assert (await account.status({}, account.ws))["connected"] is False

    @respx.mock
    async def test_a_token_the_service_no_longer_knows_is_dropped(self, account):
        """Removed on the dashboard, unused too long, or the account deleted."""
        await account.auth.store_oauth_tokens(PROVIDER, "oca_gone", "", email="ada@example.com", name="Ada")
        respx.get(f"{BASE}/auth/app/me").mock(return_value=httpx.Response(401, json={"detail": "invalid_token"}))

        result = await account.status({}, account.ws)

        assert result["connected"] is False
        assert result["error"] == account.link.LINK_GONE
        assert await account.auth.get_oauth_tokens(PROVIDER) is None
        assert _disconnected(account)

    @respx.mock
    async def test_an_unreachable_service_keeps_the_token(self, account):
        await account.auth.store_oauth_tokens(PROVIDER, "oca_test", "", email="ada@example.com", name="Ada")
        respx.get(f"{BASE}/auth/app/me").mock(side_effect=httpx.ConnectError("down"))

        result = await account.status({}, account.ws)

        assert result["connected"] is False
        assert "reach accounts.example" in result["error"]
        assert (await account.auth.get_oauth_tokens(PROVIDER))["access_token"] == "oca_test"
        assert not _disconnected(account)

    @respx.mock
    async def test_sign_out_revokes_the_link_and_forgets_the_token(self, account):
        await account.auth.store_oauth_tokens(PROVIDER, "oca_test", "", email="ada@example.com", name="Ada")
        link_route = respx.delete(f"{BASE}/auth/app/link").mock(return_value=httpx.Response(204))

        result = await account.logout({}, account.ws)

        assert result == {"success": True, "message": "OpenCompany disconnected"}
        assert link_route.calls.last.request.headers["authorization"] == "Bearer oca_test"
        assert await account.auth.get_oauth_tokens(PROVIDER) is None
        assert _disconnected(account)

    @respx.mock
    async def test_sign_out_forgets_the_token_even_when_the_service_is_unreachable(self, account):
        await account.auth.store_oauth_tokens(PROVIDER, "oca_test", "", email="ada@example.com", name="Ada")
        respx.delete(f"{BASE}/auth/app/link").mock(side_effect=httpx.ConnectError("down"))

        assert (await account.logout({}, account.ws))["success"] is True
        assert await account.auth.get_oauth_tokens(PROVIDER) is None


class TestCard:
    def test_the_card_is_listed_only_while_the_setting_is_on(self, monkeypatch):
        from core.container import container
        from services.credential_registry import CredentialRegistry
        from services.ws_handler_registry import get_ws_handlers

        monkeypatch.setattr(container, "settings", MagicMock(return_value=SimpleNamespace(account_enabled=True)))
        listed = {provider["id"]: provider for provider in CredentialRegistry().get_all_providers()}
        card = listed[PROVIDER]
        assert card["kind"] == "oauth"
        assert "fields" not in card
        # Each command the card sends is one this install answers.
        assert set(card["ws"].values()) <= set(get_ws_handlers())
        # A connected card in the AI category counts as a connected AI model.
        assert card["consumer_category"] != "ai"

        monkeypatch.setattr(container, "settings", MagicMock(return_value=SimpleNamespace(account_enabled=False)))
        assert PROVIDER not in {provider["id"] for provider in CredentialRegistry().get_all_providers()}

    def test_the_card_is_off_until_the_accounts_service_serves_the_sign_in(self):
        from core.config import Settings

        assert Settings.model_fields["account_enabled"].default is False

    def test_the_credential_is_registered(self):
        from services.account.credential import OpenCompanyAccountCredential
        from services.plugin.credential import CREDENTIAL_REGISTRY

        assert CREDENTIAL_REGISTRY[PROVIDER] is OpenCompanyAccountCredential


class TestDeviceLabel:
    def test_it_names_the_kind_of_install_and_the_system(self, monkeypatch):
        from services.account import link

        monkeypatch.setattr(link.platform, "system", lambda: "Darwin")
        monkeypatch.delenv("OPENCOMPANY_DESKTOP", raising=False)
        assert link.device_label() == "OpenCompany (macOS)"
        monkeypatch.setenv("OPENCOMPANY_DESKTOP", "1")
        assert link.device_label() == "OpenCompany desktop (macOS)"

    def test_it_carries_no_host_or_user_name(self, monkeypatch):
        from services.account import link

        monkeypatch.setattr(link.platform, "system", lambda: "Linux")
        monkeypatch.setattr(link.platform, "node", lambda: "ada-laptop")
        monkeypatch.setenv("USERNAME", "ada")
        monkeypatch.setenv("USER", "ada")
        monkeypatch.delenv("OPENCOMPANY_DESKTOP", raising=False)
        assert link.device_label() == "OpenCompany (Linux)"
