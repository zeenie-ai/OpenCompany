# OpenCompany account (sign in from the app)

An install can be signed in to its owner's opencompany.sh account from the app. Login on the **OpenCompany** card in Connectors opens the site in the browser, the owner approves there, and the install receives an app token of its own. Nothing is pasted. The accounts service behind opencompany.sh signs people in; OpenCompany only links the install to the account.

**Status:** OpenCompany's side is `server/services/account/`, covered by `server/tests/credentials/test_account_link.py`. The card is off by default. The accounts service's routes are built in its own repository (zeenie-services; its CONTRACT.md, section "Sign in from the app") and are not deployed. The approval page is a separate piece of work in the website's repository. This side has run only against a fake of that contract, never against the service. Nothing in OpenCompany uses the link yet. It is the first step towards Google access without a Google client of the owner's own on every machine, and towards an install drawing on its account's AI credit without a pasted key.

## The flow

1. **Login.** The card sends `opencompany_account_oauth_login`. The handler builds the install's callback address from the address the app is open at (`http://127.0.0.1:<port>/api/account/callback` in the desktop app) and answers a URL on the accounts service: `/auth/app/start` with an S256 PKCE challenge, a state, the callback address and a display name for the install. The app opens it in the browser.
2. **Approval.** The accounts service checks the request and sends the browser to the site's `/connect/` page, where the owner, signed in on the site, approves or cancels. A request the service refuses is reported on that page and never sent to the address it named. The one-time code goes only to an address on this machine, or on the account's own hosted VM, at exactly `/api/account/callback`.
3. **Callback.** `GET /api/account/callback` receives the code and the state. A state this install did not issue, or one already used, is refused before anything is sent. Otherwise the code and the verifier are exchanged at `/auth/app/token` for the app token.
4. **Stored.** The token goes to the OAuth token store under `opencompany_account`, with the account's email and name, and the open cards are told (`credential.oauth.connected`). The card then reads "Connected as" and the email.

The verifier stays in the backend process until step 3, so the code in the redirect is worth nothing to anyone else who sees it. Cancel on the site comes back to the callback as `error=access_denied`, which shows the failure page and stores nothing.

## OpenCompany's side

- **Settings.** `OPENCOMPANY_ACCOUNT_ENABLED` (`account_enabled`, default `false`) lists the card, through `requires_setting` in `server/config/credential_providers.json`. `OPENCOMPANY_ACCOUNT_URL` (`account_url`) is the accounts service.
- **The card** has no fields and is `kind: "oauth"`, so both shells draw it with the shared `OAuthConnect` panel and no client code is specific to it. It is kept out of the AI category on purpose: the app counts a connected card there as a connected AI model.
- **Commands and route.** `services/account/handlers.py` and `services/account/router.py` are one call each to the shared OAuth lifecycle (`server/services/events/oauth_lifecycle.py`), which builds login, status, sign-out and the callback for the other OAuth cards. It gained three options for this: `requires_client_id=False` (a public client has no client ID to store first), `path_prefix` (the route is `/api/account/callback`) and `display_name` (the wording says "OpenCompany").
- **The client.** `AccountLink` in `services/account/link.py` holds the contract with the accounts service, in the method names the lifecycle reads: `generate_authorization_url`, `exchange_code`, `fetch_user_info`, `revoke_token`. An app token is not refreshed.
- **Status** (`opencompany_account_oauth_status`, the card's Refresh) asks `/auth/app/me`. A token the service no longer knows (removed on the site's dashboard, unused too long, or the account deleted) is dropped here and the cards are told. While the service cannot be reached, the token is kept and the card shows the error.
- **Sign-out** (`opencompany_account_logout`) revokes the token at the service and removes the local copy whatever the service answers.
- **What the install says about itself.** The kind of install and its operating system, such as "OpenCompany desktop (Windows)". No host name and no user name leave the machine.
- **The credential.** `OpenCompanyAccountCredential.resolve()` returns the token as `access_token`, for code that calls the accounts service on the account's behalf.
- `server/main.py` imports the package before it mounts the registered routers, at module level: the other service packages are imported in the lifespan, which is too late for a route.

## The accounts service's routes

| Call | Made by | Answer |
|---|---|---|
| `GET /auth/app/start` with `code_challenge`, `code_challenge_method=S256`, `state`, `redirect_uri`, `device` | the browser | a redirect to the site's `/connect/` page |
| `POST /auth/app/token` with `{"code", "code_verifier"}` | the backend | `{"token", "link", "user"}`, or `400` `invalid_grant` |
| `GET /auth/app/me` with the token as a Bearer token | the backend | `{"user": {"name", "email", "picture"}, "link"}`, or `401` `invalid_token` |
| `DELETE /auth/app/link` with the token as a Bearer token | the backend | `204` |

The reference is the accounts service's own CONTRACT.md, in the zeenie-services repository; this table was checked against it on 2026-12-19. `AccountLink` is the only code here that knows these routes. What the app relies on beyond the shapes above:

- **The callback address is compared exactly.** The service accepts `http://127.0.0.1` or `http://localhost` with any port, or `https://` and the account's own hosted VM, each followed by `/api/account/callback` and nothing else: lower case, no query, no trailing slash, and no port on a VM's. The app sends what `get_redirect_uri` builds from the address the request came in on.
- **The app token is good for these routes only.** The service's other routes ignore it, so a token taken from an install cannot touch the account's plan, credit or keys, and the service keeps only the token's hash.
- **The service decides the limits:** how long a sign-in request and its code last, when an unused link ends, and how many installs an account may hold. Its CONTRACT.md has the values. The app needs none of them: a refused code shows the failure page, and a link that has ended is dropped at the next status check.

## Limits

- Only an install opened at `127.0.0.1` or `localhost`, or on the account's own hosted VM, can sign in: the accounts service refuses every other callback address. A self-hosted install on its own domain cannot yet.
- On a hosted VM the callback must be the VM's public `https://` address. The app builds it from the address the request came in on, so whatever sits in front of the backend has to pass the public scheme and host through. This has not been tried on a VM.
- A sign-in in progress is held in memory (`OAuthStateStore`), as for the other OAuth cards, for ten minutes. One started before a backend restart has to be started again.
- Credentials are not separated per user ([Authentication](./authentication.md), Known Limitations), so an install has one account link whatever `AUTH_MODE` is.

## Turning it on

The three parts go live in this order, because each needs the one before it:

1. The accounts service, with its app sign-in routes.
2. The website's `/connect/` page.
3. The app: `OPENCOMPANY_ACCOUNT_ENABLED=true`, by changing the default in `.env.template` and `account_enabled` in `server/core/config.py` for a release, or in one install's own environment to try it.

Until the third step the card is not listed and nothing sends anyone to the first two.

## Planned next, not built

Google access on request. The accounts service would hold a Google client's secret and each account's Google refresh token, and hand the app short-lived access tokens when the app asks with its app token, one Google service at a time and only after the owner agrees on Google's own screen. The Google card would then work without a Google client of the owner's own, and a client the owner has saved would still win. Nothing of this exists in OpenCompany yet.
