"""A failed call says which connection it needs (its ``credential`` block).

An employee runs with some of its apps unconnected, and a connected app can
stop taking its sign-in. The agent, and the card the owner gets, need to know
that this is what happened: ``BaseNode._execute_body`` reads it off the
exception (``connection_error``'s annotations, or an HTTP 401 for a node with
one declared credential), and each plugin whose refusal carried neither now
says so itself.
"""

from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import httpx
import pytest
import respx
from pydantic import BaseModel

import nodes  # noqa: F401 -- populate plugin registry
from services.plugin import NodeContext, NodeUserError, Operation, ToolNode
from services.plugin.base import _refused_connection
from services.plugin.credential import CREDENTIAL_REGISTRY, ApiKeyCredential, connection_error
from tests.nodes._mocks import patched_container, patched_pricing

pytestmark = pytest.mark.node_contract


def _block(provider: str, reason: str) -> dict:
    return {"provider": provider, "reason": reason, "remediation": "add_key" if reason == "missing" else "reconnect"}


def _http_error(status: int, text: str = "") -> httpx.HTTPStatusError:
    request = httpx.Request("GET", "https://api.example.com")
    response = httpx.Response(status, request=request, text=text)
    return httpx.HTTPStatusError(f"HTTP {status} {text}", request=request, response=response)


# ----- the rule -----

ONE = SimpleNamespace(type="search", credentials=(SimpleNamespace(id="perplexity"),))
SEVERAL = SimpleNamespace(type="vision", credentials=(SimpleNamespace(id="openai"), SimpleNamespace(id="gemini")))
NONE = SimpleNamespace(type="httpRequest", credentials=())


def _raised_from(cause: Exception) -> NodeUserError:
    failure = NodeUserError("The key was rejected.")
    failure.__cause__ = cause
    return failure


@pytest.mark.parametrize(
    ("node", "failure", "expected"),
    [
        (ONE, _http_error(401), _block("perplexity", "invalid")),
        # A plugin that put the refusal in its own words, from the SDK's error.
        (ONE, _raised_from(_http_error(401)), _block("perplexity", "invalid")),
        # A permission, a spent balance and an outage are not the sign-in.
        (ONE, _http_error(403), None),
        (ONE, _http_error(402), None),
        (ONE, _http_error(503), None),
        # Words alone do not tell a refused key from a bad argument.
        (ONE, ValueError("api key is not a valid argument here"), None),
        # Which of several vendors refused is not known, and no app is at fault
        # when a node declares none.
        (SEVERAL, _http_error(401), None),
        (NONE, _http_error(401), None),
        # The plugin's own word wins, whatever the node declares.
        (SEVERAL, connection_error("gemini", "no key"), _block("gemini", "missing")),
        (NONE, connection_error("mcp:orders", "sign in again", reason="invalid"), _block("mcp:orders", "invalid")),
        # A provider with no reason (an SDK error naming its vendor) says nothing.
        (NONE, type("SdkError", (Exception,), {"provider": "openai"})("boom"), None),
    ],
)
def test_which_failures_name_a_connection(node, failure, expected):
    found = _refused_connection(node, failure)
    assert (found or {}).get("credential") == expected


async def test_a_refused_key_is_no_bug_and_keeps_its_error_type(harness, monkeypatch):
    logger = MagicMock()
    monkeypatch.setattr("services.plugin.base.logger", logger)
    with respx.mock, patched_container(auth_api_keys={"perplexity": "tk"}), patched_pricing():
        respx.post("https://api.perplexity.ai/chat/completions").mock(return_value=httpx.Response(401, text="bad key"))
        result = await harness.execute("perplexitySearch", {"query": "x"})
    harness.assert_envelope(result, success=False)
    assert result["credential"] == _block("perplexity", "invalid")
    assert result["error_type"] == "HTTPStatusError"
    logger.exception.assert_not_called()


