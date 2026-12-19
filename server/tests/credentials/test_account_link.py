"""The desktop app's sign-in to its owner's opencompany.sh account
(services/account): the PKCE request Sign in with Google sends the browser off
with, the callback that turns the one-time code into the install's app token,
what the sign-in gate is told (the ``account`` block of ``/api/auth/status``),
the check at launch, sign-out, and that only the desktop app asks.

The accounts service is faked with respx on the contract its CONTRACT.md
gives for ``/auth/app/*`` (the zeenie-services repository).
"""

from __future__ import annotations

import json
from types import SimpleNamespace
from urllib.parse import parse_qs, urlsplit

import httpx
import pytest
import respx
from fastapi import FastAPI

from services.plugin.oauth import OAuthStateStore

pytestmark = pytest.mark.credentials

BASE = "https://accounts.example"
PROVIDER = "opencompany_account"
APP = "http://127.0.0.1:5678"
CALLBACK = f"{APP}/api/account/callback"
USER = {"name": "Ada Lovelace", "email": "ada@example.com", "picture": "https://pictures.example/ada.png"}
LINK = {"id": "lnk_1", "device": "OpenCompany desktop (Windows)", "created_at": 1797680000}
SIGNED_OUT = {"required": True, "signed_in": False, "user": None, "notice": None, "attempt": None, "message": None}


@pytest.fixture
def account(monkeypatch, auth_service):
    """The account package in a desktop app: the real auth service, a test
    accounts address, and a session and state store of this test's own."""
    from core.container import container
    from routers import auth as auth_router
    from services.account import link, router, session

    monkeypatch.setenv("OPENCOMPANY_DESKTOP", "1")
    settings = SimpleNamespace(
        account_url=BASE,
        account_required=True,
        cors_origins=[],
        vite_auth_enabled="false",
        jwt_cookie_name="opencompany_token",
    )
    monkeypatch.setattr(container, "auth_service", lambda: auth_service)
    monkeypatch.setattr(container, "settings", lambda: settings)
    monkeypatch.setattr(link.AccountLink, "state_store", OAuthStateStore())
    monkeypatch.setattr(link, "device_label", lambda: LINK["device"])
    fresh = session.AccountSession()
    monkeypatch.setattr(session, "session", fresh)
    monkeypatch.setattr(router, "session", fresh)

    app = FastAPI()
    app.include_router(router.router)
    app.include_router(auth_router.router)
    user_auth = SimpleNamespace(get_auth_status=lambda: {"auth_mode": "single"}, can_register=_no)
    app.dependency_overrides[auth_router.get_user_auth_service] = lambda: user_auth
    app.dependency_overrides[auth_router.get_settings] = lambda: settings
    http = httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url=APP)
    return SimpleNamespace(auth=auth_service, settings=settings, link=link, session=fresh, module=session, http=http)


async def _no() -> bool:
    return False


async def _status(account) -> dict:
    """What the sign-in gate reads."""
    return (await account.http.get("/api/auth/status")).json()["account"]


async def _start(account) -> SimpleNamespace:
    """Press Sign in with Google; the request the browser is sent off with."""
    response = await account.http.post("/api/account/sign-in")
    assert response.status_code == 200
    url = urlsplit(response.json()["url"])
    query = {key: values[0] for key, values in parse_qs(url.query).items()}
    record = account.link.AccountLink.state_store.peek(query["state"])
    return SimpleNamespace(body=response.json(), url=url, query=query, verifier=record["code_verifier"])


async def _land(account, **query) -> httpx.Response:
    """The browser arriving at the callback."""
    return await account.http.get("/api/account/callback", params=query)


def _accounts_service(*, token: str = "oca_test") -> SimpleNamespace:
    return SimpleNamespace(
        token=respx.post(f"{BASE}/auth/app/token").mock(
            return_value=httpx.Response(200, json={"token": token, "link": LINK, "user": USER})
        ),
        me=respx.get(f"{BASE}/auth/app/me").mock(return_value=httpx.Response(200, json={"user": USER, "link": LINK})),
    )


async def _signed_in(account, token: str = "oca_test") -> None:
    await account.auth.store_oauth_tokens(PROVIDER, token, "", email=USER["email"], name=USER["name"])


