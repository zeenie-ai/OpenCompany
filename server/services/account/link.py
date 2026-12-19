"""Client for the accounts service's app sign-in (``/auth/app/*``).

An authorization-code grant with PKCE, for a public client:

1. ``generate_authorization_url`` sends the browser to ``/auth/app/start``
   with an S256 challenge, a state, this install's callback address and a
   display name. The verifier stays in this process until step 3.
2. The owner approves on the site, which sends the browser to the callback
   with a one-time code.
3. ``exchange_code`` trades the code and the verifier for the app token.

The method names and return shapes are the ones
``services.events.oauth_lifecycle`` reads, so the card's commands and the
callback route come from its factories. The accounts service's side of the
contract is in its own CONTRACT.md (the zeenie-services repository).
"""

from __future__ import annotations

import base64
import hashlib
import platform
import secrets
from typing import Any, Awaitable, Callable, ClassVar, Dict, Optional
from urllib.parse import urlencode, urlsplit

import httpx

from core.logging import get_logger
from services.plugin.oauth import OAuthStateStore

logger = get_logger(__name__)

#: Catalogue entry, credential id and OAuth token store row.
ACCOUNT_PROVIDER = "opencompany_account"
ACCOUNT_DISPLAY_NAME = "OpenCompany"
#: The accounts service sends the one-time code only to this path, on this
#: machine or on the account's own hosted VM.
CALLBACK_PREFIX = "/api/account"
CALLBACK_PATH = f"{CALLBACK_PREFIX}/callback"
TIMEOUT_SECONDS = 15.0

SIGN_IN_EXPIRED = "This sign-in has expired. Start it again from OpenCompany."
LINK_GONE = "This install is no longer connected to your OpenCompany account. Sign in again."

LinkGone = Callable[[], Awaitable[None]]

# ``platform.system()`` names that are not what people call the system.
_SYSTEM_NAMES = {"Darwin": "macOS"}


def pkce_challenge(verifier: str) -> str:
    """RFC 7636 S256: ``BASE64URL(SHA256(verifier))`` without padding."""
    digest = hashlib.sha256(verifier.encode("ascii")).digest()
    return base64.urlsafe_b64encode(digest).rstrip(b"=").decode("ascii")


def device_label() -> str:
    """What the owner reads on the approval page and in their list of
    connected apps: the kind of install and its operating system. No host
    name and no user name leave the machine."""
    from core.desktop import is_desktop_mode

    system = platform.system()
    kind = "OpenCompany desktop" if is_desktop_mode() else "OpenCompany"
    return f"{kind} ({_SYSTEM_NAMES.get(system, system) or 'unknown system'})"


def _bearer(token: str) -> Dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def _body(response: httpx.Response) -> Dict[str, Any]:
    try:
        body = response.json()
    except ValueError:
        return {}
    return body if isinstance(body, dict) else {}