async def test_a_tool_tells_the_agent_which_connection_it_needs(request):
    class _Params(BaseModel):
        query: str = ""

    class _Vault(ApiKeyCredential):
        id = "refused_connections_test"
        display_name = "Vault"

    # A credential registers itself by id; the tool is abstract, so it never
    # registers. Neither is left for the tests that read the whole registry.
    request.addfinalizer(lambda: CREDENTIAL_REGISTRY.pop(_Vault.id, None))

    class _VaultTool(ToolNode, abstract=True):
        type = "refusedConnectionsTestTool"
        display_name = "Vault"
        group = ("tool",)
        credentials = (_Vault,)
        Params = _Params
        Output = _Params

        @Operation("run")
        async def run(self, ctx, params):
            raise _http_error(401)

    answer = await _VaultTool().execute_as_tool({"query": "x"}, {}, NodeContext(node_id="n1", node_type=_VaultTool.type, raw={}))
    assert answer["success"] is False
    assert answer["credential"] == _block("refused_connections_test", "invalid")


# ----- the plugins that had to say it themselves -----


async def _google(harness, failure: Exception):
    service = MagicMock()
    service.users().messages().list().execute.side_effect = failure
    with (
        patch("nodes.google._auth_helper.get_google_credentials", new=AsyncMock(return_value=MagicMock())),
        patch("nodes.google._base.build", return_value=service),
        patched_container(),
        patched_pricing(),
    ):
        return await harness.execute("googleGmail", {"operation": "search", "query": "is:unread"})


async def test_google_refusing_to_renew_the_sign_in(harness):
    from google.auth.exceptions import RefreshError

    refused = await _google(harness, RefreshError("invalid_grant: Token has been expired or revoked."))
    assert refused["credential"] == _block("google", "invalid")
    # Google not answering is not a refusal.
    unavailable = await _google(harness, RefreshError("internal_failure", retryable=True))
    assert unavailable["success"] is False and "credential" not in unavailable


async def test_google_with_nothing_connected(harness):
    with patched_container(auth_oauth_tokens={}), patched_pricing():
        result = await harness.execute("googleGmail", {"operation": "search", "query": "x"})
    assert result["credential"] == _block("google", "missing")


async def test_a_link_that_refuses_is_not_google(harness):
    with (
        respx.mock,
        patch("nodes.google._auth_helper.get_google_credentials", new=AsyncMock(return_value=MagicMock())),
        patch("nodes.google._base.build", return_value=MagicMock()),
        patch("services.netpolicy.resolved_url_block_reason", new=AsyncMock(return_value=None)),
        patched_container(),
        patched_pricing(),
    ):
        respx.get("https://files.example.com/a.pdf").mock(return_value=httpx.Response(401))
        result = await harness.execute(
            "googleDrive", {"operation": "upload", "filename": "a.pdf", "file_url": "https://files.example.com/a.pdf"}
        )
    assert "answered HTTP 401" in result["error"]
    assert "credential" not in result


@pytest.mark.parametrize(
    ("said", "refused"),
    [
        ("NO [AUTHENTICATIONFAILED] Invalid credentials (Failure)", True),
        ("cannot authenticate: 535 5.7.8 Username and Password not accepted", True),
        ("cannot connect to imap.example.com: timed out", False),
    ],
)
async def test_a_mail_server_refusing_the_sign_in(harness, said, refused):
    with (
        patch("nodes.email._himalaya.HimalayaService.ensure_binary", new=AsyncMock(return_value="himalaya")),
        patch("services.events.cli.run_cli_command", new=AsyncMock(return_value={"success": False, "error": said})),
        patched_container(auth_api_keys={"email_address": "a@b.c", "email_password": "pw"}),
        patched_pricing(),
    ):
        result = await harness.execute("emailSend", {"to": "b@x.com", "subject": "s", "body": "b"})
    assert result.get("credential") == (_block("email_himalaya", "invalid") if refused else None)


@pytest.mark.parametrize(("status", "expected"), [(401, _block("microsoft", "invalid")), (403, None)])
async def test_microsoft_refusing_the_token(harness, status, expected):
    with (
        respx.mock,
        patch("nodes.microsoft._base.ensure_fresh_microsoft_token", new=AsyncMock(return_value="tok")),
        patched_container(auth_oauth_tokens={"microsoft": {"access_token": "tok"}}),
        patched_pricing(),
    ):
        respx.post("https://graph.microsoft.com/v1.0/me/sendMail").mock(
            return_value=httpx.Response(status, json={"error": {"code": "InvalidAuthenticationToken", "message": "Expired."}})
        )
        result = await harness.execute("msMail", {"operation": "send", "to": "a@contoso.com", "subject": "s", "body": "b"})
    assert "Expired." in result["error"]
    assert result.get("credential") == expected