class TestStart:
    async def test_the_browser_is_sent_to_the_site_with_a_pkce_challenge(self, account):
        start = await _start(account)

        assert f"{start.url.scheme}://{start.url.netloc}{start.url.path}" == f"{BASE}/auth/app/start"
        assert set(start.query) == {"code_challenge", "code_challenge_method", "state", "redirect_uri", "device"}
        assert start.query["code_challenge_method"] == "S256"
        assert start.query["device"] == LINK["device"]
        # The verifier stays here; only its S256 hash travels.
        assert start.query["code_challenge"] == account.link.pkce_challenge(start.verifier)
        assert len(start.query["code_challenge"]) == 43
        assert 43 <= len(start.verifier) <= 128
        # The client is handed the address to open and nothing else.
        assert set(start.body) == {"url"}
        assert start.verifier not in json.dumps(start.body)

    async def test_the_code_comes_back_to_the_address_the_app_is_open_at(self, account):
        assert (await _start(account)).query["redirect_uri"] == CALLBACK

    async def test_the_gate_is_told_a_sign_in_is_waiting(self, account):
        assert await _status(account) == SIGNED_OUT
        await _start(account)
        assert await _status(account) == {**SIGNED_OUT, "attempt": "waiting"}

    async def test_starting_again_makes_the_earlier_page_useless(self, account):
        first, second = await _start(account), await _start(account)

        assert first.query["state"] != second.query["state"]
        assert first.verifier != second.verifier
        assert first.query["state"] not in account.link.AccountLink.state_store
        assert second.query["state"] in account.link.AccountLink.state_store

    async def test_a_sign_in_given_up_refuses_an_answer_that_still_arrives(self, account):
        start = await _start(account)

        assert (await account.http.delete("/api/account/sign-in")).json() == {"success": True}

        assert await _status(account) == SIGNED_OUT
        response = await _land(account, code="one-time", state=start.query["state"])
        assert response.status_code == 400
        assert await account.auth.get_oauth_tokens(PROVIDER) is None

    async def test_a_sign_in_nobody_finished_runs_out(self, account, monkeypatch):
        start = await _start(account)
        monkeypatch.setattr(account.link.AccountLink.state_store, "ttl_seconds", -1)

        assert await _status(account) == {**SIGNED_OUT, "attempt": "expired"}
        assert start.query["state"] not in account.link.AccountLink.state_store

    async def test_another_sites_page_cannot_start_cancel_or_sign_out(self, account):
        await _signed_in(account)
        foreign = {"origin": "https://evil.example"}

        assert (await account.http.post("/api/account/sign-in", headers=foreign)).status_code == 403
        assert (await account.http.delete("/api/account/sign-in", headers=foreign)).status_code == 403
        assert (await account.http.post("/api/account/sign-out", headers=foreign)).status_code == 403
        assert (await account.auth.get_oauth_tokens(PROVIDER))["access_token"] == "oca_test"
        # The app's own page is let through.
        assert (await account.http.delete("/api/account/sign-in", headers={"origin": APP})).status_code == 200


