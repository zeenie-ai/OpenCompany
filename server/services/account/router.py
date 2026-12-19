"""The routes of the app's sign-in (``/api/account/*``).

- ``POST /sign-in``: begin a sign-in; answers the address to open in the
  browser. ``DELETE /sign-in`` gives a waiting one up.
- ``GET /callback``: where opencompany.sh sends the browser afterwards, with
  the one-time code or the person's refusal. The system browser opens it, so
  it carries no cookie of the app's; what it trusts is the ``state`` this
  install issued.
- ``POST /sign-out``: revoke the token and forget it.

Whether the install is signed in is not asked here: it is the ``account``
block of ``GET /api/auth/status`` (routers/auth.py), which the sign-in gate
reads with the rest of the session. The three routes that change something
refuse a request from another site's page, as the app's sockets do.
"""

from __future__ import annotations

import html
from typing import Optional

from fastapi import APIRouter, HTTPException, Query, Request
from fastapi.responses import HTMLResponse

from .link import CALLBACK_PATH, ROUTE_PREFIX
from .session import Landing, session, sign_in_required

router = APIRouter(prefix=ROUTE_PREFIX, tags=["account"])

_NO_STORE = {"Cache-Control": "no-store", "Referrer-Policy": "no-referrer"}

_PAGE = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{title} - OpenCompany</title>
<style>
  :root {{ color-scheme: light dark; }}
  body {{
    margin: 0; min-height: 100vh; display: grid; place-items: center;
    font: 16px/1.5 system-ui, -apple-system, "Segoe UI", Roboto, sans-serif;
    background: Canvas; color: CanvasText;
  }}
  main {{ max-width: 26rem; padding: 2rem; text-align: center; }}
  h1 {{ margin: 0 0 0.5rem; font-size: 1.5rem; font-weight: 600; }}
  p {{ margin: 0 0 0.75rem; }}
  .hint {{ opacity: 0.7; font-size: 0.875rem; }}
</style>
</head>
<body>
<main>
  <h1>{title}</h1>
  <p>{message}</p>
  <p class="hint">{hint}</p>
</main>
</body>
</html>"""


def render_landing(landing: Landing) -> str:
    """The page the browser tab ends on. Every word is the app's own except
    the account's email, which is escaped."""
    return _PAGE.format(
        title="Signed in" if landing.ok else "Not signed in",
        message=html.escape(landing.message),
        hint="You can close this tab and go back to OpenCompany."
        if landing.ok
        else "Go back to OpenCompany to try again. You can close this tab.",
    )


def _require_app_page(request: Request) -> None:
    """Refuse a request another site's page sent. With login off there is no
    cookie to check, and a page open in any browser on this machine can
    reach ``127.0.0.1``."""
    from core.container import container
    from services.authz.ws_session import is_allowed_ws_origin

    allowed = getattr(container.settings(), "cors_origins", None) or ()
    if not is_allowed_ws_origin(request.headers.get("origin"), request.headers.get("host"), allowed):
        raise HTTPException(status_code=403, detail="Origin not allowed")


@router.post("/sign-in")
async def start_sign_in(request: Request):
    from services.oauth_utils import get_base_url

    _require_app_page(request)
    if not sign_in_required():
        raise HTTPException(status_code=404, detail="account_sign_in_off")
    return {"url": session.start(get_base_url(request) + CALLBACK_PATH)}


@router.delete("/sign-in")
async def cancel_sign_in(request: Request):
    _require_app_page(request)
    session.cancel()
    return {"success": True}


@router.post("/sign-out")
async def sign_out(request: Request):
    _require_app_page(request)
    await session.sign_out()
    return {"success": True}


@router.get("/callback")
async def callback(
    code: Optional[str] = Query(None),
    state: Optional[str] = Query(None),
    error: Optional[str] = Query(None),
):
    landing = await session.finish(code=code, state=state, error=error)
    return HTMLResponse(content=render_landing(landing), status_code=200 if landing.ok else 400, headers=_NO_STORE)