async def _twitter(harness, tokens: dict, refresh: dict | None):
    posts = SimpleNamespace(create=MagicMock(side_effect=RuntimeError("401 Unauthorized")))
    oauth = MagicMock(refresh_access_token=AsyncMock(return_value=refresh))
    with (
        patch("xdk.Client", new=lambda **_kwargs: SimpleNamespace(posts=posts)),
        patch("nodes.twitter._oauth.TwitterOAuth", return_value=oauth),
        patched_container(auth_oauth_tokens={"twitter": tokens}),
        patched_pricing(),
    ):
        return await harness.execute("twitterSend", {"action": "tweet", "text": "hi"}), oauth


async def test_twitter_renews_from_the_stored_refresh_token_and_says_when_it_cannot(harness):
    kept = {"access_token": "old", "refresh_token": "stored"}
    result, oauth = await _twitter(harness, kept, {"success": False, "error": "invalid_grant", "status_code": 400})
    oauth.refresh_access_token.assert_awaited_once_with("stored")
    assert result["credential"] == _block("twitter", "invalid")
    # No answer from X leaves the sign-in as it was.
    result, _ = await _twitter(harness, kept, {"success": False, "error": "timed out"})
    assert "credential" not in result and "Try again" in result["error"]
    result, _ = await _twitter(harness, {"access_token": "old"}, None)
    assert result["credential"] == _block("twitter", "invalid")


async def test_telegram_refusing_the_bot_token(harness):
    from telegram.error import InvalidToken

    service = MagicMock(connected=True, send_message=AsyncMock(side_effect=InvalidToken("Unauthorized")))
    with patch("nodes.telegram._service.get_telegram_service", return_value=service):
        result = await harness.execute("telegramSend", {"recipient_type": "user", "chat_id": "42", "text": "hi"})
    assert result["credential"] == _block("telegram", "invalid")


async def test_a_new_telegram_token_replaces_the_refused_one(monkeypatch):
    """The bot stays "connected" on a token Telegram stopped taking. Connect
    answered "already connected" to any token, so signing in again never
    reached the bot."""
    from nodes.telegram import _service as telegram

    service = telegram.TelegramService()
    service._connected, service._token = True, "revoked"
    monkeypatch.setattr(service, "_broadcast_status", AsyncMock())
    built = []

    def builder():
        built.append(True)
        raise RuntimeError("far enough: a new application is being built")

    monkeypatch.setattr(telegram, "Application", SimpleNamespace(builder=builder))
    assert "Already connected" in (await service.connect("revoked"))["message"]
    assert built == []
    await service.connect("fresh")
    assert built == [True] and service._token != "revoked"


def test_whatsapp_and_email_nodes_say_which_connection_they_use():
    from services.node_registry import get_node_class

    for node_type in ("whatsappSend", "whatsappDb", "whatsappReceive"):
        assert [credential.id for credential in get_node_class(node_type).credentials] == ["whatsapp"]
    for node_type in ("emailSend", "emailRead", "emailReceive"):
        assert [credential.id for credential in get_node_class(node_type).credentials] == ["email_himalaya"]


async def test_whether_whatsapp_and_email_are_set_up():
    from nodes.email._credentials import EmailCredential
    from nodes.whatsapp._credentials import WhatsAppCredential

    keys = {"email_address": "a@b.c"}
    auth = SimpleNamespace(has_valid_key=AsyncMock(side_effect=lambda key: key in keys))
    # Its pairing is not stored, so the editor has nothing to warn about.
    assert await WhatsAppCredential.is_configured(auth, {}) is True
    assert await EmailCredential.is_configured(auth, {}) is False
    keys["email_password"] = "pw"
    assert await EmailCredential.is_configured(auth, {}) is True
