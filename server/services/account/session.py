"""Whether this install is signed in to its owner's opencompany.sh account.

The desktop app opens on a sign-in screen and shows nothing else until its
owner has signed in (docs-internal/account_link.md). This module is the
backend's answer to "is it signed in": the client keeps no flag of its own
and reads the ``account`` block of ``GET /api/auth/status``, which is
:meth:`AccountSession.status`.

Signed in means the OAuth token store holds an app token under
``opencompany_account`` that the accounts service still accepts. The service
is asked (``GET /auth/app/me``) at the first status request of each launch
and again once an answer is :data:`CHECK_SECONDS` old; asking is also what
keeps the token from lapsing unused. A token the service no longer knows is
dropped and the screen says why. A service that cannot be reached changes
nothing: a signed-in person can work offline.

One sign-in is in flight at a time. Starting another makes the earlier
browser page useless, since its state is gone.
"""

from __future__ import annotations

import asyncio
import time
from dataclasses import dataclass
from typing import Any, Dict, Optional

from core.logging import get_logger

from .link import ACCOUNT_PROVIDER, SIGN_IN_REFUSED, AccountLink

logger = get_logger(__name__)

#: How long an answer from the accounts service is taken as current.
CHECK_SECONDS = 3600.0
#: How soon to ask again after the service could not be reached.
RETRY_SECONDS = 60.0
#: The launch check waits this long at most: the window shows nothing until it returns.
CHECK_TIMEOUT_SECONDS = 5.0

# ``attempt`` in the status block: where the sign-in the person started stands.
WAITING = "waiting"
CANCELLED = "cancelled"
EXPIRED = "expired"
FAILED = "failed"

#: ``notice``: the accounts service ended this install's sign-in.
SIGNED_OUT_ELSEWHERE = "signed_out_elsewhere"

CANCELLED_MESSAGE = "Sign-in was cancelled."
NOT_COMPLETED_MESSAGE = "The sign-in did not complete. Start it again from OpenCompany."
NOT_AN_ANSWER_MESSAGE = "This address is where OpenCompany receives a sign-in. Start one from the app."
UNREADABLE_MESSAGE = "The sign-in kept on this computer could not be read. Sign in again."


@dataclass
class Landing:
    """What the browser tab is told when it arrives at the callback."""

    ok: bool
    message: str


@dataclass
class _Attempt:
    state: str
    started: float
    outcome: str = WAITING
    message: str = ""


def sign_in_required() -> bool:
    """The desktop app requires sign-in unless ``OPENCOMPANY_ACCOUNT_REQUIRED``
    turns it off. No other kind of install asks: the accounts service sends
    its answer only to this machine or to the account's own hosted VM."""
    from core.container import container
    from core.desktop import is_desktop_mode

    return is_desktop_mode() and bool(getattr(container.settings(), "account_required", True))


