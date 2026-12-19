"""Client for the accounts service's app sign-in (``/auth/app/*``).

An authorization-code grant with PKCE, for a public client:

1. ``generate_authorization_url`` sends the browser to ``/auth/app/start``
   with an S256 challenge, a state, this install's callback address and a
   display name. The verifier stays in this process until step 3.
2. The person signs in on the site (with Google) and presses Continue,
   which sends the browser to the callback with a one-time code.
3. ``exchange_code`` trades the code and the verifier for the app token.

``services.account.session`` drives it. The accounts service's side of the
contract is in its own CONTRACT.md (the zeenie-services repository).
"""

from __future__ import annotations

import base64
import hashlib
import platform
import secrets
from typing import Any, ClassVar, Dict
from urllib.parse import urlencode, urlsplit

import httpx

from core.logging import get_logger
from services.plugin.oauth import OAuthStateStore

logger = get_logger(__name__)

#: The row of the OAuth token store the app token is kept in.
ACCOUNT_PROVIDER = "opencompany_account"
#: The accounts service sends the one-time code only to this path, on this
#: machine or on the account's own hosted VM.
ROUTE_PREFIX = "/api/account"
CALLBACK_PATH = f"{ROUTE_PREFIX}/callback"
TIMEOUT_SECONDS = 15.0

SIGN_IN_EXPIRED = "This sign-in has expired. Start it again from OpenCompany."
SIGN_IN_REFUSED = "The sign-in was not accepted. Start it again from OpenCompany."

# ``platform.system()`` names that are not what people call the system.
_SYSTEM_NAMES = {"Darwin": "macOS"}


def pkce_challenge(verifier: str) -> str:
    """RFC 7636 S256: ``BASE64URL(SHA256(verifier))`` without padding."""
    digest = hashlib.sha256(verifier.encode("ascii")).digest()
    return base64.urlsafe_b64encode(digest).rstrip(b"=").decode("ascii")


def device_label() -> str:
    """What the person reads on the site's page and in their list of signed-in
    apps: the kind of install and its operating system. No host name and no
    user name leave the machine."""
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

    # Shared by every instance: the callback builds a new one to finish the
    # sign-in another instance started.
    state_store: ClassVar[OAuthStateStore] = OAuthStateStore()

    def __init__(self, *, base_url: str, redirect_uri: str = "") -> None:
        self.base_url = base_url.rstrip("/")
        self.redirect_uri = redirect_uri

    def _url(self, route: str) -> str:
        return f"{self.base_url}/auth/app/{route}"

    def _unreachable(self) -> str:
        return f"Couldn't reach {urlsplit(self.base_url).hostname or self.base_url}. Check the connection and try again."

    def generate_authorization_url(self) -> Dict[str, str]:
        self.state_store.cleanup_expired()
        state = secrets.token_urlsafe(32)
        verifier = secrets.token_urlsafe(64)
        self.state_store.put(state, {"code_verifier": verifier, "redirect_uri": self.redirect_uri})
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
        A state this install did not issue is refused before anything is
        sent. The state is spent whatever the answer, as the code is on the
        server."""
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
            return {"success": False, "error": SIGN_IN_REFUSED}
        return {"success": True, "access_token": token}

    async def fetch_user_info(self, access_token: str, *, timeout: float = TIMEOUT_SECONDS) -> Dict[str, Any]:
        """Whose account the token signs this install in to. ``gone`` marks a
        token the accounts service no longer knows: this install was signed
        out on the site, went unused too long, or the account was deleted."""
        try:
            async with httpx.AsyncClient(timeout=timeout) as client:
                response = await client.get(self._url("me"), headers=_bearer(access_token))
        except httpx.HTTPError as exc:
            logger.warning("Account check: request failed", error=type(exc).__name__)
            return {"success": False, "error": self._unreachable()}
        if response.status_code == 401:
            return {"success": False, "gone": True, "error": SIGN_IN_REFUSED}
        user = _body(response).get("user") if response.status_code == 200 else None
        if not isinstance(user, dict) or not user.get("email"):
            logger.warning("Account check: unexpected answer", status=response.status_code)
            return {"success": False, "error": f"The account could not be read (HTTP {response.status_code})."}
        return {
            "success": True,
            "email": str(user["email"]),
            "name": str(user.get("name") or ""),
            "picture": str(user.get("picture") or ""),
        }

    async def revoke_token(self, token: str) -> Dict[str, Any]:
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
