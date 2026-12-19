"""OpenCompany account: this install signed in to its owner's opencompany.sh account.

The desktop app opens on a Sign in with Google screen and shows nothing else
until its owner has signed in (docs-internal/account_link.md). Pressing the
button opens opencompany.sh in the browser; the person signs in with Google
there, and the install receives an app token of its own. The app never talks
to Google and holds no Google secret or token: the accounts service signs
people in, and this package keeps the install's sign-in to the account.

- ``link``: the client for the accounts service's ``/auth/app/*`` routes.
- ``session``: whether this install is signed in, the sign-in in flight and
  sign-out. The token lives in the OAuth token store under
  ``opencompany_account``. ``GET /api/auth/status`` carries its answer.
- ``router``: ``/api/account/*``, the start, the callback and sign-out.

Side-effect import (server/main.py) mounts the routes. Only the desktop app
asks for sign-in, and ``OPENCOMPANY_ACCOUNT_REQUIRED=false`` turns that off.
"""

from services.ws_handler_registry import register_router as _register_router

from .link import ACCOUNT_PROVIDER as _ACCOUNT_PROVIDER
from .router import router as _router

_register_router(_router, name=_ACCOUNT_PROVIDER)
