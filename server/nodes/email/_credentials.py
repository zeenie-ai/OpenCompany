"""The mail account the email nodes use (IMAP and SMTP).

The account is several saved keys (address, password, and hosts for a
provider without a preset), read by ``EmailService.resolve_credentials``;
there is no one key or token to resolve. The class lets the nodes say which
connection they use. The connection page and its ``connected_check`` are in
``server/config/credential_providers.json`` (``email_himalaya``).
"""

from __future__ import annotations

from typing import Any, Dict

from services.plugin.credential import Credential


class EmailCredential(Credential):
    id = "email_himalaya"
    display_name = "Email (IMAP/SMTP)"
    auth = "custom"
    category = "Email"

    @classmethod
    async def is_configured(cls, auth_service: Any, parameters: Dict[str, Any]) -> bool:
        return bool(await auth_service.has_valid_key("email_address") and await auth_service.has_valid_key("email_password"))
