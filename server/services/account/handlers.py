"""WebSocket handlers for the OpenCompany account's Connectors card.

``opencompany_account_oauth_login`` / ``_oauth_status`` / ``_logout``, the
card's ``ws`` commands in server/config/credential_providers.json, built by
the shared OAuth lifecycle. There is no client ID to store first: the
install is a public client and proves itself with PKCE.
"""

from __future__ import annotations

from typing import Any, Dict

from services.events.oauth_lifecycle import make_oauth_lifecycle_handlers

from .link import ACCOUNT_DISPLAY_NAME, ACCOUNT_PROVIDER, account_link_factory


def _email(info: Dict[str, Any]) -> str:
    return info.get("email") or ""


WS_HANDLERS = make_oauth_lifecycle_handlers(
    provider=ACCOUNT_PROVIDER,
    oauth_factory=account_link_factory,
    user_info_to_subject=_email,
    display_name=ACCOUNT_DISPLAY_NAME,
    requires_client_id=False,
)
