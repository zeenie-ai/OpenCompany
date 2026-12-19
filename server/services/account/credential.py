"""The app token as a Connectors credential.

``OpenCompanyAccountCredential.resolve()`` returns the stored token as
``access_token``; a caller sends it as a Bearer token to the accounts
service's ``/auth/app/*`` routes. The card has no fields: signing in is the
only way to get a token (services/account/link.py).
"""

from __future__ import annotations

from services.plugin.credential import OAuth2Credential

from .link import ACCOUNT_DISPLAY_NAME, ACCOUNT_PROVIDER


class OpenCompanyAccountCredential(OAuth2Credential):
    id = ACCOUNT_PROVIDER
    display_name = ACCOUNT_DISPLAY_NAME
    category = "Services"