class TestCallback:
    @respx.mock
    async def test_the_code_becomes_the_stored_app_token(self, account):
        start = await _start(account)
        service = _accounts_service()

        response = await _land(account, code="one-time", state=start.query["state"])

        assert response.status_code == 200
        assert "Signed in" in response.text and "ada@example.com" in response.text
        assert response.headers["cache-control"] == "no-store"
        assert json.loads(service.token.calls.last.request.content) == {"code": "one-time", "code_verifier": start.verifier}
        assert service.me.calls.last.request.headers["authorization"] == "Bearer oca_test"
        tokens = await account.auth.get_oauth_tokens(PROVIDER)
        assert tokens["access_token"] == "oca_test"
        assert (tokens["email"], tokens["name"]) == (USER["email"], USER["name"])

    @respx.mock
    async def test_the_gate_then_reads_signed_in_with_the_account_and_never_the_token(self, account):
        start = await _start(account)
        service = _accounts_service()
        await _land(account, code="one-time", state=start.query["state"])

        answer = (await account.http.get("/api/auth/status")).json()

        assert answer["account"] == {**SIGNED_OUT, "signed_in": True, "user": USER}
        assert "oca_test" not in json.dumps(answer)
        assert start.verifier not in json.dumps(answer)
        # The callback had just asked the service; the gate does not ask again.
        assert service.me.call_count == 1

    @respx.mock
    async def test_a_state_is_spent_by_its_first_use(self, account):
        start = await _start(account)
        service = _accounts_service()

        assert (await _land(account, code="one-time", state=start.query["state"])).status_code == 200
        again = await _land(account, code="one-time", state=start.query["state"])

        assert again.status_code == 400
        assert "expired" in again.text
        assert service.token.call_count == 1
        assert (await _status(account))["signed_in"] is True

    @respx.mock
    async def test_a_code_the_service_refuses_stores_nothing_and_the_screen_says_so(self, account):
        start = await _start(account)
        respx.post(f"{BASE}/auth/app/token").mock(return_value=httpx.Response(400, json={"detail": "invalid_grant"}))

        response = await _land(account, code="wrong", state=start.query["state"])

        assert response.status_code == 400
        assert "not accepted" in response.text
        assert await account.auth.get_oauth_tokens(PROVIDER) is None
        assert start.query["state"] not in account.link.AccountLink.state_store
        assert await _status(account) == {**SIGNED_OUT, "attempt": "failed", "message": account.link.SIGN_IN_REFUSED}

    @respx.mock
    async def test_a_state_this_install_did_not_issue_never_reaches_the_service(self, account):
        start = await _start(account)
        token_route = respx.post(f"{BASE}/auth/app/token").mock(return_value=httpx.Response(200, json={"token": "oca_other"}))

        response = await _land(account, code="someone-elses", state="not-ours")

        assert response.status_code == 400
        assert "expired" in response.text
        assert token_route.call_count == 0
        assert await account.auth.get_oauth_tokens(PROVIDER) is None
        # The person's own sign-in is still waiting.
        assert await _status(account) == {**SIGNED_OUT, "attempt": "waiting"}
        assert start.query["state"] in account.link.AccountLink.state_store

    @respx.mock
    async def test_a_code_for_someone_else_leaves_the_signed_in_account_alone(self, account):
        await _signed_in(account)
        respx.get(f"{BASE}/auth/app/me").mock(return_value=httpx.Response(200, json={"user": USER, "link": LINK}))
        token_route = respx.post(f"{BASE}/auth/app/token").mock(return_value=httpx.Response(200, json={"token": "oca_other"}))

        assert (await _land(account, code="someone-elses", state="not-ours")).status_code == 400

        assert token_route.call_count == 0
        assert (await account.auth.get_oauth_tokens(PROVIDER))["access_token"] == "oca_test"
        assert (await _status(account))["signed_in"] is True

    @respx.mock
    async def test_an_unreachable_service_says_so_and_stores_nothing(self, account):
        start = await _start(account)
        respx.post(f"{BASE}/auth/app/token").mock(side_effect=httpx.ConnectError("down"))

        response = await _land(account, code="one-time", state=start.query["state"])

        assert response.status_code == 400
        assert "reach accounts.example" in response.text
        assert await account.auth.get_oauth_tokens(PROVIDER) is None
        status = await _status(account)
        assert status["attempt"] == "failed" and "reach accounts.example" in status["message"]

    async def test_cancel_on_the_site_stores_nothing_and_the_screen_says_so(self, account):
        start = await _start(account)

        response = await _land(account, error="access_denied", state=start.query["state"])

        assert response.status_code == 400
        assert "Sign-in was cancelled." in response.text
        assert await account.auth.get_oauth_tokens(PROVIDER) is None
        assert start.query["state"] not in account.link.AccountLink.state_store
        assert await _status(account) == {**SIGNED_OUT, "attempt": "cancelled"}

    async def test_a_refusal_for_another_sign_in_changes_nothing(self, account):
        await _start(account)

        await _land(account, error="access_denied", state="not-ours")

        assert await _status(account) == {**SIGNED_OUT, "attempt": "waiting"}

    async def test_the_page_shows_none_of_what_the_address_carried(self, account):
        """Only the app's own words reach the page, whatever the query says."""
        marker = "<script>alert(1)</script>"

        response = await _land(account, error=marker, state=marker, code=marker)

        assert marker not in response.text
        assert "alert(1)" not in response.text

    async def test_an_address_with_no_answer_in_it(self, account):
        response = await _land(account)

        assert response.status_code == 400
        assert "Start one from the app" in response.text