class AccountLink:
    """One sign-in attempt, or one call made with a stored app token."""

    # Shared by every instance: the callback route builds a new one to finish
    # the sign-in another instance started.
    state_store: ClassVar[OAuthStateStore] = OAuthStateStore()

    def __init__(self, *, base_url: str, redirect_uri: str = "", on_link_gone: Optional[LinkGone] = None) -> None:
        self.base_url = base_url.rstrip("/")
        self.redirect_uri = redirect_uri
        self._on_link_gone = on_link_gone

    def _url(self, route: str) -> str:
        return f"{self.base_url}/auth/app/{route}"

    def _unreachable(self) -> str:
        return f"Couldn't reach {urlsplit(self.base_url).hostname or self.base_url}. Check the connection and try again."

    def generate_authorization_url(self, *, state_data: Optional[Dict[str, Any]] = None) -> Dict[str, str]:
        self.state_store.cleanup_expired()
        state = secrets.token_urlsafe(32)
        verifier = secrets.token_urlsafe(64)
        self.state_store.put(
            state,
            {"code_verifier": verifier, "redirect_uri": self.redirect_uri, "data": state_data or {}},
        )
        params = {
            "code_challenge": pkce_challenge(verifier),
            "code_challenge_method": "S256",
            "state": state,
            "redirect_uri": self.redirect_uri,
            "device": device_label(),
        }
        return {"url": f"{self._url('start')}?{urlencode(params)}", "state": state}

    async def exchange_code(self, code: str, state: str) -> Dict[str, Any]:
        """The one-time code and this sign-in's verifier for the app token.
        The state is spent whatever the answer, as the code is on the server."""
        record = self.state_store.take(state)
        if not record:
            return {"success": False, "error": SIGN_IN_EXPIRED}
        try:
            async with httpx.AsyncClient(timeout=TIMEOUT_SECONDS) as client:
                response = await client.post(
                    self._url("token"),
                    json={"code": code, "code_verifier": record["code_verifier"]},
                )
        except httpx.HTTPError as exc:
            logger.warning("Account sign-in: token request failed", error=type(exc).__name__)
            return {"success": False, "error": self._unreachable()}
        token = _body(response).get("token") if response.status_code == 200 else None
        if not isinstance(token, str) or not token:
            logger.warning("Account sign-in: code not accepted", status=response.status_code)
            return {"success": False, "error": "The sign-in was not accepted. Start it again from OpenCompany."}
        return {"success": True, "access_token": token, "refresh_token": "", "scope": ""}

    async def fetch_user_info(self, access_token: str) -> Dict[str, Any]:
        """Whose account the token is linked to. A token the accounts service
        no longer knows (removed on the dashboard, unused too long, account
        deleted) is reported through ``on_link_gone``."""
        try:
            async with httpx.AsyncClient(timeout=TIMEOUT_SECONDS) as client:
                response = await client.get(self._url("me"), headers=_bearer(access_token))
        except httpx.HTTPError as exc:
            logger.warning("Account status: request failed", error=type(exc).__name__)
            return {"success": False, "error": self._unreachable()}
        if response.status_code == 401:
            if self._on_link_gone is not None:
                await self._on_link_gone()
            return {"success": False, "error": LINK_GONE}
        user = _body(response).get("user") if response.status_code == 200 else None
        if not isinstance(user, dict) or not user.get("email"):
            logger.warning("Account status: unexpected answer", status=response.status_code)
            return {"success": False, "error": f"The account could not be read (HTTP {response.status_code})."}
        return {
            "success": True,
            "email": user["email"],
            "name": user.get("name") or "",
            "picture": user.get("picture") or "",
        }

    async def refresh_access_token(self, refresh_token: str) -> Dict[str, Any]:
        """An app token is not refreshed: it lasts until it is revoked."""
        return {"success": False, "error": "App tokens are not refreshed."}

    async def revoke_token(self, token: str, token_type: str = "access_token") -> Dict[str, Any]:
        """Sign-out: the token stops working at the accounts service. The
        caller removes the local copy whatever this answers."""
        try:
            async with httpx.AsyncClient(timeout=TIMEOUT_SECONDS) as client:
                response = await client.delete(self._url("link"), headers=_bearer(token))
        except httpx.HTTPError as exc:
            logger.warning("Account sign-out: request failed", error=type(exc).__name__)
            return {"success": False, "error": self._unreachable()}
        # 401: the service had already forgotten the token.
        return {"success": response.is_success or response.status_code == 401}


async def forget_link() -> None:
    """The accounts service no longer knows this install's token: drop the
    local copy and tell the open cards."""
    from core.container import container
    from services.status_broadcaster import get_status_broadcaster

    await container.auth_service().remove_oauth_tokens(ACCOUNT_PROVIDER, customer_id="owner")
    await get_status_broadcaster().broadcast_credential_event(
        "credential.oauth.disconnected",
        provider=ACCOUNT_PROVIDER,
        customer_id="owner",
    )


async def account_link_factory(*, redirect_uri: Optional[str] = None, **_kwargs: Any) -> AccountLink:
    """The ``oauth_factory`` of the lifecycle helpers."""
    from core.container import container

    return AccountLink(
        base_url=str(container.settings().account_url),
        redirect_uri=redirect_uri or "",
        on_link_gone=forget_link,
    )
