"""OpenCompany account: this install signed in to its owner's opencompany.sh account.

"Login" on the Connectors card opens opencompany.sh in the browser. The owner
approves there, and the install receives an app token of its own
(docs-internal/account_link.md). Nothing is pasted, and no Google secret or
token is involved: the accounts service signs people in, and this package
only links the install to the account.

- ``link``: the client for the accounts service's ``/auth/app/*`` routes, in
  the shape the shared OAuth lifecycle reads.
- ``credential``: the Connectors credential. The token lives in the OAuth
  token store under ``opencompany_account``.
- ``handlers`` / ``router``: the card's three commands and the callback
  route, both built by ``services.events.oauth_lifecycle``.

Side-effect import (server/main.py) registers all of it. The card is listed
only while ``OPENCOMPANY_ACCOUNT_ENABLED`` is on.
"""

from services.ws_handler_registry import (
    register_oauth_callback_path as _register_oauth_callback_path,
    register_router as _register_router,
    register_ws_handlers as _register_ws_handlers,
)

from . import credential as _credential  # noqa: F401  (registers OpenCompanyAccountCredential)
from .handlers import WS_HANDLERS as _WS_HANDLERS
from .link import ACCOUNT_PROVIDER as _ACCOUNT_PROVIDER, CALLBACK_PATH as _CALLBACK_PATH
from .router import router as _router

_register_ws_handlers(_WS_HANDLERS)
_register_router(_router, name=_ACCOUNT_PROVIDER)
_register_oauth_callback_path(_ACCOUNT_PROVIDER, _CALLBACK_PATH)