class AccountSession:
    def __init__(self) -> None:
        self._attempt: Optional[_Attempt] = None
        self._profile: Optional[Dict[str, str]] = None
        self._check_after = 0.0
        self._notice: Optional[str] = None
        self._lock = asyncio.Lock()

    # -- helpers ---------------------------------------------------------

    @staticmethod
    def _auth():
        from core.container import container

        return container.auth_service()

    @staticmethod
    def _link(redirect_uri: str = "") -> AccountLink:
        from core.container import container

        return AccountLink(base_url=str(container.settings().account_url), redirect_uri=redirect_uri)

    async def _stored(self) -> Optional[Dict[str, Any]]:
        tokens = await self._auth().get_oauth_tokens(ACCOUNT_PROVIDER, customer_id="owner")
        return tokens if tokens and tokens.get("access_token") else None

    async def _forget(self) -> None:
        await self._auth().remove_oauth_tokens(ACCOUNT_PROVIDER, customer_id="owner")
        self._profile = None
        self._check_after = 0.0

    def _attempt_view(self) -> tuple[Optional[str], Optional[str]]:
        attempt = self._attempt
        if attempt is None:
            return None, None
        if attempt.outcome == WAITING and time.monotonic() - attempt.started > AccountLink.state_store.ttl_seconds:
            AccountLink.state_store.take(attempt.state)
            attempt.outcome = EXPIRED
        return attempt.outcome, attempt.message or None

    async def _check(self, tokens: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        """Ask the accounts service whether the stored token still stands."""
        info = await self._link().fetch_user_info(tokens["access_token"], timeout=CHECK_TIMEOUT_SECONDS)
        now = time.monotonic()
        if info.get("success"):
            self._profile = {"name": info["name"], "email": info["email"], "picture": info["picture"]}
            self._check_after = now + CHECK_SECONDS
            return tokens
        if info.get("gone"):
            logger.info("Account: the accounts service no longer knows this install; signed out")
            await self._forget()
            self._notice = SIGNED_OUT_ELSEWHERE
            return None
        # Not reached, or an answer that says nothing about the token.
        self._check_after = now + RETRY_SECONDS
        return tokens

    # -- the status block -------------------------------------------------

    async def status(self) -> Dict[str, Any]:
        """The ``account`` block of ``GET /api/auth/status``. Never raises:
        the gate reads it before anything else of the app shows."""
        block: Dict[str, Any] = {
            "required": False,
            "signed_in": False,
            "user": None,
            "notice": None,
            "attempt": None,
            "message": None,
        }
        try:
            if not sign_in_required():
                return block
            block["required"] = True
            async with self._lock:
                tokens = await self._stored()
                if tokens is not None and time.monotonic() >= self._check_after:
                    tokens = await self._check(tokens)
            if tokens is not None:
                block["signed_in"] = True
                block["user"] = self._profile or {
                    "name": tokens.get("name") or "",
                    "email": tokens.get("email") or "",
                    "picture": "",
                }
                return block
            block["notice"] = self._notice
            block["attempt"], block["message"] = self._attempt_view()
        except Exception as exc:  # noqa: BLE001 -- the gate must get an answer
            logger.warning("Account status could not be read", error=type(exc).__name__)
            block.update(required=True, signed_in=False, user=None, attempt=FAILED, message=UNREADABLE_MESSAGE)
        return block

    # -- the sign-in ------------------------------------------------------

    def start(self, redirect_uri: str) -> str:
        """Begin a sign-in; the address the browser is sent to."""
        if self._attempt is not None:
            AccountLink.state_store.take(self._attempt.state)
        data = self._link(redirect_uri).generate_authorization_url()
        self._attempt = _Attempt(state=data["state"], started=time.monotonic())
        self._notice = None
        return data["url"]

    def cancel(self) -> None:
        """The person gave up waiting: an answer that still arrives is refused."""
        if self._attempt is not None:
            AccountLink.state_store.take(self._attempt.state)
        self._attempt = None

    async def finish(self, *, code: Optional[str], state: Optional[str], error: Optional[str]) -> Landing:
        """The browser arrived at the callback."""
        attempt = self._attempt
        ours = attempt is not None and attempt.outcome == WAITING and bool(state) and state == attempt.state

        if error:
            cancelled = error == "access_denied"
            if ours and attempt is not None:
                AccountLink.state_store.take(attempt.state)
                attempt.outcome = CANCELLED if cancelled else FAILED
                attempt.message = "" if cancelled else NOT_COMPLETED_MESSAGE
            return Landing(False, CANCELLED_MESSAGE if cancelled else NOT_COMPLETED_MESSAGE)

        if not code or not state:
            return Landing(False, NOT_AN_ANSWER_MESSAGE)

        link = self._link()
        result = await link.exchange_code(code, state)
        info: Dict[str, Any] = {}
        if result.get("success"):
            info = await link.fetch_user_info(result["access_token"])
            if info.get("gone"):
                result = {"success": False, "error": SIGN_IN_REFUSED}
        if not result.get("success"):
            message = str(result.get("error") or NOT_COMPLETED_MESSAGE)
            if ours and attempt is not None:
                attempt.outcome = FAILED
                attempt.message = message
            return Landing(False, message)

        known = bool(info.get("success"))
        profile = {key: str(info.get(key) or "") for key in ("name", "email", "picture")}
        await self._auth().store_oauth_tokens(
            provider=ACCOUNT_PROVIDER,
            access_token=result["access_token"],
            refresh_token="",
            email=profile["email"],
            name=profile["name"],
            scopes="",
            customer_id="owner",
        )
        self._profile = profile if known else None
        self._check_after = time.monotonic() + (CHECK_SECONDS if known else RETRY_SECONDS)
        self._attempt = None
        self._notice = None
        logger.info("Account: this install is signed in")
        return Landing(True, f"You're signed in as {profile['email']}." if profile["email"] else "You're signed in.")

    async def sign_out(self) -> None:
        """Revoke the token at the accounts service and forget it here,
        whatever the service answers."""
        tokens = await self._stored()
        if tokens is not None:
            await self._link().revoke_token(tokens["access_token"])
        await self._forget()
        self._attempt = None
        self._notice = None


session = AccountSession()

__all__ = ["AccountSession", "Landing", "session", "sign_in_required"]
