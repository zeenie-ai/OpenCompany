"""The callback route of the OpenCompany account sign-in.

``GET /api/account/callback``: where opencompany.sh sends the browser after
the owner approves, with the one-time code. Built by the shared OAuth
lifecycle, which exchanges the code, stores the token and tells the cards.
"""

from __future__ import annotations

from typing import Any, Dict

from fastapi import APIRouter

from services.events.oauth_lifecycle import make_oauth_callback_router

from .link import ACCOUNT_DISPLAY_NAME, ACCOUNT_PROVIDER, CALLBACK_PREFIX, account_link_factory


def _email(info: Dict[str, Any]) -> str:
    return info.get("email") or ""


router: APIRouter = make_oauth_callback_router(
    provider=ACCOUNT_PROVIDER,
    oauth_factory=account_link_factory,
    user_info_to_email=_email,
    display_name=ACCOUNT_DISPLAY_NAME,
    path_prefix=CALLBACK_PREFIX,
    color_hex="#ffffff",
)
