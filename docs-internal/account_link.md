# OpenCompany account (Sign in with Google in the desktop app)

The desktop app opens on a **Sign in with Google** screen and shows nothing else until its owner has signed in to their opencompany.sh account. The app never talks to Google. The button opens opencompany.sh in the browser, the person signs in with Google there, and the app receives a token of its own. Nothing is pasted, and no Google secret or token is on the machine.

It is the app's own sign-in, not a connector: there is no card for it in Connectors. Only the desktop app asks. `company start`, a hosted VM and a self-hosted install run as before.

**Status (2026-12-19):** built here and not released. The accounts service's routes and the site's `/connect/` page are built in their own repositories and are not live: opencompany.sh answers 404 on `/auth/app/*`. **A desktop app released before both are live opens on a screen nobody can get past.** See [Before a release](#before-a-release). The server side is covered by `server/tests/credentials/test_account_link.py` against a fake of the accounts service's contract; the screen has not been seen in the running desktop app, and no sign-in has gone through the live site.

## What the person sees

1. **Launch.** The window shows the app's sign-in screen (the orb, the logo, the theme button) with one button, Sign in with Google.
2. **The browser.** Pressing it opens a page on opencompany.sh in the system browser. Signed out there, the person goes through Google first. The page shows their account, says which copy of the app is asking, and offers Continue and Cancel.
3. **Meanwhile** the app says "Finish signing in in your browser", offers the page again, and has Cancel.
4. **Continue** brings the browser to a page of the app's that says "Signed in" and that the tab can be closed. The app shows its welcome and opens. On a first run the Welcome guide comes after this.
5. **Later launches** open straight into the app.

When it does not go through, the screen says which of these happened, beside the button: the sign-in was cancelled in the browser; it ran out of time (ten minutes, or the app was restarted meanwhile); the accounts service could not be reached or refused the code.

Signed in, the account (Google name, picture and email) shows in Settings > Profile on Home and at the top of Dev's Settings panel, with **Sign out**, which asks first. Home's profile row shows the account's picture, and its name until the owner has typed one. Dev's toolbar keeps its sign-out button.

## The flow

1. **Start.** `POST /api/account/sign-in` builds the callback address from the address the app is open at (`http://127.0.0.1:<port>/api/account/callback`) and answers a URL on the accounts service: `/auth/app/start` with an S256 PKCE challenge, a state, the callback address and a display name for the install. The verifier and the state stay in the backend; the client is handed the URL and nothing else.
2. **On the site.** The accounts service keeps the request and sends the browser to `/connect/`. Continue or Cancel there is a POST with the person's site session, and its answer is the address the tab goes to next.
3. **Callback.** `GET /api/account/callback` receives the one-time code and the state, or `error=access_denied`. A state this install did not issue, or one already used, is refused before anything is sent to the service. Otherwise the code and the verifier are exchanged at `/auth/app/token` for the app token, and `/auth/app/me` is asked whose account it is.
4. **Stored.** The token goes to the OAuth token store under `opencompany_account` (encrypted, as every stored token is), with the account's email and name.
5. **The gate learns.** The WebSocket is closed until someone is signed in, so nothing can be pushed: while it waits, the screen asks `GET /api/auth/status` every two seconds.

## OpenCompany's side

**Server** (`server/services/account/`):

- `session.py` is the answer to "is this install signed in". `AccountSession.status()` is the `account` block of `GET /api/auth/status` (`server/routers/auth.py`): `required`, `signed_in`, `user` (`name`, `email`, `picture`), `notice`, `attempt`, `message`. It never raises, since the gate reads it before anything else.
- **Signed in** means a stored token the accounts service still accepts. The service is asked (`GET /auth/app/me`) at the first status request of each launch, with a five-second limit, and again once an answer is an hour old. Asking is also what keeps the token from lapsing unused.
- **A token the service no longer knows** (`401`: this copy was signed out on the site's dashboard, went unused for 90 days, or the account was deleted) is removed, and the block carries `notice: "signed_out_elsewhere"`: the screen comes back and says why.
- **Offline.** A service that cannot be reached, or answers an error, changes nothing: a signed-in person opens the app as normal, with the name and email kept at sign-in, and the service is asked again a minute later. Only the first sign-in needs the network.
- **One sign-in at a time.** Starting another removes the earlier one's state, so the earlier browser page stops working. `attempt` says where the current one stands: `waiting`, `cancelled`, `expired` or `failed` (with `message`).
- `router.py` has the four routes: `POST /api/account/sign-in`, `DELETE /api/account/sign-in` (give a waiting sign-in up), `POST /api/account/sign-out` (revoke the token at the service, then forget it whatever the service answered) and the callback. The three that change something refuse a request from another site's page, by the rule the app's sockets use (`is_allowed_ws_origin`): with login off there is no cookie to check. The callback page shows only the app's own words and the account's email, escaped; nothing from the address is echoed.
- `link.py`, `AccountLink`, is the only code that knows the accounts service's routes.
- **Settings.** `OPENCOMPANY_ACCOUNT_REQUIRED` (`account_required`, default `true`) is read only in the desktop app (`OPENCOMPANY_DESKTOP=1`); `false` there turns the sign-in off, which development and the shell's smoke test (`desktop/tests/e2e/smoke.spec.ts`) use. `OPENCOMPANY_ACCOUNT_URL` (`account_url`) is the accounts service.
- **What the install says about itself:** the kind of install and its operating system, such as "OpenCompany desktop (Windows)". No host name and no user name leave the machine.
- `server/main.py` imports the package before it mounts the registered routers, at module level: the other service packages are imported in the lifespan, which is too late for a route.

**Client:**

- `client/src/contexts/AuthContext.tsx` reads the `account` block with the rest of the status. While it says required and not signed in there is no user, so the existing gate (`client/src/components/auth/ProtectedRoute.tsx`) shows the sign-in screen and the WebSocket stays closed, as for a missing session. The client keeps no flag of its own: a reload or a deep link asks the server again. `logout` signs out of the account in an install that asks for it.
- `client/src/components/auth/AccountSignIn.tsx` is the screen, in the gate's `ConnectScreen` where the email and password form sits for an install with a login of its own. Once signed in it gives way to the same welcome (`SignedIn`).
- `client/src/components/ui/AccountCard.tsx` is the account with Sign out, one component mounted in Home's Settings > Profile and in Dev's Settings panel. It shows nothing in an install that does not ask.

The gate is the window's. It does not lock the backend's local API, which has no login in the desktop app: employees that are running keep running while the window shows the sign-in screen.

## The accounts service's routes

| Call | Made by | Answer |
|---|---|---|
| `GET /auth/app/start` with `code_challenge`, `code_challenge_method=S256`, `state`, `redirect_uri`, `device` | the browser | a redirect to the site's `/connect/` page |
| `POST /auth/app/token` with `{"code", "code_verifier"}` | the backend | `{"token", "link", "user"}`, or `400` `invalid_grant` |
| `GET /auth/app/me` with the token as a Bearer token | the backend | `{"user": {"name", "email", "picture"}, "link"}`, or `401` `invalid_token` |
| `DELETE /auth/app/link` with the token as a Bearer token | the backend | `204` |

The reference is the accounts service's own CONTRACT.md, section "Sign in from the app", in the zeenie-services repository; this table was checked against it on 2026-12-19. What the app relies on beyond the shapes above:

- **The callback address is compared exactly.** The service accepts `http://127.0.0.1` or `http://localhost` with any port, or `https://` and the account's own hosted VM, each followed by `/api/account/callback` and nothing else: lower case, no query, no trailing slash, and no port on a VM's.
- **The app token is good for these routes only.** The service's other routes ignore it, so a token taken from an install cannot touch the account's plan, credit or keys, and the service keeps only the token's hash.
- **The service decides the limits:** how long a sign-in request and its code last, when an unused sign-in ends, and how many copies of the app an account may hold. Its CONTRACT.md has the values.

## Limits

- **Only the desktop app asks.** The accounts service sends its answer to this machine or to the account's own hosted VM and nowhere else, so a required sign-in on a self-hosted install with its own domain would lock its owner out. `OPENCOMPANY_ACCOUNT_REQUIRED` has no effect outside the desktop app.
- **A sign-in in progress is held in memory** for ten minutes. One started before a backend restart has to be started again; the screen says it ran out of time.
- **The picture is not kept.** Offline, the account shows with an initial.
- **One account per install.** Credentials are not separated per user ([Authentication](./authentication.md), Known Limitations).
- **`desktop.env` can turn it off.** The operator's `desktop.env` may set `OPENCOMPANY_ACCOUNT_REQUIRED=false`. The sign-in is a product rule, not a lock on the data, which is the machine's owner's either way.

## Before a release

The three parts go live in this order, because each needs the one before it:

1. The accounts service, with its app sign-in routes.
2. The website's `/connect/` page, and its privacy policy's sentences about the app's sign-in.
3. A sign-in from the desktop app with a real Google account, through the live site.
4. Only then a desktop release. In that release the site's download page stops saying no account is needed.

Until step 3 has been done, build and test the desktop app with `OPENCOMPANY_ACCOUNT_REQUIRED=false`, or point `OPENCOMPANY_ACCOUNT_URL` at a local accounts service.

## Planned next, not built

Google access on request. The accounts service would hold a Google client's secret and each account's Google refresh token, and hand the app short-lived access tokens when the app asks with its app token, one Google service at a time and only after the owner agrees on Google's own screen. The Google card in Connectors would then work without a Google client of the owner's own, and a client the owner has saved would still win. Nothing of this exists in OpenCompany yet.