class TestAtLaunch:
    @respx.mock
    async def test_a_stored_token_is_checked_with_the_service_and_the_account_shown(self, account):
        await _signed_in(account)
        me_route = respx.get(f"{BASE}/auth/app/me").mock(return_value=httpx.Response(200, json={"user": USER, "link": LINK}))

        assert await _status(account) == {**SIGNED_OUT, "signed_in": True, "user": USER}
        assert me_route.calls.last.request.headers["authorization"] == "Bearer oca_test"
        # Not asked again while the answer is fresh.
        await _status(account)
        assert me_route.call_count == 1

    @respx.mock
    async def test_the_service_is_asked_again_once_the_answer_is_old(self, account, monkeypatch):
        await _signed_in(account)
        me_route = respx.get(f"{BASE}/auth/app/me").mock(return_value=httpx.Response(200, json={"user": USER, "link": LINK}))
        monkeypatch.setattr(account.module, "CHECK_SECONDS", -1.0)

        await _status(account)
        await _status(account)

        assert me_route.call_count == 2

    async def test_no_token_asks_nobody(self, account):
        assert await _status(account) == SIGNED_OUT

    @respx.mock
    async def test_a_token_the_service_no_longer_knows_returns_to_the_screen_and_says_why(self, account):
        """Signed out on the site's dashboard, unused too long, or the account deleted."""
        await _signed_in(account, "oca_gone")
        respx.get(f"{BASE}/auth/app/me").mock(return_value=httpx.Response(401, json={"detail": "invalid_token"}))

        assert await _status(account) == {**SIGNED_OUT, "notice": "signed_out_elsewhere"}
        assert await account.auth.get_oauth_tokens(PROVIDER) is None
        # Starting a sign-in takes the notice away.
        await _start(account)
        assert await _status(account) == {**SIGNED_OUT, "attempt": "waiting"}

    @respx.mock
    async def test_offline_a_signed_in_install_opens_as_normal(self, account):
        await _signed_in(account)
        me_route = respx.get(f"{BASE}/auth/app/me").mock(side_effect=httpx.ConnectError("down"))

        status = await _status(account)

        assert status["signed_in"] is True
        # What was kept at sign-in; the picture is not kept.
        assert status["user"] == {"name": USER["name"], "email": USER["email"], "picture": ""}
        assert (await account.auth.get_oauth_tokens(PROVIDER))["access_token"] == "oca_test"
        # Not asked again at once.
        await _status(account)
        assert me_route.call_count == 1

    @respx.mock
    async def test_a_service_error_is_not_a_sign_out(self, account):
        await _signed_in(account)
        respx.get(f"{BASE}/auth/app/me").mock(return_value=httpx.Response(503))

        assert (await _status(account))["signed_in"] is True
        assert (await account.auth.get_oauth_tokens(PROVIDER))["access_token"] == "oca_test"

    async def test_a_store_that_cannot_be_read_still_answers_the_gate(self, account, monkeypatch):
        async def broken(*_args, **_kwargs):
            raise RuntimeError("store is locked")

        monkeypatch.setattr(account.auth, "get_oauth_tokens", broken)

        status = await _status(account)

        assert (status["required"], status["signed_in"], status["attempt"]) == (True, False, "failed")
        assert "store is locked" not in json.dumps(status)


class TestSignOut:
    @respx.mock
    async def test_sign_out_revokes_the_token_and_returns_to_the_screen(self, account):
        await _signed_in(account)
        respx.get(f"{BASE}/auth/app/me").mock(return_value=httpx.Response(200, json={"user": USER, "link": LINK}))
        link_route = respx.delete(f"{BASE}/auth/app/link").mock(return_value=httpx.Response(204))
        assert (await _status(account))["signed_in"] is True

        assert (await account.http.post("/api/account/sign-out")).json() == {"success": True}

        assert link_route.calls.last.request.headers["authorization"] == "Bearer oca_test"
        assert await account.auth.get_oauth_tokens(PROVIDER) is None
        assert await _status(account) == SIGNED_OUT

    @respx.mock
    async def test_sign_out_forgets_the_token_even_when_the_service_is_unreachable(self, account):
        await _signed_in(account)
        respx.delete(f"{BASE}/auth/app/link").mock(side_effect=httpx.ConnectError("down"))

        assert (await account.http.post("/api/account/sign-out")).status_code == 200
        assert await account.auth.get_oauth_tokens(PROVIDER) is None


class TestWhoIsAsked:
    async def test_only_the_desktop_app_asks(self, account, monkeypatch):
        monkeypatch.delenv("OPENCOMPANY_DESKTOP")

        assert await _status(account) == {**SIGNED_OUT, "required": False}
        assert (await account.http.post("/api/account/sign-in")).status_code == 404

    async def test_the_setting_turns_it_off_in_the_desktop_app(self, account):
        account.settings.account_required = False

        assert (await _status(account))["required"] is False
        assert (await account.http.post("/api/account/sign-in")).status_code == 404

    def test_the_desktop_app_asks_unless_told_otherwise(self):
        from core.config import Settings

        assert Settings.model_fields["account_required"].default is True
        assert Settings.model_fields["account_required"].validation_alias == "OPENCOMPANY_ACCOUNT_REQUIRED"

    def test_it_is_not_a_connector(self):
        from services.credential_registry import CredentialRegistry
        from services.plugin.credential import CREDENTIAL_REGISTRY
        from services.ws_handler_registry import get_ws_handlers

        assert PROVIDER not in {provider["id"] for provider in CredentialRegistry().get_all_providers()}
        assert PROVIDER not in CREDENTIAL_REGISTRY
        assert not [name for name in get_ws_handlers() if name.startswith(PROVIDER)]

    def test_the_routes_are_mounted_with_the_app(self):
        """main.py imports the package at module level: the lifespan, where
        the other service packages are imported, runs after the routers are
        mounted."""
        import services.account  # noqa: F401
        from services.ws_handler_registry import get_routers

        paths = {route.path for router in get_routers() for route in router.routes}
        assert {"/api/account/sign-in", "/api/account/sign-out", "/api/account/callback"} <= paths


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
