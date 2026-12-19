# Usage-based pricing for OpenCompany: research report

Status: Historical
Date: 2026-12-14
Keep this file out of the public repository. It holds margin numbers, hosting security gaps and details of private services.

## How to read this

- Part 1 is the report: answers, design, numbers, order of work, open decisions.
- Part 2 is what the code says today, with file and line.
- Part 3 holds the eleven sets of web research notes. Every figure there has a source link and a date.

How it was made. On 2026-12-14 twelve read-only agents worked in parallel: five read the code (this repository and the sibling repositories `zeenie-services` and `disutopia-web`), seven researched the web. I then re-read the decisive items myself: the gateway runbook, its configuration and routing code, the usage recorder, the accounts service's plan and Dodo files, and the website's plan copy. A second, independent fetch re-checked six outside pages: Dodo's merchant acceptance page, LiteLLM's budget reservation, provider margin and pass-through pages, Google's Workspace quota and pricing page, and treg's terms. "Re-checked" below means one of those. The web agents' shared search allowance ran out partway through, so some later items rest on a single vendor page or are marked "from memory" in Part 3. Nothing here is legal or tax advice.

## 1. The short answers

**Can LLM APIs, other SaaS APIs and the cloud VMs all go through one common gateway?** One account, one balance and one key can cover all three. One piece of gateway software cannot. The practical shape is three services that OpenCompany runs, sharing the account and the balance:

| Service | State | What it carries |
|---|---|---|
| Model gateway (LiteLLM) | configured, not deployed from this checkout, operated by hand | model calls for 8 vendors, OpenAI speech and embeddings |
| Tool gateway | does not exist | resold search, speech, translation and scraping calls; brokered calls to the customer's own Google, Microsoft and X accounts; marketplace tools |
| Control plane (the accounts service) | accounts, plans and a VM provisioner exist, all switched off | the balance, top-ups, key issuing, hosted VM hours |

Of the 38 outside services the product calls today:

- About 21 are usage APIs with a key: ten model vendors and eleven others. A platform key can stand in for the customer's key where the vendor's terms allow a product to serve its own end users. That holds for the model vendors and for six of the others (Serper, Perplexity, Brave, Deepgram, probably DeepL, and ElevenLabs on its Scale plan). Apify needs written approval, Google Maps carries heavy conditions, TikHub's terms could not be read, TypeSafe was not researched, and residential proxies cannot be resold. DuckDuckGo has no API to resell.
- 15 are the customer's own accounts. The ones reached over plain HTTP (Google Workspace, Microsoft Graph, X, WhatsApp Business, Discord's REST calls) can be brokered and charged per call. The rest cannot pass through an HTTP gateway at all: vendor command-line tools that own their sign-in (GitHub, Cloudflare, Google Cloud, Stripe, Vercel, treg, Claude Code, Codex), held sockets (WhatsApp personal, Telegram polling, the Discord gateway), mail over IMAP, and AWS calls that are signed on the machine.
- Hosted VMs are not gateway traffic. The control plane starts and stops them, so it is the meter.

**Five findings that change the plan:**

1. **Dodo supports credits, but restricts some of what they would pay for.** Its credit billing sells "credit top-up packs ... or prepaid credit purchases" spent on "API calls, tokens, compute units". Its merchant acceptance page restricts "reselling AI APIs, datasets, or tools without clear rights or authorisation", "cloud compute credits ... or any product that provides users with persistent infrastructure", and multi-vendor platforms, reviewed case by case through `compliance@dodopayments.com` (re-checked). Resold model and tool usage, hosted VMs and the marketplace each need Dodo's written approval. Section 14 checks the rest of the rules.
2. **A 5 USD balance does not work with the gateway as it is configured.** LiteLLM holds the worst-case cost of a call before admitting it. OpenCompany sends the model's full output limit when Max Tokens is unset, so the hold is large, and the runbook records Gemini models refused on a 1 USD allowance. The fix is small and follows a pattern already in the code (section 5.4).
3. **At 5 USD the payment fee is 12 to 14 percent.** Dodo charges 4 percent plus 0.40 USD, and 1.5 percent more on non-US cards. A markup below about 16 percent loses money on a 5 USD top-up. One lost dispute costs about 35 USD.
4. **Provider terms allow a product whose users consume the model, and forbid reselling raw access or keys.** A gateway key that works in any OpenAI-compatible client looks like resale. New wholesale accounts also start in low usage tiers (Anthropic's first tier caps spend at 500 USD a month).
5. **From 2027 Google charges for Workspace API use and restricts agents.** From 2027-02-01 outside AI agents calling the REST APIs directly are held to the free tier's quotas and must use Google's MCP servers or its command-line tool. From 2027-04-01 the paid tier costs 0.10 to 0.50 USD per 1,000 requests, billed to the developer's Cloud account (re-checked). One-click Google sign-in through OpenCompany's own app therefore has a real cost per call, which supports the fee you chose.

**Recommended shape, in one paragraph.** Keep the balance in a ledger inside the accounts service, in dollars. Sell top-ups as one-time purchases (5 USD minimum; 10, 20 and 50 offered, none preselected above the minimum). Have the accounts service create each customer's gateway user and key when they sign in from the app, and keep the gateway's spending cap equal to what the ledger allows. Price model calls at the vendor's list price plus a stated 20 percent, resold tool calls at list plus 30 percent, brokered calls to the customer's own accounts at a flat 0.001 USD, and hosted VM hours at the hourly equivalent of today's monthly plans. Own keys stay free and untouched. Section 6 has the arithmetic behind those numbers.

**First steps:**

1. Write to Dodo's compliance team with the exact model and get an answer in writing (section 5.8 lists what to include and the fallbacks).
2. On the gateway's local test stack, measure the hold per route and model, and stop sending the model's full output limit on gateway routes.
3. Upgrade LiteLLM. The pinned 1.103.4 is outside the four supported minor lines, and 2026 saw two malicious releases and one exploited pre-authentication flaw.
4. Put the five questions in section 9.6 to a chartered accountant or lawyer.
5. Prepay the model vendors enough to climb their usage tiers before customers arrive.

## 2. Decisions this report builds on

Your answers during this session:

| Question | Answer |
|---|---|
| Who buys credits at launch | Gateway first, hosting later |
| How OpenCompany earns | A markup on each use |
| Seller | An Indian company |
| What "SaaS APIs through the gateway" covers | APIs OpenCompany resells, the customer's own accounts, and a tool marketplace |
| Top-up rail | Dodo Payments |
| How an install is linked to a balance | Sign in from the app |
| Own provider keys | Always free and unmetered |
| What routing the customer's own accounts should achieve | One-click sign-in, and a fee per call |
| Sandboxes | Only inside hosted VMs |
| Hosted VM billing | Hourly from credits |
| Marketplace | Resell an existing catalogue first, then OpenCompany's own |
| Balance rules already wanted | Auto-recharge |

Earlier decisions that still stand: one instance per owner, each with its own free Temporal; no shared cluster; every change to a hosted VM goes into the deployment logic.

## 3. What exists today

Part 2 has the detail. In brief:

**The model gateway** is stock LiteLLM Proxy 1.103.4 with no custom code. A person is added by hand, gets a monthly allowance (50 USD by default) that resets on the 1st, creates a key in LiteLLM's console and pastes it into Connectors. The app calls a vendor directly when the install has its own key for it, and uses the gateway only when it has none. All four environment files still hold placeholders, so the gateway is not deployed from this checkout.

**Usage records in the app** are two local tables of estimates. They have no owner id, no idempotency key and no provider request id. The recorders drop a row instead of raising. Many paid surfaces book nothing (chat-model nodes, vision, embeddings, Claude Code, Codex, Apify). These tables sit on the customer's machine in open-source code, so they cannot be the bill.

**The accounts service** (`zeenie-services`) has Google sign-in, personal keys that nothing uses, a Dodo Payments subscription flow for four monthly VM plans (20, 50, 100 and 200 USD), and a complete VM provisioner. Billing runs against Dodo's test host and the provisioner is switched off.

**What does not exist anywhere:** a balance, a ledger, a top-up product, code that creates gateway users or keys, usage flowing back from the gateway, and any link between a website account and an install.

**What the website promises** matters for pricing. The Free plan says "nothing is held back for a paid plan" and "No seats to count and no usage limits". Hosted plans say "bring your own model keys". Your answer that own keys stay free keeps those promises true. The privacy line "Employee data and encrypted credentials stay on your computer" will need a qualification once model calls and brokered account calls pass through OpenCompany's servers.

## 4. Can everything go through one gateway?

### 4.1 The split

| Kind of traffic | Count | Through a gateway? | How it is charged |
|---|---|---|---|
| Model calls | 10 cloud vendors; 8 served | Yes, live | LiteLLM's spend, against the balance |
| Other usage APIs with a key | about 11 vendors | Yes where terms allow; needs the tool gateway | a price per call, character, second or request |
| The customer's own accounts over HTTP | Google, Microsoft, X, WhatsApp Business, Discord REST | Can be brokered | a flat fee per call |
| The customer's own accounts by CLI, socket or signed SDK | about 10 | No | not charged; they stay as they are |
| Local compute (browser, code, shell) | all | Not applicable | free on the customer's machine; part of the VM hour when hosted |
| Hosted VMs | later | Not gateway traffic | hours counted by the control plane |
| Third-party paid tools | treg today | Through the tool gateway as a reseller | the seller's price plus a cut |

### 4.2 Model calls

This is the part that works. Gaps to close before selling credits:

- **Not served:** DeepSeek, Sarvam and OpenRouter (no price in the pinned list), Groq speech (billed at 0 USD by this LiteLLM version, and still callable directly through the `groq/*` wildcard), ElevenLabs and Deepgram (native formats).
- **Known billing defects in the pinned version:** a retried call on the native Gemini route is billed twice; an abandoned stream is billed for what it produced; Groq transcription is free to the caller.
- **Provider terms.** Every provider read allows a product whose end users consume the model and lets you charge for that product. None allows reselling raw access or keys. OpenAI: the customer "may not resell or lease access to its Account". Anthropic: no resale "except as expressly approved". The terms of xAI could not be read (the page refused automated access). Lower the risk by limiting gateway keys to OpenCompany installs in the gateway's own terms of use, by not documenting the gateway as a general API, and by asking for written approval where the terms offer it.
- **Usage tiers.** Vendor limits grow with what the account has bought. OpenAI: 5 USD bought unlocks 500 USD of usage a month, 100 USD unlocks 5,000. Gemini: 5 USD prepaid gives a 250 USD monthly cap, 100 USD gives 2,000. Anthropic's first tier caps spend at 500 USD a month. Every customer shares those caps, so buy early. Free allowances (Anthropic's free code-execution hours, Gemini's free search grounding) belong to the one account and cannot be promised to each customer.
- **Cost accuracy.** Cache writes cost 1.25 to 2.5 times the input price, long requests move to a higher price tier, server-side tools are billed per call, and some vendors bill a full response after the client aborts while LiteLLM books only the input. Nobody publishes how far gateway spend drifts from provider invoices. Reconcile against each provider's invoice monthly.

### 4.3 Resold usage APIs

**Terms.** The pattern that permits resale is the vendor's "customer application" clause: the platform's own product sits between vendor and customer, no customer receives a key, and the platform's terms pass the vendor's restrictions down.

| Vendor | One platform key? | Condition | List price seen 2026-12-14 |
|---|---|---|---|
| Serper | Yes, as far as its terms go | small vendor | 1.00 down to 0.30 USD per 1,000 queries |
| Perplexity | Yes | output shown inside your product. The Sonar chat-completions route ended 2026-09-27, which the `perplexitySearch` node may still call: check it | 5 USD per 1,000 searches |
| Brave Search | Yes | each end user "bound by a written agreement"; results stored only transiently; no AI training (re-checked by the agent) | 5 USD per 1,000 |
| OpenAI speech | Yes; live | no reselling account access or keys | whisper-1 0.006 USD a minute |
| Groq Whisper | Yes | this LiteLLM version bills it at 0 USD | 0.04 USD an hour |
| Deepgram | Yes | your product must add "material independent functionality"; Deepgram may train on content | 0.0043 USD a minute |
| DeepL | Probably | must name DeepL as the source; an "internal purposes" clause conflicts, so ask DeepL | not verified |
| Sarvam | Yes | no raw access; restrictions passed down | 20 to 30 INR per 10,000 characters |
| ElevenLabs | Only on its Scale plan (299 USD a month) or higher | OEM terms, with an agreement for each end user | 0.04 to 0.08 USD per 1,000 characters |
| X API | The platform's app pays X per use | no resale of content, no shared keys, no model training; posting as a customer needs that customer's sign-in | 0.005 USD per post read, 0.015 per post created |
| TikHub | Unknown | terms page did not load | 0.001 to 0.01 USD a request |
| Apify | Needs prior written approval | resale of platform features is barred without it | 0.13 to 0.20 USD per compute unit |
| Google Maps | Only inside the platform's own app | strict caching rules; use with a model only through Maps' own agent tools; the least certain of the group | Geocoding 5 USD per 1,000; Text Search 32 |
| Residential proxies | No | all five licences read forbid resale or need written permission | |
| DuckDuckGo | No | no web-search API; keep it as a free tool | |

**Mechanics.** LiteLLM can pass an arbitrary HTTP API through and charge a flat price per request, but checking the caller's key on such a route is an Enterprise feature (re-checked: `auth: boolean # Enable LiteLLM authentication (Enterprise)`). Without it the route is open to anyone. LiteLLM's Enterprise price is not published. The plain route is a small tool gateway of OpenCompany's own: one endpoint per vendor that checks the gateway key, reserves the most the call can cost, adds the vendor key, forwards the call, prices the result and debits the ledger. Outside research found no billing engine that blocks a call by itself, so the gate has to sit in this service either way.

**In the app,** the rule "own key first, else the gateway" already exists for model calls and is driven by data (`server/services/gateway/routing.py`). Extending it to tool plugins is a per-plugin change, because the shared `Connection.request` carries only five services. The three search plugins have hard-coded base URLs; speech and translate already take theirs from configuration; TikHub, Apify and Google Maps go through vendor SDKs and need a base-URL override or a plain REST path.

**Suggested order,** by how clear the terms are: Serper, Perplexity, Brave, Deepgram, then DeepL and ElevenLabs once confirmed, then Apify and TikHub with written approval.

### 4.4 The customer's own accounts: one-click sign-in and a fee per call

Today a customer who wants Gmail in OpenCompany creates their own Google developer app and pastes its id and secret; X works the same way. One-click sign-in means OpenCompany owns those apps. What that takes:

| Vendor | What OpenCompany must do | Cost and limits |
|---|---|---|
| Google Workspace | Pass Google's app verification. Scopes Google calls restricted (reading or changing Gmail, full Drive access) also need a security assessment by an approved lab every year once data is stored on or sent through a server | assessment cost not on Google's pages; about 500 to 15,000 USD or more a year (from memory, unverified). From 2027-04-01 usage above the free tier costs 0.10 to 0.50 USD per 1,000 requests, billed to OpenCompany. From 2027-02-01 agents must use Google's MCP servers or `gwscli` |
| Microsoft 365 | Publisher verification (free; needs a partner programme account) | terms bar reselling API access; one metered call exists |
| X | One developer app that pays per use | 0.005 USD per post read, 0.015 per post created; no white-label without approval |
| WhatsApp Business | Become a Tech Provider; each business still pays Meta itself. Only a Solution Partner credit line lets the platform invoice Meta's charges | AI-first providers are barred outside markets where Meta must allow them |
| Telegram, Discord | Nothing to broker | no API fee |

**A fee per call is only enforceable if OpenCompany's servers see the call.** The app is open source, so a fee counted on the customer's machine is a request, not a charge. That means the tool gateway holds the customer's refresh token and either forwards each call or issues the short-lived access token each call needs. Either way OpenCompany's servers can reach the customer's mail, which is exactly what triggers Google's yearly assessment for restricted scopes.

A workable path:

1. Start with scopes outside Google's restricted class, which need verification but no yearly assessment: sending mail and per-file Drive access, and (from memory, so check) Calendar, Tasks, Contacts and Sheets. Verification has no fee; it usually takes weeks (from memory).
2. Keep "bring your own developer app" exactly as it is, free, for everything including Gmail reading. This keeps the site's promise true.
3. Add restricted scopes to the brokered path when the yearly assessment is worth paying for.
4. Build the Google path on Google's MCP servers from the start, because the direct REST path is limited for agents from February 2027. This applies to the existing Google nodes too, whoever owns the developer app.

**Price.** Google's own charge will be 0.0001 to 0.0005 USD a request. Brokers charge more: Composio adds 0.0003 USD a call on top of vendor prices, Arcade charges 0.01, Merge 0.012, Nango 0.29 USD per connection. A flat 0.001 USD per brokered call covers Google's future charge with room for the assessment and is below every broker except Composio. For X, charge X's price plus the tool margin, since X bills OpenCompany. Section 14 changes this: the vendors' terms bar reselling access to their APIs, so the fee has to be for OpenCompany's own action, and WhatsApp Business calls cannot carry one at all.

**Data duties.** The brokered path puts customers' tokens and content on OpenCompany's servers. Google's Limited Use rules bar using that data to train models or passing it on. India's data protection rules take full effect on 2027-05-13. Make the brokered path opt-in, say plainly that OpenCompany holds the tokens, and change the website's privacy line.

### 4.5 What cannot pass through

Vendor CLIs (GitHub, Cloudflare, Google Cloud, Stripe, Vercel, treg, Claude Code, Codex) sign in by themselves and talk to their vendors directly. Held connections (the WhatsApp bridge, Telegram polling, the Discord gateway socket, the Android relay, `stripe listen`) are not request-and-response. AWS requests are signed on the machine. Mail uses IMAP and SMTP. Inbound webhooks arrive at the instance. Leave all of these alone; none has a per-call vendor fee OpenCompany could resell anyway.

## 5. The wallet

### 5.1 Where the balance lives

In the accounts service's PostgreSQL, as a ledger. The alternatives each fail on one point:

- **LiteLLM** has no wallet. It has spending caps. Its own guidance is that your product holds the balance and sets the cap: "LiteLLM reports the model cost; your billing system applies the markup."
- **Dodo's credit feature** deducts about once a minute, does not block at zero, and its documentation says not to rely on it for per-request access.
- **Billing engines** (Stripe's credit grants, Lago, Orb, Metronome, Polar) either settle at invoice time, charge for a real-time balance, or publish no latency. Stripe is invite-only in India.

A ledger is also the only place that can combine model spend, tool calls, brokered calls and VM hours into one balance.

### 5.2 The ledger

- Append-only entries with a signed integer amount. Use nano-dollars or micro-dollars, never cents: a 100-token call on a cheap model costs 0.000005 USD.
- Every entry carries a unique idempotency key from its source: Dodo's payment id, the tool gateway's call id, the VM interval's id. A webhook delivered twice then credits once.
- Kinds: top-up, model usage, tool usage, brokered call, VM time, refund, chargeback, adjustment, promotion.
- The balance is the sum, kept in a row updated in the same transaction.
- Round to cents only on screen and on receipts.

### 5.3 Enforcement for model calls

LiteLLM stays the meter and the gate for model calls. The accounts service creates one LiteLLM user per account with a `max_budget` and no `budget_duration`, so the budget never resets. Then:

- The cap is always set to "LiteLLM's recorded spend at the last read, plus the ledger balance". Setting a value, never adding to it, makes the update safe to repeat.
- A top-up raises the cap. A tool call, a brokered call or a VM hour lowers it by the same amount.
- Model spend between reads needs no update: LiteLLM already counts it against the cap in real time.
- A periodic read of each active user's spend posts the difference to the ledger as model usage. LiteLLM's spend logs (kept 90 days) give the itemised statement.

Two enforcement points then share one balance: LiteLLM for model calls, the tool gateway for everything else. A model call and a tool call racing each other can overshoot by one call.

### 5.4 Why 5 USD does not work today, and the fix

LiteLLM's hold, from its documentation (re-checked):

- "The hold prices the request's input tokens plus its output cap at the model's rates."
- The output cap is the largest limit the request sends. With none sent it is "16,384 output tokens, or ... the model's output limit when that is lower".
- "Input that LiteLLM cannot count is held at the model's input limit."
- With only part of the hold available, LiteLLM admits the call with a smaller hold, but fail-closed enforcement "refuses it instead". The gateway runs fail-closed.
- The hold "does not make a budget a hard ceiling".

What OpenCompany sends (`server/services/llm/config.py:307-328`, re-read): with Max Tokens unset, `resolve_max_tokens` returns the model's maximum output. Only OpenRouter is exempt, through `omit_default_max_tokens` in `server/config/llm_defaults.json:271`, added in November after OpenRouter held credit the same way.

The effect on a small balance, as arithmetic:

- A model with a 64,000-token output limit at 15 USD per million output tokens holds 0.96 USD per call before any input.
- A 128,000-token limit at 25 USD per million holds 3.20 USD.
- With no limit sent, the same models hold 0.25 and 0.41 USD.
- On a route where LiteLLM cannot count the input, the whole context window is held as well. That matches the runbook's note that Gemini models were refused on a 1 USD allowance, and Gemini is the gateway's default provider.

By this arithmetic the last one to three dollars of a 5 USD balance would be unusable for larger models today, and on a route that holds the whole context window some models would be refused outright.

Fixes, smallest first:

1. Send no default output limit on gateway routes, or a modest one. The flag and its code path exist.
2. On the local stack, find which routes cannot count input (start with the native Gemini route) and move those providers to a route that can. The OpenAI-format route already exists for the RLM agent.
3. When a call is refused because the hold does not fit, say "balance too low for this model" instead of the generic refusal.
4. Lower the parallel-request ceiling for small balances. Overshoot is bounded by the number of calls in flight.

Check two LiteLLM defects before trusting it with customers' money: a provider's reported cost is copied as dollars with no unit check (issue 35829, which recorded millions of dollars of phantom spend), and abandoned streamed `/responses` calls never release their hold (issue 52362, open). A sanity ceiling per request when posting spend to the ledger guards against the first.

### 5.5 Applying the markup

Three ways to add a margin to model calls:

| Way | How | Trade-off |
|---|---|---|
| A marked-up price list | The gateway already loads prices from a URL pinned to a commit. Generate a copy with every price multiplied by 1 plus the margin | Works on any LiteLLM version. Holds, caps, `/user/info` and the per-call cost header are all in customer prices, so the app's allowance display needs almost no change. LiteLLM no longer shows cost and price side by side |
| `cost_margin_config` | A LiteLLM setting: a percentage or fixed amount, global or per provider | Not marked Enterprise. The documentation does not say whether the margin counts toward budgets (re-checked: not stated). Test after the upgrade |
| In the ledger | LiteLLM records cost; the ledger multiplies | Most flexible, and LiteLLM's own advice. The cap must then be converted, and the app can no longer read the balance from the gateway |

Start with the price list. Publish the vendor's list price and the margin beside each other. Outside research shows the pattern customers trust is the vendor's price with a named platform percentage, and the pattern they resent is an invented credit unit with a hidden rate.

### 5.6 Signing in from the app

- The Connectors card for the gateway opens the website's Google sign-in and shows a short code. The panel already renders a link and code for CLI logins.
- The accounts service creates the LiteLLM user if needed, creates one key for this install, registers it with LiteLLM, and returns it.
- The app stores it as it stores the pasted key today.
- The balance and the top-up link come from the accounts service. `/user/info` remains a fallback.
- A hosted VM gets its key from the provisioner when it is created. Today no key is minted for a VM.
- One key per install lets a customer revoke a single machine from the website.

### 5.7 What the app shows

- The balance in dollars, where the allowance text is now.
- The exact charge per reply. LiteLLM returns each call's cost in the `x-litellm-response-cost` header, and the app already has a path for booking a provider's own charge (used for OpenRouter).
- A pause with a clear reason when the balance is empty. A `budget_exceeded` refusal already stops the run without retrying and pauses a deployed employee; the message needs rewording from "allowance for this month" to "balance".
- Low-balance warnings in Home's attention line.
- The existing spend limit per reply and monthly budget per employee, which are off by default. Consider turning them on for credit users, since the products praised in outside research ship with caps on.

### 5.8 Top-ups through Dodo, and the risk

Mechanically this is a small addition to what the accounts service has: a one-time product per amount, a checkout session carrying the account id, the existing signed-webhook handling, and a ledger credit keyed on Dodo's payment id. Refunds and disputes post reversing entries. Dodo adds the customer's sales tax or VAT at checkout, so the balance credited is the pre-tax amount.

**The risk is acceptance.** Credits themselves are a Dodo feature: its credit billing sells top-up packs drawn down by API calls and tokens. What needs approval is what the credits pay for. Quotes from Dodo's acceptance page (re-checked):

- Financial products: "anything involving stored value, lending, or managing funds".
- Software resale: "reselling AI APIs, datasets, or tools without clear rights or authorisation".
- Hosting: "cloud compute credits, bandwidth reselling, or any product that provides users with persistent infrastructure".
- Marketplaces: "selling on behalf of others, operating a multi-vendor platform, or taking funds and forwarding them elsewhere".
- Also listed: scraping tools and proxy tools.
- "SaaS & AI products" are welcomed, and restricted types are reviewed "on a case to case basis".

The hosting line may also touch the monthly VM plans already built on Dodo.

What to send Dodo: the balance is prepayment for OpenCompany's own service, usable only inside OpenCompany, never withdrawable or transferable; it pays for model and tool usage inside the product under each provider's customer-application terms; later it pays for hours of a hosted instance of the same product; later still for third-party tools that OpenCompany buys and resells under its own name. Ask for approval of each of the four in writing.

If Dodo declines:

| Route | Fee | Notes |
|---|---|---|
| Polar (merchant of record) | 5 percent plus 0.50 USD; 1.5 percent more on non-US cards | pays out to Indian companies through Stripe Connect Express with about 1 percent conversion; has a credits feature; its acceptance rules were not read |
| Creem (merchant of record) | 3.9 percent plus 0.40 USD | lists credit wallets; whether it pays out to India is unknown |
| Paddle (merchant of record) | 5 percent plus 0.50 USD | products under 10 USD need bespoke pricing |
| Razorpay, direct | about 3 percent plus GST, no fixed fee | cheapest at 5 USD; has RBI's cross-border licence; the company then owes foreign VAT itself, in the EU and UK from the first sale |

Stripe is invite-only in India, Stripe's merchant-of-record product is not offered there, and Lemon Squeezy closes on 2027-03-31.

### 5.9 Balance rules

**Auto-recharge (you want this).** The customer sets a threshold and an amount, with a cap on recharges per day and per month. Two constraints:

- Dodo documents no way to charge a saved card later for a chosen amount ("Auto Top-Up" appears only as a ledger label). Confirm before designing.
- Consumer law sets how it is switched on, disclosed and switched off: off by default, never a pre-ticked box, the customer picks threshold and amount, the terms beside the switch, a receipt for every charge, and the off switch on the same page (section 14.5).
- Indian-issued cards and UPI cannot be charged instantly. RBI's e-mandate rules require a one-time mandate and a notice at least 24 hours before each debit, with extra authentication above 15,000 INR. For those customers auto-recharge has to be forecast-based: warn when the balance will run out in about two days, and debit a day later. Hosted VM spend is predictable, so this fits hosting well.

**At zero (you did not choose an overdraft).** No new call starts once the balance is used up. A call already running finishes, because no gateway cuts a stream on a dollar balance, and cache writes can cost more than the hold. The small negative tail comes off the next top-up. OpenAI, Gemini and Mistral behave this way; Anthropic is the only large vendor that states a hard stop.

**Expiry (not chosen).** One year after purchase is the norm at OpenAI, Anthropic, Gemini and OpenRouter. Together and DeepSeek do not expire credits. For consumers, leave balances without expiry: German courts struck down the expiry of prepaid phone credit after 365 days (secondary reports), and California's gift-certificate law bans expiry if it reaches this kind of balance, which is unclear (section 14.5). Refund the balance when OpenCompany closes an account for any reason other than fraud. For business customers, a lapse after 12 months without activity, with notice, is common practice. India has no rule for a balance of this kind; its prepaid-instrument rules, used as a benchmark, expect at least 12 months and a warning. US unclaimed-property rules still need review.

**Starter credit (not chosen).** None at launch. Free credit is the main thing abusers farm, and Replicate reported that moving to prepaid "essentially solved" its fraud problem.

**Refunds.** The vendors say non-refundable "except where required by law". EU consumers can expect a refund of unused credit within 14 days: the EU's consumer authorities said on 2025-03-21 that refusing withdrawal for unused prepaid in-game currency within 14 days should be avoided (section 14.5). Dodo's pricing page says 1 USD per refund; its agreement says at least 30 USD, EUR or GBP for each refund or chargeback it is required to make (section 14.3).

**Wording.** Follow the labs: the balance is not a bank account or stored-value account, has no cash value, and cannot be transferred. Never call it a gift.

### 5.10 Fraud

Prepayment limits the loss on a leaked key to the balance. It does not stop a stolen card being used to top up and then disputed. Controls others use:

- Sign-in with Google before any purchase (exists).
- Card authentication on the first purchase.
- A low maximum balance and top-up size for new accounts, rising with account age and payment history. Groq, OpenAI and Gemini all grow limits this way.
- A cap on top-ups per day.
- Rate ceilings per key (the gateway has them: 120 requests a minute, 32 in parallel).

## 6. The numbers

### 6.1 What Dodo keeps

Fees: 4 percent plus 0.40 USD; 1.5 percent more on non-US cards; 0.5 percent more for subscriptions and usage billing, which one-time top-ups avoid; 1 USD per refund; 30 USD per dispute; 5 USD per payout under 1,000 USD and 25 USD per USD wire. Dodo's own agreement (last updated 2026-02-26) states a higher default, 5 percent plus 0.50 USD, and charges at least 30 USD, EUR or GBP (or INR 3,000) for each refund or chargeback it is required to make. Confirm the rate in the order form (section 14.3).

| Top-up | Fee, US card | Fee, non-US card |
|---|---|---|
| 5 USD | 0.60 (12.0%) | 0.68 (13.5%) |
| 10 USD | 0.80 (8.0%) | 0.95 (9.5%) |
| 20 USD | 1.20 (6.0%) | 1.50 (7.5%) |
| 50 USD | 2.40 (4.8%) | 3.15 (6.3%) |

### 6.2 What is left after the vendor and Dodo

The customer pays P, spends all of it, and each use is priced at vendor cost times 1 plus the markup. Non-US card. Not counted: disputes, refunds, payout fees, currency loss, fixed costs.

| Top-up | Markup 10% | Markup 20% | Markup 30% |
|---|---|---|---|
| 5 USD | -0.22 | +0.16 (3.2%) | +0.48 (9.6%) |
| 10 USD | -0.04 | +0.72 (7.2%) | +1.36 (13.6%) |
| 20 USD | +0.32 (1.6%) | +1.83 (9.2%) | +3.12 (15.6%) |
| 50 USD | +1.40 (2.8%) | +5.18 (10.4%) | +8.39 (16.8%) |

Break-even markup: 15.6 percent at 5 USD, 10.5 at 10, 8.1 at 20, 6.7 at 50.

### 6.3 What else eats the margin

- **Disputes.** One lost dispute on a spent 5 USD top-up costs about 35 USD: the 5 USD returned, the 30 USD fee, and vendor cost already paid. At a 20 percent markup that is the margin of about 220 clean 5 USD top-ups, or 19 clean 20 USD ones. Fraud controls matter more than a few points of markup.
- **Payouts.** Dodo no longer pays out in INR. At low volume a 25 USD wire fee is a large share of revenue, so let payouts accumulate.
- **Currency.** Revenue arrives in USD and vendor bills are in USD. Converting to INR and back loses 1.5 to 6 percent depending on the route. Keeping dollars in an exporter's foreign-currency account and paying vendors by wire loses 0.2 to 0.5 percent. Whether API bills count as permitted payments from that account is a question for the accountant.
- **GST on vendor bills.** Imported API and cloud services carry 18 percent GST under reverse charge, paid in cash and recovered later as an exporter's refund. That ties up about 18 percent of vendor cost as working capital.
- **Prepaying vendors.** The labs sell prepaid credit, so vendor cost is paid before customers pay.
- **Fixed cost of the gateway.** The Terraform declares two to ten Fargate tasks, Aurora and a replicated Redis for production. Sizes are module defaults that were not read. My own rough estimate from AWS list prices held in memory is about 200 USD a month at the smallest plausible sizes, before staging. At a 20 percent markup and 20 USD top-ups, that needs roughly 110 top-ups a month to cover. A single small machine running LiteLLM with its database and cache would cost a fraction of that while there are few customers.

### 6.4 Recommended prices

| Meter | Price | Why |
|---|---|---|
| Model calls | vendor list price plus 20 percent | the lowest round figure that clears Dodo's fee at every top-up size, including 5 USD on a non-US card |
| Resold tool calls | vendor list price plus 30 percent | the amounts are tiny (a search is half a cent), and vendor volume discounts and free tiers add margin |
| Brokered actions on the customer's own Google or Microsoft account | 0.001 USD an action | priced as OpenCompany's action, never as a resold API call (section 14) |
| X actions through OpenCompany's app | X's price plus 30 percent, once on X's Enterprise plan | X's pay-per-use plan is for a limited number of end users (section 14) |
| Hosted VM hours (later) | today's monthly plan divided by 730 | section 7 |
| Marketplace tools (later) | the seller's price plus 20 percent | Apify takes 20 percent, RapidAPI 25 |
| Own keys | free | your decision, and the site's promise |

Top-ups: 5 USD minimum, with 10, 20 and 50 offered and none preselected above the minimum; India's dark patterns guidelines make a nudged larger amount a risk (section 14.5). A 5 USD top-up roughly breaks even and works as a trial. If 5 USD top-ups turn out to dominate, the lever is a visible processing charge on small top-ups, as OpenRouter (5.5 percent, 0.80 USD minimum) and Cloudflare (5 percent) do. It has to apply to every payment method and be in the price shown before payment (section 14.2).

### 6.5 What comparable products charge

- **Routers and at-cost sellers:** OpenRouter 5.5 percent on top-ups; Kilo and Requesty about 5 percent; OpenCode 4.6 percent plus 0.31 USD; Vercel no markup but the buyer pays processing; Cloudflare 5 percent on credits.
- **Agent platforms closest to OpenCompany:** Sim (open source) charges 0.005 USD per run and its free plan runs only on the user's own keys. Gumloop bills models at cost plus 8 percent, 16 percent on the user's own keys, and 1.50 USD per active compute hour. Relevance AI bills models at cost and charges 80 USD per 1,000 actions.
- **Brokers and marketplaces:** Composio adds 0.0003 USD a call; Apify takes 20 percent; RapidAPI 25 percent.
- **Entry price:** 5 USD is the minimum at OpenAI, Anthropic and Gemini, and Railway's entry plan is 5 USD including 5 USD of usage.
- **What went badly elsewhere:** a meter appearing without warning (Cursor in 2025, GitHub Copilot in 2026), credits burned by retry loops (Lovable, Bolt, Manus), and bills with no cap (Replit).

A 20 percent markup is above the routers. Developers who compare will use their own keys, which are free here. Credits are for people who do not want to manage keys, and for them a published percentage with a cost shown per reply is the fair version of a markup.

## 7. Hosting, hourly from credits (later)

### 7.1 Today's plans as hourly rates

Raw cost is AWS us-east-1 on-demand plus gp3 disk, from the price note of 2026-12-02 in this folder. It leaves out the public address, data transfer and Cloudflare.

| Plan | Machine | USD a month | Raw AWS cost | Multiple | USD an hour | Hours 5 USD buys |
|---|---|---|---|---|---|---|
| Basic | t3.micro, 1 GiB, 10 GB | 20 | 8.39 | 2.4x | 0.027 | 182 (7.6 days) |
| Pro | t3.small, 2 GiB, 15 GB | 50 | 16.38 | 3.1x | 0.068 | 73 (3.0 days) |
| Max | t3.medium, 4 GiB, 30 GB | 100 | 32.77 | 3.1x | 0.137 | 36 (1.5 days) |
| Ultra | t3.large, 8 GiB, 50 GB | 200 | 64.74 | 3.1x | 0.274 | 18 (0.8 days) |

For comparison, sandbox and browser specialists charge 2 to 6 times AWS list, and platforms where hosting is one feature of something larger charge about list price. The existing plans sit in between.

### 7.2 What hourly billing means in practice

- **Five dollars is a trial for hosting.** A month of the smallest plan is 20 USD. Hosted customers will need auto-recharge or larger top-ups, and a minimum balance to start a VM, for example a day of runtime.
- **Most employees need the VM running all the time.** Schedules and mail polling live in the instance's own Temporal, and Telegram, Discord, personal WhatsApp and the Android relay hold connections open. All of them stop while the VM is off. Only employees started by an inbound webhook could survive a stop, and only if something outside woke the VM, which nothing does today. The cold start is 5 to 16 seconds. "On demand" therefore means the customer chooses when the VM runs and pays for those hours. Say so on the Start and Stop buttons.
- **A stopped VM still costs its disk:** 0.80 to 4.00 USD a month at cost for these sizes.
- **The meter is the control plane.** The provisioner makes every start and stop call, so it can post an entry per interval. Cloud billing data arrives a day or two late and cannot stop a prepaid balance at zero. Reconcile against it monthly.
- **At zero:** stop the VM, keep the disk for a stated period, warn, then delete. Railway deletes trial volumes after 30 days, Codespaces after 30 days stopped, and DigitalOcean after about two weeks.
- **A hard stop of the backend counts as a crash,** and the next start brings deployments back paused. The stop has to go through the backend's own shutdown.

### 7.3 Before selling hosting at all

- **Sandboxes are the VM (your choice).** Nothing in the app is isolated: shell, process and coding tools run as the same OS user as the backend. On a hosted VM they can reach the cloud's metadata service and probably see the instance's secret keys in their environment. A prompt-injected agent is the threat. Before hosting is sold: run agent tools as a separate low-privilege user or in a container, block the metadata service, keep secrets out of the inherited environment, and give the instance no cloud permissions.
- **A hosted VM should get a gateway key when it is created,** so hosted customers can use credits for models with no setup.
- **Dodo's hosting category** (section 5.8) may cover hosted instances, including today's monthly plans.
- **India's CERT-In directions** require cloud and VPS providers to keep validated customer identity records for five years. Whether a hosted app instance counts is a question for the lawyer.
- **The accounts service's own AWS account** is recorded in that repository's notes as due to close on 2027-05-09 unless upgraded. Not checked further.
- **Other providers.** The note of 2026-12-02 found Oracle about half AWS's price with billing paused while stopped, and Vultr and DigitalOcean cheaper for always-on but billed while off. This research added that only Fly Machines, Fly's Sprites, Railway and Koyeb wake on an inbound request with a persistent disk. The provisioner is built for AWS, so start there.

## 8. The marketplace: resell first, then your own

### 8.1 Reselling treg's catalogue

- **It is permitted.** treg's terms (updated 2026-11-20, re-checked): "Using the hosted treg.to API inside your own product - with your own billing layer and the pass-through attribution mechanics - is allowed; that is calling our API, not reselling it." What they forbid is redistributing treg's open-source software "as a competing hosted, managed, or embedded registry service". That is why the existing node drives treg's CLI with the customer's own sign-in.
- **How it would work.** The tool gateway calls treg's hosted API on OpenCompany's account, tags each call with the customer, and uses treg's per-call cost ceiling and tag budgets. The customer pays from OpenCompany's balance. The existing node keeps working for customers who have their own treg account.
- **Economics.** treg sells at the vendor's price with no markup and has no wholesale tier, so OpenCompany's cut is its own margin on top. treg's affiliate programme pays only when customers hold their own treg accounts.
- **Risks.** treg is in early access with "no uptime commitment and no support commitment", and no stated refund or expiry terms for balances. Each upstream provider's terms still apply to what treg returns.
- **Ask treg:** whether a platform account serving many end customers needs anything beyond the terms; and how its seller side works, since its API lists publishing a tool, setting a price and reading earnings. If treg pays sellers, a third party could list there and OpenCompany would never run payouts.

### 8.2 OpenCompany's own marketplace

Structure decides almost everything:

- **Reseller of record:** OpenCompany buys each tool call from the seller and resells it under its own name and price. OpenRouter, Hugging Face, treg and Poe work this way. Sellers are paid monthly as ordinary suppliers.
- **Agent:** OpenCompany collects for the seller and passes the money on. Apify, RapidAPI and the cloud marketplaces work this way.

For an Indian company the agent structure is mostly closed:

- Holding other merchants' money is payment aggregation under RBI's directions, which need authorisation and a net worth in crores of rupees.
- A balance that can pay third-party sellers directly becomes an authorised prepaid instrument, loadable only in INR, which cannot work for a dollar balance held by foreign customers.
- Stripe's cross-border payout products do not serve platforms based in India. Razorpay Route is a domestic split product.
- Dodo does not support multi-vendor platforms.

Reseller of record avoids all four if the substance matches: OpenCompany sets the price, issues the receipt and carries refunds. No RBI guidance on that structure was found, so it is the first question for the lawyer. It also makes each payment to a foreign seller an import of services, with reverse-charge GST and withholding to work out.

What a marketplace needs beyond payments: a price declared per tool in a manifest, a ceiling the caller sets per call (treg's design, already supported by the node), rules for failed calls, review and takedown, seller identity checks and tax forms, and screens for self-dealing. Payouts need a minimum (10 to 100 USD is typical) because one 5 USD balance earns a seller about 3.33 USD.

### 8.3 Agent payment protocols

x402, Stripe's machine payments and Google's AP2 are not a base for the wallet. Real agent spending on x402 is small, Stripe's rails are in preview with a 0.50 USD card minimum, and AP2 is an authorisation layer. They may later serve as a way for the tool gateway to pay a few vendors per call.

## 9. Selling this from an Indian company

### 9.1 What Dodo covers

As merchant of record Dodo is the seller to the customer: it charges the card and collects and remits sales tax, VAT and GST worldwide. That is what its fee buys. An Indian company selling direct owes EU VAT from the first euro and UK VAT from the first pound, and US state sales tax once sales in a state pass about 100,000 USD.

The Indian routes are cheaper per top-up: Razorpay, Cashfree and PayU charge about 3 percent plus GST with no fixed fee, so about 4.75 to 4.84 USD of a 5 USD top-up reaches the bank against 4.33 to 4.40 through Dodo. The gap closes by 20 USD.

### 9.2 The balance under RBI's rules

Paragraph 2.1 of RBI's Master Directions on prepaid instruments (updated 2026-09-30): a balance usable only for the issuer's own goods and services, with no cash withdrawal, is a closed-system instrument and needs no authorisation. Keep the balance non-withdrawable, non-transferable and spendable only on OpenCompany's own service. Section 8.2 covers what changes with a marketplace.

### 9.3 Tax and foreign exchange, in brief

- **Exports:** sales to foreign customers, or to a foreign merchant of record, are zero-rated under a Letter of Undertaking when paid in convertible foreign exchange.
- **Indian customers:** a circular of 2024 treats vouchers as not a supply, taxing the service when used, but an advance for services is taxed on receipt. The cautious reading is 18 percent GST at each Indian top-up. If Dodo is the seller it handles this; confirm.
- **Vendor bills:** 18 percent GST under reverse charge, recovered by refund (section 6.3). Withholding on payments to foreign API vendors is argued case by case; collect each vendor's tax residency certificate.
- **Export proceeds:** under the 2026 export regulations services must be paid for within nine months of invoice. An exporter's foreign-currency account can hold dollars briefly to pay dollar bills.

### 9.4 Selling inside India later

UPI payments up to 2,000 INR carry no merchant fee, so a 400 to 450 INR top-up could be nearly free to collect. Dodo has dropped INR wallets and payouts. A second rail for Indian customers is a later option.

### 9.5 Data and logs

- CERT-In's directions require every company to keep system logs for a rolling 180 days, stored in India, and to report listed incidents within six hours.
- The data protection rules' main duties start on 2027-05-13: notice and consent, breach reports within 72 hours.
- Data pulled from a customer's Gmail includes other people's personal data. Rely on the account holder's consent, collect the minimum and keep it briefly.
- The e-commerce rules require published refund and cancellation terms and a grievance officer.

### 9.6 Five questions for the accountant or lawyer

1. Does a reseller-of-record structure keep the balance a closed-system instrument, and keep OpenCompany an ordinary merchant under the payment aggregator directions?
2. Is an Indian top-up an advance (GST on receipt) or a voucher (GST when used) after October 2025? What is the fastest way to recover the 18 percent reverse-charge GST?
3. What must be withheld on payments to foreign API vendors and marketplace sellers, and which forms apply to card and to wire payments?
4. Can dollar payouts be held in an exporter's foreign-currency account to pay dollar vendor bills? What are the export-declaration and nine-month duties?
5. Which route costs and risks least at this size: direct sales with the company's own EU, UK and US registrations, a merchant of record, or a foreign subsidiary?

## 10. Risks

| Risk | Why it matters | What reduces it |
|---|---|---|
| Dodo declines the model | the chosen rail cannot be used | ask first; fallbacks in 5.8 |
| A provider treats the gateway as resale | loss of the wholesale account | keys limited to the product; written approval; no public API documentation |
| LiteLLM supply chain | the gateway holds every vendor key and the meter. 2026: backdoored PyPI releases in March, an exploited pre-authentication SQL injection in April, a malicious release and Docker tags in October | pin versions and image digests (CI already verifies image signatures); upgrade on a schedule; keep the master key out of reach |
| LiteLLM miscounts | customers overcharged, or OpenCompany undercharged | sanity ceiling per request; monthly reconciliation with provider invoices; keep the contract tests |
| Stolen-card top-ups | about 35 USD lost per disputed 5 USD top-up | limits that grow with account age; card authentication |
| Vendor tier caps | the whole customer base stalls at a few hundred dollars a month | prepay early; request higher tiers |
| A meter that surprises customers | the backlash seen at Cursor and Copilot | publish prices; show cost per reply; caps on by default; warn before the balance runs out |
| Google's 2027 changes | Google nodes limited to free-tier quotas for agents | move to Google's MCP servers |
| Hosted instances without isolation | a prompt-injected agent reads the instance's secrets | section 7.3 |
| treg's early-access status | the resold catalogue can go down or change | keep it optional; keep the customer's-own-account path |
| The gateway is a single point | no fallback when it is unreachable, one region | own keys always work; status shown in the app |

## 11. Order of work

**Before building**

1. Dodo's written answer on credits, hosted instances and the marketplace.
2. Provider questions: Anthropic's approval wording; usage tiers at each vendor.
3. The five questions in 9.6.
4. Gateway tests on the local stack: the hold per route and model with and without an output limit; the margin setting; the per-call cost header.
5. Decide the gateway's first footprint (the full AWS module, or one small machine).

**Phase 1: credits for model calls**

1. Ledger tables and the top-up product in the accounts service; webhook to ledger; refunds and disputes.
2. LiteLLM user and key issuing from the accounts service; the cap kept in step with the ledger.
3. Sign in from the app; balance and top-up link in the Connectors card; a key for hosted VMs.
4. The marked-up price list and a public price page.
5. In the app: no default output limit on gateway routes; the gateway's charge booked on each reply; the "balance empty" pause and warnings.
6. LiteLLM upgrade to a supported line.
7. Limits for new accounts; terms, refund and privacy wording; website copy.

**Phase 2: resold tool APIs.** The tool gateway with reserve-then-settle; the "own key first, else the gateway" rule extended to the search plugins, then speech and translation.

**Phase 3: brokered sign-in.** OpenCompany's Google, Microsoft and X apps; the token store; the Google path on Google's MCP servers; a fee per call.

**Phase 4: hosted VMs by the hour.** Isolation and secrets first (7.3); hourly entries from the provisioner; stop at zero with a retention period; auto-recharge.

**Phase 5: marketplace.** treg through the tool gateway; then a seller programme as reseller of record once the lawyer has answered.

## 12. Open decisions

For you:

1. The margins in 6.4: 20 percent on models, 30 on tools, 0.001 USD on brokered calls.
2. Whether a 5 USD top-up may roughly break even, or carries a visible processing charge.
3. Expiry and refund wording (5.9).
4. Whether to pay for Google's yearly assessment, or keep Gmail reading on the customer's own developer app for now.
5. The gateway's first footprint.
6. Whether hosted plans move fully to hourly billing or the monthly plans remain beside it for customers who prefer a fixed price.

For others:

- Dodo: approval of the four uses; whether it can charge a saved card later for auto-recharge.
- Vendors: Anthropic (resale approval), Apify (written approval), ElevenLabs (Scale plan), DeepL (the "internal purposes" clause), TikHub (terms), treg (platform use and its seller side).
- Accountant and lawyer: section 9.6, plus the CERT-In identity-record duty for hosting.

## 13. What was not verified

- Whether Dodo onboards the model as described, and whether it charges saved cards on demand.
- Whether LiteLLM's provider margin counts toward budgets; whether its customer surcharge needs an Enterprise licence.
- Which gateway routes cannot count input; the README's Gemini refusals were not reproduced.
- The gateway's AWS sizes and so its monthly cost; whether it has ever been applied.
- The cost of Google's security assessment; current Google Maps terms; DeepL prices; TikHub's terms; xAI's current terms.
- Whether the `perplexitySearch` node still works after Perplexity ended its Sonar chat-completions route.
- Indian points marked "from memory" in Part 3: GST statutory text, withholding section numbers, corporate-card currency markups.
- US card rates at Stripe (its pricing page served the India version).
- Anything about how many customers would pay; no vendor publishes the share of users who buy credits.

## 14. Does the credit model break any rule?

Checked later on 2026-12-14. Five more agents read the governing texts themselves: the model vendors' terms, Dodo's agreement and credit billing pages, the developer terms of Google, Microsoft, X and Meta, LiteLLM's licence, and the EU's consumer pages. I read the website's privacy policy and terms in the `disutopia-web` repository. A sixth agent then checked consumer law on auto-recharge, refunds and expiry: section 14.5, with its notes as Notes K in Part 3. On 2026-12-19 three more agents checked a balance the customer loads by hand, with no auto-recharge: section 14.6, with Notes L, M and N. Nothing here is legal advice.

### 14.1 Fine as designed

- **A prepaid balance spent only on OpenCompany's own service.** Dodo's credit billing is built for it: "One-time credit products are ideal for credit top-up packs, promotional bundles, or prepaid credit purchases", deducted for "API calls, tokens, compute units, or any custom metric".
- **India:** a balance usable only for the issuer's own goods and services, with no cash withdrawal, is a closed-system instrument and needs no RBI authorisation (PPI Master Directions, paragraph 2.1).
- **United States:** closed-loop prepaid access is excluded from FinCEN's prepaid access rules, and a reloadable balance that is not marketed as a gift falls outside the federal gift card rules (12 CFR 1005.20). Both were read earlier the same day.
- **A markup on each use.** No rule found forbids it, as long as prices are shown before use.
- **LiteLLM's licence:** everything outside `litellm/enterprise/` is MIT, which allows commercial use with its notices kept.
- **treg:** its terms (2026-11-20) allow "Using the hosted treg.to API inside your own product - with your own billing layer".
- **Own keys staying free** keeps the website's Free plan copy true.

### 14.2 What the design as written would break

| Part of the design | Rule (date) | What it says | What fixes it |
|---|---|---|---|
| Model usage sold on gateway keys that work in any OpenAI-, Anthropic- or Gemini-compatible client | Google Cloud terms 3.3(c) and 1.1 (2026-03-24) | Customer "will not, and will not allow End Users to" "sell, resell, sublicense, transfer, or distribute any or all of the Services"; integration is allowed into "any Customer Application that has material value independent of the Services"; no exception | Gemini on credits only for calls OpenCompany's app makes, with keys limited to that use; or a Google Cloud partner or reseller agreement; or no Gemini on credits (it is the gateway's default model today) |
| same | Anthropic commercial terms D.4 (effective 2025-06-17) | may not "resell the Services" except "as expressly approved by Anthropic"; A.1 allows powering "products and services Customer makes available to its own customers and end users" | written approval for the gateway; keys limited to the app |
| same | Groq 6.3(c) (2026-06-22); Moonshot 3.2(6) (2026-07-30); Cerebras terms of use (2024-08-27) | resale only "as expressly approved" (Groq) or with "authorization" (Moonshot); Cerebras bars resale and needs "prior written consent" for any key transfer | approval from each, or leave them off credits |
| same | OpenAI services agreement 3.1 and 3.3(g) (effective 2026-01-01); Mistral 2.1 and 2.2 (2026-09-25) | both allow serving end users through your product; OpenAI bars reselling "access to its Account" and trading API keys; Mistral requires its restrictions passed to end users | keys limited to the app; the vendors' policies in OpenCompany's terms |
| A fee per call on WhatsApp Business calls relayed through OpenCompany | Meta's WhatsApp Business terms 4.1(c) and 4.1(h) (2026-09-23) | may not "distribute, sell, resell, or rent the WhatsApp Business Platform to third parties", nor "create APIs that function substantially the same as our WhatsApp Business Platform and offer them for use by third parties" | no fee and no relay: each business keeps its own account and retains OpenCompany as its Solution Provider (4.7: a business "may retain an AI Provider as your Solution Provider") |
| A fee per call on X calls | X developer agreement III.A(d), III.A(e), III.L and III.M (2026-04-27) | no providing access "to any third party"; no use "on a service bureau, rental or managed services basis"; pay-per-use is for "applications with a limited number of end-users", beyond that "an Enterprise plan" | price OpenCompany's action, never X access; X's Enterprise plan before many customers use it |
| A fee per call on Microsoft Graph calls | Microsoft APIs terms 3(b)(14) (October 2025) | may not "Redistribute or resell, or sublicense access to, the Microsoft APIs, any data obtained using the Microsoft APIs" | price OpenCompany's action; 3(a) lets customers use "your integration of the Microsoft APIs within your Application" |
| A relay that forwards Google Workspace calls for installs | Google APIs terms 4.a.1 and 4.b.1 (2021-11-09) | may not "Sublicense an API for use by a third party", so "you will not create an API Client that functions substantially the same as the APIs and offer it for use by third parties"; "Developer credentials may not be embedded in open source projects" | the server performs OpenCompany's own actions and never exposes a Google-shaped API; OpenCompany's client secret stays on its servers |
| Gemini on the gateway for anyone under 18 | Google Cloud service terms §20(d) (2026-04-02) | generative AI may not be used in a Customer Application "directed towards or is likely to be accessed by individuals under the age of 18" | an 18+ condition in the terms for gateway use |
| A card fee on small top-ups | EU consumer rules (Your Europe, last checked 2026-01-27) | "Traders in the EU are not allowed to charge you extra for using your credit or debit card." | no card-specific fee; any top-up fee applies to every payment method and is in the price shown before payment |
| "Credits are non-refundable" | EU right of withdrawal (Your Europe, last checked 2026-04-28) | 14 days for services; lost only for "fully delivered services" after the consumer "expressly agreed to start immediately", "acknowledging you would lose the right of withdrawal" | "except where the law requires"; refund unused credit to EU consumers who withdraw within 14 days |
| The balance paying marketplace sellers directly | RBI PPI paragraph 2.1; Dodo acceptance page, marketplaces | closed-system only for the issuer's own goods and services; Dodo does not support "selling on behalf of others, operating a multi-vendor platform, or taking funds and forwarding them elsewhere" | OpenCompany buys each tool call and resells it in its own name |
| Hosted VM hours sold through Dodo | Dodo acceptance page, hosting | "cloud compute credits, bandwidth reselling, or any product that provides users with persistent infrastructure" | Dodo's written approval first; this may also cover the monthly VM plans already built |
| The website's own pages | `disutopia-web/src/app/privacy/page.tsx:26, 119`; `disutopia-web/src/app/terms/page.tsx:30, 36` | "what your AI employees read, write and do stays there and does not reach us"; "We get no access to your Google data and keep no token that could read it"; "You bring your own AI provider accounts ... Their charges and their terms are between you and them"; "the terms for payment will be added here before they are" | rewrite both before selling. The first sentence is already inaccurate for anyone using the gateway, if it is live |

The common thread in the vendor rows: every vendor allows serving your own users through your own product, and none allows selling raw access. The deciding fact is that every gateway key works as a general model API today, and the app is open source, so no technical lock is complete. What vendors would look at is the limited routes and models, the terms that bind the keys to OpenCompany, the per-user identifiers on calls, and written approval where their terms offer it. xAI's terms could not be read (HTTP 403); its API documentation tells anyone who "run[s] a gateway or platform that routes many end users through one API key" to send a per-user identifier, so it expects such gateways.

### 14.3 Needed before the first top-up

- **Terms of service:** payment and refund terms; EU withdrawal information; gateway keys only for use inside OpenCompany; 18 and over; the vendors' usage policies passed to users (OpenAI 3.3, Anthropic D.2, Google Cloud 3.1, Mistral 2.2, Moonshot section 3); Anthropic's D.3 notice that factual claims in outputs need checking (the current "AI models make mistakes" sentence may cover it).
- **Privacy policy:** the gateway as a recipient of prompts and replies, in the United States; the model vendors; Dodo; and, with one-click sign-in, the tokens held for customers' accounts.
- **Dodo's agreement (2026-02-26):** its default fee is "5% of the SRP plus USD 50 cents", above the pricing page's 4 percent plus 0.40 USD, which is 15 percent of a 5 USD top-up; each refund or chargeback it is required to make costs at least 30 USD, EUR or GBP, or INR 3,000; it may end the contract above a 0.5 percent monthly refund, cancellation or chargeback rate; and the merchant "shall not issue any invoice or make any demand for payment to any Buyer". With EU withdrawal rights on 5 USD top-ups, these terms need negotiating.
- **Auto-recharge:** Dodo documents no way to charge a saved card later ("Auto Top-Up" appears only as a ledger label), so confirm with Dodo. Indian-issued cards need an e-mandate and a notice at least 24 hours before each debit. Section 14.5 sets out what consumer law and the card networks require of it.
- **India:** a grievance officer and a published refund and cancellation policy under the 2020 e-commerce rules. CERT-In's 2022 directions ask for 180 days of system logs kept in India, while the gateway keeps spend logs for 90 days in the US; ask whether the gateway's logs fall under them.
- **GST counterparty:** Dodo's agreement names Dodo Payments Inc., Dodope Payments Limited and Sarvapanchhi Technologies Private Limited, without saying which one buys from the merchant. If an Indian entity buys, the sale is not an export and carries 18 percent GST. Ask Dodo and the accountant.

### 14.4 Corrections to earlier sections

- Section 1, finding 1, and section 5.8 first overstated Dodo's rules: credits are a Dodo feature. What needs approval is resold AI usage (which turns on the vendor terms in 14.2), hosting and the marketplace. Both are corrected above.
- Sections 4.4 and 6.4: a fee for each brokered vendor call conflicts with the WhatsApp, X, Microsoft and Google terms in 14.2. Price OpenCompany's action instead, and leave WhatsApp Business out. Both are amended above.
- Section 6.1: Dodo's contract fee may be 5 percent plus 0.50 USD. Noted above.

- Sections 1, 5.9 and 6.4: the preselected 20 USD amount and a 12-month lapse for consumer balances are withdrawn (section 14.5).

### 14.5 Auto-recharge, refunds and expiry under consumer law

From the sixth agent; its notes are Notes K in Part 3. India's 2023 dark patterns guidelines and 2020 e-commerce rules were read in the official gazette. The EU and UK statute texts would not load, so those points come from memory, checked against German law and the UK government's guidance. Mastercard's rule text and the German judgments come from secondary sources.

Almost everywhere checked, an automatic top-up is treated as a recurring charge:

| Where | Rule | What it means here |
|---|---|---|
| India | Dark patterns guidelines (2023): "SaaS billing" includes "silent recurring transactions whereby the user's account is debited without being notified"; "basket sneaking" includes "automatic addition of paid ancillary services with a pre-ticked box"; "subscription trap" includes a cancellation that is hidden or complex. E-commerce rules (2020): rule 4(9) bars recording consent "in the form of pre-ticked checkboxes"; rule 7(1) asks for "the procedure to cancel regular payments", fees, chargeback options and the total price in one figure including tax | off by default, a notice for every charge, the off switch as easy as the on switch, no nudged amounts |
| India, from 2027-01-01 | Amended e-commerce rules (government release of 2026-09-10; rule 4(15) read on 2026-12-19 in a reproduction of the gazette text, section 14.6) | a yearly dark-pattern self-audit with a certificate shown on the site; link-up with the National Consumer Helpline |
| United States | The Restore Online Shoppers' Confidence Act: a top-up triggered by a low balance fits its "negative option feature". The FTC's 2021 policy statement: disclosures next to the consent, "A 'pre-checked box' does not constitute affirmative consent", name the entity that bills, cancelling as easy as signing up. The FTC's 2024 click-to-cancel rule was vacated on 2025-07-08 | the material terms before the card details, express consent, a simple way to stop |
| California | Automatic renewal law: an automatic top-up is probably a "continuous service" | the terms beside the consent, express consent, a confirmation the customer keeps, consent records for three years, cancellation online |
| United Kingdom, from 2027-01-01 | New rules for subscription contracts (government guidance of 2026-12-10); the top-up probably counts | the key terms in the checkout flow, a reminder about every six months, exit online, a confirmation within 24 hours, a 14-day cooling-off period; penalties up to 300,000 GBP or 10 percent of global turnover |
| Card networks | Visa's stored-credential guide gives "account auto-top up" as its example of an unscheduled charge started by the merchant. The agreement with the cardholder must cover the "Transaction amount or how it will be calculated" and the "event (unscheduled) that will prompt the transaction". Mastercard: the cardholder must "expressly authorize" storage | Dodo must support and flag these charges; it documents no such feature yet |

Refunds and expiry:

- **European Union:** consumers can withdraw within 14 days from a service that is not yet fully performed. The EU's consumer authorities said on 2025-03-21 that prepaid in-game currency "is not digital content" and that refusing withdrawal for unused currency within 14 days should be avoided. If the withdrawal information is missing, the period runs about 12 months longer (from memory). German courts struck down the expiry of prepaid phone credit after 365 days and its forfeiture when the contract ended (secondary reports).
- **United States:** the federal gift card rules exclude a reloadable balance that is not marketed as a gift; marketing it as a gift even occasionally brings it in. California's gift-certificate law bans expiry and fees and makes balances under 15 USD cashable from 2026-04-01; whether it reaches this kind of balance is unclear. Dormant balances of US customers may become claimable by their state (from memory).
- **Marketplace:** in the EU, a balance that pays third-party sellers becomes electronic money or a payment service, unless OpenCompany truly resells or a licensed payment provider carries the money.

What keeps the design within these rules (the agent's checklist; a lawyer to confirm):

1. Auto-recharge off by default, switched on in its own step after a purchase, never through a pre-ticked box at checkout. The customer picks the threshold and the amount; any default is the minimum; an optional monthly cap.
2. Beside the switch: the amount, the card's last four digits, the trigger, "until you turn this off", that Dodo charges on OpenCompany's behalf, how to turn it off, and the refund policy. A button that says what it does.
3. A record of each consent (time, wording version, address), kept at least three years after the arrangement ends.
4. A confirmation email; a receipt for every charge; the 24-hour notice for Indian cards; for UK consumers, a reminder at least every six months.
5. The off switch on the same page as the on switch, working at once. Stop after a declined charge and ask the customer.
6. All-in top-up prices; per-use prices shown before use; no card fee; no "at cost" claim.
7. Refund unused credit on request within 14 days of each top-up, simplest offered worldwide. Refund the balance when OpenCompany closes an account for any reason other than fraud. No expiry and no dormancy fees for consumer balances.
8. Never sell or describe credits as a gift.

For the lawyer, beside section 9.6: whether the automatic top-up is a negative option (United States), a continuous service (California) and a subscription contract (United Kingdom); whether AI credits count as a service for withdrawal, and whether Dodo or OpenCompany owes the refund; whether an expiry or a no-refund clause survives in the EU, the UK, California and India; whether an Indian company is exposed to US unclaimed-property claims.

### 14.6 A balance the customer loads by hand (checked 2026-12-19)

The question: with no auto-recharge, where the customer loads credit by a one-time payment they start themselves, does the model still run into the dark-pattern rules? Three agents read the texts: India (Notes L), the EU and UK (Notes M) and the United States (Notes N). Read whole on 2026-12-19: India's 2023 guidelines in the regulator's own copy, the Consumer Protection Act sections in PRS India's copy of the gazette, the EU authorities' principles on in-game currencies, the EU's Digital Fairness Act proposal with its annexes, the FTC's 2022 staff report and its Genshin Impact complaint. The EU consumer rights directive would not load again, so its points stay from memory.

**The top-up itself breaks nothing found.**

- India: it matches none of the 13 practices in Annexure 1. Basket sneaking, subscription trap and SaaS billing each need an add-on the user did not choose, or a recurring charge.
- United States: the renewal law applies only to a "negative option feature", where "the customer's silence or failure to take an affirmative action" is read as acceptance (16 CFR 310.2(w)). A top-up confirmed each time has none. The FTC's virtual-currency cases rest on real cost hidden behind game currency; its Genshin Impact complaint says the company "could have transparently priced virtual goods". A dollar balance with dollar prices does that.
- EU and UK: no text read attacks a top-up in real money with a free choice of amount.
- Business buyers: India's Act excludes a person who "avails of such service for any commercial purpose" (s.2(7), read).

**The model is not cleared as a whole.** India's clause 4 bans "any dark pattern practice" under the general definition, and Annexure 1 says its entries "provide only guidance". Each screen and term is judged on its own, and the choices still open decide the outcome:

| Choice | Text | What keeps it clean |
|---|---|---|
| "Credits are non-refundable" | India: an unfair contract includes "imposing on the consumer any unreasonable charge, obligation or condition which puts such consumer to disadvantage" (s.2(46)(vi)); rule 7(4) bars refusing a refund for a deficient service; the National Commission called a no-refund membership clause "one-sided and unfair" (press report of 2026-11-10). EU: the authorities' principles list as a practice to avoid "Denying consumers' right to withdraw ... within 14 days for any in-game virtual currency that remains unused". California: a gift certificate under 15 USD is cashable (Civil Code 1749.5(b)(2)); the definition "includes gift cards and electronic gift cards" and has no gift element; no ruling found either way | Refund unused paid balance on request, to the original payment method; always refund failed calls |
| Expiry of unused balance | No text read bans it in India or the EU. California bans "An expiration date" on a gift certificate (the same open question). Washington: stored value is "presumed abandoned" three years after the last activity and passes to the state (RCW 63.30.090) | No expiry on paid balance; see the 365-day point below |
| Work stopping at zero | India, drip pricing (iv): "a user is prevented from availing a service which is already paid for unless something additional is purchased"; forced action, illustration (a): "prohibiting a user from continuing with the use of product or service for the consideration originally paid and contracted for, unless they upgrade for a higher rate or fees". EU proposal, Annex 1 item 57: "Creating the false impression that the consumer does not have any other option apart from the prominently featured option" | Estimate before a long task; pause and keep what was produced; "use my own key" as prominent as "top up"; no overdraft |
| Refunds paid as credit only | India: the regulator directed a ride-hailing company to give consumers the choice of a refund to the bank account or a coupon (press release title and summary only); rule 4(10). EU: the same means of payment (directive Article 13(1), from memory). US: the FTC's Epic order "bars Epic from blocking consumers from accessing their accounts for disputing unauthorized charges" | Refund to the card by default; credit only if the customer picks it; never restrict an account over a chargeback |
| "Free" | India, drip pricing (iii): "advertised as free without appropriate disclosure of the fact that the continuation of use requires in-app purchase". UK banned practice 23, and the EU's list as carried into the proposal (item 29): "Describing a product as 'gratis', 'free', 'without charge' or similar if the consumer has to pay anything other than the unavoidable cost of responding to the commercial practice". US: conditions "in close conjunction with the offer" (16 CFR 251.1) | "Free with your own AI keys (your provider bills you), or buy credit" beside every "free" |
| Amounts offered | India rule 4(9): no consent "in the form of pre-ticked checkboxes". FTC report: "Preselection". EU proposal item 55: defaults for "a different quantity of the product". The EU principles list "Denying consumers the possibility to choose the specific amount" | Nothing preselected above the minimum; equal weight; keep the custom amount |
| Per-use prices and the markup | No text requires showing the margin. India: drip pricing (i), and the right "to be informed about the quality, quantity, potency, purity, standard and price" (s.2(9)(ii)). Minnesota: disclose "the factors that determine the total price" and "that the total cost of the services may vary" (325D.44 subd. 1a(g)) | A published price list in dollars and a cost per run; never "at cost" or "vendor price" |
| A fee added at checkout | California's Attorney General: "if a business only accepts credit cards as a form of payment, then the credit card fee is mandatory", so it belongs in the advertised price; Massachusetts and Minnesota the same. UK guidance: drip pricing "is prohibited". India rule 7(1)(e). The FTC's fees rule covers only "Live-event tickets" and "Short-term lodging" | One price including tax and any fee |
| Bonus credit | India, false urgency, illustration (b): "falsely creating time-bound pressure to make a purchase". FTC report: "False Limited Time Message". India's new rule 4(13), if the bonus is framed as a price cut: show the lowest price of the prior 30 days | Real end dates; say what happens to bonus credit on a refund |
| Low-balance prompts | India, nagging: "repeated and persistent interactions ... to effectuate a transaction and make some commercial gains, unless specifically permitted by the user" | One notice per threshold, set by the customer, with an off switch |

The 5 USD minimum breaks no text by itself. All three agents gave the same strongest case against the model: a minimum far above the per-use price, no refunds, expiry and bonuses together profit from balances that go unused. Without the no-refund and expiry terms that case has little left.

**In the app today.**

- The out-of-allowance message already names the free path and lets the run resume: "Your OpenCompany allowance for this month is used up." with the hint "Ask your OpenCompany admin to raise it, or add your own key for this provider in Settings > Connectors, then resume." (`server/services/gateway/errors.py:20-38`).
- The model picker shows no price before a call: `client/src/components/ui/ModelMenu.tsx` has no price or cost text, and `get_chat_models` in `server/services/chat/choice.py` sends none.
- The gateway holds each call's worst case before admitting it (section 5.4; Part 2, A.6). A customer with a few dollars left can be refused on a large model and asked to top up, though the call would have cost cents. That leftover is paid-for service the customer cannot use without buying more, which is the drip pricing (iv) pattern. Cap the output to what the balance covers, or refund the remainder on request.

**New rules and dates.**

- **India, in force 2027-01-01:** rule 4(15), "Every e-commerce entity shall comply with the Guidelines for Prevention and Regulation of Dark Patterns, 2023 and also conduct yearly self-audit to ensure that its platform is free from dark patterns and a certificate to this effect shall be displayed prominently." Read in a reproduction of the gazette text and in the government's release; the official gazette PDF would not load. An e-commerce entity is "any person who owns, operates or manages digital or electronic facility or platform for electronic commerce", so the rule applies once credit is sold to consumers in India. A law firm's note (secondary) says no audit method, format or auditor is specified.
- **India, penalties (read):** the regulator may order a practice discontinued (s.20(c)); up to ten lakh rupees for a misleading advertisement (s.21); up to six months or twenty lakh rupees for ignoring a direction (s.88).
- **EU:** the Digital Fairness Act was proposed on 2026-11-11 (COM(2026) 1100 final). It is not law; it would apply 12 months after it enters into force. Article 14(1): a trader offering "paid-for virtual currencies" for "virtual items or other products" must show their "monetary value in the currency in which the consumer acquired the first virtual currency". A dollar balance with dollar prices already shows that. Charging in euros or pounds for a dollar balance, bonus credit, or "credits" as a unit each move the balance toward what the article regulates. Article 14(2) would switch paid virtual currencies off by default for minors.
- **Indian company law (secondary copies only):** under the Companies (Acceptance of Deposits) Rules 2014, rule 2(1)(c)(xii)(a), an advance for goods or services stays outside "deposit" if it is appropriated within 365 days. Commentators disagree on whether an unused advance converts automatically, and whether the rule reaches a balance sold through a merchant of record is a question for the accountant. If it does, a balance that never expires and is never refunded is the worst case. Refunding balances idle for about a year would satisfy this rule and the consumer rules together.

**Corrections to section 14.5 and Notes K.**

- Notes K read "SaaS billing" illustration (c) as a risk for expiring balances. That entry covers payments collected "on a recurring basis", so it is weak for a one-time top-up. The texts that apply to unused balance are in the table above.
- Notes K left the Digital Fairness Act unchecked (its item 13). It is now read, as above.
- The Commission notice C/2026/3601 mentioned in Notes K was not found anywhere. Treat that mention as unconfirmed.

**Not verified.**

- The EU consumer rights directive text (EUR-Lex returned empty pages again): the 14-day withdrawal and same-payment-method points are from memory, backed by the EU authorities' principles, which were read.
- The official gazette PDF of India's 2026 amendment; the regulator's refund-mode order; the National Commission's order (press reports only).
- Any court ruling on California's gift-certificate law and a balance bought for the buyer's own use.
- Whether selling through a merchant of record moves any of these duties to it.
- What has happened to the Digital Fairness Act since 2026-11-11.

---

# Part 2. Evidence from the code (read 2026-12-14)

Five read-only agents read the main repository and its sibling repositories on 2026-12-14. Paths are relative to the repository root unless a sibling repository is named. Line numbers are as the agents reported them. Items marked "(re-read)" I opened myself afterwards; the rest I did not re-read. "Not checked" is carried over from the agents.

## A. The gateway as built

### A.1 What it is

- Stock LiteLLM Proxy 1.103.4, deployed with BerriAI's Terraform module. The repository holds configuration, Terraform and tests only: "there is no custom gateway code" (`gateway/README.md:3`, re-read).
- Declared for AWS: ECS Fargate, Aurora PostgreSQL, ElastiCache Redis, an ALB, in us-east-1 (two zones), with staging and prod (`gateway/infra/terraform/main.tf:68-106`, `variables.tf:1-26`).
- Prod runs 2 to 10 gateway tasks and staging 1 to 3, scaling at 60 percent CPU (`envs/prod.tfvars:4-5`, `envs/staging.tfvars:4-5`). Task CPU and memory, the Aurora class and the cache node type are module defaults and were not checked.
- All four environment files still hold `REPLACE_WITH` placeholders. Whether anything has been applied was not checked.
- Secrets: eight vendor keys, a Slack webhook, a salt key and a master key, in AWS Secrets Manager, set by hand (`variables.tf:50-64`, `README.md:71-78`).

### A.2 People, keys and the allowance

| Fact | Where |
|---|---|
| A person is a LiteLLM internal user with a monthly USD allowance (`max_budget`, `budget_duration: 1mo`, reset on the 1st, UTC) | `gateway/README.md:16` (re-read) |
| New people default to 50 USD a month | `gateway/litellm/config.yaml:93-94` (re-read) |
| An operator creates the person by hand, in the console or with `POST /user/new`, then `POST /invitation/new`, and sends the link personally (email delivery is a LiteLLM Enterprise feature) | `gateway/README.md:100-104` (re-read) |
| The person creates one Default-type key per install and pastes it into Connectors | `gateway/README.md:17, 104` (re-read) |
| No application code calls LiteLLM's admin API (`/key/generate`, `/user/new`, `/customer/new`, `/budget/new`, `/team/new`); only the contract tests do | `gateway/tests/test_gateway_contract.py:180, 185` |
| The app shows "$X of $Y used · resets Mon D", read from `GET /user/info` with the key (`user_info.spend`, `max_budget`, `budget_reset_at`) | `server/services/gateway/allowance.py:19-62` (re-read) |
| A spent allowance is refused with error type `budget_exceeded` (HTTP 429 on 1.103.x, 402 from 1.104). The app classifies it as a billing stop, does not retry, and pauses a deployment-spawned run | `gateway/README.md:18`; `server/services/llm/protocol.py:1016-1020`; `server/services/gateway/errors.py:20-67` |
| The key is stored install-wide like any API key. It cannot be a 1Password reference, and distributed mode turns the gateway off | `server/services/gateway/credential.py:3-31`; `server/services/gateway/routing.py:50-57` (re-read) |

### A.3 What goes through it today

| Surface | Deciding line |
|---|---|
| Chat, agent loops, chat runs, employee setup, judgment's chat-model fallback | `server/services/llm/unifier.py:171`; `server/services/temporal/agent_activities.py:231-236, 1529-1533` |
| Translate through an LLM | `server/nodes/translate/_base.py:26-34` |
| Embeddings, OpenAI only | `server/services/memory/vector_store.py:428-438` |
| Speech and dictation, OpenAI only | `server/nodes/speech/_base.py:42-45` |
| Vision (OpenAI, Anthropic, Gemini SDKs) | `server/nodes/vision/vision_analyze/__init__.py:132-149` |
| RLM agent (OpenAI-format `/v1` with `openai_prefix`) | `server/services/rlm/service.py:117-123` |
| Claude Code, after its own login and the install's Anthropic key | `server/nodes/agent/claude_code_agent/_oauth.py:316-348` |

Served vendors: OpenAI, Anthropic, Gemini (on Vertex express mode), Groq, Cerebras, xAI, Moonshot, Mistral for chat; OpenAI for speech and embeddings (`gateway/README.md:25-31`, re-read).

Never through the gateway (`gateway/README.md:33`, re-read): OpenRouter, DeepSeek and Sarvam (no price in the list), Groq speech (1.103.4 bills it at 0 USD), ElevenLabs and Deepgram (native formats), "and every tool API (Brave, Serper, TikHub, Google Maps, Perplexity, DeepL, Apify and the rest). Those stay on each install's own keys." Also Codex, an embeddings endpoint override, and `fetch_models`.

### A.4 Own keys first

`server/services/gateway/routing.py` (re-read, whole file):

- `GatewayRouter.route` returns a route only when the gateway is enabled, the install is not in distributed mode, the provider has a `"gateway"` block in `server/config/llm_defaults.json`, and a gateway key is stored (lines 70-89).
- `key_or_route(ctx, credential_id, provider)` gives a plugin node the install's own key, and falls back to the gateway only when the own key is missing (lines 129-144). Speech and vision use it.
- With no global model set and no own keys, an install that has a gateway key uses the gateway's default provider and model (`gateway_default`, lines 116-126).
- Which providers are served is data. Adding one is a `"gateway"` block plus a wildcard in `gateway/litellm/config.yaml` (`gateway/README.md:35-39`).

### A.5 Metering and enforcement in the gateway

- Prices come from a pinned copy of LiteLLM's price list (`LITELLM_MODEL_COST_MAP_URL`). A model with no price is refused with HTTP 403 (`block_requests_for_models_without_pricing: true`, `gateway/litellm/config.yaml:100`, re-read).
- One price override exists: `gpt-4o-mini-tts` at `input_cost_per_token: 0.000075`, because the speech route returns no usage (`config.yaml:75-80`, re-read).
- "Budgets are checked before every call: LiteLLM reserves the worst-case cost in Redis, then settles the real cost" (`README.md:18`, re-read). Enforcement fails closed (`fail_closed_budget_enforcement: true`, `config.yaml:122`).
- Spend is written in batches every 60 seconds and spend logs are kept 90 days (`config.yaml:116-119`).
- Key ceilings: 120 requests a minute, 2 million tokens a minute, 32 parallel requests (`config.yaml:102-105`).
- Retries of a Temporal LLM step replay from a Redis cache at 0 USD (`README.md:21`; `server/services/gateway/attribution.py:72-86`).
- Attribution sent on each call: a session id (chat run, else execution, else Temporal workflow), tags (`source:`, `workflow:`, `user:`), and metadata with chat run, execution, workflow, node, employee job and user ids (`server/services/gateway/attribution.py:27-69`). LiteLLM stores them on the spend row.
- The app also writes its own usage row for a gateway call, priced from its own `server/config/pricing.json`, with no marker that the call went through the gateway (`server/services/temporal/agent_activities.py:697-710`).

### A.6 Known limits the runbook already records (`gateway/README.md:129-138`, re-read)

1. An abandoned stream is billed for what it produced.
2. "A small allowance refuses expensive models outright. LiteLLM reserves each call's worst case (the model's full context plus its maximum output) before admitting it, so an allowance below that refuses the model with `budget_exceeded`, even unspent. With $1, `gemini-3.5-flash`, `gemini-3.1-pro-preview` and `gemini-2.5-pro` were refused; the $50 default admits them."
3. Calls on the native Gemini route lose their per-call metadata and are not replayed from the cache, so a retried Gemini step is billed twice.
4. The `groq/*` wildcard lets a person call Groq Whisper directly, billed 0 USD to them.
5. Claude Code holds the gateway key in its process environment, where its own tools can read it.
6. "The open-source tier has no SSO beyond 5 users, no audit log, no automatic key rotation, and no route permissions for tool pass-through. Those need a LiteLLM Enterprise license."

Three contract tests are strict expected failures that pin LiteLLM gaps: Groq transcription billed at 0 USD, native Gemini metadata dropped, native Gemini retry not replayed (`gateway/tests/test_gateway_contract.py:441, 456, 469`).

### A.7 LiteLLM billing features the config does not use

Soft budgets, teams, end users or customers, tag budgets, pass-through endpoints, billing callbacks, margins. There is no margin setting in the configuration today.

## B. How the app records usage and cost

### B.1 The two tables (`server/models/database.py`)

| | `token_usage_metrics` (406-438) | `api_usage_metrics` (487-516) |
|---|---|---|
| Amounts | six integer token counts; `input_cost`, `output_cost`, `cache_cost`, `total_cost` as floats in USD | `resource_count` float, `cost` float in USD |
| Scope ids | `session_id`, `node_id`, `workflow_id`, `execution_id`, `chat_run_id`, `employee_job_id` | `session_id`, `node_id`, `workflow_id`, `chat_run_id`, `employee_job_id`, `service`, `operation`, `endpoint` |
| Owner or user id | none | none |
| Idempotency key, provider request id, uniqueness guard | none | none |
| Updates or deletes | none in code; no retention | none in code; no retention |

`UserSettings` holds `chat_run_spend_limit_usd` and `employee_monthly_budget_usd` on a single `user_id="default"` row (314-325).

### B.2 The recorders (`server/services/usage/recording.py`, re-read)

"A recorder never raises" (lines 3-7). A failed price lookup or a failed write is one warning in the log and the row is lost (98-99, 157-158). A provider's own charge, when passed as `cost`, replaces `total_cost` only (78-79).

### B.3 Who books usage

| Surface | Unit | Price source | Call site |
|---|---|---|---|
| Temporal agent LLM step | six token classes | `pricing.json`, or the provider's reported charge | `server/services/temporal/agent_activities.py:699-710` |
| In-process agent, only with a memory session | one row for the whole run | `pricing.json` | `server/services/ai.py:1524-1537`; `server/services/compaction.py:158` |
| Compaction summarizer | tokens | `pricing.json` or reported | `server/services/compaction.py:361-374` |
| Hire setup call | tokens, no workflow id | `pricing.json` or reported | `server/services/employees/setup.py:245-254` |
| Judgment (chat model) | tokens | `pricing.json` or reported | `server/nodes/judgment/_providers/llm.py:154-163` |
| Judgment (TypeSafe, OpenRouter) | per input token | 4.2e-8 USD, or `usage.cost` | `server/nodes/judgment/_providers/systemone.py:256-273` |
| X/Twitter | per request or per item | `pricing.json` | `server/nodes/twitter/_base.py:35` |
| Google Workspace, Microsoft Graph | per request, 0 USD | `pricing.json` | `server/nodes/google/_base.py:64`; `server/nodes/microsoft/_base.py:232` |
| Google Maps | per request | `pricing.json` | `server/nodes/location/_service.py:44` |
| Brave, Serper | per query | `pricing.json` | `server/nodes/search/brave_search/__init__.py:121`; `serper_search/__init__.py:118` |
| Perplexity | per request | the response's own cost, else a flat fee | `server/nodes/search/perplexity_search/__init__.py:130-138` |
| TikHub | 0.001 USD per successful request | `pricing.json` | `server/nodes/scraper/tikhub_action/_sdk.py:549` |
| treg | per call | treg's `charged_micro`, or `reserved_micro` for a task | `server/nodes/treg/treg_action.py:283-297, 485-489` |
| Speech (five vendors) | characters, seconds or minutes | `pricing.json` | `server/nodes/speech/_base.py:117-147` |
| Translate (DeepL, Sarvam) | characters | `pricing.json` | `server/nodes/translate/_base.py:62-87` |
| `proxyRequest` | GB of response body | the owner's `cost_per_gb` | `server/nodes/proxy/_usage.py:25` |

Paid surfaces that book nothing: standalone chat-model nodes; in-process agents without a memory session; LLM-backed translation; vision; embeddings; Claude Code, Codex and RLM agents (cost is computed or returned but never written); Apify; proxy traffic from the HTTP and scraper nodes; Pinecone; and every plugin whose only cost code is an `@Operation(cost=...)` tag, which nothing reads (37 files declare one).

### B.4 How an LLM call is priced (`server/services/pricing.py`)

- Priced: uncached input, output, cache read, cache write. Reasoning tokens are never priced separately. `Usage` has no audio or image fields.
- Lookup: exact model, prefix, substring, the model registry (OpenRouter and OpenAI-compatible only), the provider's default, then a global 1 USD and 5 USD per million tokens (143-182).
- An API action missing from `operation_map` costs 0 USD silently (331-333).
- Only OpenRouter supplies a reported charge. A failed call books nothing. A stopped stream books nothing, although the vendor bills what was produced.
- `pricing.json` has 14 LLM provider blocks, 87 named model rows and 21 API services. It is edited by hand or through `save_pricing_config`. Its own notes admit several mispricings. The cost is frozen on the row with no price version.

### B.5 Limits as built (`server/services/usage/limit.py`)

- A spend limit per reply and a monthly budget per employee, both off (0) by default.
- Both are checked only inside the Temporal LLM step, before each model call, by summing rows and then calling, with no reservation (`agent_activities.py:578-608`). Concurrent agents can each pass. A check that errors lets the step run.
- They cannot stop a tool call in flight, a paid tool call, a manual canvas run, or a workflow with no agent step.

### B.6 Time-based usage

Nothing that could bill compute is recorded for billing. What exists: `Execution.execution_time`, chat run start and finish times, team task timestamps, CLI agent wall-clock time (broadcast only), process start times (in memory), OpenTelemetry spans (console export only). The nearest hook is `BaseNode.execute`, which already opens a span and binds workflow, execution, chat run, employee job and user ids (`server/services/plugin/base.py:716-752`).

### B.7 What this means for billing

The local tables are an estimate for display. They live on the customer's machine in open-source code, carry no owner id, lose rows by design, and price from a hand-edited file. A bill has to be computed from what OpenCompany's own servers observe.

## C. Every outbound service, and where a gateway could sit

### C.1 Inventory

| # | Service | How the call is made | Credential | Base URL | Books usage | A gateway holding a platform key |
|---|---|---|---|---|---|---|
| 1 | LLM chat, ten cloud vendors | `ChatUnifier`, then the vendor SDK | owner key | `llm_defaults.json`, plus a per-provider proxy row | yes | yes; live for 8 vendors |
| 2 | OpenRouter | `ChatUnifier`; direct httpx for judgments | owner key | config | yes, reported cost | pass-through only; it is itself a reseller |
| 3 | Embeddings (OpenAI) | OpenAI SDK directly | owner key, else gateway | node parameter | no | yes; live |
| 4 | Vision | vendor SDKs directly | `key_or_route` | gateway route | no | yes; live |
| 5 | RLM agent | OpenAI-format library | owner key, else gateway | from the route | not checked | yes; live |
| 6 | Speech: OpenAI, Groq, ElevenLabs, Deepgram, Sarvam | direct httpx | owner key; OpenAI falls back to the gateway | `speech_defaults.json` | yes | yes; live for OpenAI only |
| 7 | Translate: DeepL, Sarvam, LLM | direct httpx | owner key | `translate_defaults.json` | yes | yes |
| 8 | Judgment: TypeSafe | direct httpx | owner key | `judgment_defaults.json` | yes | yes |
| 9 | Brave, Serper, Perplexity | the shared `Connection.request` | owner key | hard-coded | yes | yes; the easiest to move |
| 10 | DuckDuckGo | library | none | in the library | no | no key to hold |
| 11 | TikHub | vendor SDK | owner key | in the SDK | yes | yes |
| 12 | Apify | vendor SDK | owner token | SDK default | no | yes; billed in compute units |
| 13 | Google Maps | vendor SDK | key put into node parameters | SDK default | yes | partly; the static map URL carries the key in the node's output |
| 14 | Residential proxies | httpx `proxy=` | owner username and password | database template | only in `proxyRequest` | yes, as a proxy pool, not an HTTP API |
| 15 | treg | treg CLI subprocess | the CLI's own sign-in | none | yes | no; it is already a prepaid broker |
| 16 | Claude Code | subprocess | CLI login, then owner key, then gateway | `ANTHROPIC_BASE_URL` | not checked | yes when there is no login; live |
| 17 | Codex | subprocess | CLI device login | not wired | not checked | not wired |
| 18 | Mobile agent's model calls | worker process | owner key in env | env | no | possible through env |
| 19 | Google Workspace (6 APIs) | Google's client library | OAuth with the owner's own client id and secret | in the SDK | yes (0 USD) | meter only |
| 20 | Microsoft Graph | `Connection.request` | OAuth | hard-coded | yes (0 USD) | meter only |
| 21 | X/Twitter | vendor SDK | OAuth2 through the owner's developer app | in the SDK | yes | meter only |
| 22 | Telegram | library, long polling | bot token | SDK default | no | meter only (sends) |
| 23 | WhatsApp personal | Go bridge over a local socket | QR pairing | bridge only | no | no |
| 24 | WhatsApp Business | `Connection.request` | system user token | hard-coded | no | meter only |
| 25 | Discord | gateway socket plus httpx REST | bot token | hard-coded | no | meter only (REST) |
| 26 | Email (IMAP, SMTP) | himalaya CLI | mailbox password | provider presets | no | no |
| 27 | Stripe | stripe CLI and `stripe listen` | the CLI's own | in the CLI | no | no |
| 28 | Dodo Payments | vendor SDK | owner key | SDK | no | meter only |
| 29 | GitHub | gh CLI | the CLI's own | n/a | no | no |
| 30 | Vercel | vercel CLI | CLI login or token | n/a | no | no |
| 31 | Cloudflare | cf CLI plus httpx GraphQL | CLI login or API token | hard-coded | no | meter only (GraphQL) |
| 32 | Google Cloud | gcloud CLI | the CLI's own | n/a | no | no |
| 33 | AWS | boto3 | owner access keys, signed requests | SDK | no | no; requests are signed |
| 34 | Custom MCP servers | MCP SDK | header token or OAuth | the owner's URL | no | pass-through only |
| 35 | Generic HTTP nodes | direct httpx | none | any URL | no | pass-through only |
| 36 | OpenCompany Gateway | used by rows 1 and 3 to 7, and 16 | gateway key | `OPENCOMPANY_GATEWAY_URL` | LiteLLM spend logs plus local rows | this is the gateway |
| 37 | Android relay | websocket | relay key | env | no | n/a (socket) |
| 38 | Update feed, installers | electron-updater, httpx | none | hard-coded | no | n/a |

### C.2 The four groups

- Usage APIs the platform could resell: 21 keyed vendors (ten LLM vendors, ElevenLabs, Deepgram, DeepL, TypeSafe, Brave, Serper, Perplexity, TikHub, Apify, Google Maps, proxy vendors). Seven are already on the gateway.
- The owner's own accounts: 15 (Google Workspace, Microsoft, X, Telegram, WhatsApp personal and Business, Discord, email, Stripe, Dodo, GitHub, Vercel, Cloudflare, AWS, Google Cloud).
- Local compute with no vendor: browser, Python, JS/TS and Monty executors, shell, Pi, the mobile emulator, local model servers, local embeddings, the generic HTTP nodes.
- Services that bill the owner themselves: treg, OpenRouter, MCP connectors, and the Claude Code and Codex subscription logins.

### C.3 Choke points

- `Connection.request` (`server/services/plugin/connection.py:82-140`) carries only five services: Brave, Serper, Perplexity, Microsoft Graph and WhatsApp Business. Its docstring says it "tracks usage" but it records nothing. A grep of mine for `.request(` calls under `server/nodes` found 20 calls in 12 files, including speech and translate providers that use a client of their own, so the shared facade is not where most traffic passes.
- `Credential.resolve` (`server/services/plugin/credential.py:177, 430, 506`) is passed by about 16 vendors.
- `AuthService.resolve_api_key` and `get_api_key` (`server/services/auth.py:115, 269`) are passed by every stored key: 130 call sites in 59 files.
- `ChatUnifier.chat` (`server/services/llm/unifier.py:121`, gateway decision at 171) carries all chat-model traffic.
- "Own keys first, else the gateway" is already implemented at seven sites (the unifier, `key_or_route`, translate, the vector store, RLM, Claude Code, the agent activity) and is driven by data, but covers LLM-shaped calls only.
- The proxy service is opt-in per call, not transparent. `netpolicy` is a denylist against server-side request forgery and never sees calls made from vendor SDKs. The code executors and the shell can reach anything the host can.

### C.4 What would not survive "all egress through one HTTP gateway"

- Held sockets and bridges: the WhatsApp Go bridge, Telegram long polling, the Discord gateway socket, the Android relay, `stripe listen`, MCP over SSE, IMAP.
- Vendor CLIs that own their sign-in: gh, cf, gcloud, stripe, vercel, treg, claude, codex.
- OAuth redirects and device flows, inbound webhooks, multipart uploads up to 25 MB for speech and up to 100 MB WhatsApp frames.
- SDKs with no base-URL override in use: Google's client library, googlemaps, the X SDK, python-telegram-bot, discord.py, apify_client, dodopayments, boto3, ddgs.

### C.5 Credentials (`server/config/credential_providers.json`)

46 providers: 29 API-key (three of them local endpoints, one the gateway key), 12 labelled OAuth (three real redirects: Google, Microsoft, X; eight CLI-managed; one bot token), two QR pairings, one email, one browser profiles, one MCP.

### C.6 Things already built that resemble brokered spending

- treg: a caller-side ceiling per call (`max_cost_usd`, default 0.10 USD, which the model cannot raise), the vendor's own charge booked, a `balance` operation, refused while the owner asks first (`server/nodes/treg/treg_action.py:65-67, 283-297, 379-389, 469, 486`).
- `side_effects: "money"` on four apps in `server/config/employee_apps.json`, and the approval class `money` (`server/services/approvals/classes.py:29`). Chat models are class `read` although they cost money.
- Spend limit per reply, monthly budget per employee, a daily budget in the proxy service.

## D. Hosting one owner's instance, and isolation

### D.1 What an instance is today

| | GCP | AWS |
|---|---|---|
| Resources | firewall, service account, VM (`cli/terraform/gcp/main.tf:28-120`) | security group, EC2 instance (`cli/terraform/aws/main.tf:19-82`) |
| Default size | e2-standard-2, 40 GB | t3.micro with standard CPU credits, 10 GB |
| Runs as | root (systemd with no `User=`) | `ubuntu` |
| TLS | none; plain HTTP on the app port | none |
| Firewall | 22, 80, 443 and the app port from 0.0.0.0/0 by default | same |

Size evidence: 1 GiB is the smallest size the app runs on (`cli/terraform/aws/variables.tf:13`). Idle, the backend holds about 180 MB and Temporal about 115 MB; two Chromium profiles bring the total to about 900 MiB (`docs-internal/docker.md:139`). A fresh install uses about 4.5 GiB of disk.

There is no upgrade command, and a second `deploy up` mints new keys (on GCP the next reboot then makes `credentials.db` unreadable; inferred, not run).

### D.2 What must stay running

| Trigger | Mechanism | Kind |
|---|---|---|
| Webhook trigger, WhatsApp Business, Discord interactions | an inbound HTTP request | push |
| Discord messages | a gateway socket per bot | held socket |
| Telegram | long polling; no webhook mode in code | held |
| WhatsApp personal | a supervised Go bridge | held socket |
| Android | an outbound relay socket | held socket |
| Stripe | the `stripe listen` daemon | held socket |
| Gmail, IMAP | a polling workflow that sleeps inside the instance's Temporal | poll |
| Cron | a Temporal Schedule inside the instance | schedule |

Everything with a held socket, every poll and every cron stops while the instance is down, because the timers live in the instance's own Temporal. Only webhook triggers, WhatsApp Business and Discord interactions could survive an outside HTTP waker, with a cold start of 5 to 16 seconds. A hard kill counts as a crash and the next start pauses running deployments. No idle detection, sleep or wake code exists.

### D.3 State

Almost everything is under `DATA_DIR`: `workflow.db`, `credentials.db`, `temporal.db` with its payload folder, workspaces, browser profiles, packages, CLI sessions. Outside it on a VM: the keys in `/etc/<name>/opencompany.env`, CLI logins under the home directory, JS user packages. A move needs the app stopped, the encryption key together with `credentials.db`, and a local disk.

### D.4 Isolation as built

Every executor runs on the same host as the same OS user as the backend. Nowhere in `server/` is there a resource limit, a container, a microVM or a per-tenant user.

| Executor | What exists | Missing |
|---|---|---|
| Python | in-process `exec` with restricted builtins | the timeout is not enforced; no memory limit |
| JS/TS | a bun sidecar with a `node:vm` context, a timeout and a token; the code says "vm is not a security boundary" | memory limit, network policy |
| Monty | a Rust interpreter with enforced time and memory limits, deny by default | nothing |
| Shell | workspace as working directory, a timeout, an output cap; inherits the backend's environment | containment, network policy |
| Pi tools | file tools confined to the workspace; Bash and PowerShell are open | containment for Bash |
| Process manager | up to 10 processes, a prefix blocklist | timeouts, limits |
| Browser | an egress proxy applies the network policy | Chrome runs `--no-sandbox` when root on Linux |

On a hosted VM the shell, process manager and Pi Bash can reach the cloud metadata server, and probably see the instance's secret keys in their environment (inferred).

### D.5 Seams for a remote sandbox

- The JS executor is usable now: `NODEJS_EXECUTOR_URL` plus `NODEJS_EXECUTOR_TOKEN` point the node at an external executor, and only code and input data are sent (`server/nodes/code/_nodejs.py:22-50`).
- Per-queue Temporal workers and the browser owner queues need distributed mode, which needs PostgreSQL and an external Temporal. That conflicts with one Temporal per instance.
- The workspace backend is a class, but `get_backend` always returns the local one, and media routes read local paths directly.
- The Python executor and Monty run in-process; there is no seam.

### D.6 Measurement

`/health` reports uptime since the process started, the backend process's own memory and CPU, and disk percentage. There is no heartbeat to any OpenCompany service. The cloud provider's own instance state is the only real measure of VM uptime.

## E. Accounts, plans and the website (sibling repositories)

### E.1 The accounts service (`zeenie-services`)

- Python 3.12, FastAPI, async SQLAlchemy and Alembic on PostgreSQL, with ClickHouse and Grafana for analytics and four Cloudflare Workers. Last commit 2026-12-07; 55 commits since 2026-09-01.
- Tables: `users` (keyed on the Google `sub`), `sessions`, `logins`, `interest`, `api_keys`, `activity`, `vms`, `subscriptions`, `checkouts`, `billing_events` (`services/accounts/src/accounts/models.py`).
- Sign-in is Google OpenID Connect only, with a 30-day session cookie.
- Routes: sign-in and session, a canvas link, plan interest, a personal key (`POST /auth/key`, `POST /auth/key/verify`), billing (`GET /auth/plans`, `POST /auth/billing/checkout`, `/plan`, `/portal`, `/webhook`), and an owner summary.
- Personal keys have the form `sk-u_<payload>.<HMAC>` and `/auth/key/verify` exists "for other services: is this key valid, and whose is it" (`keys.py:1-40`, `app.py:18, 533`, re-read by grep). Nothing calls it, and the website removed the key screen.
- It runs on one small AWS VM behind Cloudflare. The agent noted the AWS account is on the free plan and is due to close on 2027-05-09 unless upgraded (from that repository's own notes; not checked further).

### E.2 Plans and payment as built

- Four monthly plans in code, each a VM size and nothing else (`billing/plans.py:36-44`, re-read):

| Plan | USD a month | Machine |
|---|---|---|
| Basic | 20 | t3.micro, 2 vCPU, 1 GiB, 10 GB |
| Pro | 50 | t3.small, 2 vCPU, 2 GiB, 15 GB |
| Max | 100 | t3.medium, 2 vCPU, 4 GiB, 30 GB |
| Ultra | 200 | t3.large, 2 vCPU, 8 GiB, 50 GB |

- Payment is Dodo Payments as merchant of record: "it charges the card and handles sales tax, so this service never sees one" (`billing/dodo.py:1-9`, re-read). The client calls checkouts, subscriptions, change-plan, the customer portal and cancel. There is no one-time product and no usage product.
- The client defaults to Dodo's test host, and in test mode checkout is the owner's alone (`billing/dodo.py:18, 42-45`, re-read). Nothing is on sale until the Dodo secrets are set.
- A subscription in good standing (`active`, `past_due`) grants a VM; a lapsed one loses it after a grace period (`billing/plans.py:46-49`, re-read).

### E.3 The VM provisioner (`zeenie-services/services/accounts/src/accounts/vms/`)

Committed, complete and tested. Per user it creates an EC2 instance sized by plan, a Cloudflare Tunnel, a host name and a Cloudflare Access application that admits only that user's Google email. It installs OpenCompany from the pinned installer. No gateway key is minted for the VM. It is capped at 10 live VMs and stays off until a switch and the cloud secrets are set.

### E.4 What does not exist anywhere

- Code that creates LiteLLM users, keys or budgets, or reads spend from the gateway.
- A prepaid balance, a ledger, a top-up product, usage ingestion from installs or from the gateway, invoices other than Dodo's portal.
- A link between the two identity systems: Google accounts at the website, and LiteLLM users on the gateway. A desktop or self-hosted install signs in to neither.
- Retired prior art: an archived Android chat service had a wallet with credit and debit, Razorpay top-up orders and UPI links (2026-07).

### E.5 What the website says today (`disutopia-web/src/lib/plans.ts`, re-read)

- Free: "$0", "self-hosted, MIT licensed", "Every AI employee and every provider: nothing is held back for a paid plan", "No seats to count and no usage limits", "Bring your own model keys, or run Ollama and LM Studio locally".
- Hosted: "Billed monthly in US dollars, never per seat", "bring your own model keys", "Not backed up: keep a copy of anything you cannot lose".
- Every hosted plan shows "Coming soon" beside a link to book a call. The terms page says payment terms will be added before paid plans open. There is no refund wording.

### E.6 Services the product contacts

| Endpoint | Sends | Identity |
|---|---|---|
| The installer and version endpoints on the website | a plain GET | anonymous |
| GitHub Releases update feed | an update check | anonymous |
| The gateway | model calls with attribution headers; `/user/info` | the gateway key: the only channel that carries an account |
| The Android relay | a socket with a pasted relay key | relay key |

### E.7 Licences

The main repository is MIT. The accounts service and the website have no licence file.

---

# Part 3. Research notes (2026-12-14)

The web research agents' notes (seven from the first pass, Notes K from the compliance check in section 14, and Notes L, M and N from the check of 2026-12-19 in section 14.6), unedited except that headings are moved two levels down. Each figure carries its source and the date it was seen. Items the agents could not confirm are marked in the text and listed at the end of each set. The agents were told not to put the product's name into searches, so the notes describe it generically.

## Notes E. Billing mechanics, payment rails, tax and fraud

### E. Billing mechanics, payment rails, tax and legal, fraud

Research slice for: prepaid credit wallet (5 USD minimum top-up) drawn down by LLM tokens, third-party API calls and on-demand compute.
Research date: 2026-12-14. Web research only.

Conventions:
- "seen 2026-12-14" = the page showed no date; I read it on 2026-12-14.
- "unverified, from memory" = I could not confirm it on a page this session. My own knowledge stops in mid-2026.
- Partway through, the shared web-search budget ran out. After that I could only fetch pages whose URLs I already knew, so some items stay unverified (listed at the end).
- Blocked pages, noted and not worked around: paypal.com fee page (HTTP 403); ecfr.gov (redirects to an "unblock" page; I used Cornell LII for the same CFR text); amberflo.io (TLS handshake failure); stripe.com/pricing (served the India page to this machine for every locale I tried, so US Stripe rates come from third-party pages); eur-lex.europa.eu (empty body); cleartax.in (HTTP 410).

---

#### 1. Prepaid-credit programs at API and infrastructure vendors

##### 1.1 Table

| Vendor | Model | Min top-up | Credit expiry | Auto-recharge | Purchase fee | Refunds | At zero / negative | New-account limits | Source (date) |
|---|---|---|---|---|---|---|---|---|---|
| OpenAI API | Prepaid by default for new API accounts | $5 (default $10) | 1 year; Japan purchases after 2026-11-13: 180 days; cannot be extended | On by default at setup; min $5; max set by trust tier; optional monthly recharge limit (caps auto purchases only) | None stated | Generally non-refundable; exceptions: law/contract, verified billing error, confirmed OpenAI outage, wrong restriction. Disputed/refunded payments remove the credits | Error `credit_balance_exhausted`; access "may continue briefly", balance can go negative, deducted from next purchase. "Not an instant spending cutoff" | Trust tier caps max balance and max recharge. Tiers by total credit purchases: Free (allowed geography, $100/mo usage), Build ($5 purchased, $500/mo), Launch ($100, $5,000/mo), Grow ($500, $200,000/mo). No waiting period stated | [help.openai.com 8264644](https://help.openai.com/en/articles/8264644-how-can-i-set-up-prepaid-billing) ("updated 13 days ago", seen 2026-12-14); [Service Credit Terms](https://openai.com/policies/service-credit-terms/) (updated 2026-11-12); [rate limits](https://developers.openai.com/api/docs/guides/rate-limits) (seen 2026-12-14) |
| Anthropic API (Claude Console) | Prepaid credits | Not stated on support page | 1 year from purchase, not extendable; credits also expire if account closed | Yes: balance trigger + target balance; immediate charge if already below trigger | None stated; "plus applicable taxes" | "All credit purchases are non-refundable" | "you can no longer call the API or use the playground until you add more" | New orgs may start in an Evaluation tier with lower limits "part of how Anthropic prevents fraud and abuse"; monthly spend caps Start $500, Build $1,000, Scale $200,000 | [support.claude.com 8977456](https://support.claude.com/en/articles/8977456-how-do-i-pay-for-my-api-usage) ("updated over 3 weeks ago"); [Credit Terms](https://www.anthropic.com/legal/credit-terms) (effective 2024-03-04); [rate limits](https://platform.claude.com/docs/en/api/rate-limits) (seen 2026-12-14) |
| OpenRouter | Prepaid credits | Crypto: $10 min; card min not stated | "reserve the right to expire unused credits after one year" (Terms 4.2: 365 days) | Yes, threshold based; needs a payment method that supports off-session charging | Card: 5.5% with $0.80 minimum, added on top; crypto: 5%. Fees non-refundable | Unused credits refundable only within 24 hours; crypto never refundable; promo credits non-refundable | Not stated | Free models: 50 requests/day; 1,000/day after buying at least 10 credits | [FAQ](https://openrouter.ai/docs/faq) (seen 2026-12-14); [Terms](https://openrouter.ai/terms) (updated 2026-08-31) |
| Google Gemini API (AI Studio) | Prepay default for new users since 2026-03-23 (Postpay also exists) | $5; max prepay $5,000 | 12 months | Optional, with a monthly auto-charge limit | None stated | Not allowed, except switching to Postpay (refund to card); closing forfeits credits | All keys on that billing account stop at once, HTTP 402; usage may overrun ~10 minutes, negative deducted from next purchase | Tier 1: $5 prepaid, spend cap $250/month; Tier 2: $100 total, $2,000/month; Tier 3: $1,000 total, $20,000-100,000+/month | [aistudio.google.com/docs/billing](https://aistudio.google.com/docs/billing) (seen 2026-12-14) |
| Google Vertex AI | Normal Cloud Billing (postpay invoice) | n/a | n/a | n/a | n/a | n/a | n/a | n/a | unverified, from memory |
| xAI (Grok API) | Prepaid credits; optional invoiced billing (off by default, $0 limit) | Docs page: auto top-up min $5. A search snippet of another xAI page said "minimum $25" for a top-up (conflict) | Not stated | Yes; min $5; optional monthly max; warning at 80%. Search snippet: max 5 auto top-ups per 24 h | Not stated | xAI FAQ (search snippet): no refunds on prepaid credit "unless in regions required by law" | Requests rejected when credits depleted | Not stated | [docs.grok.com/console/billing](https://docs.grok.com/console/billing) (seen 2026-12-14); search snippets of docs.x.ai FAQ |
| DeepSeek | Prepaid "topped-up balance" plus "granted balance" | Not found | Topped-up balance does not expire; granted balance has its own expiry | Not found | Not found | Unused balance refundable, self-service on Billing page | HTTP 402 insufficient balance (third-party) | Granted balance used before topped-up | Official FAQ as quoted in search results ([api-docs.deepseek.com/faq](https://api-docs.deepseek.com/faq) is now a redirect stub; full FAQ not fetched) |
| Mistral (La Plateforme) | Prepaid credits needed to enable pay-as-you-go | Not stated | Not stated (history shows an expiration column) | "Auto Recharge" by threshold | Not stated. "Credits are deducted including tax, while spending limits apply before tax" | Case by case (help centre). 14-day withdrawal applies to web subscriptions, not API credits | HTTP 402 code 2308; balance can dip slightly below zero, overage on next invoice; Enterprise keeps access at zero unless hard stop requested | Email at 80% of last top-up used | [docs.mistral.ai billing](https://docs.mistral.ai/admin/billing-usage/billing) (seen 2026-12-14); [refund policy](https://help.mistral.ai/en/articles/568728-refund-policy-eligibility-timing-and-how-it-works) ("updated this week") |
| Groq | Postpay, "progressive billing" (no prepaid flow found) | n/a; nothing billed below $0.50 | n/a | n/a | n/a | Case by case | Failed payment: 2 retries, then possible suspension | New Developer-tier accounts charged at lifetime usage thresholds $1, $10, $100, $500, $1,000; **India billing addresses: $1, $10, then every $100**; above $1,000 monthly invoices | [console.groq.com/docs/billing-faqs](https://console.groq.com/docs/billing-faqs) (seen 2026-12-14) |
| Together AI | Prepaid credits | First purchase $15, then $5; free credits don't count | "do not currently have an expiration date" | Cards only (ACH as default turns it off) | Not stated | Not stated | "API access is suspended until you add credits" | No free trial; before first purchase no playground, no API keys | [docs.together.ai/docs/billing-credits](https://docs.together.ai/docs/billing-credits) (seen 2026-12-14) |
| Replicate | Prepaid credit (all new accounts since 2025-07-16) | Not stated | 1 year; non-refundable | Min threshold $5, min reload-to balance $15 | Not stated | Non-refundable | No new work starts at zero; rare overrun charged to card at month end | Moved to prepaid to stop fraud (see 5) | [replicate.com/docs/.../prepaid-credit](https://replicate.com/docs/topics/billing/prepaid-credit) (seen 2026-12-14) |
| fal | Prepaid credits | Not found | Purchased 365 days; free credits/coupons 1 week to 1 year | Not found on official pages | Not found | Not found | Account locked below a "lock threshold" (amount not stated); 5xx never charged, 422 may be | Enterprise invoice accounts not auto-locked | [fal.ai/docs/model-apis/faq](https://fal.ai/docs/model-apis/faq) (seen 2026-12-14) |
| Vercel AI Gateway | Prepaid "AI Gateway Credits"; free tier with monthly free credit (amount not on page) | Not stated | Not stated | Off by default; trigger + target; "Maximum Monthly Auto Top-up Limit" | **No markup on tokens; "You're responsible for any payment processing fees"**; Enterprise invoice avoids them | Not stated | Not stated; BYOK requires purchased credits and a positive balance | Free tier: subset of models, lower rate limits | [vercel.com/docs/ai-gateway/pricing](https://vercel.com/docs/ai-gateway/pricing) (last_updated 2026-11-13) |
| Cloudflare AI Gateway (Unified Billing) | Prepaid credits | Not stated | Not stated | Yes (threshold + amount) | **5% on all credits purchased** ($100 costs $105) | Not stated | "In rare instances, your credit balance may go negative"; charged at start of next month | Prepaid credits give higher frontier-model rate limits | [developers.cloudflare.com unified-billing](https://developers.cloudflare.com/ai-gateway/features/unified-billing/) (dateModified 2026-12-11) |
| Railway | Subscription ($5 Hobby incl. $5 usage) plus optional prepaid credits for Hobby | Not found | Trial credits 30 days (docs conflict) | Not found | n/a | See refunds page (not fetched) | Services stopped when trial credits exhausted | Free credit used before purchased credit | [docs.railway.com/pricing/plans](https://docs.railway.com/pricing/plans) (via search, seen 2026-12-14) |
| Fly.io | Postpay with card; prepaid credits as alternative | $25 via dashboard; $5/$10/$25/$50/$100 via MPP agent endpoint | Not stated | No auto top-up found | n/a | Case by case | Orgs created since 2026-12-09 charged mid-month at usage thresholds | Card pre-authorised (usually < $10) at signup; prepaid cards can add credits but cannot be the default method; Free plan $1 credit, $5/month once a card is added | [docs.fly.io/about/billing](https://docs.fly.io/about/billing) (seen 2026-12-14); [changelog MPP](https://fly.io/changelog/agents-can-buy-fly-credits-with-mpp/) (2026-11-23) |
| Modal | Postpay monthly; payment method required | n/a | Starter: $30/month free credits (official pricing page, via search) | n/a | n/a | n/a | Auto-charged for incremental usage the first time thresholds are exceeded (thresholds not published) | Workspace and environment budgets | [modal.com/docs/guide/billing](https://modal.com/docs/guide/billing) (seen 2026-12-14) |
| E2B | Postpay monthly in arrears after free credits | n/a | Hobby: $100 one-time credits | n/a | n/a | n/a | Without a payment method the workspace is blocked when credits run out | Per-project monthly spend limit | [docs.e2b.dev/billing](https://docs.e2b.dev/billing) (seen 2026-12-14) |

##### 1.2 What the pattern says

- The $5 minimum is the market norm for self-serve AI APIs (OpenAI, Gemini, Together after first purchase, xAI auto top-up). Together asks $15 the first time; Fly $25.
- One-year expiry is the norm for the large labs and model hosts (OpenAI, Anthropic, Gemini, Replicate, fal, OpenRouter's reserved right). Exceptions: Together and DeepSeek do not expire, and DeepSeek refunds unused balance on request. OpenAI cut expiry to 180 days in Japan from 2026-11-13, which signals that local law (Japan's prepaid payment instruments rules, unverified) drives this.
- Non-refundable is the norm, worded with a "except where required by law" carve-out (OpenAI) or flat (Anthropic). OpenRouter allows 24-hour refunds of unused credit.
- Nearly everyone tolerates a small negative balance because metering lags: Gemini ~10 minutes, OpenAI "briefly", Mistral "slightly", Cloudflare "rare", Replicate "rare". All recover it from the next purchase or the card on file. Anthropic is the only one that states a hard stop.
- Who pays the card fee: OpenRouter (5.5%, min $0.80) and Cloudflare (5%) add it to the buyer's charge; Vercel states the buyer is "responsible for any payment processing fees". The labs absorb it (no fee stated).
- Gateways and compute hosts that bill in arrears (Groq, Modal, E2B, Fly) control risk with small early-charge thresholds instead of prepayment. Groq's $1 / $10 first thresholds, and a different ladder for India billing addresses, are the clearest published example.

---

#### 2. Billing engines with a credit wallet plus usage metering

##### 2.1 Table

| Engine | Wallet / credit grants | Real-time balance or entitlement check | Ingestion and idempotency | Price / take rate | Self-host, licence | Seller in India | LLM gateway integration | MoR? | Source |
|---|---|---|---|---|---|---|---|---|---|
| Stripe Billing (Meters + credit grants) | Credit grants (prepaid or promotional), priority/expiry/category burn order, max 100 unused grants per customer; ledger "immutable, append-only" | **No.** "Credits apply to invoices only at the time of finalisation." Balance is not drawn down per event | Meter events API (dedup identifier: unverified, from memory) | 0.7% of billing volume (pay-as-you-go) | No | Stripe India is **invite-only**; India account page lists Billing 0.7% | Vercel AI Gateway can emit Stripe meter events (needs preview dimensions); token billing now routed through Metronome | No (except Managed Payments) | [billing credits](https://docs.stripe.com/billing/subscriptions/usage-based/billing-credits); [India exports](https://docs.stripe.com/india-exports) (seen 2026-12-14) |
| Stripe usage-based billing = Metronome (acquired; closed 2026-01-14 per third-party reports) | Prepaid commits, credits, custom pricing units ("AI Credit"), prepaid-balance thresholds with auto-recharge (threshold min $5, recharge-to at least $10 above; no ACH for auto-recharge); "spend threshold billing" for PLG fraud | "Real-time usage metering and alerting"; "Metronome evaluates usage in real time"; no latency figure published | Usage events API | Starter: 0.8% of billing volume + $0.04 per 1k events | No | Not stated | **"Bill for LLM tokens" in public preview**: Stripe syncs OpenAI/Anthropic/Google token prices, you set markup; credit packs and top-ups supported. Earlier private preview announced 2026-03-02 (TechCrunch) | No | [docs.stripe.com/billing/token-billing](https://docs.stripe.com/billing/token-billing); [metronome.com/pricing](https://metronome.com/pricing); [Metronome thresholds](https://docs.metronome.com/manage-product-access/prepaid-balance-thresholds) (via search) |
| Orb (acquired by Adyen, $335M, closed 2026-07-01 per press) | Credits and allocations, custom pricing units each with own ledger, threshold billing | "reflects changes to the credit balance as soon as events are ingested" | Event streams stored raw; backdated replay | Business: $6 per Orb credit ≈ 0.60% of billing volume + events; 100 free credits; Enterprise custom | No | Not stated | None found | No | [withorb.com/pricing](https://www.withorb.com/pricing) (seen 2026-12-14) |
| Lago | Wallets: paid vs granted credits, currency per wallet, expiry, priority 1-50 then soonest-expiry, recurring top-ups | "Ongoing balance" refreshes "typically in under a second"; **requires premium licence** | Events API (transaction_id dedup: unverified, from memory) | Cloud Launch: first $100k billed free, then 0.7%; events first 5M free then $20/M; Scale from $12k/yr | AGPLv3 open-source edition (real-time wallet balance is premium) | Not stated | **Native LiteLLM callback** (`callbacks: ["lago"]`) | No | [getlago.com/pricing](https://www.getlago.com/pricing); [wallet docs](https://getlago.com/docs/guide/wallet-and-prepaid-credits/overview); [LiteLLM Lago](https://docs.litellm.ai/docs/observability/lago) |
| OpenMeter (Kong acquired 2025-09-03; now "Konnect Metering & Billing") | Entitlements with one-time or recurring grants; prepaid credit balances | Entitlement balance API (latency not published) | CloudEvents ingestion (dedup by CloudEvents id: unverified, from memory) | Konnect pricing not fetched | Apache 2.0; "Releases are beta" | Not stated | **Native LiteLLM callback** (`callbacks: ["openmeter"]`) | No | [GitHub](https://github.com/openmeterio/openmeter); [Kong press release](https://konghq.com/company/press-room/press-release/kong-acquires-openmeter-to-unlock-ai-and-api-monetization-for-the-agentic-era); [LiteLLM OpenMeter](https://docs.litellm.ai/docs/observability/openmeter) |
| Flexprice | Prepaid credits, wallets, entitlements; "real-time prepaid credit balance" listed | Claimed, no latency figure | SDK events; vendor claims 60k+ events/s (unverified) | Launch $99/mo (to $300k billed); Growth $500/mo + 0.40% (50M events/mo); Scale custom | AGPLv3 core (open core) | Founders' names suggest an India-based team; HQ not stated on page | Not found | No | [flexprice.io/pricing](https://flexprice.io/pricing) (published 2026-12-11) |
| Autumn | Credit systems, top-ups, entitlements on top of your Stripe account; auto top-ups with purchase limits and **30-second cooldown** | `check`/`track`; SDKs fail-open; optional edge cache answers during outages (may be stale); no latency figure | track calls | Not found | Open source, self-hostable (licence not confirmed) | Inherits Stripe (invite-only in India) | Not found | No | [auto top-ups doc](https://docs.useautumn.com/documentation/modelling-pricing/auto-top-ups.md) |
| Polar | Meters, metered prices, "Meter Credits" benefit | **Does not block usage past balance** (per docs search result) | Events API | Starter free 5% + 50c; Pro $20/mo 3.8% + 40c; Growth $100/mo 3.6% + 35c; Scale $400/mo 3.4% + 30c; +1.5% non-US cards; dispute $15 regardless of outcome | Open source code (licence not checked) | Not stated | Not found | **Yes** | [polar.sh/docs/fees](https://polar.sh/docs/fees) (seen 2026-12-14) |
| Dodo Payments | Credit entitlements: fiat or custom unit (0-10 decimals, fixed at creation), expiry 7/30/60/90/custom/never, rollover rules, overage with 4 end-of-cycle modes, full credit ledger | **Async deduction about every minute**; "doesn't block usage when a balance reaches zero"; docs say not to rely on it for per-request access control | `usageEvents.ingest` with `event_id` (dedup not documented) | 4% + 40c (US); +1.5% international; +0.5% subscriptions/usage billing; $1 per refund; $30 per dispute; India domestic 4% + 15c | No | Lists India domestic pricing; seller eligibility not stated (unverified) | "LLM Ingestion Blueprint" mentioned, no details found | **Yes** | [pricing](https://dodopayments.com/pricing); [credit billing](https://docs.dodopayments.com/features/credit-based-billing); [meters](https://docs.dodopayments.com/features/usage-based-billing/meters) |
| Paddle | No native wallet; sell credits as one-time products and track balance in your app; usage billing in early access | No | n/a | 5% + 50c; "under 10$ value ... contact us for bespoke pricing"; min chargeable ~70 US cents | No | Not stated | No | **Yes** | [paddle.com/pricing](https://www.paddle.com/pricing); [developer docs](https://developer.paddle.com/build/usage-based-billing) |
| Lemon Squeezy | n/a | n/a | n/a | 5% + 50c | No | n/a | n/a | Yes, **but closing**: no new sign-ups; shuts down 2027-03-31; migration to Stripe Managed Payments | [lemonsqueezy.com/blog/2026-update](https://www.lemonsqueezy.com/blog/2026-update) (banner seen 2026-12-14) |
| Stripe Managed Payments | Works with Checkout/Billing; usage billing not mentioned | n/a | n/a | +3.5% on top of Stripe processing | No | **"Not available in your country" on the India site** | n/a | **Yes** (Stripe via Link) | [stripe.com/managed-payments](https://stripe.com/managed-payments) (seen 2026-12-14) |
| Creem | "Credit wallets" and usage-based billing listed | Not stated | Not stated | 3.9% + 40c; "No international card fees" | No | Not stated | No | **Yes** | [creem.io/pricing](https://www.creem.io/pricing) (seen 2026-12-14) |
| Chargebee | Prepaid credits, credit pools with rollover | Not stated | 100M usage events/mo included | "$0 + 0.80%" and "$99 + 0.65%" (plan labels unclear in extract); startup offer "free to $1M" (search snippet) | No | Chargebee began in India (unverified, from memory) | No | No | [chargebee.com/pricing](https://www.chargebee.com/pricing/) (seen 2026-12-14) |
| Kill Bill | OSS: basic account credit; Aviate edition: wallet with paid/free credits, top-off, expiry | Not stated | Usage API; Aviate metering | OSS free; Aviate $9,999/month, annual, 12-month minimum; no revenue share | Apache 2.0 | Self-hosted, so yes | No | No | [killbill.io/pricing](https://killbill.io/pricing/) |
| Amberflo | Could not load page (TLS error) | - | - | - | - | - | - | - | unverified |
| m3ter | Prepaid balances (competitor's description) | - | - | Enterprise | No | - | - | No | Acquired by Salesforce, closed 2026-07-01 (press via search) |

##### 2.2 Consolidation in 2026 (relevant to vendor risk)
- Stripe bought Metronome (closed January 2026, reported). Stripe now points new usage-based and LLM-token integrations at Metronome; basic Meters remain.
- Adyen bought Orb ($335M, announced 2026-06-11, closed 2026-07-01).
- Salesforce bought m3ter (closed 2026-07-01).
- Kong bought OpenMeter (2025-09-03).
- Stripe is closing Lemon Squeezy (2027-03-31) in favour of Stripe Managed Payments, which is not offered to India-based sellers.

##### 2.3 Fit for this brief
- **A real-time, per-request balance check is not something most engines give you.** Stripe's credit grants settle at invoice time; Dodo deducts about once a minute and says not to gate requests on it; Polar and Dodo do not block at zero; Lago's sub-second "ongoing balance" is a premium feature. Metronome and Orb claim real time but publish no latency. Conclusion: keep the authoritative "can this request run" balance in your own ledger next to the gateway, and use the billing engine for invoices, receipts, tax and reporting.
- **LiteLLM integrates natively with Lago and OpenMeter only** (callbacks). Stripe token billing integrates with Vercel AI Gateway and OpenRouter (TechCrunch), not LiteLLM.
- For a seller in India the open-source options (Lago AGPL, OpenMeter Apache, Flexprice AGPL, Kill Bill Apache) avoid both the take rate and Stripe's invite-only status, but you still need a payment rail (Razorpay, Stripe-by-invite, PayPal or an MoR).

---

#### 3. Fee economics of small top-ups

##### 3.1 Rate inputs

| Rail | Rate used | Source and status |
|---|---|---|
| Stripe US, domestic card | 2.9% + $0.30 | Third-party pages dated 2026-10-19 ([turbostarter](https://www.turbostarter.dev/blog/lemon-squeezy-vs-stripe)) and 2026-11-18 ([checkoutpage](https://checkoutpage.com/blog/polar-sh-pricing)); stripe.com served the India page to me |
| Stripe US, international card | +1.5% | [checkoutpage](https://checkoutpage.com/blog/polar-sh-pricing) (2026-11-18) |
| Stripe US, currency conversion | +1% | unverified, from memory |
| Stripe US, ACH Direct Debit | 0.8%, capped at $5 | unverified, from memory |
| Stripe Link | same as card rate | unverified, from memory |
| Stripe stablecoin payments | 1.5%; US businesses GA; EU, HK, MX, CH in private preview; India not listed; no disputes; US$10,000 per-transaction cap | Fee: unverified, from memory. Eligibility, no disputes, cap: [docs.stripe.com stablecoin](https://docs.stripe.com/payments/stablecoin-payments) |
| Stripe US dispute | $15 received fee + separate "dispute countered" fee (returned if you win) | Fee structure: [docs.stripe.com disputes](https://docs.stripe.com/disputes/how-disputes-work); amounts ($15 + $15) unverified, from memory |
| Stripe India (invite-only) | Indian cards 2%; cards issued outside India 3%; no fixed fee; GST on fees "based on your location" (18%, unverified) | [stripe.com/in/pricing](https://stripe.com/in/pricing) (seen 2026-12-14); [invite-only](https://docs.stripe.com/india-exports) |
| Razorpay | Domestic 2% (business credit cards 2.15%); international cards "up to 3%"; 18% GST on the fee; UPI "MDR-free per RBI policy"; refunds Rs 0 | [razorpay.com/pricing](https://razorpay.com/pricing/) ("Last updated: December 2026") |
| PayPal US | PayPal checkout 3.49% + $0.49; +1.5% international; chargeback ~$20 | page blocked (403); unverified, from memory |
| Polar (MoR) | Starter 5% + $0.50; +1.5% non-US cards; Pro ($20/mo) 3.8% + $0.40; dispute $15 | [polar.sh/docs/fees](https://polar.sh/docs/fees) |
| Dodo (MoR) | 4% + $0.40; +1.5% international; +0.5% usage billing/subscriptions; dispute $30; refund $1 | [dodopayments.com/pricing](https://dodopayments.com/pricing) |
| Paddle (MoR) | 5% + $0.50 (bespoke under $10); min charge ~$0.70 | [paddle.com/pricing](https://www.paddle.com/pricing) |
| Creem (MoR) | 3.9% + $0.40, no international surcharge | [creem.io/pricing](https://www.creem.io/pricing) |
| Stripe Managed Payments (MoR) | 3.5% + Stripe processing (2.9% + $0.30 US) | [stripe.com/managed-payments](https://stripe.com/managed-payments); not available to India sellers |
| Lemon Squeezy (MoR, closing) | 5% + $0.50; +1.5% intl; +0.5% subscriptions | [turbostarter](https://www.turbostarter.dev/blog/lemon-squeezy-vs-stripe) |

##### 3.2 Cost per top-up (USD, and % of top-up)

Computed from the rates above. GST on Indian processors' fees is included (x 1.18).

| Rail | $5 | $10 | $20 | $50 |
|---|---|---|---|---|
| Stripe US, US card (2.9% + 0.30) | 0.45 (8.9%) | 0.59 (5.9%) | 0.88 (4.4%) | 1.75 (3.5%) |
| Stripe US, non-US card (4.4% + 0.30) | 0.52 (10.4%) | 0.74 (7.4%) | 1.18 (5.9%) | 2.50 (5.0%) |
| Stripe US, non-US card + conversion (5.4% + 0.30) | 0.57 (11.4%) | 0.84 (8.4%) | 1.38 (6.9%) | 3.00 (6.0%) |
| Stripe US, ACH (0.8%, cap $5) | 0.04 (0.8%) | 0.08 (0.8%) | 0.16 (0.8%) | 0.40 (0.8%) |
| Stripe stablecoin (1.5%, unverified) | 0.08 (1.5%) | 0.15 (1.5%) | 0.30 (1.5%) | 0.75 (1.5%) |
| Stripe India, foreign card (3% + 18% GST) | 0.18 (3.5%) | 0.35 (3.5%) | 0.71 (3.5%) | 1.77 (3.5%) |
| Stripe India, Indian card (2% + GST) | 0.12 (2.4%) | 0.24 (2.4%) | 0.47 (2.4%) | 1.18 (2.4%) |
| Razorpay, foreign card (up to 3% + GST) | 0.18 (3.5%) | 0.35 (3.5%) | 0.71 (3.5%) | 1.77 (3.5%) |
| Razorpay, UPI (MDR-free per page; platform fee unclear) | ~0 | ~0 | ~0 | ~0 |
| PayPal US checkout (3.49% + 0.49, unverified) | 0.66 (13.3%) | 0.84 (8.4%) | 1.19 (5.9%) | 2.24 (4.5%) |
| PayPal, international (+1.5%, unverified) | 0.74 (14.8%) | 0.99 (9.9%) | 1.49 (7.4%) | 2.99 (6.0%) |
| Polar Starter, US card (5% + 0.50) | 0.75 (15.0%) | 1.00 (10.0%) | 1.50 (7.5%) | 3.00 (6.0%) |
| Polar Starter, non-US card (6.5% + 0.50) | 0.83 (16.5%) | 1.15 (11.5%) | 1.80 (9.0%) | 3.75 (7.5%) |
| Polar Pro, non-US card (5.3% + 0.40) +$20/mo | 0.67 (13.3%) | 0.93 (9.3%) | 1.46 (7.3%) | 3.05 (6.1%) |
| Dodo, US card (4% + 0.40) | 0.60 (12.0%) | 0.80 (8.0%) | 1.20 (6.0%) | 2.40 (4.8%) |
| Dodo, international card (5.5% + 0.40) | 0.68 (13.5%) | 0.95 (9.5%) | 1.50 (7.5%) | 3.15 (6.3%) |
| Dodo, international + usage billing (6% + 0.40) | 0.70 (14.0%) | 1.00 (10.0%) | 1.60 (8.0%) | 3.40 (6.8%) |
| Paddle (5% + 0.50) | 0.75 (15.0%) | 1.00 (10.0%) | 1.50 (7.5%) | 3.00 (6.0%) |
| Creem (3.9% + 0.40) | 0.60 (11.9%) | 0.79 (7.9%) | 1.18 (5.9%) | 2.35 (4.7%) |
| Stripe Managed Payments, US card (6.4% + 0.30) | 0.62 (12.4%) | 0.94 (9.4%) | 1.58 (7.9%) | 3.50 (7.0%) |
| Reference: OpenRouter charges buyer 5.5% (min $0.80) | 0.80 (16.0%) | 0.80 (8.0%) | 1.10 (5.5%) | 2.75 (5.5%) |

##### 3.3 Reading the numbers
- **On a $5 top-up an MoR keeps 12-16.5%** (Creem 11.9%, Dodo 12-14%, Polar 15-16.5%, Paddle 15%). A US Stripe account keeps 9-11%. An Indian processor (Stripe India by invite, Razorpay) keeps about 3.5% on a foreign card because it has no fixed per-transaction fee, which makes small top-ups much cheaper from an India entity. That is before tax handling, which the MoR includes and the processor does not.
- The fixed fee dominates below $20. Raising the minimum from $5 to $10 cuts the MoR loss from ~15% to ~10%; a $20 minimum gets it to 6-9%.
- A single lost dispute on a $5 top-up costs the $5 (credits already spent), the processing fee, and a dispute fee of $15 (Stripe, Polar) to $30 (Dodo): about $20-35. Worked example with US Stripe fees and a 20-30% token markup: a clean $5 top-up nets about $0.38-0.70 after token cost and fees, so one lost dispute wipes out roughly 30-55 clean top-ups.
- Cheaper rails: UPI (India customers only, MDR-free), ACH (US, 0.8%), stablecoins (no chargebacks, 1.5% unverified; Stripe offers it to US businesses only). Fly.io's "Machine Payments Protocol" lets an agent buy $5-$100 of credits with Stripe Link approval in the Link app ([changelog 2026-11-23](https://fly.io/changelog/agents-can-buy-fly-credits-with-mpp/)); rail cost not stated.
- Market practice is to pass the fee on: OpenRouter 5.5% (min $0.80), Cloudflare 5%, Vercel "you're responsible for any payment processing fees".

---

#### 4. Tax and legal for prepaid credits

##### 4.1 When indirect tax is due
- **EU VAT, vouchers (Directive 2016/1065, Articles 30a-30b, applies to vouchers issued from 2019-01-01)**: a single-purpose voucher (place of supply and VAT due known at issue) is taxed when issued; a multi-purpose voucher is taxed when redeemed. Prepaid credits for one standard-rated digital service sold to a customer whose country is known look single-purpose, so VAT at top-up; credits redeemable for differently taxed things would be multi-purpose. Separately, a payment on account for a precisely identified supply is taxed on receipt (VAT Directive Art. 65). unverified, from memory (EUR-Lex returned an empty page). Practical result for B2C: charge VAT at top-up at the customer's country rate. For EU B2B with a valid VAT ID: reverse charge.
- **US sales tax**: SaaS/digital services are taxable in some states and not others; for prepaid credits most states look to the sale (payment) date, but treatment of stored-value/credits varies. unverified, from memory. An MoR takes this on; a self-registered seller needs nexus tracking.
- **India GST (domestic customers)**: 18% on services; time of supply for services is the earlier of invoice or receipt of payment, so GST is due on the top-up (advance). Voucher time-of-supply rules (CGST s.12(4)/13(4)) may also be argued. unverified, from memory.
- Market wording: Anthropic auto-reload charges include "plus applicable taxes" and its Credit Terms authorise "applicable fees and taxes for the amount of Credits added" (tax at top-up). Mistral: "Credits are deducted including tax". OpenAI and OpenRouter: promotional credits "will not be applied against ... sales, use, gross receipts, or similar ... taxes".

##### 4.2 MoR vs registering yourself
- MoR (Polar, Dodo, Paddle, Creem, Stripe Managed Payments) is the legal seller: it collects and remits VAT/GST/sales tax, handles chargebacks and invoices. Cost from section 3: about 3.4-6.5% + $0.30-0.50 per transaction.
- Registering yourself: processor fees only, but you register for EU OSS/non-Union OSS, UK VAT, US states past economic nexus, and others as you grow. unverified, from memory.
- Two MoR options are closed to an India-based seller: Stripe Managed Payments shows "Not available in your country" on the India site, and Lemon Squeezy is closing. Third-party guides also say India-based Lemon Squeezy sellers need another provider. Dodo lists India domestic pricing; whether it onboards India-incorporated sellers was not confirmed.

##### 4.3 Seller incorporated in India
- **Export of services, zero-rated**: IGST Act s.2(6) conditions (supplier in India, recipient outside India, place of supply outside India, payment in convertible foreign exchange or INR where RBI permits, not establishments of the same person); s.16 zero-rating; supply under a Letter of Undertaking (Form GST RFD-11, filed each financial year) without paying IGST, or pay IGST and claim refund. For online services (OIDAR), place of supply is the recipient's location (IGST s.13(12)). unverified, from memory (official tutorial page 404, ClearTax 410).
- **Receiving foreign currency**: Stripe India settles exports in INR; requires a registered business (not an individual), a transaction purpose code (e.g. P0802 software consultancy, P0803 database or data processing charges, P0807 off-site software exports), customer name and billing address and a service description on every international payment, and **3D Secure on international card payments**. Standard Chartered issues payment advice per export payout. [docs.stripe.com/india-exports](https://docs.stripe.com/india-exports) (seen 2026-12-14). Razorpay: registered business with website, video KYC, settles in INR, 160+ currencies, purpose codes chosen at onboarding ([docs](https://razorpay.com/docs/payments/international-payments/)). Export realisation period (9 months) and RBI's PA-CB cap of Rs 25 lakh per export transaction: unverified, from memory.
- **RBI rules on recurring / auto-recharge card payments (India-issued cards and UPI)** ([docs.stripe.com/india-recurring-payments](https://docs.stripe.com/india-recurring-payments), seen 2026-12-14, citing RBI notifications Id=11668, 12002, 12051):
  - An e-mandate must be registered once with additional factor authentication (3DS for cards, UPI PIN for UPI).
  - Customers must get a pre-debit notification at least 24 hours before each charge, with the exact amount and an option to skip or cancel.
  - Any off-session charge above INR 15,000 (or the mandate maximum) needs AFA each time; UPI does not support off-session charges above INR 15,000.
  - Networks and Stripe treat **any** off-session merchant-initiated transaction as in scope, so a threshold auto-recharge is covered.
  - Stripe waits 26 hours after the request before charging; the PaymentIntent sits in `processing` and cannot be cancelled.
  - **Stripe does not support India e-mandates on PaymentIntents or SetupIntents; only Subscriptions.** Without a mandate the off-session payment is declined.
  - This applies to Indian-issued cards whether the merchant is in India or abroad.
  - Consequence: "top up instantly when the balance falls below $X" cannot work for Indian cards. Options: on-session top-ups, a fixed monthly subscription that grants credits, or UPI AutoPay mandates. A later RBI relaxation to INR 1 lakh for some categories (mutual funds, insurance, credit card bills) does not cover SaaS: unverified, from memory.

##### 4.4 US entity: money transmission, gift cards, escheat
- **FinCEN prepaid access** (31 CFR 1010.100, via [Cornell LII](https://www.law.cornell.edu/cfr/text/31/1010.100)): closed-loop prepaid access, usable only for goods or services "involving a defined merchant or location", is excluded from "provider of prepaid access" if it does not exceed **$2,000 maximum value per device per day**. A wallet spendable only on your own service fits closed loop. State money-transmitter laws: generally exempt closed-loop stored value, but state by state. unverified, from memory.
- Stripe's own product rule says the same thing in practice: billing credits may not be offered "as stored value", may not be used "for payments to third parties", and may not be gift cards or linked to Apple Pay/Google Pay ([billing credits](https://docs.stripe.com/billing/subscriptions/usage-based/billing-credits)). Reselling third-party LLM usage inside your own service is still your service, but letting customers pay other merchants with the balance would break both the closed-loop exclusion and Stripe's terms.
- **Federal gift card rule** (Reg E 12 CFR 1005.20, via [Cornell LII](https://www.law.cornell.edu/cfr/text/12/1005.20)): bans expiry under 5 years and limits dormancy fees for gift certificates, store gift cards and general-use prepaid cards, **but excludes cards "Reloadable and not marketed or labeled as a gift card or gift certificate"** and loyalty/promotional cards. A reloadable API credit balance not marketed as a gift card falls outside it. Do not sell "gift credits" without checking this.
- **State gift-certificate and unclaimed property (escheat) laws**: some states restrict expiry of gift certificates; many treat unused customer credit balances as reportable after a dormancy period (3-5 years typical), with the state of incorporation (often Delaware) claiming when the owner's address is unknown. Expiring credits after 12 months does not by itself remove escheat exposure. unverified, from memory; get counsel.
- **How OpenAI words it** ([Service Credit Terms](https://openai.com/policies/service-credit-terms/), updated 2026-11-12): expire "one year after the date of purchase or issuance if not used"; Japan 180 days from 2026-11-13; "not refundable except where required by law"; "non-transferable"; not "redeemable ... for any sum of money ... (except where required by law)"; the balance "is not a bank account, digital wallet, stored value account, or other payment device".
- **How Anthropic words it** ([Credit Terms](https://www.anthropic.com/legal/credit-terms), effective 2024-03-04): "Usage Credits expire one calendar year from the date Anthropic sends the Confirmation Notice"; credits expire if the account is closed; "non-refundable"; "may not transfer or sell Credits"; "not legal tender or currency of any kind and have no cash value".
- **OpenRouter** ([Terms](https://openrouter.ai/terms), 2026-08-31): may expire after 365 days; refund window 24 hours; fees and crypto never refundable; refund of remaining credits within 30 days if it terminates you without breach.

##### 4.5 EU consumer withdrawal rights (digital services)
- Consumer Rights Directive 2011/83/EU: 14-day withdrawal for distance contracts; for services, the right is lost only once the service is fully performed after express consent and acknowledgment (Art. 16(a)); if the consumer asked for performance to start during the window and then withdraws, they pay for what was supplied (Art. 14(3)). For prepaid credit, the service is not "fully performed" at top-up, so a consumer can withdraw within 14 days and get the unused part back. unverified, from memory.
- Practice seen: Mistral applies the 14-day window to web subscriptions and handles API credit refunds case by case ([help.mistral.ai](https://help.mistral.ai/en/articles/568728-refund-policy-eligibility-timing-and-how-it-works)). OpenAI and Anthropic API terms are business terms. If desktop users are consumers, plan to refund unused credit on request within 14 days of purchase; it is cheap compared with a dispute.

##### 4.6 Revenue recognition (ASC 606 / IFRS 15)
- Top-up = contract liability (deferred revenue); recognise as credits are consumed. Orb: "any unused credits are a deferred revenue burden, and can only be recognized as revenue when they're used or expired" ([Orb guide](https://www.withorb.com/blog/an-ai-founders-guide-to-prepaid-credits)).
- Breakage (ASC 606-10-55-46 to 49): if you expect breakage, recognise it in proportion to the pattern of usage; otherwise when use becomes remote; not if unclaimed-property law requires remitting it (then it stays a liability). unverified, from memory.
- Principal vs agent when reselling third-party API usage: principal (gross revenue) if you control the service before transfer, indicators being primary responsibility to the customer, pricing discretion, and your own gateway/SLA; BYOK pass-through is agent-like (net). A hosted gateway selling tokens at your price on your credits is usually argued as principal. unverified, from memory.

---

#### 5. Fraud and abuse specific to prepaid AI credits

##### 5.1 Threats
| Threat | Published example |
|---|---|
| Stolen cards used to buy usage of expensive models | Replicate: after Veo 3 launched at $6 per 8-second video, "the risk profile changed overnight, attracting more fraud"; moving to prepaid credits "essentially solved the immediate fraud problem"; built in 14 days on Metronome; 90% of users migrated; signups and conversion steady ([Metronome case study](https://metronome.com/customer-stories/replicate), ©2026) |
| Card testing on cheap top-up endpoints | Stripe: testers use card setup and small payments; signs are spikes in declines and 402s; controls: Checkout/Payment Element (CAPTCHA built in), login before payment, rate limits per IP and per customer, limit cards per account, Radar velocity rules, refund suspicious payments ([docs](https://docs.stripe.com/disputes/prevention/card-testing)) |
| Stolen credentials / keys resold ("LLMjacking") | Sysdig (2024-05-06): stolen cloud credentials checked against ten LLM services, access resold through an "OAI Reverse Proxy"; worst case estimated at over $46,000/day to the victim ([Sysdig](https://www.sysdig.com/blog/llmjacking-stolen-cloud-credentials-used-in-new-ai-attack)) |
| Chargeback after credits are spent | Structural: a card dispute can come up to ~120 days after payment ([Stripe](https://docs.stripe.com/disputes/how-disputes-work)); OpenAI removes credits for disputed payments ([help](https://help.openai.com/en/articles/8264644-how-can-i-set-up-prepaid-billing)); stablecoin and UPI-type pushes have no chargebacks ([Stripe stablecoin](https://docs.stripe.com/payments/stablecoin-payments)) |
| Free-credit farming | Vendors cap or remove free tiers (below) |

##### 5.2 Controls vendors publish
| Control | Who, and the rule |
|---|---|
| Prepay before use | OpenAI (default for new API accounts), Gemini (default from 2026-03-23), Replicate (all new accounts since 2025-07-16), Together, Anthropic |
| Usage tiers that grow with payment history | OpenAI: $5 → $500/mo usage, $100 → $5,000, $500 → $200,000 (by total credit purchases). Gemini: $5 → $250/mo cap, $100 → $2,000, $1,000 → $20k-100k+. Anthropic: Evaluation tier for new orgs "part of how Anthropic prevents fraud and abuse", Start cap $500/mo |
| Max balance and max recharge tied to trust | OpenAI ("trust tier, based on usage and payment history") |
| Small early-charge thresholds instead of prepay | Groq: charges at lifetime usage $1, $10, $100, $500, $1,000; India billing addresses $1, $10 then every $100. Fly.io: mid-month threshold charges for orgs created since 2026-12-09. Modal: auto-charge on first thresholds. Metronome: "spend threshold billing" "to reduce fraud in Product-Led Growth workflows" |
| Card checks | Fly.io: pre-authorises a small amount (usually < $10) at signup; prepaid cards can't be the default method. Together: small $0-type authorisation hold to verify card. India: 3DS required on international card payments to Indian businesses (Stripe) |
| Identity checks | OpenAI organisation verification: original government ID, selfie; "individuals can verify only one account or organization" ([help](https://help.openai.com/en/articles/10910291-api-organization-verification)) |
| Limits on auto top-up | xAI: at most 5 auto top-ups per 24 h (search snippet); Autumn: 30-second cooldown + per-month purchase limit; OpenAI/Gemini/Vercel: monthly auto-recharge cap |
| Free tier constraints | OpenRouter: free models 50 requests/day, 1,000/day after buying 10 credits. Vercel: free tier limited to a model subset; BYOK only with purchased credits. Together: no free trial, no API keys before first $15 purchase. E2B: $100 one-time, blocked without card |
| Spend caps per key/project | Anthropic workspace limits; E2B per-project monthly limit; Vercel budgets per team/project/key/member; Cloudflare gateway spend policies |
| Payout hold (MoR side) | Polar: accounts created on/after 2026-05-12 wait 7 days before withdrawal (third-party, [checkoutpage](https://checkoutpage.com/blog/polar-sh-pricing)) |
| Leaked keys | GitHub secret-scanning partner programme revokes leaked OpenAI/Anthropic keys: unverified, from memory |

##### 5.3 What this implies for a $5 wallet
- Prepay alone stops "use now, never pay"; it does not stop stolen-card top-ups or post-spend chargebacks. Add: 3DS on first purchase, a low max balance and a low max single top-up for new accounts (e.g. $20-50) that rises with clean payment age, a cap on how much a new account can spend per hour regardless of balance, and a hold of a few days before a new account can use the most expensive models or GPU compute.
- Keep free credits small, tied to a verified identity signal (phone or card check), and gated to cheap models, as OpenRouter and Vercel do.

---

#### 6. Wallet design practice

##### 6.1 Ledger
- Double-entry, append-only. Stripe's Ledger: "Transactions previously published into Ledger cannot be deleted or modified"; corrections by reversal; clearing accounts must net to zero, and "Find the clearing Accounts with nonzero balance" catches missing events; ~5 billion events/day ([stripe.dev, 2024-02-16](https://stripe.dev/blog/ledger-stripe-system-for-tracking-and-validating-money-movement)).
- Modern Treasury: accounts, transactions, entries; "money cannot be moved without specifying the source and destination"; "Money can't be double-spent, even when transactions are written out of order or in parallel" ([2025-08-13](https://www.moderntreasury.com/journal/how-to-scale-a-ledger-part-i)).
- Stripe credit grants sit on "an immutable, append-only ledger" with ledger balance vs available balance ([docs](https://docs.stripe.com/billing/subscriptions/usage-based/billing-credits)). Dodo records balance before/after and a source reference on every ledger entry ([docs](https://docs.dodopayments.com/features/credit-based-billing)).
- Idempotency: the transfer id is the idempotency key, so a retry after a lost reply cannot apply twice (TigerBeetle, [data modelling](https://docs.tigerbeetle.com/coding/data-modeling/)).

##### 6.2 Units and precision
- Use integers: "map the smallest useful unit ... to 1" and compute on integers; the scale is hard to change later, so pick a finer one than cents up front (TigerBeetle).
- Arithmetic for this product (not from a source): a cheap model at $0.05 per million input tokens costs $0.00000005 per token; a 100-token call costs $0.000005. Cents cannot represent it; micro-dollars (1e-6 USD) represent one call but not one token. Store per-request charges in nano-dollars (1e-9 USD) or micro-dollars with per-request rounding, keep the wallet in the same unit, and round to cents only on invoices and display. Dodo lets custom credit units have 0-10 decimals, fixed at creation.

##### 6.3 Reserve then settle (streaming LLM calls and long compute)
- Two-phase transfers: a pending transfer reserves funds; post settles the actual (possibly smaller) amount and returns the rest; void releases; a timeout expires the hold; "the second step ... will never cause the accounts' configured balance invariants" to break ([TigerBeetle two-phase](https://docs.tigerbeetle.com/coding/two-phase-transfers/)).
- Pattern: before a call, reserve max_tokens x output price + input estimate (or a per-second compute budget for a VM/sandbox lease); stream; settle the actual usage; void on failure. For long compute, reserve in chunks (e.g. 5 minutes) and extend.

##### 6.4 Negative balance, grace and cut-off
- Market tolerance: Gemini overrun ~10 minutes, deducted from next purchase; OpenAI "may continue briefly", negative deducted; Mistral slight dip; Cloudflare negative charged next month; Replicate overrun charged at month end; Anthropic hard stop; Dodo offers four overage modes (forgive, bill, carry deficit, auto-repay). With reserve-then-settle the negative tail is bounded by one request's overrun.
- Gate requests on your own balance: Dodo deducts every ~1 minute and says not to rely on it for per-request access; Polar and Dodo do not block at zero; Autumn's SDKs fail open.

##### 6.5 Alerts and auto top-up
- Thresholds: Metronome minimum $5 threshold, recharge-to at least $10 above; Replicate threshold min $5, reload-to min $15; OpenAI min recharge $5; Mistral email at 80% of the last top-up; xAI warning at 80% of monthly auto top-up limit; monthly caps on automatic charges at OpenAI, Gemini, Vercel, xAI.
- Pitfall: Metronome notes that a threshold measured across several credit types can fail to fire (a separate credit type kept the combined balance above threshold).
- India-issued cards cannot do instant threshold auto-recharge (section 4.3).

##### 6.6 Burn order
- Promotional/free first is the common rule: OpenAI ("Free credits are used before purchased credits"), Railway, DeepSeek (granted first).
- Engines default to soonest-expiry first: Stripe (priority, then earliest expiry, then promotional category, then effective date); Lago (priority 1-50, then soonest expiry, no-expiry last); Dodo (FIFO by soonest expiry).
- Promotional-first protects paid balance and revenue recognition (paid credits are deferred revenue; promo credits are not).

##### 6.7 Expiry
- One year from purchase is the norm (section 1); each top-up has its own clock (fal: each purchase starts its own 365-day expiry). Orb argues expiry gives "a contractual incentive for use" and lets unused credit be recognised. Against: Together and DeepSeek do not expire; escheat and consumer law limit how much breakage you can keep (section 4.4).

##### 6.8 Dollars vs invented credit units
- For credits: discounts are just a lower price per credit; one unit spans tokens, API calls and compute; Metronome supports an "AI Credit" custom unit ([Stripe token billing](https://docs.stripe.com/billing/token-billing)); Orb leans towards custom credits for discounting ([Orb guide](https://www.withorb.com/blog/an-ai-founders-guide-to-prepaid-credits)).
- For dollars: the labs and gateways that customers compare against (OpenAI, Anthropic, Gemini, OpenRouter, Vercel, Cloudflare) all show a dollar balance; a dollar balance makes pass-through pricing and markups readable; an invented unit invites "how much is a credit" questions and, if it can be bought and spent like money, still has the same stored-value analysis.
- Middle path seen in engines: dollar-denominated wallet internally, optional display unit; Lago and Flexprice wallets carry a credit-to-currency rate.

##### 6.9 Multi-currency
- Lago: each wallet has its own currency and only pays invoices in that currency. Stripe: credit grant currency must match the invoice. Practical: keep the wallet in USD; present the top-up price in local currency (Stripe India supports 135+ presentment currencies for exports); conversion fees fall on the customer or on you depending on rail (Dodo "Adaptive Currency": customer pays 2-4% FX).

---

#### What I could not verify
1. Stripe US standard rates from stripe.com itself (the site served the India page): 2.9% + $0.30 and +1.5% international come from two third-party pages dated 2026-10/11; +1% conversion, ACH 0.8% cap $5, Link pricing, stablecoin 1.5%, US dispute fee amounts ($15 + $15 countered) are from memory.
2. PayPal US fees (page returned 403): all PayPal numbers from memory.
3. Amberflo pricing and features (TLS failure on its site).
4. Anthropic's minimum credit purchase (not stated on the support page).
5. xAI minimum top-up ($5 auto vs $25 in a search snippet) and the 5-per-24-hour auto top-up cap (search snippet only).
6. DeepSeek terms (official FAQ is now a redirect stub; figures from search summaries of it).
7. fal minimum top-up and auto top-up; Vercel free-credit amount and purchased-credit expiry; Cloudflare minimum top-up and expiry; Railway credit details; Fly credit expiry.
8. Real-time balance latency for Metronome, Orb, OpenMeter, Flexprice, Autumn (none published); event-dedup semantics for Stripe Meters, Lago, OpenMeter, Dodo.
9. Whether Dodo Payments, Polar or Creem onboard sellers incorporated in India.
10. Pricing for Kong Konnect Metering & Billing; Autumn's own pricing; Chargebee plan labels.
11. EU voucher directive text, VAT Art. 65, CRD Art. 14/16 (EUR-Lex returned empty pages): stated from memory.
12. India GST (s.2(6), s.13(12), LUT RFD-11, time of supply), FEMA realisation period, RBI PA-CB Rs 25 lakh cap, RBI INR 1 lakh category relaxation: from memory. RBI e-mandate rules are verified only through Stripe's documentation of them.
13. US state money-transmitter exemptions, state gift-certificate laws, escheat rules for credit balances: from memory; needs counsel.
14. ASC 606 breakage and principal/agent guidance: from memory.
15. GitHub secret-scanning revocation of leaked AI keys: from memory.
16. Exact closing date and price of Stripe's Metronome deal (third-party reports: 2026-01-14, ~$1B unconfirmed).

## Notes F1. LLM gateways: what they can do for billing, alternatives, provider terms

### F1: What an LLM gateway can and cannot do for billing, the alternatives, and provider rules on reselling

Research date: 2026-12-14. Web research only. Every claim carries a source URL and either the date printed on the page or "seen 2026-12-14". Items marked **(unverified, from memory)** were not confirmed this session. Items marked **(third-party)** come from blogs or competitor pages, not the vendor.

Research limits hit during this session: the shared web-search budget ran out part-way through topic 3, so the rest was done by fetching known official URLs. x.ai legal pages returned HTTP 403 (not worked around). portkey.ai/pricing now redirects to Palo Alto Networks (not followed).

Note on versions: model names and prices below are as printed on the vendor pages on 2026-12-14 (for example "Claude Opus 5.5", "gpt-6.3-astra", "Gemini 3.8 Flash"). They change often; recheck before quoting in a price list.

---

#### Key findings (short)

1. **LiteLLM has no wallet.** It has spend caps (budgets) per key, team, user, customer and so on, checked before each call against a Redis counter, plus (since v1.84.0, default on) a *reservation* of the request's worst-case cost. A prepaid wallet has to be built on top: the vendor's billing system holds the balance and sets or raises the LiteLLM budget. LiteLLM's own docs recommend this pattern ("LiteLLM reports the model cost; your billing system applies the markup and sends the invoice").
2. **Budgets are not a hard ceiling.** LiteLLM says so itself ("does not make a budget a hard ceiling"). Vercel calls its budget "a soft cap". Cloudflare says "eventually consistent". Independent load tests show LiteLLM holds a cap under a 30-request burst with reservation on, overshoots 200 % with it off, and once under-recorded 10.5 % of spend in an older version during a DB stall.
3. **Markup now exists in LiteLLM** (provider margin, percent or fixed per request; customer surcharge, percent only, 0-10, since v1.112.0; budgets enforced on the surcharged amount). Whether the customer surcharge needs an Enterprise licence is unclear.
4. **Several alternatives have per-customer keys with credit caps built in**: OpenRouter (Management API, 5.5 % fee on credit purchases), Vercel AI Gateway (API-key budgets, no token markup), Cloudflare (metadata-split spend policies, 5 % fee on credits), Requesty, Bifrost (Apache-2.0, self-hosted). Kong (ex-OpenMeter) and Stripe/Metronome supply the wallet and invoicing side but say the gateway does not block on its own.
5. **Every major provider allows building a product whose end users consume the model and charging for it; every one forbids reselling raw access or API keys.** A hosted OpenAI-compatible endpoint that customers' installs call with a per-customer key sits close to that line. Anthropic and Groq allow resale only "as expressly approved"; OpenRouter's terms ban "reselling API access to Models". Get written confirmation.
6. **Cost accuracy is the hard part**: cache writes vs reads, long-context tiers (100k, 200k, 272k thresholds), reasoning tokens, server-side tools billed per call with org-level free allowances, service tiers (batch, flex, fast/priority, ultrafast), data-residency uplifts, providers that keep billing after a stream is aborted, and a ~30 % tokenizer change on newer Claude models.

---

#### 1. LiteLLM Proxy, feature by feature

##### 1.1 Licence, price, release cadence

| Item | Finding | Source |
|---|---|---|
| Licence | MIT for everything outside `litellm/enterprise/`; that directory "is licensed under the license defined in litellm/enterprise/LICENSE" (paid licence needed in production). | https://raw.githubusercontent.com/BerriAI/litellm/main/LICENSE (seen 2026-12-14) |
| Open-source tier (vendor's list) | "Free forever, self-hosted": 100+ providers, virtual keys plus users and teams, spend tracking, budgets and rate limits, fallbacks, request/response logging, Prometheus metrics. | https://www.litellm.ai/pricing (seen 2026-12-14) |
| Enterprise tier | Price not published: "Annual, sized to your usage", based on annual gateway request capacity, architecture and support, "never per token". Adds SSO/SCIM, OIDC/JWT auth, audit logs, secret managers and key rotation, org and team admin roles, multi-region control plane, 24/7 SLA support, air-gap; comparison table adds spend breakdown by org, tag-based spend tracking, RBAC. 30-day trial key; AWS Marketplace. | same |
| Third-party price estimates | ~USD 250/month "Basic", USD 250-2,500/month overall. **(third-party, competitor, unverified)** | https://www.truefoundry.com/blog/litellm-enterprise (seen 2026-12-14) |
| Release cadence | 10 tags between 10 and 13 Dec 2026, up to 3 per day: stable lines v1.113.x and v1.112.x, LTS 1.108.x, pre-releases v1.114.0-rc.N and v1.115.0-dev.N. | https://github.com/BerriAI/litellm/releases (seen 2026-12-14) |

##### 1.2 Identities

| Identity | OSS or Enterprise | Notes | Source |
|---|---|---|---|
| Virtual keys | OSS | Per-key `max_budget`, `budget_duration`, rpm/tpm. | https://www.litellm.ai/pricing ; https://docs.litellm.ai/docs/proxy/budgets |
| Internal users | OSS | User budget covers personal keys, and team keys only if `apply_user_budget_to_team_keys` is on. A key in a team ignores the owner's personal budget (third-party test, v1.104.0). | https://docs.litellm.ai/docs/proxy/budgets ; https://dplouffe.ca/2026/10/07/litellm-budget-limits-postgres/ (2026-10-07) |
| Teams, team members | OSS | `team_member_budget` / `max_budget_in_team`. | budgets page |
| Organizations | Org budgets **Enterprise**; org admin roles Enterprise | | budgets page; pricing page |
| Projects | **Enterprise** | Keys in a project also count toward the team. | budgets page |
| End users (legacy "customers") | OSS | Identified by the OpenAI `user` field or a customer header; one budget per customer shared across all keys. `max_end_user_budget_id` points at a `/budget/new` budget; the old float `max_end_user_budget` is reported as no longer enforced **(third-party)**. | budgets page; https://github.com/magnus919/agent-skills/blob/main/litellm/references/03-keys-teams-budgets-spend.md |
| Customer Management (new, since v1.111.0) | OSS up to **5 customer orgs x 5 teams x 5 members**; Enterprise removes the limits | Headers `x-litellm-customer-org-alias` and `x-litellm-customer-member-id`; costs recorded at member, team and org; budget templates; `/management/v1/customer_portal/limits` reports `limits_apply`. Needs PostgreSQL. | https://docs.litellm.ai/blog/customer-management (2026-11-13); https://docs.litellm.ai/docs/proxy/customer_management/api_reference (seen 2026-12-14) |
| Applications | Not stated | Since v1.112.0: a team, project or key type counts as an "application"; spend tracked per application and customer. | https://docs.litellm.ai/docs/proxy/customer_management/applications.md (seen 2026-12-14) |
| Tags, model access groups, agent sessions | Budgets listed on budgets page; tag-based spend *reports* Enterprise | `max_budget_per_session` for agent sessions. | budgets page; pricing page |

The 5x5x5 free limit matters: a vendor with thousands of customers cannot use Customer Management without Enterprise. The legacy end-user budget or one virtual key per customer are the OSS routes.

##### 1.3 Budgets: fields, when they are checked, which spend figure

Fields (https://docs.litellm.ai/docs/proxy/budgets and the Customer Management API reference, seen 2026-12-14):
- `max_budget` (USD), `soft_budget` (notification only: "This value does not block requests"), `budget_duration` (30s, 30m, 24h, 30d, 1mo; reset in a chosen timezone), `budget_limits` (extra windows, Customer Management accepts only "1mo" and "12mo"), `cap_policy` (`pause_until_reset` or `pause_allow_increase`), temporary increases with expiry.
- Per-model budgets: **Enterprise** ("Per-model budgets (Enterprise)"; per-model budgets for orgs, projects, tags since v1.114.0-rc.1).
- Budget reset job runs every 10 minutes by default, so short durations do not reset that fast (third-party test, v1.104.0, https://dplouffe.ca/2026/10/07/litellm-budget-limits-postgres/).

When checked:
- "Before it calls the provider, LiteLLM checks every budget that applies to a budget-enforced request, and a request over any of them is refused." "Each budget is checked on its own, so the strictest active cap wins." Refusal: HTTP 422 `budget_exceeded` (429 if configured, 429 for router budgets, 503 under fail-closed when spend cannot be read). Source: budgets page.
- Models priced at USD 0 skip budget checks (budgets page; https://docs.litellm.ai/docs/proxy/custom_pricing).
- Without a database, budgets do not cap spend; the global `litellm_settings.max_budget` only logs a startup warning (fails open) while virtual keys fail with 500 (third-party test, 2026-10-07, v1.104.0).

Which spend figure, and how it is updated (https://docs.litellm.ai/docs/proxy/fail_closed_budgets, seen 2026-12-14):
- "Budget checks read a shared Redis counter, and the database catches up in the background." The DB is read only when the counter is missing, reads below cached spend, or for a budget window. If Redis is unreachable, requests are admitted on whatever spend can still be read, including the worker's in-memory copy.
- "A Redis restart from an old snapshot can bring a counter back lower than the spend already recorded."
- Fail-closed mode (`general_settings.fail_closed_budget_enforcement: true`, since v1.90.0, default off): budgeted requests must verify spend against Redis or the DB or get 503; adds up to one DB read per budget, cached 5 s per worker; uses the higher of Redis and DB. Does not cover the whole-proxy budget.
- DB writes are batched: `proxy_batch_write_at` default 10 s; production guide recommends 60 s. https://docs.litellm.ai/docs/proxy/config_settings ; https://docs.litellm.ai/docs/proxy/prod (seen 2026-12-14). Above ~1K RPS enable batched spend writes plus the Redis transaction buffer; spend rollups use `SPEND_ROLLUP_LOCK_TIMEOUT_MS` (5,000 ms) and are requeued on timeout. https://docs.litellm.ai/docs/proxy/db_sizing (seen 2026-12-14).

Budget reservation (https://docs.litellm.ai/docs/proxy/budget_reservation, seen 2026-12-14):
- Since v1.84.0, **on by default**; `disable_budget_reservation: true` since v1.90.0.
- Hold = input tokens + output cap at the model's rates. Output cap from `max_tokens` / `max_completion_tokens` / `max_output_tokens`, limited to the model's output limit; if none is sent, **16,384 tokens** or the model limit if lower. Multiplied by `n`. Uncountable input is held at the model's input limit. Embeddings, rerank, moderation hold input only. Taken before routing, so a model group holds its **most expensive** deployment's price.
- "Once the response is priced, LiteLLM replaces the hold with the actual cost." Failed requests settle at zero. "A client cancel after the provider call starts settles at input cost." Holds are renewed during long requests.
- Not reserved: whole-proxy budget, per-model budgets, Customer Management `max_budget` (its windows are held), agent-session budgets, router budgets, free models, requests that cannot be priced before the call (e.g. per-image generation), batches (hold released after submission; cost recorded at batch completion). "AI tool spend is checked against the budget row, but nothing is reserved" (search snippet of the fail-closed page).
- If some room remains but less than the hold, the request is admitted with a smaller hold and can overshoot slightly (fail-closed refuses instead; the fail-closed page and the reservation page partly contradict each other on this).
- "Holds live in the spend counters that workers share through Redis, so without Redis each worker sees only its own holds."
- The hold "does not make a budget a hard ceiling."

Measured overshoot and drift:
- budgetproof harness (DEV article dated Dec 12, measurements 26 Nov 2026, v1.111.0 and v1.104.2; USD 0.01 per request, USD 0.10 cap): burst of 30 with reservation on passed in all repeats; **reservation off: 30 of 30 served, +200 %**; sequential with reservation off: 11 served (+10 %). Slow DB (12 s): v1.104.2 left USD 0.02 of 0.19 (~10.5 %) unrecorded in 1 of 5 repeats (Prisma P2028); v1.111.0 recorded every cent in 10 of 10. Fail-closed returned 503 and charged nothing. Streaming not tested. https://dev.to/harshit3355/30-requests-a-cap-of-10-do-litellm-budgets-hold-under-load-49m1 ; https://github.com/harshit3355/budgetproof
- GitHub issues (status checked only where stated):
  - #52362 (opened 2026-11-17, v1.108.10, open, fix PR #52383): client disconnects from a streamed `/responses` request before output; reservation never released; Redis counter drifts above DB; about USD 0.25 leaked per abandoned request at gpt-5.4 prices; false `budget_exceeded`. https://github.com/BerriAI/litellm/issues/52362
  - #35829 (opened 2026-08-04, closed 2026-09-03 via PR #39441, reported still live in v1.104.2 on 2026-10-09): a provider's `usage.cost` is copied verbatim as USD with no unit check; nano-dollar values recorded as USD 3,144,000 per request and spend of 26 million against a USD 25 budget. https://github.com/BerriAI/litellm/issues/35829
  - #26672 enforcement bypassed in v1.82.3; #12905 user budget not enforced for team keys; #17054 org budget not enforced; #27480 tag budget skipped when tags come via header; #40020 process-local `_current_cost` never resets; #53018 doubled counter (not reproduced by budgetproof). Current status of these not checked. https://github.com/BerriAI/litellm/issues/26672 etc.
  - PR #34742: atomic per-session reservation at admission (merge status not confirmed). https://github.com/BerriAI/litellm/pull/34742

##### 1.4 Prepaid credits, wallet, margin, markup, custom prices

| Feature | Exists? | Detail | OSS/Ent | Source |
|---|---|---|---|---|
| Prepaid wallet / credit balance | **No** | API reference has no credits or balance concept; it uses caps, counters and `effective_budget`. The blog pattern: sell a USD 100 pack, set a USD 60 member cap, keep the rest as margin; "LiteLLM reports the model cost; your billing system applies the markup and sends the invoice." | n/a | https://docs.litellm.ai/blog/monetize-ai-agents (2026-11-16); API ref |
| Budget webhooks | Yes | `customer_budget_webhook`: `soft_budget_crossed`, `budget_crossed`; fires after a positive spend update commits; **best effort, 10 s timeout, no retry queue or replay**; reconcile with usage reads. Also generic Slack, webhook and email budget alerts. | OSS (callback) | API ref; budgets page |
| Provider discount | Yes | `cost_discount_config`: percent per provider; headers show original and final cost. | not stated | https://docs.litellm.ai/docs/proxy/provider_discounts (seen 2026-12-14, via search) |
| Provider margin | Yes | `cost_margin_config`: `global` or per provider; percent (0.10) or `fixed_amount` per request. Order: base, then discount, then margin. Headers `x-litellm-response-cost-margin-amount`, `-percent`. Aimed at "internal chargebacks". | not stated | https://docs.litellm.ai/docs/proxy/provider_margins (undated, footer 2026) |
| Customer surcharge | Yes, since v1.112.0 | `cost_margin_config.customer`, percent only (0-10; "A fixed amount per request is not supported"); "Customer budgets are enforced against the billed amount"; recorded as `x-litellm-response-cost` (billed) vs `x-litellm-response-cost-original`, `metadata.cost_breakdown.customer_margin_amount`, `total_customer_margin_spend`. Per-application override merged 2026-11-18 (PR #52492). Requests without a customer are never surcharged. | **Unclear**: the fetched page shows no Enterprise marker; one search summary said it is marked Enterprise | https://docs.litellm.ai/docs/proxy/customer_management/customer-surcharge ; https://github.com/BerriAI/litellm/pull/52492 |
| Custom per-model prices | Yes | `model_info` overrides: per input/output token, cache creation/read, `cost_per_second` (v1.105.0+, "full request duration, including streaming until the last chunk"), per image, `_above_200k_tokens` tiers (video `_above_128k_tokens`), audio, reasoning, character-based, priority/PayGo, flex/batch, per-page OCR. Setting any custom field detaches that deployment from the default cost map. `pricing_provider` fixes USD 0 billing when an OpenAI-compatible route serves another provider's model. | OSS (no marker) | https://docs.litellm.ai/docs/proxy/custom_pricing (footer 2026) |

##### 1.5 Billing integrations, spend logs

- Lago callback (`litellm.callbacks=["lago"]`, `LAGO_API_CHARGE_BY` default `end_user_id`), OpenMeter callback (logs successful calls; OpenMeter connects to Stripe). No native Stripe callback found. https://docs.litellm.ai/docs/observability/lago ; https://docs.litellm.ai/docs/observability/openmeter ; https://docs.litellm.ai/docs/proxy/billing (seen 2026-12-14). Search results also list CloudZero, Vantage, Mavvrik integrations (not opened).
- `/global/spend/report` with `group_by` is Enterprise; non-admin access to `/spend` endpoints needs Enterprise. https://docs.litellm.ai/docs/proxy/cost_tracking (seen 2026-12-14)
- Spend-log table growth: "1-2 KB per logged request without prompts"; `store_prompts_in_spend_logs` ~10x; formula `RPS x 86400 x retention days x bytes`; at 10K RPS 0.86-1.73 TB/day before indexes and WAL; connection exhaustion ("too many clients") warned; a read replica does not remove write contention. https://docs.litellm.ai/docs/proxy/db_sizing (seen 2026-12-14)
- Pre-creating a spend-log partition blocked every SpendLogs insert (fix PR #53858). https://github.com/BerriAI/litellm/pull/53858
- Retention setting exists (max retention plus cleanup interval). https://docs.litellm.ai/docs/proxy/config_settings

##### 1.6 Cost tracking beyond chat

| Surface | Cost tracking | Notes | Source |
|---|---|---|---|
| Chat, Responses, Anthropic Messages | Yes, usage x cost map; `x-litellm-response-cost` header | Tier pricing (Vertex PayGo/priority, Bedrock service tiers) applied "when the response includes tier metadata". Zero-cost requests with usage log a warning and `litellm_zero_cost_requests_total`. | https://docs.litellm.ai/docs/proxy/cost_tracking |
| Embeddings, rerank, moderation | Yes | Reservation holds input only. | budget_reservation |
| Images | Yes (per-image keys) | Cannot be reserved before the call when priced per image. | budget_reservation; custom_pricing |
| Audio speech / transcription | Price keys exist (audio, per-character, per-second) | Not separately documented on the cost-tracking page. | custom_pricing |
| Video | `_above_128k_tokens` variant listed | | custom_pricing |
| OCR | Per-page key | | custom_pricing |
| Realtime | Yes since v1.66.0 | | https://docs.litellm.ai/release_notes/v1.66.0-stable/v1.66.0-stable |
| Batches | Cost recorded on completion | Budget can be exceeded before it is seen. | budget_reservation; dplouffe.ca |
| Search (`/search`, Perplexity-compatible) | Yes | Providers: perplexity, tavily, parallel_ai, exa_ai, brave, google_pse, dataforseo, firecrawl, searxng, linkup, duckduckgo, searchapi, serper, you_com and others; cost tracking added v1.79.0 for Google PSE, Tavily, Parallel AI, Exa; `input_cost_per_query` per tool, else cost-map price. | https://docs.litellm.ai/docs/search/ ; https://docs.litellm.ai/release_notes/v1-79-0 |
| Built-in provider tools (e.g. OpenAI web search, Anthropic web search) | Not confirmed this session | Cost-map field for web-search context cost exists **(unverified, from memory)**. | n/a |
| MCP gateway | Yes, configured | `mcp_info.mcp_server_cost_info`: `default_cost_per_query`, `tool_name_to_cost_per_query`; or a custom `async_post_mcp_tool_call_hook`. Whether MCP cost counts against budgets not confirmed. | https://docs.litellm.ai/docs/mcp_cost |
| A2A agents | Yes since v1.80.10 | Flat cost per query or per-token pricing; attributed to the calling key. | https://docs.litellm.ai/docs/a2a_cost_tracking ; https://docs.litellm.ai/release_notes/v1-80-10 |

##### 1.7 Pass-through endpoints for arbitrary HTTP APIs

https://docs.litellm.ai/docs/proxy/pass_through and https://docs.litellm.ai/docs/proxy/pass_through_cost_tracking (seen 2026-12-14):
- Define `path` -> `target`, `include_subpath`, per-method targets; inject upstream credentials with `headers` (e.g. `Authorization: os.environ/...`), `forward_headers`, `default_query_params`.
- Virtual-key auth on custom pass-through routes: `auth: true` is marked **"(Enterprise)"**; `allowed_passthrough_routes` / `denied_passthrough_routes` are Enterprise. Built-in provider pass-throughs (Anthropic, Vertex, OpenAI) accept virtual keys in their documented headers.
- Cost: flat `cost_per_request` (defaults to 0.0 on config-defined endpoints), or the target reports `x-litellm-response-cost` (USD) and `x-litellm-total-tokens` in response headers, which win over the flat value; read on error responses too; a target that learns its cost only after streaming cannot report it. "Recorded cost counts toward budgets the same way any other request's cost does"; pre-call checking/reservation for pass-through is not described. OpenAI pass-through tracks chat, embeddings, images, image edits, Responses; vLLM pass-through has no cost tracking.

So: arbitrary non-LLM APIs (search, scraping, TTS vendors) can be fronted and charged a flat fee per call in OSS, but authenticating customers with virtual keys on custom routes needs Enterprise.

##### 1.8 Reliability and security history in 2026

| Date | Event | Source |
|---|---|---|
| 2026-03-24 | PyPI releases 1.82.7 and 1.82.8 backdoored (`litellm_init.pth` runs on every Python start); "TeamPCP"; entry via the Trivy dependency in CI; live ~40 min. Later analysis tied a 153 GB stolen archive to ~2,488 corporate domains. | https://docs.litellm.ai/blog/security-update-march-2026 ; https://futuresearch.ai/blog/litellm-pypi-supply-chain-attack/ ; https://www.helpnetsecurity.com/2026/10/22/litellm-compromised-supply-chain-attack-pypi-docker/ |
| 2026-04-20 | CVE-2026-42208 (GHSA-r75f-5x8p-qvmc), pre-auth SQL injection in proxy API-key verification, CVSS 9.3, v1.81.16-1.83.6, fixed 1.83.7 (vendor recommends 1.83.10-stable); first exploitation seen 2026-04-26; in CISA KEV. | https://docs.litellm.ai/blog/cve-2026-42208-litellm-proxy-sql-injection ; https://www.sysdig.com/blog/cve-2026-42208-targeted-sql-injection-against-litellms-authentication-path-discovered-36-hours-following-vulnerability-disclosure ; https://labs.cloudsecurityalliance.org/research/csa-research-note-litellm-cve-2026-42208-ai-proxy-sqli-20260/ |
| 2026-10-21 | 1.107.0 malicious on PyPI (11:39-13:23 UTC) and on Docker tags `v1.107.0`, `latest`, `main-latest`, `main-stable` (11:46-14:20 UTC): credential stealer targeting cloud keys, SSH, browser data, AI-tool auth files and LiteLLM DB credentials. Entry: admin key for an internal LiteLLM deployment committed to a public repo on 2026-05-27 and never revoked; GitHub CLI OAuth tokens of three engineers used. Enterprise customers on the private registry unaffected. Safe version cited: v1.106.2. | https://www.microsoft.com/en-us/security/blog/2026/10/23/inside-the-litellm-1-107-0-supply-chain-compromise-credential-theft-through-python-startup-hooks/ ; https://www.helpnetsecurity.com/2026/10/22/litellm-compromised-supply-chain-attack-pypi-docker/ |

Implication for a hosted gateway: pin exact versions and image digests, never track `latest`/`main-stable`, and keep provider keys out of the gateway's environment where possible.

---

#### 2. Alternatives

##### 2.1 Comparison table

| Option | Per-customer budget / credit enforcement | Markup support | Cost figure from | Non-LLM coverage | Self-host / licence | Price |
|---|---|---|---|---|---|---|
| **LiteLLM OSS** | Budgets per key, user, team, legacy end user; Customer Mgmt limited to 5x5x5 without Enterprise; reservation default on | Provider margin, customer surcharge (licence unclear) | Provider usage x cost map (or provider-reported `usage.cost`) | Embeddings, images, audio, search, MCP, A2A, pass-through flat fee | Yes, MIT except `enterprise/` | Free; Enterprise unpublished |
| **OpenRouter** (as single upstream) | Management API creates a key per customer with `limit` and `limit_reset` (daily/weekly/monthly, midnight UTC) and `include_byok_in_limit`; at the limit "403 Forbidden ... Key limit exceeded"; enforcement timing and concurrency not documented | None built in (you mark up outside) | OpenRouter's own charge in `usage.cost` on every response ("The total amount charged to your account") | Chat models incl. multimodal; other surfaces not checked | No | 5.5 % on credit purchases (Standard), 8 % Business, Enterprise discounts; BYOK first USD 25,000/month list-price inference free then 5 % |
| **Vercel AI Gateway** | Budgets for team, project, API key, team member; API-key budgets via REST (`aiGatewayQuota`), 402 `quota_for_entity_exceeded`; "soft cap ... the request that crosses the limit still completes"; new budget may not count for 1-2 min; BYOK spend excluded from budgets | None (no-markup reseller) | Gateway rates = provider list price | Embeddings, images, video, batch listed for regional fee | No | No token markup; customer pays card processing fees; add-ons (custom reporting USD 0.075/1k writes, USD 5/1k queries; team-wide allowlist/ZDR USD 0.10/1k; regional 5 %; BYOK without fallback USD 0.20/1k) |
| **Cloudflare AI Gateway** | Spend limits being replaced by Policies; rules split by metadata value (e.g. `user_id`) give each user a budget; 20 rules per gateway; 429 at limit; "eventually consistent" | None | "best-effort estimation" from tokens x model price | Workers AI models + OpenAI, Anthropic, Google AI Studio, Vertex, xAI, Groq | No | Gateway free; Unified Billing 5 % fee on credits; card only; negative balance charged next month |
| **Portkey** (now Palo Alto Networks) | Budget limits (USD or tokens) on integrations/workspaces, Enterprise and "select Pro" | Not found | Portkey pricing data; unpriced models do not count | 3,000+ models, MCP, agents | Gateway open-sourced 2026-03-24 (MIT per third party); per-key budgets reported as paid | Pricing page redirects to PAN sales |
| **Helicone** | Not found | 0 % markup on gateway credits **(third-party)** | n/a | n/a | Open source (licence not stated) | Hobby free, Pro USD 79, Team USD 799; in maintenance mode since Mintlify deal (2026-03-03), since then sold again to Experiential Labs |
| **Kong Konnect Metering & Billing** (ex-OpenMeter) | Prepaid credit wallets (since 2026-07-01): at zero "block the usage automatically or allow it to go negative"; but "AI Gateway does not automatically block traffic when a customer's entitlement is exhausted" (needs webhook or rate-limit policy) | Rate cards, credits as custom unit | Token counts from AI Proxy plugin events | Any API traffic | OpenMeter self-hosted exists; Konnect is SaaS | Not published |
| **Bifrost** (Maxim) | Customer, team and virtual-key budgets; reset 1m..1Y, calendar-aligned option; overrides; 402 `budget_exceeded` | Not found | Not stated on governance page | MCP (listed under enterprise) | Apache-2.0, ~10.4k stars | OSS free; Enterprise adds BU, user, project budgets |
| **TensorZero** | Rate limits incl. cost-based, shared via Valkey/Postgres; no budget-cap feature found | Not found | Per-provider `cost` config in TensorZero | Embeddings | Self-hosted, open source (licence not verified) | Free |
| **Envoy AI Gateway** | Token-weighted global rate limits (`llmRequestCosts`, CEL) and QuotaPolicy (429); per-user via header selectors | No (tokens, not dollars) | Token usage from OpenAI-format responses | n/a | Apache Envoy project | Free |
| **agentgateway** | Token-bucket budgets per user/key; local per replica unless global limiter; dollar budgets via model cost catalog, but docs say cost-based rate limiting "not enforced correctly on the current build" | No | Model cost catalog -> `llm.cost` | MCP/A2A focus | Open source | Free |
| **Requesty** | Per-key monthly spend cap in console; HTTP 412 at cap; per-customer keys blog | Not found | Requesty | n/a | No | 5 % on top-ups **(third-party)** |
| **AWS Bedrock** | No real-time per-tenant cap; application inference profiles with cost-allocation tags flow to Cost Explorer / CUR 2.0 (up to 24 h, not retroactive); one profile per model; alerts via CloudWatch/SNS you build | n/a | AWS bill | Many model families | n/a | Provider list prices; regional endpoints +10 % for Claude 4.5+ |
| **Azure AI Foundry** | Not researched in depth | n/a | Azure bill | "Models sold by Azure ... billed through your Azure subscription, covered by Azure service-level agreements" | n/a | Claude in Foundry billed in CCUs, arrears only |
| **Vertex AI Model Garden** | Not researched in depth | n/a | GCP bill | | n/a | GCP ToS 3.3(c) restricts resale (section 3) |
| **Stripe / Metronome token billing** (billing layer, not a gateway) | Prepaid "AI credit" packs and top-ups; real-time enforcement not described | Managed rate cards = provider price + your markup (default and per model); prices synced for 800+ models | Usage events you send | Any custom unit | SaaS | Public preview; needs Metronome account |

##### 2.2 Sources and detail per alternative

**OpenRouter**
- Management API keys: create/rotate/delete keys, set budgets; use case "Automatically create unique API keys for each customer instance"; per-key `usage`, `usage_daily/weekly/monthly`, `byok_usage*`, `limit_remaining`; management keys cannot call completions; key list returns 100 per page. https://openrouter.ai/docs/guides/overview/auth/provisioning-api-keys (undated, seen 2026-12-14)
- At limit: 403 "Key limit exceeded"; workspace budgets "returns 403 Forbidden on the next request once any configured limit is reached"; BYOK counted at what OpenRouter would have charged; `include_byok_in_limit` defaults false. https://openrouter.ai/docs/guides/best-practices/capping-shared-agent-keys (seen 2026-12-14). One third-party guide says 402 instead; conflict noted.
- Fees: Standard 5.5 %, Business 8 % "when you buy credits, not on individual API requests"; Enterprise "Fee discounts available"; BYOK "USD 25,000 of list price inference / month with no fees, 5% fee after"; Business has no minimum, DPA on request, EU/US in-region routing; free models 20 rpm, 50/day (1,000/day after USD 10 purchases). https://openrouter.ai/pricing (seen 2026-12-14). Minimum fee USD 0.80 and 5 % crypto rate appear only in third-party blogs.
- Data policy: "We do not train on your data." "Provider-side retention can be disabled for the account or per request." (pricing page)
- Credits: refund requests within 24 h; platform fees non-refundable; crypto never refundable; OpenRouter "reserves the right to expire unused credits three hundred sixty-five (365) days after purchase". https://openrouter.ai/terms (Last Updated 2026-08-31)
- Cost field: `usage.cost` "The total amount charged to your account"; `cost_details.upstream_inference_cost` only for BYOK; token counts "calculated using the model's native tokenizer". https://openrouter.ai/docs/use-cases/usage-accounting (seen 2026-12-14)

**Vercel AI Gateway**: https://vercel.com/docs/ai-gateway/pricing (last_updated 2026-11-13) and https://vercel.com/docs/ai-gateway/observability-and-spend/budgets (last_updated 2026-11-19). Key quotes: "AI Gateway charges no markup and no platform fee on tokens." "You're responsible for any payment processing fees that may apply." "A budget is a soft cap, not a hard limit. The check runs at the start of each request, so the request that crosses the limit still completes and total spend can end up slightly over the budget." "Budgets limit usage; they do not reserve or purchase capacity." Budget-change API limit: 1,000 changes/hour per user, 2,000 per team. Per-request surcharges apply even to "a response the provider blocks on safety grounds and still charges for".

**Cloudflare AI Gateway**: https://developers.cloudflare.com/ai-gateway/reference/pricing/ (dateModified 2026-12-11); https://developers.cloudflare.com/ai-gateway/features/spend-limits/ (dateModified 2026-12-10); https://developers.cloudflare.com/ai-gateway/features/unified-billing/ (dateModified 2026-12-11). Spend limits launched 2026-06-05 (https://developers.cloudflare.com/changelog/post/2026-06-05-spend-limits/). Enforcement: checked before forwarding, but "Cost is recorded after a request completes, so concurrent bursts can briefly go over the limit." ZDR only for Unified Billing with Cloudflare-managed credentials. Logs: Workers Free 100,000 logs total; Workers Paid 10,000,000 per gateway (legacy logs).

**Portkey**: acquisition announced 2026-04-30, closed 2026-05-29 (https://www.paloaltonetworks.com/company/press/2026/palo-alto-networks-completes-acquisition-of-portkey-to-secure-ai-agents). Budget limits: https://portkey.ai/docs/product/ai-gateway/virtual-keys/budget-limits (seen 2026-12-14): USD minimum USD 1 or tokens minimum 100; weekly (Sunday 00:00 UTC) or monthly reset; cannot be edited once set; requests to unpriced models "will not count towards the providers's budget limit". Open-source announcement 2026-03-24 (https://lite.aol.com/tech/story/0022/20260324/9677252.htm); third-party review says per-key budgets remain paid and repo activity slowed after the acquisition (https://geekflare.com/open-source/portkey-gateway/, third-party).

**Helicone**: https://www.helicone.ai/pricing (seen 2026-12-14; banner "Helicone is now part of Experiential Labs"); https://helicone.ai/blog/joining-mintlify ; https://dealroom.co/news/179168-experiential-labs-acquires-llm-observability-startup-helicone (third-party).

**Kong**: https://konghq.com/blog/product-releases/metering-billing-prepaid-credits (2026-07-01); https://developer.konghq.com/ai-gateway/meter-llm-traffic/ (undated); https://developer.konghq.com/plugins/metering-and-billing/ ; https://konghq.com/blog/news/kong-acquires-openmeter . Credits: grants promotional / invoiced / externally settled; one fiat currency per wallet; "invoice overage" mode overflows to invoice.

**Bifrost**: https://github.com/maximhq/bifrost (Apache-2.0, seen 2026-12-14); https://docs.getbifrost.ai/features/governance (seen 2026-12-14).

**TensorZero**: https://www.tensorzero.com/docs/operations/track-usage-and-cost ; https://www.tensorzero.com/docs/operations/enforce-custom-rate-limits (seen 2026-12-14, via search summary).

**Envoy AI Gateway**: https://aigateway.envoyproxy.io/docs/capabilities/traffic/usage-based-ratelimiting ; https://aigateway.envoyproxy.io/docs/capabilities/traffic/quota-policy (seen 2026-12-14, via search summary).

**agentgateway**: https://agentgateway.dev/docs/kubernetes/latest/documentation/llm/cost-controls/budget-limits/ (seen 2026-12-14, via search summary).

**Requesty**: https://docs.requesty.ai/features/api-limits ; https://www.requesty.ai/blog/per-customer-llm-api-keys-and-budgets-saas ; fee from https://standardcompute.com/requesty-pricing (third-party).

**AWS Bedrock**: https://docs.aws.amazon.com/bedrock/latest/userguide/cost-mgmt-application-inference-profiles.html ; https://aws.amazon.com/blogs/machine-learning/manage-multi-tenant-amazon-bedrock-costs-using-application-inference-profiles/ (seen 2026-12-14, via search summary). Per-account limit on number of profiles not found.

**Azure Foundry**: https://learn.microsoft.com/en-us/azure/ai-foundry/foundry-models/concepts/models-sold-directly-by-azure (updated_at 2026-11-24). Claude in Foundry and Claude Platform on AWS: "Arrears only (postpaid); no prepaid credits", billed in Claude Consumption Units (USD 0.01 each). https://platform.claude.com/docs/en/about-claude/pricing (seen 2026-12-14)

**Stripe / Metronome**: https://docs.stripe.com/billing/token-billing (seen 2026-12-14): "Billing for LLM tokens is in public preview and available to all users with a Metronome account." "Stripe syncs model prices across providers, and you set your own margin." https://docs.metronome.com/guides/pricing-packaging/billing-model-guides/token-billing (undated): managed rate cards = provider price + markup; 800+ models; credit packs with payment-gated top-ups.

---

#### 3. Provider terms on passing API access through to end customers

Not legal advice. Clauses are quoted from the pages as fetched on 2026-12-14.

##### 3.1 Governing clauses

| Provider | Allowed | Prohibited | Source (date) |
|---|---|---|---|
| **OpenAI** | §2.2 grants "the right to use OpenAI's API to integrate the Services into Customer Applications" and "to make Customer Applications available to End Users". | §3.1 "Customer may not resell or lease access to its Account or any End User Account." §3.3(g) may not "buy, sell, or transfer API keys from, to, or with a third party". §3.3(e) no use of Output to build competing models (with exceptions). | https://openai.com/policies/services-agreement/ (Effective January 1, 2026) |
| **Anthropic** | A.1: use the Services "including to power products and services Customer makes available to its own customers and end users". | D.4: may not "access the Services to build a competing product or service" or "resell the Services except as expressly approved by Anthropic". D.5: "Customer is responsible for all activity under its account." | https://www.anthropic.com/legal/commercial-terms (page lists effective date Jun 17, 2025) |
| **Google Gemini API** | "You may only access the Services (or make API Clients available to users) within an available region." "You may use only Paid Services when making API Clients available to users in the European Economic Area, Switzerland, or the United Kingdom." | Incorporates the Google APIs Terms: §4(a)(1) may not "Sublicense an API for use by a third party" and "you will not create an API Client that functions substantially the same as the APIs and offer it for use by third parties." Grounding with Google Search results may not be resold. | https://aistudio.google.com/docs/terms (Effective March 23, 2026); https://developers.google.com/terms (Last modified November 9, 2021) |
| **Google Vertex AI / Google Cloud** | Customers build "Customer Applications" (software they create or host on GCP); a reseller programme exists ("customer of an unaffiliated Google Cloud reseller"). | §3.3: will not "(c) sell, resell, sublicense, transfer, or distribute any or all of the Services", nor (d)(iii) create multiple Customer Applications, Accounts or Projects "to simulate or act as a single" one or to avoid fees or quotas. | https://cloud.google.com/terms (seen 2026-12-14) |
| **xAI** | Current enterprise terms not readable (HTTP 403). | December 2024 enterprise version (search snippet): "Customer shall not, and shall not allow any third party (including any Permitted User) to: (a) sell, rent, lease or use any xAI Service for time sharing purposes"; no competing products unless the order form approves. Older consumer terms barred sublicensing/reselling and buying/selling API keys. A search snippet says the contracting party is now "SpaceX Super Intelligence LLC" (unverified). | https://x.ai/legal/terms-of-service-enterprise (403); snippet from https://x.ai/legal/terms-of-service-enterprise/previous-2024-12-23 |
| **Mistral** | §2.1 licence "non-sublicensable (except to its End Users)"; "Customer Offering" = Customer's products made available to third parties (§1.4); Customer must flow down substantially equivalent restrictions to End Users (§2.2). | §2.2(h) may not buy, sell or transfer API keys or Mistral accounts with third parties; §2.2(i) no granting third parties access to Mistral products without written authorisation (stated in the Vibe context); §14.2 no assignment. No explicit resale ban; resale is reserved to "authorized" partners (§1.2). | https://legal.mistral.ai/terms/commercial-terms-of-service (Effective September 25, 2026) |
| **DeepSeek** | §1.1 "You can integrate the capabilities of the DeepSeek models into various downstream systems"; §3.2 you are responsible for downstream products and your end-user terms. | §2.2 "do not share or publicly disclose your API key with others." No explicit resale clause; output may be used for distillation (§4.2). | https://cdn.deepseek.com/policies/en-US/deepseek-open-platform-terms-of-service.html (Effective April 29, 2026) |
| **Groq** | §3.1 may "make the Cloud Services and AI Model Services available to End Users through your Customer Applications". | §3.2 "Customer may not resell or lease access to its Account." §6.3(c) may not "sell, resell, sublicense, transfer, or distribute any of the Cloud Services except as expressly approved by Groq." §6.3(e) no similar or competing offerings. | https://console.groq.com/docs/legal/services-agreement (seen 2026-12-14) |
| **OpenRouter** | §5.1 covers "your customers (to the extent you incorporate the Service into your own products and services)"; §5.2 you must require customers to comply and are responsible for them. Enterprise agreement §2.1(a)(ii): licence "to access and use the Service for the purpose of making the Service available to Customer's End Customers". | §7(4): may not "access the Site or Service for purposes of reselling API access to Models or otherwise developing a competing service". Enterprise §2.3.7: may not "rent, resell or otherwise allow any third-party access to or use of the Service". OpenRouter also says it must comply with upstream providers' terms; users report regional bans. | https://openrouter.ai/terms (Last Updated 2026-08-31); https://openrouter.ai/terms-of-service-enterprise (Last Updated 2026-06-22); https://news.ycombinator.com/item?id=47702048 |

Reading (synthesis, not legal advice): every provider allows a product that uses the model for its own end users and charges for that product. None allows reselling raw API access or keys. The vendor's design (customers' self-hosted installs call a hosted, OpenAI-compatible gateway with a per-customer key) works like an API for any client that holds the key, which looks closer to "reselling API access" (OpenRouter, Anthropic, Groq, OpenAI §3.1) than to an app feature. Mitigations: bind keys to the vendor's own product (signed client, model and route allow-lists, no general OpenAI-compatible use), add product value (agents, tools, orchestration) rather than pass-through, and get written approval where the terms offer it ("except as expressly approved" for Anthropic and Groq; OpenRouter Enterprise licence for "End Customers"). A HN thread shows an OpenRouter-affiliated commenter saying apps with end users are fine, "just don't build a proxy" was another commenter's reading (unofficial).

##### 3.2 What matters to a wholesaler

| Provider | Tiers and limits tied to spend | Prepay | Discounts |
|---|---|---|---|
| OpenAI | Free USD 100/month; Build (USD 5 total credit purchases) USD 500/month; Launch (USD 100) USD 5,000/month; Grow (USD 500) USD 200,000/month; tier rises with total credit purchases; `credit_balance_exhausted` 429; hard spend limits return 429. https://developers.openai.com/api/docs/guides/rate-limits (seen 2026-12-14) | Credit purchases drive tiers | Batch 0.5x; cache reads 0.1x or 0.05x on new models; cache writes 1.25x (30 min) or 2.5x (12 h). Pricing page (section 4) |
| Anthropic | Start USD 500/month spend cap, Build USD 1,000, Scale USD 200,000, Custom none; new orgs may start in an Evaluation tier; at cap HTTP 429 `enforced_spend_limit_reached`, no retry-after, until 1st of next month; ramp limits on sharp increases; cache reads do not count toward ITPM. https://platform.claude.com/docs/en/api/rate-limits (seen 2026-12-14) | "The Claude API has no free tier"; minimum credit purchase USD 5; invoicing for enterprise. https://platform.claude.com/docs/en/about-claude/pricing | Batch 50 %; cache multipliers stack with batch and data residency; volume discounts negotiated case by case |
| Google Gemini API | Tier 1 (USD 5 prepay or linked billing) cap USD 250; Tier 2 (USD 100) USD 2,000; Tier 3 (USD 1,000) USD 20,000-100,000+; spend-based rolling 10-minute limit USD 10 (Tier 1) / USD 200 (Tiers 2-3). https://aistudio.google.com/docs/rate-limits (undated, seen 2026-12-14) | Prepay or postpay | Batch and Flex 50 %; Priority ~1.8x |
| DeepSeek | Not checked | "you may need to prepay"; refunds case by case, "partial refunds are not supported" (§6.1, §6.3) | Not checked |
| OpenRouter | Free-model limits only (above) | Prepaid credits; 365-day expiry right | Provider prices passed through; caching reported (`cached_tokens`, `cache_write_tokens`) |
| xAI, Mistral, Groq | Not checked (search budget exhausted; xAI 403) | | |

Org-level free allowances (Anthropic 1,550 free code-execution hours/month; Gemini 5,000 free grounding queries/month) and discounts accrue to the account that holds the key. Under one wholesale account they are shared across all customers, so they cannot be cleanly passed to any one customer.

---

#### 4. Cost-accuracy pitfalls and how gateways handle them

| Pitfall | Provider facts (seen 2026-12-14) | How gateways handle it |
|---|---|---|
| Provider usage vs local estimate | Claude 4.7+ tokenizer "produces approximately 30% more tokens for the same text" (Anthropic pricing). | LiteLLM: usage x cost map; unknown model logs USD 0 with `litellm_zero_cost_requests_total`; OpenAI-compatible routes to another provider's model bill USD 0 unless `pricing_provider` set. Cloudflare: "best-effort estimation". OpenRouter: its own charged amount. LiteLLM #35829: a provider's `usage.cost` trusted verbatim produced phantom spend in the millions. |
| Streaming usage | Anthropic: `message_delta` usage "cumulative". OpenRouter: a final usage chunk before `[DONE]`; Responses API usage in `response.completed`. OpenAI Chat Completions needs `stream_options.include_usage` **(unverified, from memory; not on the page fetched)**. | LiteLLM `cost_per_second` counts "until the last chunk". Pass-through targets that only know cost after streaming cannot report it. |
| Aborted or failed streams still billed | OpenRouter: aborting stops billing only for providers that support cancellation (OpenAI, Azure, Anthropic, xAI, DeepSeek, Together, Fireworks...); for Bedrock, Groq, Google, Google AI Studio, Mistral, Perplexity and others "you are billed for the full response". https://openrouter.ai/docs/api-reference/streaming | LiteLLM settles a client cancel "at input cost" (under-charges when the provider bills the full response) and #52362 shows holds leaking on abandoned streams. Vercel surcharges apply to blocked-but-billed responses. Anthropic: a failed web search is not billed. |
| Cache write vs read | Anthropic: 5-min write 1.25x, 1-h write 2x, read 0.1x (0.05x Opus/Sonnet 5.5, 0.025x Fable 5.1/5.2); `input_tokens` counts only tokens after the last breakpoint, total = cache read + cache write + input. OpenAI (GPT-5.6+): write 1.25x (30 min) or 2.5x (12 h), read 0.1x/0.05x; "`cached_tokens` counts billed reads and excludes tokens charged as writes". Gemini: cache storage per hour (USD 0.50-4.50 per 1M tokens/hour), a time charge not tied to one request; Gemini 4 cache writes 1.25x from 2027-01-12. | LiteLLM cost map has cache read/write keys; OpenRouter reports `cached_tokens` and `cache_write_tokens`. Hourly cache storage has no per-request home: needs a separate meter. |
| Reasoning tokens | Billed as output (Gemini: billed "including thinking tokens"). OpenRouter reports `reasoning_tokens`. | Reservation must cover `max_tokens` including thinking; LiteLLM defaults to 16,384 when none sent. |
| Long-context tiers | OpenAI >272K input: 2x input, 1.5x output, 2x cached (gpt-6.3-astra, gpt-6.2-sol). Gemini 3.1 Pro >200k: USD 2 -> 4 in, USD 12 -> 18 out. Claude Haiku 5.5 >100k: the whole request at the higher rate, cache reads included. Claude 4.6+ (except Haiku 5.5) flat to 1M. | LiteLLM has `_above_200k_tokens` keys; other thresholds (100k, 272k) need checking against its cost map. |
| Server-side tools billed per call | Anthropic web search USD 10 / 1,000; code execution free with web search/fetch 20260209+, otherwise 1,550 free hours/month then USD 0.05/hour/container, 5-min minimum, billed even when not called if files attached; Managed Agents USD 0.08/session-hour. OpenAI web search USD 10/1k calls + content tokens (preview variant USD 25/1k); file search USD 2.50/1k calls; containers USD 0.03-1.92 per 20-min session (page also says per-minute with 5-min minimum). Gemini grounding 5,000 free/month then USD 14/1k queries. | Counts appear in usage (`server_tool_use.web_search_requests`, `code_execution_requests`); container time is not in the response. LiteLLM per-call coverage for these not confirmed. |
| Image, audio, video tokens | OpenAI audio input at 20 tokens/second (2x multiplier included); gpt-image-2 image tokens; transcription USD 0.003-0.006/min. Anthropic computer-use toolset ~4,500 input tokens, browser toolset ~6,600, screenshots billed as image input. | LiteLLM per-image and per-second keys; images not reservable before the call. |
| Service tiers | OpenAI: Batch 0.5x, "Fast" (Priority renamed 2026-07-30) 2x, Ultrafast 3x promotional until 2027-02-28 then 6x, background windows -30 %/-40 %; regional processing +10 %. Gemini: Flex = Batch price, Priority ~1.8x. Anthropic: fast mode 2x (Opus 5.5 USD 8/40), batch 50 %, `inference_geo: "us"` 1.1x on all categories; Bedrock/Vertex regional endpoints +10 %. | LiteLLM applies tier prices "when the response includes tier metadata"; anything not echoed in the response is priced at standard. |
| Retries and fallbacks | | LiteLLM holds the most expensive deployment in a model group; Vercel retries a failed BYOK request on Vercel keys and bills credits; OpenRouter bills per generation **(how fallbacks are billed not verified)**. |
| Batches | | LiteLLM records batch cost only on completion. |

Reconciliation practice found:
- Per-request IDs and headers: LiteLLM `x-litellm-call-id` to match spend logs, `x-litellm-response-cost`; OpenRouter `upstream_inference_cost` (BYOK only); Bedrock CUR 2.0 with inference-profile tags; Anthropic Console usage and cost views. Provider usage/cost admin APIs exist for OpenAI and Anthropic **(unverified, from memory)**.
- Published drift numbers are scarce: budgetproof (~10.5 % under-record once, v1.104.2); #52362 (+USD 0.2465 per abandoned stream); #35829 (unit errors, orders of magnitude). Cloudflare and Vercel both tell customers to check provider dashboards for exact amounts. No operator write-up with systematic gateway-vs-invoice drift percentages was found.

---

#### 5. Real-time balance enforcement for streaming calls

| Pattern | Who documents it | Details |
|---|---|---|
| Check recorded spend before each call (post-pay, soft cap) | Vercel, Cloudflare, OpenRouter (timing undocumented), Requesty (412), Bifrost (402), Anthropic org spend caps | Vercel: "the request that crosses the limit still completes". Cloudflare: "Cost is recorded after a request completes, so concurrent bursts can briefly go over the limit." |
| Reserve worst case, then settle | LiteLLM (since v1.84.0, default on) | Input + output cap (default 16,384 tokens) x price x n; settle to actual; failures 0; client cancel = input cost; holds renewed on long requests; shared via Redis; partial-room admits allow small overshoot unless fail-closed. Session-level atomic reservation PR #34742. Third-party pattern: GooeyAI checks balance, refuses with 402 when empty, deducts reported cost after (https://github.com/GooeyAI/GooeyAI/pull/1154). |
| Cut off mid-stream when balance runs out | Not found for any gateway | LiteLLM renews holds during long requests but does not document cutting a stream. Provider OTPM limits are rate limits, not budgets. |
| Allowed overdraft | Kong credits ("allow it to go negative"); Cloudflare Unified Billing (negative balance charged next month); Vercel/Cloudflare soft caps | |
| Template-level fallback when budget is hit | Cloudflare (route to a cheaper model when the primary's budget is exceeded); LiteLLM Enterprise per-model key budgets with fallback | |

Synthesis for a USD 5 minimum prepaid wallet (my design note, not from a source):
1. Require `max_tokens` (or set it at the gateway) so the hold is bounded; add per-call caps for server tools and a per-wallet concurrency limit so N parallel holds cannot exceed the balance.
2. Hold = counted input x input price (worst tier, including long-context and data-residency multipliers) + max output x output price + max tool fees; settle from the provider's usage object; never trust an unvalidated provider-reported cost.
3. On abort, charge what the provider bills (full response for non-cancellable providers), not input only.
4. Allow a small, explicit overdraft (e.g. one maximum request) instead of promising a hard cap; block new requests at zero; top-up raises the cap.
5. Reconcile daily against provider invoices and against the gateway's DB, and keep the wallet ledger in the vendor's billing system, not only in LiteLLM's Redis counter.

---

#### Could not verify

- Whether LiteLLM's customer surcharge (`cost_margin_config.customer`) and provider margin need an Enterprise licence (sources disagree / silent).
- Status of LiteLLM issues #26672, #12905, #17054, #27480, #40020, #53018 and PR #34742.
- Whether LiteLLM prices provider built-in tools (web search, code execution containers) per call, and whether MCP and pass-through costs are reserved before the call.
- LiteLLM Enterprise price (only third-party estimates).
- OpenRouter: how key limits behave under concurrency and streaming; 402 vs 403; how fallback attempts are billed; USD 0.80 minimum fee and 5 % crypto fee (third-party only).
- Current xAI enterprise terms (HTTP 403) and the contracting-entity change.
- Mistral, Groq and xAI usage tiers and prepay rules; DeepSeek tiers (search budget exhausted).
- OpenAI streaming usage option (`stream_options.include_usage`) and OpenAI/Anthropic billing for client-cancelled streams on their own docs.
- Portkey licence, plan prices and current open-source scope after the Palo Alto Networks acquisition; Helicone's status under Experiential Labs.
- TensorZero and Envoy AI Gateway licences; Requesty BYOK fee; Bedrock limit on the number of application inference profiles; Vertex per-tenant cost labels; Azure Foundry per-tenant controls.
- Any published, systematic measurement of drift between gateway spend and provider invoices.

## Notes F2. Non-LLM APIs: metering gateways, brokers, agent payments, reseller terms, prices

### F2. Non-LLM APIs: metering gateways, tool brokers, agent-payment protocols, and vendor resale terms

Research date: 2026-12-14. The research was done on the web only; no repository was read or changed, and no account was created or used.

How the notes were made:
- Five parallel research passes covered the topics as follows: (1) gateways; (2) brokers and per-call search APIs; (3) payment protocols; (4) usage-API terms and prices; and (4) messaging, suites, proxies, payments and clouds.
- I then re-fetched a few load-bearing pages and wrote topic 6 myself. Rows marked **re-checked** were confirmed by a second fetch of the same page.
- A date in a row is the page's own date. Where a page showed none, the row says "seen 2026-12-14".
- "Unverified, from memory" marks anything that came from model memory rather than a page.
- The shared web-search allowance (200 calls) ran out partway through. Later items therefore rest on direct fetches of vendor pages only, and some rest on a single source. Those are listed at the end.

Case labels used throughout:
- **(a)** A platform may hold one key or account and charge its customers for usage.
- **(b)** Each end customer needs their own account, key or OAuth grant, so the platform can only meter.
- **(c)** Resale or sharing is prohibited, or needs a partner or reseller agreement.

---

#### 0. Changes in 2025-2026 that matter (most happened after mid-2026)

| Change | Source / date |
|---|---|
| Kong bought OpenMeter (announced 2025-09-03). Konnect Metering & Billing went GA 2026-01-06; prepaid credits shipped 2026-07-01. | [press](https://konghq.com/company/press-room/press-release/kong-acquires-openmeter-to-unlock-ai-and-api-monetization-for-the-agentic-era) 2025-09-03; [GA](https://konghq.com/blog/product-releases/ai-cost-control) 2026-01-06; [credits](https://www.konghq.com/blog/product-releases/metering-billing-prepaid-credits) 2026-07-01 |
| Metronome is "now part of Stripe". Stripe's usage-based-billing docs now point new integrations to Metronome. | [metronome.com](https://metronome.com/), [docs.stripe.com/billing/usage-based](https://docs.stripe.com/billing/usage-based), seen 2026-12-14 |
| Portkey's banner reads "now PRISMA AIRS AI Gateway" (Palo Alto Networks). Helicone is "now part of Experiential Labs". | [portkey.ai](https://portkey.ai/) metadata 2026-11-20; [helicone.ai/pricing](https://www.helicone.ai/pricing) seen 2026-12-14 |
| Zuplo API Monetization entered public beta. | [changelog](https://zuplo.com/changelog/2026/03/26/api-monetization-beta) 2026-03-26 |
| Deno is joining Cloudflare (2026-10-09). Deno Sandbox, which substitutes secrets at egress, is closed to new customers. | [deno.com/blog](https://deno.com/blog) seen 2026-12-14 |
| Arcade bought Smithery (2026-08-05). Smithery's connection layer (proxy, managed identity, API) shut down 2026-10-31; only the directory is left. | [arcade blog](https://www.arcade.dev/blog/smithery-joins-arcade/) 2026-08-05; [smithery.ai/future](https://smithery.ai/future) seen 2026-12-14 |
| Klavis archived its open-source MCP repo (2026-11-05) and moved into RL environments. | [GitHub](https://github.com/Klavis-AI/klavis); [klavis.ai/products](https://www.klavis.ai/products) seen 2026-12-14 |
| Workday owns Pipedream. Pipedream Workflows shuts down 2027-03-31; Connect "is not affected". | [pipedream docs](https://pipedream.com/docs/workflows) seen 2026-12-14 |
| A competitor's blog reports a Pipedream key-theft incident (Dec 2-10, 2026) and a Composio OAuth-token revocation (May 2026). Neither vendor's own statement was seen, so treat both as unconfirmed. | [nango blog](https://nango.dev/blog/learnings-from-the-pipedream-and-composio-security-incidents) 2026-12-10 |
| Composio "Instant" (2026-10-08) pays vendors from Composio's own accounts out of the customer's credits: a working "one balance, many APIs" product. | [launch](https://composio.dev/blog/composio-instant) 2026-10-08 |
| Zapier MCP tool calls cost 0 tasks from 2026-11-23 to 2027-01-05, then 1 task per successful call (previously 2). | [docs](https://docs.zapier.com/mcp/features/usage) seen 2026-12-14 |
| X API pay-per-use pricing went GA 2026-02-06 (Basic and Pro remain). From 2026-10-02 the free credit is $20 plus a match up to $50. | [changelog](https://docs.x.com/changelog); [pricing](https://docs.x.com/x-api/getting-started/pricing) seen 2026-12-14 |
| Perplexity: "Sonar Chat Completions support ended on September 27, 2026". The replacements are the Agent API and the Search API. | [migration](https://docs.perplexity.ai/docs/agent-api/migrate-from-sonar) seen 2026-12-14 |
| Meta merged its business terms into "Meta Terms for WhatsApp Business Platform" (2026-09-23). The account model was split into a WhatsApp account plus Messaging accounts (GA 2026-09-23). Service messages above 1,000 free per number per month are charged again from 2026-10-01. | [terms](https://www.facebook.com/legal/Meta-Terms-for-WhatsApp-Business-Platform); [pricing](https://developers.facebook.com/docs/whatsapp/pricing) seen 2026-12-14 |
| Meta's ban on general-purpose "AI Providers" (terms of 2026-01-15) applies with carve-outs by country. On 2026-06-09 the EU Commission ordered free access restored for rival assistants. | [EC IP/26/1276](https://ec.europa.eu/commission/presscorner/detail/en/ip_26_1276) 2026-06-09 |
| Google Workspace APIs: "Scaled Tier" charges begin 2027-04-01. From 2027-02-01, "external AI agents" calling the REST APIs directly are held to Standard Tier quotas and must use MCP or `gwscli`. | [quota-pricing](https://developers.google.com/workspace/guides/quota-pricing) seen 2026-12-14 |
| Microsoft Graph: Teams APIs stopped being metered on 2025-08-25. | [metered-api-list](https://learn.microsoft.com/en-us/graph/metered-api-list) updated 2026-04-03 |
| The x402 Foundation (Linux Foundation) launched operationally 2026-07-14 with 40 members, Stripe, Visa, Mastercard, AWS, Google and Cloudflare among them. | [LF press](https://www.linuxfoundation.org/press/linux-foundation-announces-operational-launch-of-x402-foundation-to-standardize-internet-native-payments-for-ai-agents-and-applications) 2026-07-14 |
| Stripe Machine Payments Protocol (MPP) and the Tempo mainnet launched 2026-03-18; both are still preview API versions. | [Stripe blog](https://stripe.com/ae/blog/machine-payments-protocol) 2026-03-18; [docs](https://docs.stripe.com/payments/machine) seen 2026-12-14 |
| Coinbase Payments MCP / Agentic Wallet is being retired; funds must be withdrawn by 2027-01-15. | [CDP](https://docs.cdp.coinbase.com/payments-mcp/welcome) seen 2026-12-14 |
| Rapid (RapidAPI) is owned by Nokia (since Nov 2024). The provider fee has been a flat 25% since 2025-11-15. | [docs](https://docs.rapidapi.com/docs/payouts-and-finance) seen 2026-12-14 |

---

#### 1. Metered egress gateways (hold the vendor key, charge per call)

##### 1.1 API gateways and monetization products

| Product | Egress proxy for third-party APIs (holds key)? | How a call is metered; can price vary by endpoint or response? | Real-time prepaid enforcement? | List price | Self-host / OSS |
|---|---|---|---|---|---|
| **Kong Gateway + Konnect Metering & Billing** (ex-OpenMeter) | Yes. A general reverse proxy; secrets via `{vault://…}` references (env vars in OSS, external vaults in Enterprise) ([docs](https://developer.konghq.com/gateway/secrets-management/), seen 2026-12-14). Injecting the key with Request Transformer is unverified, from memory. | The `metering-and-billing` plugin emits one event per request (method, URI, sizes, status, route). Custom attributes come from the request header, query or path only, **not** from the response ([plugin](https://developer.konghq.com/plugins/metering-and-billing/), seen 2026-12-14). Per-result or per-second pricing needs your own events through the ingest API. | The Entitlement Enforcement plugin (3.16+) returns 429 when an entitlement is exhausted. It polls (3 s in the tutorial), needs Redis, and **`fail_policy` defaults to allow** ([get-started](https://developer.konghq.com/metering-and-billing/entitlement-enforcement/get-started/)). Credits "block automatically or go negative" ([balance model](https://developer.konghq.com/metering-and-billing/credits/balance-model/)). There is no reservation API. A docs PR called credit-backed enforcement "planned" (unverified). | M&B: $20 per 1M events + 0.4% of billing; Gateway from $25/mo ([pricing](https://konghq.com/pricing), seen 2026-12-14) | OpenMeter core Apache 2.0 ([GitHub](https://github.com/openmeterio/openmeter)); Kong plugins enterprise |
| **Zuplo API Monetization** (public beta since 2026-03-26) | Probably, via URL rewrite plus env secrets (unverified, from memory); the monetization docs are silent | `setMeters` / `addMeters` in an **outbound** policy sees the response, so pricing on a response field works. Usage is sent after the response ([dynamic metering](https://zuplo.com/docs/articles/monetization/dynamic-metering), seen 2026-12-14). | Yes: hard limits return 403 "immediately, not after a batch sync"; prepaid credit bundles; Stripe only ([docs](https://zuplo.com/docs/articles/monetization)) | Free and Builder ($25/mo) include 100K monetization events ([pricing](https://zuplo.com/pricing), metadata 2026-12-09) | Self-host on Enterprise only |
| **Apigee monetization** | Yes (target endpoints can be any URL; key held in KVM or Secret Manager, unverified, from memory) | Rate plans with consumption fees. DataCapture can set `perUnitPriceMultiplier` from the **response**, and `transactionSuccess` decides whether to charge ([capture](https://docs.cloud.google.com/apigee/docs/api-platform/monetization/capture-monetization-data), seen 2026-12-14). | Yes, prepaid wallets with the MonetizationLimitsCheck policy. **Each message processor caches the balance and syncs periodically, so wallets can go negative**; wait about 5 minutes between credits ([prepaid](https://docs.cloud.google.com/apigee/docs/api-platform/monetization/manage-prepaid-balances)). | PAYG $20 per 1M standard proxy calls plus environment fees from $365/mo/region; monetization only under Subscription, no list price ([pricing](https://cloud.google.com/apigee/pricing)) | Apigee hybrid runtime; not OSS |
| **Tyk** | Yes (gateway) | Quotas only; "does not include built-in billing or payment processing" ([docs](https://tyk.io/docs/portal/overview/intro)) | Quotas, not money | No public prices ([pricing](https://tyk.io/pricing/) updated 2026-10-28) | OSS gateway (MPL 2.0) |
| **Unkey** | No. It is a key-verification service your proxy calls. | Integer credits per key; decrement per verification (a per-call `credits.cost` parameter appears in search snippets, unverified). Refill daily or monthly. | Yes (`USAGE_EXCEEDED` at 0), but changes "may take up to 30 seconds to reach all edge regions" ([update credits](https://www.unkey.com/docs/api-management/api-reference/keys/update-key-credits)) | Free 150K verifications; Pro from $25 ([pricing](https://www.unkey.com/pricing)) | License unclear (repo URL returned 404 on 2026-12-14) |
| **Moesif** (WSO2 / Choreo Labs) | No (analytics and billing fed by plugins) | Meters; prepaid credits burn down as calls arrive; negative balances allowed | Governance rules pulled by plugins, latency not stated; "not designed as a replacement for traditional rate limiting" ([credits](https://www.moesif.com/solutions/prepaid-credits-and-balance); [governance](https://www.moesif.com/docs/api-governance-rules/)) | Not published | No |
| **AWS API Gateway usage plans + Marketplace metering** | Partly (HTTP integrations; key injection via stage variable or Lambda, unverified) | Per request; `BatchMeterUsage` hourly, after the fact ([metering](https://docs.aws.amazon.com/marketplace/latest/userguide/metering-for-usage.html)) | **No.** Quotas are "best-effort… Don't rely on usage plan quotas… to control costs or block access" ([docs](https://docs.aws.amazon.com/apigateway/latest/developerguide/api-gateway-api-usage-plans.html)) | REST $3.50 per 1M; HTTP $1.00 per 1M ([pricing](https://aws.amazon.com/api-gateway/pricing/)) | No |
| **Cloudflare Workers + Secrets Store** (build your own) | Yes: a Worker injects the secret (Secrets Store, open beta, [docs](https://developers.cloudflare.com/secrets-store/) 2026-08-14) | Anything you code: parse the response, price it, debit a ledger (e.g. one Durable Object per customer for atomic balance updates) | Whatever you build; Durable Objects give serial, consistent debits | Workers Paid $5/mo + $0.30 per 1M requests; Durable Objects $0.15 per 1M ([pricing](https://developers.cloudflare.com/workers/platform/pricing/) 2026-12-08) | No |
| **Cloudflare AI Gateway** | "Custom providers" for "any AI provider that has an HTTPS API endpoint" get logs, caching and rate limits; BYOK and cost tracking for them are not stated ([custom](https://developers.cloudflare.com/ai-gateway/configuration/custom-providers/) 2026-11-04) | LLM only | **Unified Billing** = prepaid credits for catalog LLM providers only (OpenAI, Anthropic, Google, xAI, Groq, Workers AI). Nothing for non-LLM or custom endpoints. 5% fee on credit purchases; balance "can occasionally go negative" ([unified billing](https://developers.cloudflare.com/ai-gateway/features/unified-billing/) 2026-12-11) | Core free ([pricing](https://developers.cloudflare.com/ai-gateway/reference/pricing/)) | No |

##### 1.2 Generic pass-through in LLM gateways

| Gateway | Non-LLM HTTP pass-through | Cost model for non-LLM | Budget block | Source |
|---|---|---|---|---|
| **LiteLLM proxy** | **Yes.** Pass-through routes map a path to any URL and inject headers from env secrets ("admins don't need to give developers upstream provider keys"). Route `auth: true` is Enterprise. | Flat `cost_per_request` per route, or a cost the upstream reports in the `x-litellm-response-cost` header. Native `/search` covers about 20 providers (Tavily, Exa, Brave, Serper, Firecrawl…) priced per query. | Key `max_budget`: once reached, the key's requests fail. This is checked after spending, so in-flight calls can overshoot. Not stated whether it applies to pass-through routes. | [pass-through](https://docs.litellm.ai/docs/proxy/pass_through), [search](https://docs.litellm.ai/docs/search), [budgets](https://docs.litellm.ai/docs/proxy/key_budgets), seen 2026-12-14 |
| **OpenRouter** | No generic HTTP, but it **resells web search from the same credit balance** | Exa $7 per 1K requests (10 results, then $0.001 each); Parallel $1 / $5 per 1K; Perplexity $0.005 per request; Firecrawl $0.005 per search + $0.0125 per result; X search $5 per 1K posts from 2026-09-21 | Prepaid credits | [web search](https://openrouter.ai/docs/features/web-search), **re-checked** 2026-12-14 |
| Vercel AI Gateway | Catalog models only | Credits, no token markup; paid add-ons | Budgets per team, project or key | [pricing](https://vercel.com/docs/ai-gateway/pricing) 2026-11-13 |
| Portkey / Prisma AIRS | Not established | Budgets count only providers Portkey prices | Key expires at its limit | [budget limits](https://portkey.ai/docs/product/ai-gateway/virtual-keys/budget-limits) |
| Helicone | No | "0% markup" credits for LLM providers | n/a | [docs](https://docs.helicone.ai/gateway/overview) |

##### 1.3 Billing and metering engines (often paired with a proxy)

| Engine | Prepaid wallet | Pre-call balance check / blocking | Price | Open source |
|---|---|---|---|---|
| OpenMeter / Konnect M&B | Yes | Entitlement API + Kong plugin (poll, fail-open default) | $20 per 1M events + 0.4% | Apache 2.0 core |
| Lago | Yes (up to 6 wallets per customer) | No pre-call check; you combine the wallet API or alerts with your own access control. The "ongoing balance" needs Premium ([wallets](https://getlago.com/docs/guide/wallet-and-prepaid-credits/overview)) | 0.7% of billing above $100K; events above 5M at $20 per 1M ([pricing](https://getlago.com/pricing)) | AGPLv3 |
| Orb | Credit blocks with expiry | Depletion webhooks; "without an alert or blocking logic, usage beyond the balance is billed" ([docs](https://docs.withorb.com/product-catalog/prepurchase)) | ≈0.6% of billing ([pricing](https://www.withorb.com/pricing)) | No |
| Metronome (Stripe) | Prepaid commits, auto-recharge | Recommends keeping the entitlement flag **in your own system**, flipped on the $0 balance webhook ([guide](https://docs.metronome.com/guides/pricing-packaging/billing-model-guides/prepaid-credits)) | 0.8% + $0.04 per 1K events ([pricing](https://metronome.com/pricing)) | No |
| Stripe Billing credit grants | Applied **only when an invoice finalises** | No live gating. **Prohibited use: credits may not be stored value or used "for payments to third parties"** ([billing credits](https://docs.stripe.com/billing/subscriptions/usage-based/billing-credits)) | 0.7% of billing ([pricing](https://stripe.com/billing/pricing)) | No |
| Flexprice | Wallets, top-ups | Entitlements your app checks | Launch $99/mo; Growth $500/mo + 0.40% ([pricing](https://flexprice.io/pricing) 2026-12-11) | AGPL-3.0 core + `ee` |
| Polar (merchant of record) | Meter credits | "Polar doesn't block usage when a balance runs out" ([docs](https://polar.sh/docs/features/usage-based-billing/credits)) | 5% + 50¢ per transaction on Starter ([pricing](https://polar.sh/resources/pricing)) | License not on page |

**Pattern:** none of the billing engines blocks a call itself. The gateway has to own the allow/deny decision and an atomic per-customer balance. The engine handles invoicing, top-ups and reporting.

##### 1.4 Credential-injection proxies built for agents or sandboxes

| Product | How it works | Meters? | Source |
|---|---|---|---|
| Fly.io `tokenizer` (Apache 2.0) | The client seals the secret to the proxy's public key and sends it in a `Proxy-Tokenizer` header; the proxy decrypts and injects it (header, query, HMAC, SigV4, OAuth2, GitHub App). `allowed_hosts` stops exfiltration to other hosts. | No | [GitHub](https://github.com/superfly/tokenizer), [blog](https://fly.io/blog/tokenized-tokens/) |
| Cloudflare Sandbox / Containers | The container calls a hostname you choose; a Worker intercepts it and adds the token. `enableInternet:false` turns those hosts into an allowlist. | No, but the intercepting Worker is where a meter would go | [network docs](https://developers.cloudflare.com/sandbox/network/) 2026-09-30 |
| Deno Sandbox | Code sees placeholder secrets; real values are substituted at egress, only for each secret's listed hosts | No; closed to new customers | [blog](https://deno.com/blog/introducing-deno-sandbox) 2026-02-03 |
| Aembit (workload IAM) | Agent Proxy injects credentials; MCP Identity Gateway | No | [docs.aembit.io](https://docs.aembit.io/) (aembit.io returned **403**) |
| Arcade, Composio | Agent auth and tool execution; credentials kept out of LLM context | Yes, per tool call (see §2) | §2 |

##### 1.5 Lessons for one gateway and one balance across heterogeneous APIs (synthesis)
1. **Put the gate in the gateway and the money in a ledger.**
   - No engine blocks calls. Metronome says to keep the entitlement flag in your own system, and Polar says it never blocks.
   - Keep an atomic per-customer balance at the proxy.
2. **Every "real-time" balance lags, so cap the overdraft yourself.**
   - The lag is visible everywhere: Apigee caches balances per processor, Kong polls and fails open, Unkey takes up to 30 s to propagate, and Cloudflare's own credits can go negative.
   - Fail closed, and limit each customer's in-flight calls so the worst-case overrun on a $5 balance is acceptable.
3. **Reserve, then settle.**
   - Before forwarding, hold the most the call can cost: price × results requested, the TTS characters in the request, the STT audio duration, or a byte cap for proxy traffic.
   - After the response, price the actual quantity, settle, and release the rest.
   - This is what Apigee's response multiplier, Zuplo's outbound `addMeters` and Kong's "live balance minus open charges" approximate.
   - x402's `upto` scheme and Stripe MPP sessions express the same idea on payment rails (§3).
4. **Keep one price table per vendor endpoint.** Each row holds the unit, the unit price, and where the quantity comes from (request field, response JSON path, header, or byte counter).
5. **Keep the key away from the agent.**
   - Inject it at the gateway, with a per-secret host allowlist, as tokenizer and the Cloudflare sandbox pattern do.
6. **Use an append-only, idempotent ledger.** Record vendor cost beside customer price so each vendor's invoice can be reconciled.

---

#### 2. Tool and integration brokers

| Broker | Unit charged | List prices | Whose credentials | Vendor API cost on broker's bill? | Self-host | Embed / resell to your users | Source |
|---|---|---|---|---|---|---|---|
| **Composio** | Tool call; credits for "Instant" tools | Hobby $0 (100K calls hard cap, $2 credit); Pro $29/mo (100K calls then **$0.0003/call**, $29 credit); trigger events $0.003 over 50K; team plan "Standard" $18/seat, $0.005/call overage ("Coming soon") | Both. Composio-managed OAuth apps (rate limits shared with other Composio customers) or your own app or key. | **Yes, via Instant (since 2026-10-08):** "Instant tools run on Composio's provider accounts and need no API keys… paid from your credits at the rate shown" | Enterprise BYOC / VPC only | White-label is a priced feature ($0.30/connection add-on for advanced). **No clause found on reselling Instant credits.** | [platform pricing](https://composio.dev/pricing/platform), [instant rates](https://composio.dev/pricing/for-you/instant-tools) **re-checked**, [managed vs custom](https://docs.composio.dev/docs/custom-app-vs-managed-app), seen 2026-12-14 |
| **Pipedream Connect** (Workday) | External user + credit (1 credit per 30 s of compute) | Startup $99/mo annual or $150 monthly; 100 users incl., then $2/user/mo; 10K credits, then $0.012 each | End users connect their own accounts (Pipedream's OAuth clients or yours) | No | No | Built for embedding; no resale clause found | [pricing](https://pipedream.com/pricing), [connect docs](https://pipedream.com/docs/connect) |
| **Nango** | Connection + compute hour + GB | Free (10 connections); $50/mo PAYG, then **$0.29/connection/mo**, $0.72/compute h, $0.50/GB; Enterprise "as low as $0.01/connection" | Nango-managed or your own OAuth apps; each connection is the end user's own | No | Free self-host = Auth + Proxy only, single organization ([docs](https://www.nango.dev/docs/guides/platform/free-self-hosting)); Elastic License 2.0 per secondary sources | Core embedding use; ELv2 bars offering Nango itself as a managed service (secondary) | [pricing](https://www.nango.dev/pricing) |
| **Arcade** | Tool call | Free 2,000 calls; Team **$25/mo + $0.01/call** | Arcade auth providers or your own; **vendor API keys are yours** (e.g. Google Search toolkit uses your SerpApi key and quota) | No | `arcade-mcp` MIT; Engine self-managed on Enterprise | Built for agents acting for your users | [pricing](https://www.arcade.dev/pricing), [google search toolkit](https://docs.arcade.dev/en/resources/integrations/search/google_search) |
| **Paragon / ActionKit** | Tenant | Sales only | End users connect their own apps | No | Enterprise self-host / on-prem | Yes; white-labelled Connect Portal | [pricing](https://www.useparagon.com/pricing), [actionkit](https://www.useparagon.com/actionkit) 2026-12-11 |
| **Merge** (Agent Handler; Unified API) | Credits / tool call; linked account | Agent Handler Free (2,000 credits); Pro $300/mo, **$0.012/call over 25K**. Unified API Launch $650/mo for 10 linked accounts, then $65 each | End users' own | No | Enterprise on-prem / VPC | Yes, the product model | [agent-handler pricing](https://www.merge.dev/pricing/agent-handler), [pricing](https://www.merge.dev/pricing) |
| **Zapier MCP / Agents** | Task (MCP: 0 tasks until 2027-01-05, then 1 per successful call; failed calls free) | Free 100 tasks; Pro 750 tasks $19.99/mo annual ($29.99 monthly); overage 1.25× (annual) / 2.5× (monthly) the base rate. Agents: "basic access" plus add-ons, no prices shown. | The user's own Zapier-connected accounts | No | No | No multi-tenant clause found | [MCP usage](https://docs.zapier.com/mcp/features/usage), [pricing](https://zapier.com/pricing), [rates](https://zapier.com/pricing/rates) |
| **Toolhouse** | Request / credit | **$5 per 1,000 requests** ($0.005/credit; 20% off from 1M, 40% off from 10M) | Built-in search and scrape tools apparently its own (not stated) | Probably, inside credits (not stated) | Private cloud on Business | Not stated | [pricing](https://toolhouse.ai/pricing), [docs](https://docs.toolhouse.ai/) |
| **Klavis** | — | No public pricing; repo archived 2026-11-05 | — | — | Archived Apache-2.0 | Not a viable dependency | [klavis.ai/pricing](https://www.klavis.ai/pricing) |
| **Smithery** | — | Connection layer shut down 2026-10-31; pricing page 404 | — | — | — | Directory only | [smithery.ai/future](https://smithery.ai/future) |
| **RapidAPI Hub** ("Rapid", Nokia) | Each API's own plan | Per API. Provider fee: "flat 25% marketplace fee on all payments" (since 2025-11-15; earlier 20%) | Provider runs the API; Rapid bills the consumer | **Yes**: one key, one bill, but a separate subscription and quota per API (consumer billing model unverified, from memory) | No | Terms page did not render; resale clause unknown | [payouts](https://docs.rapidapi.com/docs/payouts-and-finance) seen 2026-12-14 |
| **Apify Store** | Compute unit / event / result | Platform Free $5/mo usage; Starter $19; Scale $199; Business $999; CU $0.20 → $0.13. Actor prices are set by the developer (e.g. Instagram Scraper $2.30 per 1,000 results). Apify keeps **20% commission**. | Apify's infrastructure and proxies | **Yes**: one prepaid balance | Crawlee OSS (Apache 2.0, unverified, from memory) | General Terms §5.2(iv) bars sublicensing; AUP §2.1(9) bars "resale of any Platform features without… prior written approval" | [pricing](https://apify.com/pricing), [monetize](https://docs.apify.com/platform/actors/publishing/monetize), [legal](https://docs.apify.com/legal) (Terms eff. 2026-07-09) |

##### 2.1 Per-call search and scrape APIs agents buy directly

| Vendor | Unit price (first tier) | Free tier | Resale / redistribution clause | Source |
|---|---|---|---|---|
| **Firecrawl** (prices effective 2026-09-04) | Scrape 1 credit/page (+4 for JSON); search 2 credits per 10 results. Hobby $19 for 5K credits; Standard $99 for 100K (≈$0.99 per 1K pages); add-on $5 per 1K credits on Hobby. | 1,000 credits/mo | §3 "You agree not to provide any other person with access to this Service". §5.d.3 no "sell, distribute". **A platform gateway needs a written agreement.** | [pricing](https://www.firecrawl.dev/pricing), [ToS](https://firecrawl.dev/terms-of-service) rev. 2026-10-07 |
| **Exa** | Search `auto`/`fast` **$7 per 1K** (10 results); `lite` $4; deep $12; contents $1 per 1K pages per type; answer $5 per 1K; Agent $0.012–$1.00 per request | $10/mo credit | **Not verified** (terms are a PDF that would not parse) | [pricing](https://exa.ai/pricing) seen 2026-12-14 |
| **Tavily** | Basic search 1 credit, advanced 2; PAYG **$0.008/credit** (≈$8 / $16 per 1K); Project $30 for 4K | 1,000 credits/mo | §3.2(ii) no "resell, distribute" but **integration into Customer Applications for third-party end users is carved out** (§3.5); §2 "internal business purposes" | [pricing](https://www.tavily.com/pricing), [terms](https://www.tavily.com/terms) 2026-05-04 |
| **Jina AI** (Elastic-owned since Oct 2025) | Token-metered: Reader bills output tokens; Search from 10K tokens per request. **Per-token price not retrieved.** | 10M tokens per new key | §4.3 no restriction on use of Output; §3.6 customer liable for end users; licence non-sublicensable | [reader](https://jina.ai/reader/), [legal](https://jina.ai/legal/) 2026-05-04 |
| **Linkup** | Standard/fast **$0.005** per call ($0.006 sourced answer); deep $0.05; fetch $0.001–0.01; research $0.25–2.50 | $20 credit/mo for work emails | Terms not found (404) | [pricing](https://docs.linkup.so/pages/documentation/development/pricing) |
| **Parallel** | Search turbo/fast **$1 per 1K**, basic/advanced $5 per 1K; Extract $1 per 1K; Task API $5–2,400 per 1K runs | $5/mo + up to $80 at signup | **Clearest platform-friendly clause:** §2(b) licence "to integrate the Services into the Customer Applications and to make Customer Applications available to End Customers". Output must be "primarily for the use of one End Customer only" and not "cached, stored, or made available to other End Customers". No "timesharing or service bureau". | [pricing](https://docs.parallel.ai/getting-started/pricing), [customer terms](https://parallel.ai/customer-terms) seen 2026-12-14 |

##### 2.2 Takeaways (synthesis)
- Most brokers (Pipedream Connect, Nango, Paragon, Merge, Arcade, Zapier) are **auth brokers**. They store the end user's own OAuth tokens or your keys, and vendor costs stay on the vendor's bill.
- Only four put third-party API cost on one balance: **Composio Instant**, **Apify**, **RapidAPI** (one subscription per API) and probably **Toolhouse**.
- Composio Instant is the closest existing product to the owner's idea. It prices at vendor list (§6), and no resale clause for Instant credits was found.
- Broker per-call fees are large next to cheap search calls: Arcade $0.01 and Merge $0.012 per call, against a $0.005 Linkup or Parallel search.
- The broker market churned in H2 2026: Smithery closed, Klavis was archived, and Pipedream was acquired (with an incident reported by a competitor). Design so a broker can be swapped out.

---

#### 3. Agent-payment protocols

| Protocol / program | Maturity (Dec 2026) | Who accepts it (concrete) | Fees | Settlement asset | Per-call pricing? | Source |
|---|---|---|---|---|---|---|
| **x402** (HTTP 402; x402 Foundation under the Linux Foundation) | Spec v2.0 dated 2025-12-09. Schemes: `exact`, `upto` (charge up to a max, settle actual), `batch-settlement`, plus `auth-capture` and `clearing`. HTTP, MCP and A2A transports. Foundation operational since 2026-07-14. | **Exa** (search $0.004–0.015/request, contents $0.001/URL; USDC on Base, Solana, Arc). **Tavily** ($0.01 per Advanced Search at `x402.tavily.com`). **Apify** (≥$1 to buy a prepaid token valid 14 days, "experimental"). Cloudflare Agents SDK `paidTool`. | "Zero protocol fees" ([x402.org](https://www.x402.org/) 2026-12-07). CDP facilitator: first 1,000 settles/mo free, then **$0.001 each** (batch $0.0001), seller pays; OFAC and KYT screening. | USDC/EURC on Base, Polygon, Arbitrum, Solana and others. The spec allows ISO-4217 fiat codes, but no fiat facilitator was found. | Yes (`exact`, `upto`) | [spec](https://github.com/x402-foundation/x402/blob/main/specs/x402-specification-v2.md); [CDP FAQ](https://docs.cdp.coinbase.com/x402/support/faq); [Exa](https://exa.ai/docs/integrations/payments/x402/quickstart.md); [Tavily](https://docs.tavily.com/documentation/machine-payments/x402.md); [Apify](https://docs.apify.com/platform/integrations/x402) |
| x402 real volume | Chainalysis (2026-06-03): >100M agentic transactions on Base but "mass adoption remains distant". Forkast (2026-08-04): real commerce about $28K/day. CoinDesk (2026-03-11): about half of activity artificial. | — | — | — | — | [Chainalysis](https://www.chainalysis.com/blog/x402-agentic-payments-adoption/); [Forkast](https://forkast.news/the-x402-foundation-activated-a-27-year-old-internet-code-200-million-transactions-later-the-real-volume-is-still-tiny/); [CoinDesk](https://www.coindesk.com/markets/2026/03/11/coinbase-backed-ai-payments-protocol-wants-to-fix-micropayment-but-demand-is-just-not-there-yet) |
| **Stripe MPP + Tempo; Stripe x402** | Launched 2026-03-18. **Preview API versions** (`2026-05-27.preview` / `2026-07-29.preview`). Stablecoin acceptance in every US state except NY; elsewhere on request. | Launch partners: Browserbase, Parallel and others. Exa accepts MPP on Tempo. | MPP-specific fee not published; 1.5% on stablecoin per a secondary report. **SPT card minimum $0.50; stablecoin minimum 0.01 USDC.** Sessions accrue in 0.000001 USDC steps but settle in whole cents. | USDC.e on Tempo, USDC on Solana, USDC on Base (x402); paid out to the Stripe balance in fiat | Yes. MPP sessions are effectively a per-merchant prepaid escrow. | [docs](https://docs.stripe.com/payments/machine); [sessions](https://docs.stripe.com/payments/machine/mpp/sessions); [Yahoo](https://finance.yahoo.com/news/stripe-charges-1-5-stablecoin-145737023.html) (secondary) |
| **Stripe ACP + Shared Payment Tokens** | ACP (with OpenAI, Apache 2.0) covers merchant checkout. SPTs on `2026-09-30.preview`. OpenAI scaled back Instant Checkout on 2026-03-24. | Merchants (checkout), not APIs | Card fees; $0.50 minimum | Cards, Link, wallets, BNPL | No | [agenticcommerce.dev](https://www.agenticcommerce.dev/); [SPT](https://docs.stripe.com/agentic-commerce/concepts/shared-payment-tokens.md?agent-seller=agent); [TechCrunch](https://techcrunch.com/2026/03/24/openais-plans-to-make-chatgpt-more-like-amazon-arent-going-so-well) |
| **Stripe Projects** | Live (CLI/MCP) | Provisions **a separate prepaid account per provider**: ElevenLabs, Exa, Firecrawl, Parallel, Perplexity ($10 minimum purchase and top-up) and 60+ others. Spend limits are per provider, "not a shared budget". | Provider's own | Card via SPT | No (per-provider credit) | [docs](https://docs.stripe.com/projects); [Perplexity](https://docs.perplexity.ai/docs/getting-started/integrations/stripe-projects.md) |
| **Google AP2** | v0.2 (2026-04-28) donated to the FIDO Alliance; the repo holds "code samples and demos", no releases | — (authorization layer only; carries no price) | — | Rail-agnostic | No (sits on a rail such as x402) | [Google blog](https://blog.google/products-and-platforms/platforms/google-pay/agent-payments-protocol-fido-alliance/); [GitHub](https://github.com/google-agentic-commerce/AP2) |
| **Visa** Trusted Agent Protocol / Intelligent Commerce; **Visa CLI** | TAP = agent request signatures (no status shown). Visa CLI on Tempo (2026-11-24): agents "pay APIs that charge per request" from an OUSD stablecoin wallet; invite-only, US cardholders (secondary). | Merchants; Visa CLI → MPP sellers | — | Card (TAP); stablecoin (CLI) | Only via the stablecoin CLI | [Visa TAP](https://developer.visa.com/capabilities/trusted-agent-protocol/overview); [Tempo blog](https://tempo.com/blog/visa-cli-brings-verified-agents-to-mpp-with-trusted-agent-protocol/) |
| **Mastercard Agent Pay** | Agentic tokens for card purchases. Reported x402/USDC-on-Base adoption (secondary, 2026-10-24). Newsroom returned **403**. | Merchants | Card | Card; USDC (reported) | No (card) | [TokenPost](https://www.tokenpost.com/news/technology/40024) (secondary) |
| **American Express** | ACE developer kit, Agent Purchase Protection (2026-04-14); Intent Intelligence framework (2026-10-13) | Merchants | — | Card | No | [Fortune](https://fortune.com/2026/04/14/american-express-ai-payments-developers-purchase-protection/) |
| **Skyfire / KYAPay** | Launched 2025-06-26 | Apify, Dappier, BuildShip and others | Not published (2–3% per a secondary source) | Custodial balance funded by card, USDC or ACH (secondary) | Yes (per use, per MB) | [docs](https://docs.skyfire.xyz/); [BusinessWire](https://www.businesswire.com/news/home/20250626772489/en) |
| **Nevermined** | Live (credits + x402 card delegation) | Exa (agent buys $7 credit packs, rebuys on 402) | 1% stablecoin / 2% card (its own marketing) | USDC or card | Credits | [Exa x Nevermined](https://exa.ai/docs/integrations/payments/nevermined); [Nevermined](https://nevermined.ai/solutions/accept-agent-payments/) |
| **L402** (Lightning Labs; Aperture proxy) | Spec plus proxy with per-request pricing; no version or date on the page | Not established | Lightning fees | BTC sats | Yes | [docs](https://docs.lightning.engineering/the-lightning-network/l402) |
| **Coinbase for Agents** | Coinbase MCP pays allowlisted x402 resources from a Coinbase USDC balance; Wallet MCP is self-custodial with daily budgets. The earlier Payments MCP is being retired (withdraw by 2027-01-15). | x402 sellers | — | USDC | Yes | [let your agent pay](https://docs.cdp.coinbase.com/ai-agents/coinbase-for-agents/let-your-agent-pay.md) |
| **Paid MCP servers** | x402 MCP transport: the server returns `PaymentRequired` in `structuredContent`; the client pays in `_meta["x402/payment"]`. Cloudflare Agents SDK `paidTool`. No payment proposal found in the official MCP spec. | Small | per rail | per rail | Yes | [mcp.md](https://github.com/x402-foundation/x402/blob/main/specs/transports-v2/mcp.md); [CF x402](https://developers.cloudflare.com/agents/x402/) 2026-10-22 |
| **Cloudflare pay-per-crawl** | "Currently in closed beta". Cloudflare is merchant of record; HTTP 402 with a price; per-zone price; crawlers identified by Web Bot Auth. | Site owners on Cloudflare | Not stated | Not stated | Per crawl (content, not APIs) | [what is PPC](https://developers.cloudflare.com/ai-crawl-control/features/pay-per-crawl/what-is-pay-per-crawl/) 2026-07-28 |
| **AWS AgentCore Payments** | Announced 2026-11-19 (secondary): agents pay per request for some x402 products on AWS Marketplace, **charged in dollars on the customer's AWS bill**. GA status unknown. | AWS Marketplace x402 listings | — | USD on AWS bill | Yes | [TokenPost](https://www.tokenpost.com/news/technology/70988) (secondary) |

##### 3.1 Which listed vendors accept agent payments (seen 2026-12-14)
- **Per-call x402:** Exa and Tavily. Exa also accepts MPP.
- **Apify:** x402 or Skyfire, but only to buy a prepaid token.
- **Stripe Projects:** ElevenLabs, Exa, Firecrawl and Perplexity can be provisioned through it, but each becomes a separate prepaid account.
- **Card-prepaid only:** Brave ($5 per 1K, $5/mo credit) and X (prepaid pay-per-use credits).
- **Nothing found:** Deepgram and DeepL.
- **Not checked:** Serper and Google Maps.

##### 3.2 Prepaid-balance regulation (affects the owner's credit wallet)
- **US (FinCEN).** "Closed loop prepaid access" is usable only for goods or services "involving a defined merchant". Closed-loop access up to $2,000 per device per day is not a prepaid program ([31 CFR 1010.100](https://www.law.cornell.edu/cfr/text/31/1010.100), seen 2026-12-14; eCFR blocked automated access).
  - Credits redeemable only for the platform's own metered service, with the platform as seller, fit this.
  - Forwarding user value to third-party sellers as the user's agent starts to look like money transmission.
  - State law not checked.
- **India (RBI).** A closed-system PPI is "issued by an entity for facilitating the purchase of goods and services from that entity only" and needs no RBI authorisation. Credits spendable with third parties are semi-closed, which needs authorisation and KYC ([RBI Master Directions on PPIs](https://www.rbi.org.in/Scripts/BS_ViewMasDirections.aspx?id=12156), updated 2026-09-30).
- **EU.** PSD2 Art. 3(k) "limited network" exclusion, with notification above €1M/yr. A balance usable across unrelated API vendors is unlikely to qualify unless the platform resells the calls as its own service ([EBA guidelines](https://www.eba.europa.eu/regulation-and-policy/payment-services-and-electronic-money/guidelines-limited-network-exclusion-under-psd2); the article text is from memory, unverified).
- **Processor rules.**
  - Stripe Billing credits "may not be stored value" or used "for payments to third parties" ([docs](https://docs.stripe.com/billing/subscriptions/usage-based/billing-credits)).
  - Dodo Payments' acceptance list excludes "stored value", "reselling AI APIs, datasets, or tools without clear rights" and "cloud compute credits" ([merchant acceptance](https://docs.dodopayments.com/miscellaneous/merchant-acceptance.md), seen 2026-12-14). **A credit-selling platform should get Dodo's explicit approval before using it to collect top-ups.**
- **Consequence.** Sell credits as prepayment for **the platform's own tool-execution service** (closed loop, platform is merchant of record). Do not describe them as a wallet for paying third parties.

##### 3.3 Verdict on protocols
- **Premature as the base for the wallet.**
  - Only 2 of the 12 vendors checked take per-call x402, both in USDC.
  - Stripe's per-call rails are preview, AP2 is samples only, and card programs cover checkout, not micropayments.
  - The $0.50 card minimum rules out card-per-call.
- **Usable later as an outbound settlement rail** behind the platform's own closed-loop ledger, for vendors that accept it.
  - Cost: $0.001 per settle, paid by the seller.
  - It needs a USDC treasury and brings KYT and OFAC exposure.
- **An alternative that avoids stored value:** per-user wallets (Coinbase for Agents, Skyfire, Visa CLI).
  - But each user needs one of those accounts, and the Visa CLI is US-only.

---

#### 4. Reseller and pass-through terms, vendor by vendor

**Common pattern among usage-billed APIs.** Most allow one platform account if:
1. the platform's own application sits between the vendor and the customer and adds value of its own;
2. customers never see a vendor key;
3. the platform's terms pass the vendor's restrictions on to its end users;
4. results stay inside the platform's product.

The wording differs by vendor: "Customer Applications" (Brave, Perplexity, OpenAI, Groq, Tavily, Parallel), "material independent functionality" (Deepgram), "Customer Solution" (ElevenLabs), and "material value independent of the Services" (Google Cloud). What they forbid is resale of raw access, keys or credits.

##### 4.1 Usage APIs

| Vendor | Case | Governing clause (quote or close paraphrase) | Storage / AI notes | Source / date |
|---|---|---|---|---|
| **Google Maps Platform** | (a) inside the platform's own Customer Application only; (c) for resale (Google reseller/partner) | Archived text: "Customer will not: … (c) sell, resell, sublicense, transfer, or distribute the Services". The current ToS has a "Reseller Orders" section for customers of "an unaffiliated Google Maps reseller", so resale goes through Google Cloud partners. **No clause found either way on one key serving many customers' apps.** Passing raw Places output for customers' own use looks like distribution (interpretation). | Place IDs may be stored indefinitely. Lat/lng may be cached "for up to 30 consecutive calendar days". "Don't export, extract, or scrape Google Maps Content". "Don't create content based on Google Maps Content". No use "with or near a non-Google Map". **LLM use:** the Maps agent tools ("Maps Experience", formerly Grounding Lite) may be used only with an LLM that does not cache, store or train on Maps content, and sources must "immediately follow the generated content". | [places policies](https://developers.google.com/maps/documentation/places/web-service/policies), [FAQ](https://developers.google.com/maps/faq), [grounding-lite](https://developers.google.com/maps/ai/grounding-lite) seen 2026-12-14. Current ToS body did not render; clause names from [conductatlas](https://conductatlas.com) (third-party tracker, captured 2026-12-10); archived text via search snippet ([archive](https://cloud.google.com/archive/maps-platform/terms-20200506)). |
| **X API** | (c) for resale and keys; (b) for acting as a user. The platform's app pays X per use. | §III.A(d) no "sell, rent, lease, sublicense, distribute, redistribute, syndicate". §III.A(e) no making "any token, key, password, or other login credentials" available to third parties. §III.A(k) no use "to fine-tune or train a foundation or frontier model". Policy: redistribution of IDs only (≤1.5M Post IDs per 30 days per entity); "'White label' versions… are not permissible" without approval; max 3 apps per use case; explicit consent before automated replies. | Posting as a customer needs that customer's OAuth user token, but usage is billed to the developer app, which can recover the cost from the platform balance (interpretation). | [agreement](https://docs.x.com/developer-terms/agreement) updated 2026-04-27; [policy](https://docs.x.com/developer-terms/agreement-and-policy) seen 2026-12-14 |
| **Brave Search API** | (a) inside Customer Applications; (c) for redistributing results | **Re-checked:** §3(a)(ii) "use the Search Results with the Customer Applications". §3(b)(xii) no "redistribute, resell, or sublicense the Search Results". §4(a) "may not share the API Key with any third party other than its affiliates, contractors and agents". §4(c) "Customer shall ensure that each End User is bound by a written agreement with Customer". | §3(b)(i) no "store, cache, or create a database of Search Results… other than transient storage". §3(b)(xiii) no training or improving AI models. Storage or training rights: "Yes, with a custom plan" ([brave.com/search/api](https://brave.com/search/api)). Feeding results to an LLM at inference is not expressly barred. | [ToS](https://api-dashboard.search.brave.com/terms-of-service) last updated 2026-09-01, **re-checked** 2026-12-14 |
| **Perplexity API** | (a) | §2.1 licence "non-exclusive, non-sublicensable and non-transferable"; Output displayed "solely within the Customer Applications". §2.2 "Customer" includes "end users of the Customer Applications". All key use counts as Customer's. | No caching restriction or attribution clause found | [API ToS](https://www.perplexity.ai/hub/legal/perplexity-api-terms-of-service) updated 2026-01-23 |
| **DeepL API** | (a) with disclosure; (c) for reselling credentials | §1.6 "Application" = software "developed by or on behalf of Customer which utilizes the API"; §1.18 End Users = users of that Application. §8.3.3 "If Customer provides an Application to Customer's End Users, Customer must disclose" DeepL as the source. §8.1.4 no repackaging or reselling access credentials without written agreement. **§8.1.1 "solely for its internal purposes" conflicts with this; confirm with DeepL.** | §8.1.1(g) no training machine translation. The free tier lets DeepL "perpetually store any Content". | [pro-license](https://www.deepl.com/en/pro-license) undated, seen 2026-12-14 |
| **ElevenLabs** | (a) **only on Scale, Business or Enterprise under the OEM Terms**; (c) below that | OEM §2.B: Free, Starter, Creator and Pro plans are "expressly prohibited from Making Available the Services". §1.C: services "cannot be used independent of the Customer Solution". §3.A: each End User must accept an End User Agreement naming ElevenLabs as third-party beneficiary. No onward sublicensing. ToS §6(b)(iv): prepaid credits may not be "sold… sublicensed". Free plan non-commercial only. | — | [OEM terms](https://elevenlabs.io/oem-terms) 2025-02-28; [ToS](https://elevenlabs.io/terms-of-use) 2026-10-09 |
| **Deepgram** | (a) | §2.4(4): may integrate into your product "provided that your Application contributes material independent functionality"; standalone resale barred. §1.3 and §2.4(13): no credential sharing. | §3.2: Deepgram may use your content to train its models. §2.4(9): no competitive model training. | [terms](https://deepgram.com/terms) 2026-08-06 |
| **Apify** | (a) for data inside your product; (c) for reselling platform features | AUP §2.1(9): no "resale of any Platform features without obtaining Apify's prior written approval". Terms §5.2(iv): no sublicensing. §4.3: no multiple accounts. §4.2: no third-party access to your account. | §5.8: the account holder is solely responsible for the legality of scraped data | [legal](https://docs.apify.com/legal) (Terms eff. 2026-07-09; AUP 2026-02-20) |
| **Serper** | (a) as far as the text goes | The terms say you "will not permit your end users…" to misuse the Data, which assumes end users exist. No resale clause. | — | [terms](https://serper.dev/terms) 2024-05-29 |
| **DuckDuckGo** | (c); there is no web-search API | AUP: no "Sell or resell any portion of the services". The only official API is the Instant Answer API, which returns no web results (unverified, from memory). The `ddgs` library scrapes unofficially. | robots.txt on duckduckgo.com disallows `/html` and `/lite` | [AUP](https://duckduckgo.com/acceptable-use) seen 2026-12-14 |
| **TikHub** | Unknown | Terms page is a JavaScript app and did not render | — | [terms](https://user.tikhub.io/terms) |
| **OpenAI (speech)** | (a) | **Re-checked:** §2.2 right "to make Customer Applications available to End Users". §3.1 "may not resell or lease access to its Account or any End User Account". §3.3(g) may not "buy, sell, or transfer API keys from, to, or with a third party". | — | [services agreement](https://openai.com/policies/services-agreement/) effective 2026-01-01, **re-checked** |
| **Groq** | (a) | §3.1 make the services "available to End Users through your Customer Applications". §3.2 no reselling the account. §6.3(c) no "sell, resell, sublicense… except as expressly approved by Groq". | Orpheus TTS is preview, "should not be used in production" | [services agreement](https://console.groq.com/docs/legal/services-agreement) 2026-06-22 |
| **Sarvam AI** | (a) with flow-down; (c) for raw access | §4.1 may "offer your own products… including for a fee". §10.5(d) no "resell, rent, lease, sub-licence, or provide access to the APIs… to third parties". §9 no "hosted-service basis". | §10.5(a) no ML training on Output; §10.2 no standalone commercial exploitation of audio | [ToS v2.0](https://www.sarvam.ai/terms-of-service) eff. 2026-07-29 |
| **Tavily / Parallel / Jina / Firecrawl / Exa / Linkup** | Tavily, Parallel, Jina (a); Firecrawl (c); Exa, Linkup unknown | See §2.1 | Parallel: one result per End Customer, no sharing | §2.1 |
| **API marketplace reached through its own CLI** | Not researched by name (kept out of queries under the privacy rule) | It is already a prepaid, per-call broker on its own account. Whether a platform may resell its calls depends on its own licence. The caller's internal notes reportedly say the licence forbids embedding its software in a product sold to others without permission; **not checked here**. | — | — |

##### 4.2 Messaging, suites, payments, clouds, proxies

| Service | Case | Governing clause | Source / date |
|---|---|---|---|
| **WhatsApp Business Platform** | (b) as a Tech Provider; Solution Partner needed to bill customers for Meta charges; (c) for reselling the platform | Who pays Meta: per delivered message by category and market. "Each Messaging account maintains its own billing relationship, payment method, and spend limits." Tech Provider: "clients pay Meta directly for API usage". Solution Partner (BSP) may "extend credit lines to clients" and "invoice them directly". Onboarding needs App Review + Advanced Access to `whatsapp_business_management`/`messaging`, Embedded Signup, and client business verification. §4.1(c): may not "distribute, sell, resell, or rent the WhatsApp Business Platform to third parties". "A WhatsApp account or a Messaging account must belong to only one business portfolio". **One number for many businesses: not allowed in practice** (resale ban, impersonation rule, per-client account model; an explicit "one WABA" page returned 403). §4.7: AI Providers whose primary function is AI are "strictly prohibited… directly or indirectly", **but "you may retain an AI Provider as your Solution Provider"**. Allowed only in markets where Meta is legally required (Italy, Brazil, EU/EEA, Türkiye). | [terms](https://www.facebook.com/legal/Meta-Terms-for-WhatsApp-Business-Platform) 2026-09-23; [solution providers](https://developers.facebook.com/docs/whatsapp/solution-providers); [pricing](https://developers.facebook.com/docs/whatsapp/pricing); [AI providers](https://developers.facebook.com/documentation/business-messaging/whatsapp/pricing/ai-providers), seen 2026-12-14 |
| WhatsApp prices (examples) | — | North America: marketing $0.025, utility/auth/service $0.0034. India: marketing ₹0.8631, utility/auth ₹0.115. **Both from third-party pages**; Meta's figures sit in CSV/PDF rate cards. Free: 1,000 service messages per number per month, and a 7-day entry window after ads. Meta Business Agent (Meta's own AI) $2.00 per 1M tokens. | [sleekflow](https://sleekflow.io/en-us/blog/whatsapp-business-price), [myoperator](https://myoperator.com/blog/whatsapp-business-api-pricing-india-2026) (third-party); Meta pricing page |
| **Telegram bots** | (b), with no API fee | Bot Platform terms list no fee (only paid broadcasts and Stars fees). §4.5: no publishing credentials. §4.3: no collecting data "aimed at creating large datasets, machine learning models and AI products". One bot may serve many users. Bot API 9.6 (2026-04-03) **Managed Bots**: a manager bot can have each user create their own bot in one tap and fetch its token. Paid broadcast above 30 msg/s costs 0.1 Star per message (needs ≥100K Stars and ≥100K MAU). Digital goods must be sold in Stars. | [bot developer ToS](https://telegram.org/tos/bot-developers); [managed bots](https://core.telegram.org/api/bots/managed-bots); [FAQ](https://core.telegram.org/bots/faq), seen 2026-12-14 |
| **Discord bots** | (b), with no API fee | Developer Policy (from search extracts; pages returned **403**): no selling, licensing or commercializing **API Data**; no training ML/LLMs on message content "unless expressly permitted". Licence non-sublicensable. One app installed in many servers is the normal model. Developer terms effective 2024-07-08. | [developer policy](https://support-dev.discord.com/hc/en-us/articles/8563934450327) (403) |
| **Google Workspace APIs** (hosted multi-tenant) | (b) | Gmail restricted scopes: `gmail.readonly`, `gmail.modify`, `gmail.compose`, `gmail.metadata`, `mail.google.com` and others. Sensitive: `gmail.send`. Restricted Drive scopes: `drive`, `drive.readonly` and others. "If you store restricted scope data on servers (or transmit), then you must go through a security assessment" — a **yearly** CASA assessment by an App Defense Alliance lab (Letter of Validation). Cost is not on Google's pages; ≈$500–$1,000 (lab tier) to $4,500–$15,000+ (higher tier) **unverified, from memory**. Limited Use bars transfers or sale of data and "using user data to create, train, or improve a machine learning or artificial intelligence model". **API cost:** Standard tier free; **Scaled Tier from 2027-04-01** costs $0.10–$0.50 per 1K requests above daily allowances, billed to the developer's Cloud billing account. Gmail, Calendar and Drive MCP on Scaled are billed from the first request. From 2027-02-01, "external AI agents" calling REST directly are held to Standard quotas and must use MCP or `gwscli`. | [gmail scopes](https://developers.google.com/workspace/gmail/api/auth/scopes); [CASA](https://support.google.com/cloud/answer/13465431); [user data policy](https://developers.google.com/terms/api-services-user-data-policy) 2024-02-15; [workspace AI policy](https://developers.google.com/workspace/workspace-api-user-data-developer-policy); [quota-pricing](https://developers.google.com/workspace/guides/quota-pricing), seen 2026-12-14 |
| **Microsoft Graph / 365** | (b) | §3(b)14: may not "Redistribute or resell, or sublicense access to, the Microsoft APIs, any data obtained using the Microsoft APIs". §3(b)13: no circumventing users' need for valid licences. §2(b): credentials non-transferable. §3(c): email APIs for sync or backup only unless expressly permitted. Multi-tenant apps need publisher verification (free; needs a Microsoft AI Cloud Partner Program account) for user consent. Remaining metered API: `assignSensitivityLabel` **$0.00185 per call**, billed to the app's Azure subscription. | [API terms](https://learn.microsoft.com/en-us/legal/microsoft-apis/terms-of-use) Oct 2025; [publisher verification](https://learn.microsoft.com/en-us/entra/identity-platform/publisher-verification-overview) 2026-12-05; [metered list](https://learn.microsoft.com/en-us/graph/metered-api-list) |
| **Residential proxies** | (c) for all five | **Bright Data:** "Not engage in any reselling of the Service… without Bright Data's prior written authorization" (§10.1.III); internal operations; KYC (possibly a video call) for residential ([license](https://brightdata.com/license) 2026-10-12). **Oxylabs:** no "sell, resell (unless explicitly agreed otherwise in the SoW)"; "used only by and for the benefit of the Customer" ([ToS](https://oxylabs.io/legal/oxylabs-terms-of-service) 2025-10-08). **Decodo:** no use for "time sharing, hosting, service provider or like purposes" ([license](https://decodo.com/legal/license-agreement) 2025-06-16). **IPRoyal:** no making the Services available to any third party "for that third party's own commercial exploitation"; ID verification; must respect robots.txt and rate limits ([ToS](https://iproyal.com/terms-of-service/) 2026-10-15). **SOAX:** no "resell, sublicense, lease, redistribute, white-label" without written consent; KYC/KYB ([terms](https://soax.com/terms-of-use) 2026-06-01). No public reseller programs found; IPRoyal's former reseller page is 404. | as cited |
| **Stripe** | (b); (c) for one account serving many sellers | Restricted: "Payment facilitation and aggregation (including receiving settlement proceeds for goods or services that you did not provide…)". Prohibited: facilitating for "another undisclosed merchant". SSA §1.2(a)(viii): no acting as "service bureau or pass-through agent… with no added value". §3: account not to be used by anyone else. Connect is the sanctioned route. | [restricted businesses](https://stripe.com/legal/restricted-businesses) 2026-09-22; [SSA](https://stripe.com/legal/ssa) 2026-09-28 |
| **Dodo Payments** | (c) | Merchant of record ("As a Merchant of Record/ reseller", §4.3). "If you're selling on behalf of others, operating a multi-vendor platform… that's not supported". Also excludes stored value, "reselling AI APIs… without clear rights", "cloud compute credits", proxy and scraping tools. | [terms](https://dodopayments.com/legal/terms-of-use) 2026-02-26; [acceptance](https://docs.dodopayments.com/miscellaneous/merchant-acceptance.md) |
| **GitHub** | (b), with no API fee | "a single login may not be shared by multiple people"; "You may not share API tokens to exceed GitHub's rate limitations" (§H). AUP §6: no "sell, resell or exploit any portion of the Service… without our express written permission". Per-customer GitHub App installations. | [ToS](https://docs.github.com/en/site-policy/github-terms/github-terms-of-service) 2026-04-27; [AUP](https://docs.github.com/en/site-policy/acceptable-use-policies/github-acceptable-use-policies) |
| **Vercel** | (b); (a) only for the platform's own product via Vercel for Platforms | §12(i) no "sublicense, resell… or make the Services available to any third party"; §12(iv) no "timesharing or service bureau". Vercel for Platforms supports "AI app builders and coding platforms" (multi-tenant, project per tenant, team per tenant). | [terms](https://vercel.com/legal/terms) 2026-10-19; [platforms](https://vercel.com/docs/platforms) 2026-09-03 |
| **Cloudflare** | (b); (c) for resale | §2.2.1: may not "rent, lease, loan, export, or sell access to the Services" nor "sign up for the Services on behalf of a third party" without written permission. The Tenant API is for Channel and Alliance partners. Workers for Platforms ($25/mo) and Cloudflare for SaaS cover the platform's own multi-tenant product. | [terms](https://www.cloudflare.com/terms/) 2025-09-12; [tenant](https://developers.cloudflare.com/tenant/) |
| **AWS** | (a) for the platform's own SaaS; (c) for reselling AWS; (b) for agents running customers' AWS | §6.4(c): no "resell the Services or AWS Content". End Users "under your account" are allowed, and you are responsible for them. Resale only via the Solution Provider Program. | [customer agreement](https://aws.amazon.com/agreement/) 2026-10-29; [solution provider](https://aws.amazon.com/partners/programs/solution-provider/) |
| **Google Cloud** | (a) for SaaS "that has material value independent of the Services"; (c) for resale | No "sell, resell, sublicense, transfer, or distribute any or all of the Services"; resale via the reseller ("Resold Customers") route | [terms](https://cloud.google.com/terms) seen 2026-12-14 |

---

#### 5. List prices for the usage APIs (seen 2026-12-14 unless dated)

| Vendor | Product / SKU | Unit | List price (first tier) | Free allowance | Source |
|---|---|---|---|---|---|
| Google Maps | **March 2025 change:** the $200 monthly credit was replaced by free caps per SKU. Categories: Essentials 10K/mo, Pro 5K, Enterprise 1K (India 7×). | — | — | per SKU | [march-2025](https://developers.google.com/maps/billing-and-pricing/march-2025); effective 2025-03-01 |
| Google Maps | Geocoding (Essentials) | 1K calls | $5.00 | 10K/mo | [pricing](https://developers.google.com/maps/billing-and-pricing/pricing) |
| Google Maps | Places Text Search Essentials (IDs only) / Pro / Enterprise / +Atmosphere | 1K | — / $32 / $35 / $40 | unlimited / 5K / 1K / — | same |
| Google Maps | Place Details Essentials / Pro / Enterprise | 1K | $5 / $17 / $20 | 10K / 5K / 1K | same |
| Google Maps | Autocomplete Requests | 1K | $2.83 | 10K (Session Usage unlimited) | same |
| Google Maps | Nearby Search Pro / Enterprise / +Atmosphere | 1K | $32 / $35 / $40 | 5K / 1K / — | same |
| Google Maps | Maps agent tools Essentials / Pro | 1K | $7 / $14 | 10K / 5K | [grounding-lite](https://developers.google.com/maps/ai/grounding-lite) |
| X API (pay-per-use, GA 2026-02-06) | Post read / User read / Owned read | each | $0.005 / $0.010 / $0.001 | $20 credit + match up to $50 (from 2026-10-02) | [pricing](https://docs.x.com/x-api/getting-started/pricing) |
| X API | Post create / with URL / summoned reply; DM; like or follow | each | $0.015 / $0.20 / $0.010; $0.015 | — | same ($0.015 since 2026-04-16) |
| X API | Cap | — | 3M post reads per cycle, then Enterprise. Legacy Basic $200/mo and Pro $5,000/mo **unverified, from memory**. | — | same |
| Brave Search | Web / LLM Context | 1K requests | $5 | $5 credit/mo | [brave.com/search/api](https://brave.com/search/api) |
| Brave Search | Answers | 1K requests + 1M tokens | $4 + $5 | same | same |
| Serper | Packs 50K / 500K / 2.5M / 12.5M | 1K queries | $1.00 / $0.75 / $0.50 / $0.30 | 2,500 free; credits valid 6 months | [serper.dev](https://serper.dev) |
| Perplexity | Search API standard / fast | 1K requests | $5 / $1 | none found | [pricing](https://docs.perplexity.ai/getting-started/pricing) |
| Perplexity | Agent API `perplexity/sonar` | 1M tokens | $0.25 in / $2.50 out; web_search tool $0.0025 (fast $0.001) per call | — | [models](https://docs.perplexity.ai/docs/agent-api/models) |
| Perplexity | Legacy Sonar request fees (retired 2026-09-27) | 1K requests | sonar $5/$8/$12 by context size, **unverified, from memory** | — | — |
| Apify | Plans Free / Starter / Scale / Business | month | $0 / $19 / $199 / $999 (as prepaid usage) | $5/mo | [pricing](https://apify.com/pricing) |
| Apify | Compute unit (1 GB-hour) | CU | $0.20 → $0.13 by plan | — | same |
| Apify | Residential proxy; SERP proxy | GB; 1K SERPs | $8 → $7; $2.50 → $1.70 | — | same |
| TikHub | API request | request | $0.001–$0.01 by endpoint; daily volume discounts down to 50% | ≈$0.05; $5 minimum top-up | [pricing](https://tikhub.io/pricing) |
| ElevenLabs | TTS Multilingual v2/v3 · Flash/Turbo | 1K chars | $0.08 · $0.04 | 10K chars/mo free (non-commercial) | [api pricing](https://elevenlabs.io/pricing/api) |
| ElevenLabs | Plans Starter / Creator / Pro / **Scale** / Business | month | $6 / $22 / $99 / **$299** / $990 | 75K / 275K / 1.238M / 3.738M / 12.375M chars | same (Scale is the minimum plan for OEM resale) |
| ElevenLabs | Scribe STT (batch) | hour | $0.20 | 5 h on Free | same |
| Deepgram | Nova-3 mono, pre-recorded / streaming | min | $0.0043 / $0.0048 (streaming "Promo") | $200 credit, no expiry | [pricing](https://deepgram.com/pricing) |
| Deepgram | Nova-3 multilingual | min | $0.0052 / $0.0058 | same | same |
| Deepgram | Aura-2 TTS | 1K chars | $0.030 | same | same |
| OpenAI | tts-1 / tts-1-hd | 1M chars | $15 / $30 | — | [pricing](https://developers.openai.com/api/docs/pricing) |
| OpenAI | gpt-4o-mini-tts | 1M tokens | $0.60 text in / $12 audio out | — | same |
| OpenAI | whisper-1; gpt-4o-transcribe; gpt-4o-mini-transcribe; gpt-transcribe | min | $0.006; ≈$0.006; ≈$0.003; $0.0045 | — | same |
| Groq | whisper-large-v3 / v3-turbo | audio hour | $0.111 / $0.04 (10 s minimum) | — | [STT docs](https://console.groq.com/docs/speech-to-text) |
| Groq | Orpheus TTS (preview, not for production) | 1M chars | $22 | — | [models](https://console.groq.com/docs/models) |
| Sarvam | Bulbul V3 / V4 Flash TTS | 10K chars | ₹30 / ₹20 | ₹100 at signup | [api-pricing](https://www.sarvam.ai/api-pricing) |
| Sarvam | STT (real-time or batch) | hour | ₹29.40 (₹35.40 with diarization) | same | same |
| Sarvam | Translate / transliterate | 10K chars | ₹20 / ₹20 | same | same |
| DeepL | API Free | chars | free | 500K chars/mo | **unverified** (third-party, matches memory) |
| DeepL | API Pro | month + 1M chars | $5.49 + $25 (≈€4.99 + €20) | — | **unverified** ([G2](https://www.g2.com) 2026-01-20). DeepL support pages returned 403. A search snippet says API Pro "can no longer be purchased", replaced by Free / Growth / Enterprise. |
| Exa · Tavily · Firecrawl · Linkup · Parallel · Jina | see §2.1 | | | | |
| Residential proxies | Bright Data / Oxylabs / Decodo / IPRoyal / SOAX entry PAYG | GB | $4 / $5 / $4 / $7.35 / $5 (tier 1) | — | [Bright Data](https://brightdata.com/pricing/proxy-network/residential-proxies), [Oxylabs](https://oxylabs.io/pricing/residential-proxy-pool), [Decodo](https://decodo.com/proxies/residential-proxies/pricing), [IPRoyal](https://iproyal.com/pricing/residential-proxies/), [SOAX](https://soax.com/pricing) |
| Residential proxies | Volume | GB | $2 (Oxylabs ≥1.25K GB, Decodo 1K GB), $1.75 (IPRoyal 10 TB), $0.35–0.85 (SOAX Enterprise) | — | same |

---

#### 6. Markup practice (published examples)

| Seller | What it resells | Pricing rule observed | Source |
|---|---|---|---|
| **OpenRouter** | Web search (Exa, Parallel, Perplexity, Firecrawl) from LLM credits | **At vendor list price:** Exa $7 per 1K = Exa's own $7 per 1K; Parallel $1/$5 per 1K = Parallel list; Perplexity $0.005 = Perplexity Search API $5 per 1K. The margin is the **5.5% fee on credit purchases (minimum $0.80)**, so on a $5 top-up the fee is $0.80, i.e. 16%. Exception: Firecrawl is $0.005 per search + $0.0125 per result, far above Firecrawl's own ≈$0.002 per search; the page does not explain the difference. | [web search](https://openrouter.ai/docs/features/web-search) **re-checked**; [FAQ](https://openrouter.ai/docs/faq) |
| **Composio Instant** | ~3,000 tools on its own vendor accounts | **At the vendor's first-tier list price, without the vendor's free allowance or volume discounts:** Google Maps Text Search $0.032 = Google Pro $32 per 1K; Place Details $0.017 = Pro $17 per 1K; Geocoding $0.005 = $5 per 1K (Google's 5K–10K free caps per SKU stay with Composio). Serper $0.001/credit = Serper's smallest pack ($1.00 per 1K; volume packs fall to $0.30). Exa $0.007 and Tavily $0.008 = list. Deepgram $0.004/min, slightly under Deepgram's $0.0043. Firecrawl $0.003/page and $0.007/search, about Firecrawl's Hobby-tier price (≈3× its Standard rate). "% off" badges imply a reference price the page does not define. Plus Composio's own $0.0003 per tool call on Pro. | [instant tools](https://composio.dev/pricing/for-you/instant-tools) **re-checked** 2026-12-14 |
| **Apify Store** | Third-party scrapers | Developer sets the price; Apify keeps **20% commission** and deducts platform usage. | [monetize](https://docs.apify.com/platform/actors/publishing/monetize) |
| **Apify proxy** | Residential proxy | $8 → $7 per GB, against wholesale list $2–5 per GB from proxy vendors (Apify's own supplier not disclosed). | [apify pricing](https://apify.com/pricing) |
| **RapidAPI** | Third-party APIs | Provider sets the price; Rapid takes a **flat 25%** (20% before 2025-11-15). | [payouts](https://docs.rapidapi.com/docs/payouts-and-finance) |
| **AWS Marketplace** | SaaS / API listings | **3%** listing fee on public SaaS offers ("also applies to Agentic Commerce products"); private offers 3% / 2% / 1.5% by contract size; +0.5% via channel partners; +1% for South Korea. | [listing fees](https://docs.aws.amazon.com/marketplace/latest/userguide/listing-fees.html) **fetched** 2026-12-14 |
| **Cloudflare AI Gateway Unified Billing** | LLM inference | Provider rates + **5% fee on credit purchases** | [unified billing](https://developers.cloudflare.com/ai-gateway/features/unified-billing/) 2026-12-11 |
| **Vercel AI Gateway** / **Helicone** | LLM inference | "No markup" on tokens; Vercel charges add-ons ($0.10 per 1K for team allowlist, $0.20 per 1K for BYOK without fallback, 5% regional) | [Vercel](https://vercel.com/docs/ai-gateway/pricing) 2026-11-13; [Helicone](https://docs.helicone.ai/gateway/overview) |
| **Vapi** (voice agents) | STT/TTS/LLM/telephony | **"Provider costs with no markup"**, "pass-through at cost"; revenue from a **$0.05/min hosting fee** (prepaid) or package fees | [vapi pricing](https://vapi.ai/pricing) **fetched** 2026-12-14 (no date on page) |
| **Retell AI** (voice agents) | STT/TTS/LLM/telephony | Itemized per-minute: platform $0.055/min + voice $0.015/min (own and several providers) or ElevenLabs $0.040+/min + LLM per model; markup not stated; volume discounts only on Enterprise | [retell pricing](https://www.retellai.com/pricing) **fetched** 2026-12-14 |
| **Zapier** | Its own tasks | Overage at **1.25×** (annual plans) or **2.5×** (monthly plans) the base per-task rate | [pricing](https://zapier.com/pricing) |
| **Per-call broker fees** (on top of vendor cost) | — | Composio $0.0003; Toolhouse $0.005; Arcade $0.01; Merge $0.012; Pipedream $0.012 per 30 s credit | §2 |

What the precedents show about free tiers and volume discounts:
- **Free vendor tiers belong to the reseller's account, not the end customer.** Google's free caps per SKU per billing account, Brave's $5/mo, Serper's 2,500 free, Deepgram's $200, Exa's $10/mo, Tavily's 1,000 credits and X's $20 + match are each used up once by a shared gateway.
  - Composio prices Maps at full first-tier rates, so the free allowance becomes its margin.
  - A gateway cannot honestly promise "the vendor's free tier" to each customer.
- **Volume discounts are kept as margin.** Examples: Serper $1.00 → $0.30 per 1K, TikHub daily discounts down to 50%, Apify CU $0.20 → $0.13, proxies $4–7 → $2 per GB, Google Maps tiered SKUs above 100K.
  - Resellers quote the small-buyer price (Composio Serper at the 50K-pack rate).
- **The dominant margin models are:**
  1. pass through at list price plus a top-up fee (OpenRouter 5.5%, Cloudflare 5%);
  2. at cost plus a per-unit platform fee (Vapi $0.05/min, Composio $0.0003/call, Arcade $0.01/call);
  3. marketplace commission (Apify 20%, RapidAPI 25%, AWS 3%).
- No published example found of a large percentage markup on a single resold non-LLM API call, beyond the Firecrawl pricing at OpenRouter and Composio (≈2–3× Firecrawl's Standard rate).
- **Card fees dominate at $5.** Stripe US card ≈2.9% + 30¢ (**unverified, from memory**; the fetched page served India pricing) is about 9% of $5. This is why OpenRouter sets a $0.80 minimum fee.

---

#### 7. Verdict material: sorting the service list

##### 7.1 "One gateway, one balance" is realistic
These are usage-billed APIs whose terms allow one platform account under the "Customer Application" pattern. Conditions for all of them:
- the platform's agent product is the application;
- no customer ever gets a key;
- the platform's own terms flow the vendor's restrictions down to end users;
- results are used per customer and not pooled.

| Service | Why it fits | Watch-outs |
|---|---|---|
| Brave Search | §3(a)(ii) use with Customer Applications | Written end-user agreement (§4(c)); transient storage only; no AI training; storage needs a custom plan |
| Serper | No resale clause; end users anticipated | Small vendor (scrapes Google) |
| Perplexity (Search API, Agent API) | Output within Customer Applications; end users covered | Sonar Chat Completions ended 2026-09-27 |
| Parallel, Tavily, Jina | Explicit Customer Application / end-user grants | Parallel: one result per End Customer, no caching across customers |
| OpenAI speech; Groq Whisper | Customer Applications for End Users | No reselling account access or keys; Groq TTS is preview only |
| Deepgram | "material independent functionality" | Deepgram may train on content |
| DeepL | §8.3.3 contemplates End Users of the Application | Disclosure required; confirm the "internal purposes" wording; plan line-up uncertain |
| Sarvam | May offer own products for a fee | No raw access or hosted-service basis; no ML training on output |
| ElevenLabs | Allowed under OEM terms | **Only on Scale ($299/mo) or higher**, with an End User Agreement per end user; prohibited on lower plans |
| X API (reads; writes via customer OAuth) | The platform's app pays X per use; customers' OAuth grants for acting as them | No resale or redistribution of content (IDs only), no keys to third parties, no model training, no white-label without approval |
| TikHub | Prepaid per-request vendor | Terms unread (page did not render) |
| Google Maps | Only inside the platform's own app | Strict caching rules, no content derived from Maps, LLM use only through Maps' agent tools with a non-retaining LLM, attribution; resale through Google partners only. **Lowest-confidence member of this group.** |

##### 7.2 "Meter only": the customer's own account pays
For these, the customer's own account and OAuth are required. The platform can count calls, but the vendor bills the customer (or nothing).

| Service | Reason |
|---|---|
| WhatsApp Business (as Tech Provider) | Each business has its own WhatsApp and Messaging accounts and pays Meta directly. Only a **Solution Partner** credit line lets the platform invoice Meta charges, and still per business. One number for many businesses is not allowed. AI-first use is restricted outside listed markets. |
| Telegram, Discord | No API fee to pass on. Per-customer bots (Telegram Managed Bots) or one installed app. Discord bars selling API Data. |
| Google Workspace | Per-user OAuth. Restricted scopes need a yearly CASA assessment. Limited Use bars resale and AI training. From 2027-04-01 Scaled Tier usage is billed to the platform's own Cloud account, a platform cost that can be passed into prices. |
| Microsoft Graph | Per-tenant consent and licences. Reselling API access is banned. The one metered API bills the app's Azure subscription. |
| GitHub | Per-installation App or OAuth; no fee; no token pooling. |
| Stripe | Customers' own accounts. Using one account for many sellers is restricted payment facilitation, so Connect is required. |
| Vercel, Cloudflare, AWS, Google Cloud | Agents act on customers' own accounts. Reselling access needs partner or reseller programs. The platform may run its *own* product on them (Vercel for Platforms, Workers for Platforms, its own AWS/GCP account). |
| Apify (fallback) | If no written approval is obtained, each customer uses their own Apify account and prepaid balance. |

##### 7.3 Cannot be proxied or resold (without a special agreement)

| Service | Reason |
|---|---|
| DuckDuckGo | No web-search API; AUP bars resale; `ddgs` scraping is unofficial. Keep it as a free tool with no billing, or drop it. |
| Residential proxies (Bright Data, Oxylabs, Decodo, IPRoyal, SOAX) | Every licence is for internal use. Resale needs written authorization or a statement of work (Bright Data, SOAX, Oxylabs) or is barred outright (Decodo, IPRoyal). KYC is required. |
| Firecrawl | "not provide any other person with access"; no selling or distributing; needs a written agreement. |
| Apify (resale of platform features) | Needs prior written approval (AUP §2.1(9)). |
| Dodo Payments | No sub-merchants. **Also a risk for collecting the platform's own credit top-ups:** it excludes stored value, resold AI APIs and compute credits. |
| WhatsApp as a shared service | Reselling the platform is barred (§4.1(c)), and per-business accounts are mandatory. |
| ElevenLabs below Scale; X data resale or training; Google Maps outside the platform's own app | As above. |
| API marketplace via CLI | Not researched by name; check its licence before reselling its calls. |

##### 7.4 Bottom line for the owner's question
- **Not all of it.** About 12–14 of the ~40 services can sit behind one gateway and one prepaid balance: search, speech, translation, maps (conditionally), X, scraping (with agreements).
- **About 15 are identity-bound** (suites, messaging, payments, dev clouds). Most have no per-call vendor fee to pass on anyway. The platform can meter them and charge its own per-call fee, but the vendor relationship stays with the customer.
- **Proxies and DuckDuckGo** need agreements or a different design.
- **Billing design.** The balance has to be framed as prepayment for the platform's own tool-execution service (closed loop, platform as merchant of record). That framing satisfies processor and stored-value rules and the vendors' "Customer Application" clauses.
- **Agent-payment rails** (x402, MPP) are an optional outbound rail for a few vendors (Exa, Tavily, Apify), not the foundation.

---

#### Could not verify

**Google Maps**
- The current ToS and Service Specific Terms text (cloud.google.com rendered the title only).
- Any explicit clause on one key serving many customers.
- The End User Terms flow-down (from memory).
- The Reseller Orders text (search snippet only).

**X**
- Legacy Basic ($200) and Pro ($5,000) prices.
- The official start date of the 3M post-read cap.

**DeepL**
- Current API prices and whether API Pro was retired (support pages returned 403).
- The pro-license effective date.

**Perplexity**
- Legacy Sonar per-request fees (from memory).
- Whether there is any free tier.

**Brave**
- Whether the $5 monthly credit changed to prepaid credits in October 2026 (a third-party claim).
- Custom storage-rights pricing.

**ElevenLabs**
- Overage rates per plan.

**TikHub, Exa, Linkup, RapidAPI**
- Their terms of service. The pages did not render, were unreadable PDFs, or returned 404.

**Jina**
- Price per token.

**Composio**
- Whether Instant credits may be resold to a platform's end users.
- What its "% off" reference prices mean.

**WhatsApp**
- Meta's own rate-card figures (third-party figures were used).
- An explicit "one number, one business" page (Vonage's returned 403).
- The outcome of the EU appeal and the Italian AGCM case.

**Discord**
- Developer Policy clauses come from search extracts; the pages returned 403.

**Google CASA**
- Assessment cost and timeline, and any 2025–2026 fee change or Google funding (all from memory).

**Proxies**
- Whether formal reseller or white-label programs exist.
- The Oxylabs Acceptable Use Policy.

**Stripe**
- US card and Connect fees (the pricing page served India's version).
- Whether the 1.5% stablecoin fee applies to MPP and x402.

**Agent-payment items**
- AWS AgentCore Payments primary source and GA status.
- Mastercard x402 adoption (newsroom returned 403).
- Visa CLI eligibility details.
- Skyfire and Nevermined fees.
- AP2 x402 extension readiness.
- Any payments proposal in the MCP spec.
- x402 status at Serper and Google Maps.

**Gateways and engines**
- Kong credit-backed blocking GA and its latency.
- Zuplo upstream-key injection details.
- Apigee monetization price.
- The Unkey licence and `credits.cost` parameter.
- Moesif prices.
- Whether LiteLLM budgets apply to pass-through routes.
- Prisma AIRS pricing.
- Aembit details (homepage returned 403).

**Regulation**
- EU PSD2/EMD2 article text (from memory).
- US state stored-value rules.

**Searches never run**
- The shared web-search allowance ran out midway, so these were not covered: other sandbox vendors' secret substitution, other agent-auth vendors, Tavily ownership in 2026, PayPal agent offerings, and L402 adoption.
- Several later items rest on a single fetched page.

## Notes G. Compute that can be resold by usage

### G. Compute that can be resold by usage: suspend and resume, sandboxes, browsers, resale, cost model

Status: research notes, read 2026-12-14. Builds on the local note `research/compute-pricing-2026-12-02.md` (cited below as "local note, 2026-12-02"), which already holds VM list prices, unit prices per vCPU-hour and GiB-hour, the sandbox price table, GPUs and API stability. This file adds what that note does not have: wake behaviour, retention, browser sessions, how others resell compute, a reusable cost model, metering sources and resale risks. It does not repeat the note's tables; where a number comes from it, it says so.

Conventions: US dollars; a month is 730 hours unless a provider prices per 30 days; "seen 2026-12-14" means the page carried no date and was read today; "unverified, from memory" marks anything not read on a page today. Web search was rate-limited late in the session (shared budget), so a few items below rest on one source.

---

#### 1. Suspend, resume and scale-to-zero for a stateful single-tenant app

The shape that matters: one app per customer, a persistent disk (local database), inbound webhooks that must be answered, and scheduled triggers that must fire even when nobody is looking.

##### 1.1 Product by product

| Product | What stopped or suspended costs | Resume or cold start | Inbound HTTP wakes it? | Schedule wakes it? | Billing granularity and minimum | Egress |
|---|---|---|---|---|---|---|
| AWS EC2, stop | No instance charge. EBS ($0.08/GB-month gp3) and an Elastic IP keep billing (local note, 2026-12-02) | "a few minutes" to stop or start (local note, 2026-12-02) | No. Needs a front door you run that calls StartInstances | Not natively from the instance; an external scheduler must call the API (unverified, from memory: EventBridge Scheduler can) | Per second, 60 s minimum (local note, 2026-12-02) | First 100 GB/month free per account, then $0.09/GB (local note, 2026-12-02) |
| AWS EC2, hibernate | Billed while `stopping`; in `stopped` only EBS, including the saved RAM (local note, 2026-12-02). Root volume must be encrypted EBS and large enough for RAM; Linux RAM under 150 GiB; can be enabled only at launch ([prerequisites](https://docs.aws.amazon.com/AWSEC2/latest/UserGuide/hibernating-prerequisites.html), seen 2026-12-14). Not supported beyond 60 days hibernated ([limitations](https://docs.aws.amazon.com/AWSEC2/latest/UserGuide/instance-hibernate-limitations.html), via search snippet 2026-12-14) | Not stated by AWS; depends on RAM size | No | Same as stop | Same | Same |
| Amazon Lightsail | Stopped instances are billed: "charged only when they're in the running or stopped state". Unattached static IP $0.005/h after 1 h; block storage $0.10/GB-month; snapshots $0.05/GB-month ([FAQ](https://aws.amazon.com/lightsail/faq/), seen 2026-12-14) | n/a | No | No | Hourly up to the plan's monthly cap | Allowance per plan (cheapest 1 TB), overage $0.09/GB in US East |
| AWS Fargate | A stopped task is gone. Persistent data needs EFS ($0.30/GB-month) (local note, 2026-12-02) | Task start, not measured here | No (needs a load balancer plus something that starts the task) | ECS scheduled tasks (unverified, from memory) | Per second, one-minute minimum (local note, 2026-12-02) | $0.09/GB |
| Google Compute Engine, suspend | Memory is written to persistent storage and counts against "Persistent disk standard (GB)" quota. Max 60 days suspended, then `TERMINATED`. Not for >208 GB memory, GPUs/TPUs, Confidential VMs, bare metal ([suspend/resume](https://docs.cloud.google.com/compute/docs/instances/suspend-resume-instance), seen 2026-12-14). Price of the suspended state not on that page (unverified, from memory: memory state billed like standard PD, plus disks and static IP) | Not stated on the page | No | Instance schedules (unverified, from memory) | Per second, 1-minute minimum (unverified, from memory) | Not checked |
| Google Cloud Run with volumes | Nothing while scaled to zero on request-based billing (local note, 2026-12-02). The only persistent volume on the page read is a Cloud Storage bucket via FUSE, which "does not provide concurrency control for multiple writes (file locking)" and "is not a fully POSIX-compliant file system" ([volume mounts](https://docs.cloud.google.com/run/docs/configuring/services/cloud-storage-volume-mounts), seen 2026-12-14). So an embedded SQLite database is a poor fit (my inference) | Not measured | Yes | Cloud Scheduler can call the URL (unverified, from memory) | See local note | Not checked |
| Azure Container Apps | "You aren't billed usage charges if your container app scales to zero"; replicas held in memory may bill at a lower idle rate. Minimum replicas default 0; cool-down 300 s before scaling to zero ([scale-app](https://learn.microsoft.com/en-us/azure/container-apps/scale-app), updated 2026-05-20) | Not stated | Yes, HTTP and TCP scale rules; with ingress disabled and min 0 the app "has no way of starting back up" | Custom KEDA scalers; a cron scaler (unverified, from memory) | Per second (local note, 2026-12-02) | Not checked |
| Oracle Cloud VM | Standard shapes: "Stopping an instance pauses billing", still counts toward service limits. Dense I/O, most GPU and HPC shapes keep billing. "Shutting down an instance using the instance's OS does not stop billing" ([stopped instances](https://docs.oracle.com/en-us/iaas/Content/Compute/Tasks/resource-billing-stopped-instances.htm), seen 2026-12-14). Boot volume $2.13/month for 50 GB (local note, 2026-12-02) | Not measured | No | No | Not stated on the page read | 10 TB/month included (local note, 2026-12-02) |
| Hetzner Cloud | "Cloud resources are billed as long as they exist — powering them off does not stop billing"; hourly, rounded up to full hours, capped at the monthly price ([billing FAQ](https://docs.hetzner.com/cloud/billing/faq/), via search snippet 2026-12-14). CX and CAX closed to new orders since 26 June 2026 (local note, 2026-12-02) | n/a | No | No | Hourly, monthly cap | Included traffic (not checked) |
| DigitalOcean Droplets | Billed while powered off (local note, 2026-12-02). Per-second billing since 1 January 2026, minimum 60 s or $0.01; bundled plans capped at 672 h a month ([Droplet pricing docs](https://docs.digitalocean.com/products/droplets/details/pricing/), via search snippet 2026-12-14) | n/a | No | No | Per second, 60 s minimum | Included transfer (not checked) |
| Vultr | "Stopped instances are still billed" ([Vultr docs](https://docs.vultr.com/support/platform/billing/are-stopped-instances-still-billed-on-vultr), via local note, 2026-12-02) | n/a | No | No | Hourly ($0.027 for 2/4, $0.055 for 4/8) capped at $20 / $40 a month ([plans API](https://api.vultr.com/v2/plans?type=vc2), seen 2026-12-14) | 3 TB / 4 TB included with those plans |
| Fly.io Machines | Stopped or suspended: $0.15/GB-month of rootfs; volumes $0.15/GB-month in every state ([pricing](https://docs.fly.io/about/pricing), seen 2026-12-14) | Stop: "about 2 seconds or more for common apps". Suspend: "a few hundred milliseconds" ([autostop](https://docs.fly.io/launch/autostop-autostart), seen 2026-12-14) | Yes: "Fly Proxy starts a stopped Machine and routes the request to it" (only for apps with services) | Machines can carry a `schedule`, but a machine with a schedule cannot suspend ([suspend-resume](https://docs.fly.io/reference/suspend-resume), seen 2026-12-14) | Per second | $0.02/GB North America and Europe, $0.04 APAC/SA, $0.12 Africa/India |
| Fly.io suspend limits | Up to 2 GB memory, no swap, no schedule; "Snapshots aren't guaranteed to persist" (cold start after deploys, host migration, maintenance) | | | | | |
| Fly.io Sprites (stateful agent computers) | Warm and cold Sprites bill no compute. Hot storage $0.000683/GB-hour (about $0.50/GB-month) while awake; cold $0.000027/GB-hour (about $0.02/GB-month) ([Sprites](https://fly.io/sprites/), seen 2026-12-14) | Not stated | Yes: "An incoming request to a Sprite's URL wakes it automatically" | Not stated | Hourly, on CPU and memory actually used | "Bandwidth is not metered for Sprites" |
| Railway services (Serverless) | "A slept service accrues no compute charges" (local note, 2026-12-02). Volume billing while asleep not stated | First request delayed by "cold boot time" and "may also return a 502" | Yes, from the internet or another service on the private network ([app sleeping](https://docs.railway.com/reference/app-sleeping), seen 2026-12-14) | Not mentioned | Per second on used CPU and memory (local note, 2026-12-02) | $0.05/GB (local note, 2026-12-02) |
| Render | Paid services are always on (local note, 2026-12-02). Free web services spin down after 15 min without inbound traffic and wake on the next HTTP request or WebSocket in "about one minute"; local filesystem changes are lost ([free tier](https://render.com/docs/free), seen 2026-12-14) | ~1 min (free) | Free tier only | No | Prorated to the second (local note, 2026-12-02) | $0.15/GB (local note, 2026-12-02) |
| Koyeb | Scale-to-zero and Light Sleep "currently in public preview" (page updated 2026-05-27) ([scale-to-zero](https://www.koyeb.com/docs/run-and-scale/scale-to-zero), seen 2026-12-14). Mistral AI agreed to buy Koyeb, February 2026 (local note, 2026-12-02) | Deep Sleep 1–5 s; Light Sleep about 200 ms | Yes, except HTTP/2 requests | Not stated | Per second (local note, 2026-12-02) | Not checked |
| Northflank | Prices in local note. Pause and wake behaviour not verified | | | | Per second | $0.06/GB (local note, 2026-12-02) |
| Cloudflare Containers and Sandbox SDK | Nothing while asleep. "All disk is ephemeral by default"; snapshots (beta) and R2 via FUSE are the persistence options ([architecture](https://developers.cloudflare.com/containers/platform-details/architecture/), modified 2026-12-03) | "often be in the 1-3 second range" | Yes, but only through a Worker and the container's Durable Object | "Scheduled work runs from an alarm, whether or not the container is running" | 10 ms (local note, 2026-12-02) | $0.025/GB after 1 TB in NA/EU (local note, 2026-12-02) |
| Modal | Sandboxes max 24 h (local note, 2026-12-02). Snapshots: filesystem and directory kept 30 days by default (custom TTL or none), memory snapshots 7 days, not extendable; a memory snapshot restores only on the same instance type ([sandbox snapshots](https://modal.com/docs/guide/sandbox-snapshots), seen 2026-12-14) | Not stated | Web endpoints scale to zero and wake on request (unverified, from memory) | Cron and period schedules (unverified, from memory) | Per second (local note, 2026-12-02) | $0.04/GiB (local note, 2026-12-02) |

##### 1.2 2026 entrants aimed at persistent agent computers

| Product | Model | Price as published | Wake | Notes |
|---|---|---|---|---|
| [Maritime](https://maritime.sh/) (YC F26, per [secondary coverage](https://explainx.ai/blog/maritime-yc-f26-managed-cloud-production-ai-agents-november-2026)) | Persistent micro-VM per agent | Agent box $1/month per 2 GB RAM, awake or asleep, 5 GB disk included. VM $0.0055/vCPU-hour + $0.00275/GB-hour awake (2 vCPU/4 GB = $0.022/h). Asleep: disk only, $0.08/GB-month. Plans $20–$5,000 a month, fee returned as credit. Per-second billing | Agent boxes "about a second" | Seen 2026-12-14. Prices sit below AWS Spot; a newly funded startup with no track record. Whether HTTP wakes a box is not stated |
| [Fly.io Sprites](https://fly.io/sprites/) | Persistent Linux computer, 100 GB volume, copy-on-write checkpoints | See 1.1 | HTTP to its URL | Hero plan $100/month includes 1,200 CPU-hours, 4,800 RAM GB-hours, 150 GB; Free plan $5 usage a month |
| machine0 | Persistent KVM VM | 2 vCPU / 4 GB about $0.052/h; full rate while stopped, storage only when suspended ([vendor blog](https://machine0.io/blog/cloud-computers-for-ai-agents), dated 2026-10-27) | Manual start | Vendor-written comparison |
| Agent37 | gVisor sandboxes that sleep and wake | "$0.36 for a fully sleeping retained sandbox" (search snippet only) | Claimed wake on request | Not opened; unverified |
| DigitalOcean MicroVMs | Pause keeps memory, files and processes; GA 17 Nov 2026 in one region | $0.022/vCPU-h, $0.0085/GiB-h; storage $0.05/GiB-month in every state; egress $0.01/GiB (local note, 2026-12-02) | Each MicroVM has its own HTTPS URL; whether a request wakes it is not stated | Idle timeout default 5 min, max 1 to 4 h |
| AWS Lambda MicroVMs | Suspend keeps memory and disk; snapshot storage only while suspended | $0.1176/vCPU-h, $0.0156/GB-h (local note, 2026-12-02) | n/a | 8-hour lifetime counts suspended time, so unusable as a month-long home |

##### 1.3 What this means for a per-customer instance

- Only four products combine a persistent disk, scale-to-zero and wake-on-HTTP without a vendor-built front door: Fly Machines (stop, or suspend under 2 GB), Fly Sprites, Railway Serverless and Koyeb (preview). Cloud Run and Azure Container Apps wake on HTTP but have no local block disk for an embedded database (Cloud Run's bucket mount has no file locking).
- Every VM product (EC2, GCE, Oracle) needs a vendor-run "waker": a front door that accepts the webhook, starts or resumes the machine, and replays the request; plus a scheduler that wakes the machine before each scheduled trigger. Products without wake-on-schedule (Sprites, Railway, Koyeb) need the same scheduler.
- A memory-preserving suspend matters for an app whose own boot is slow (workflow engine, database, browser). Fly's suspend is limited to 2 GB, so neither 4 GB nor 8 GB shapes qualify there; GCE suspend (60 days) and EC2 hibernate (60 days) do, but neither wakes on HTTP.
- Hetzner, DigitalOcean, Vultr and Lightsail bill a powered-off server in full. They suit always-on plans only; for hourly resale on them the vendor would have to snapshot and destroy.

---

#### 2. Sandbox products for agent code execution

Prices per vCPU-hour and GiB-hour for every product below are in the local note (unit price table and "Other on-demand platforms"); they are repeated only where needed for a conversion. This section adds pause semantics, session limits, snapshots, self-hosting and 2026 events.

| Product | Price (per hour, from per-second rates) | Pause and resume | Max session | Snapshot cost | Free allowance | Self-host | 2026 events |
|---|---|---|---|---|---|---|---|
| E2B | $0.0504/vCPU, $0.0162/GiB (local note, 2026-12-02); 2 vCPU/4 GiB = $0.166 | Pause saves memory and filesystem (or filesystem only); pausing takes ~4 s per GiB of RAM, resuming ~1 s; paused sandboxes kept indefinitely by default, retention settable 1 h to 100 years ([persistence](https://docs.e2b.dev/sandbox/persistence), seen 2026-12-14) | Hobby 1 h, Pro 24 h continuous; pause and resume resets it | Storage charge for paused sandboxes not stated | Hobby: one-time $100 credit (local note) | Yes: open-source infra deployed with Terraform; GCP supported, AWS reported as beta by secondary sources; BYOC run by E2B for Enterprise ([search results incl. e2b-dev/infra](https://raw.githubusercontent.com/e2b-dev/infra/main/self-host.md), 2026-12-14) | Several breaking changes; access tokens retired on ~40 days' notice (local note) |
| Daytona | Same rates as E2B; storage $0.000108/GiB-h after 5 GiB (local note) | Auto-stop after 15 min idle by default (memory lost, filesystem kept); auto-pause (VM sandboxes) default 60 min, keeps memory; auto-archive default 7 days, max 30, moves filesystem to object storage; auto-delete off by default; optional wall-clock TTL with no stated maximum ([sandboxes](https://www.daytona.io/docs/en/sandboxes.md), seen 2026-12-14). Stopped and paused: disk only; archived: not billed (local note) | None by default | Snapshots of deleted sandboxes "remain billed for storage" (local note) | $200 credits (local note) | No: closed source since 11 June 2026 (local note) | Host breach 28 Nov 2026, env variables of ~600 orgs (local note) |
| Modal Sandboxes | $0.1419/core-h (core = 2 vCPU), $0.024/GiB-h; 3x the function rate (local note) | Filesystem, directory and memory snapshots; memory snapshots expire after 7 days ([snapshots](https://modal.com/docs/guide/sandbox-snapshots), seen 2026-12-14) | 24 h (local note) | Storage billing not stated | Starter $30 credits a month (local note) | No | Breaking SDK releases 1.3 to 1.7; v1.5 changed snapshot TTL default to 30 days |
| Vercel Sandbox | $0.128/active CPU-h, $0.0212/GB-h (local note) | Filesystem saved on stop; snapshot $0.08/GB-month (local note) | Pro 24 h, resets on resume | $0.08/GB-month; snapshots expire 30 days after last use | Hobby: 5 CPU-h and 420 GB-h a month | No | Four major SDK versions in 2026; April 2026 security incident via a third-party AI tool (local note) |
| Cloudflare Sandbox | $0.072/vCPU-h (active), $0.009/GiB-h (local note) | Sleeps after 10 min by default; "All files are deleted" when it stops; snapshots in beta, free during beta (local note) | Not stated | Free during beta | Workers Paid $5 includes 375 vCPU-min, 25 GiB-h, 200 GB-h disk | No | GA 13 Apr 2026; SDK 1.0 on 30 Sep 2026 with a one-way migration (local note) |
| Blaxel | $0.0414/GB-h with CPU included (local note) | Scales to zero after a few seconds idle, resumes in under 25 ms; snapshot storage billed while suspended (local note) | Not stated | $0.20/GB-month | Up to $200 credits | No | Acquired by Baseten, announced 10 Sep 2026; "Blaxel will continue to operate and its product does not change" ([TheNextWeb](https://thenextweb.com/news/baseten-acquires-blaxel-ai-agent-sandboxes), 2026-09-10) |
| Morph Cloud | $0.05 per MCU-hour; MCU = 1 vCPU + 4 GB + 16 GB disk, charged on the largest (local note) | Snapshot-based; idle and paused billing not verified | Not verified | 1 MCU = 5 TB snapshot-hours, about $0.0073/GB-month (my calc from local note) | Developer plan $0 with 0 MCU | No | Not checked |
| Runloop | $0.108/CPU-h, $0.0252/GB-h (local note) | Suspend and resume is a Pro feature ($250/month); suspended devboxes pay storage only | Not stated | $0.000072/GB-h (about $0.053/GB-month) | $50 credit with Pro trial | Not checked | Not checked |
| Freestyle | $0.0403/vCPU-h, $0.0129/GiB-h (local note) | Not stated | Not stated | Storage $0.000086/GiB-h | Free plan 200 vCPU-h, 400 GiB-h (hard stops) | Not checked | Not checked |
| CodeSandbox SDK, now Together Code Sandbox | $0.0446/vCPU-h, $0.0149/GiB-h; legacy SDK by the minute (local note) | Hibernation billing not stated | Not stated | Shared filesystem $0.16/GiB-month | Not checked | No | CodeSandbox part of Together AI since 12 Dec 2024 ([PitchBook profile](https://pitchbook.com/profiles/company/267951-16), via search 2026-12-14) |
| DigitalOcean MicroVMs | $0.022/vCPU-h, $0.0085/GiB-h; 2 vCPU/4 GiB = $0.078 (local note) | Pause keeps memory, files and processes; storage $0.05/GiB-month accrues running or paused | Idle timeout max 1–4 h | Checkpoints billed as storage | None stated | No | GA 17 Nov 2026, one region, no SLA (local note) |
| Northflank sandboxes | $0.01667/vCPU-h, $0.00833/GB-h (local note) | Not verified | Not verified | Disk $0.11657/GiB-month | Free tier up to $20/month of resources | Bring your own cloud (unverified, from memory) | API abused to take secrets from 1.5% of teams, 30 Oct 2026 (local note) |

Other agent-execution products seen today:
- Google Vertex AI Agent Engine Code Execution: began charging on 11 February 2026 (moved from 28 January); runtime SKUs listed at $0.0994/vCPU-hour and $0.0105/GiB-hour in release notes; default sandbox 2 vCPU and 1.5 GB ([release notes](https://docs.cloud.google.com/agent-builder/release-notes), [code execution overview](https://docs.cloud.google.com/agent-builder/agent-engine/code-execution/overview), via search snippets 2026-12-14). Whether the runtime SKUs apply to the sandbox: not confirmed.
- Amazon Bedrock AgentCore: the local note has $0.1505/vCPU-h and $0.0199/GB-h; Fly's 5 Oct 2026 comparison lists $0.0895/vCPU-h and $0.00945/GB-h on actual CPU used ([Fly learn](https://fly.io/learn/code-interpreter-pricing/), 2026-10-05). The two disagree; not resolved here.
- Docker bought Ito.ai to work on Docker Sandboxes, reported December 2026 ([Dealroom](https://dealroom.co/news/181010-docker-buys-ito-ai-to-strengthen-its-agent-sandboxes), via search 2026-12-14). One source.
- OpenAI agreed on 11 June 2026 to buy Ona (formerly Gitpod) for Codex ([OpenAI](https://openai.com/index/openai-to-acquire-ona), [SiliconANGLE](https://siliconangle.com/2026/06/11/openai-acquires-ai-agent-orchestration-startup-ona/)); ona.com now carries "Part of OpenAI" and only a contact-sales form ([ona.com/pricing](https://ona.com/pricing), seen 2026-12-14).

---

#### 3. Hosted browser sessions

| Service | Per browser-hour | Proxy per GB | Plan fee and included | Concurrency | Session cap | Extras | Source |
|---|---|---|---|---|---|---|---|
| Browserbase | $0.12 (Developer), $0.10 (Startup), "billed per ms" | $12 (Developer, 1 GB incl.), $10 (Startup, 5 GB incl.) | Free $0 / 1 h; Developer $20 / 100 h; Startup $99 / 500 h; Scale custom | 3 / 25 / 100 / 250+ | Free 15 min; paid not listed | Captcha solving on paid; stealth "Basic", "Advanced" on Scale; retention 7–30 days | [pricing](https://www.browserbase.com/pricing), seen 2026-12-14 |
| Steel | $0.10 (Launch), $0.08 (Scale), per second rounded up | $10, or $6 on Scale | Launch $0 + $30 one-time credit; Scale $250 + $100/month credit | 10 / 100 / 1,000+ | 15 min / 1 h / up to 24 h (Enterprise) | Captcha $3 per 1k (Launch), $1 per 1k (Scale) | [pricing](https://steel.dev/pricing), seen 2026-12-14 |
| Hyperbrowser | $0.10 (100 credits; 1,000 credits = $1) | $10 | Free 5,000 credits; Startup $30; Scale $100 (fee = usage) | 1 / 25 / 100 / 1,000+ | Not stated | Captcha and basic stealth on paid; "ultra stealth" +$0.009 per page | [pricing](https://www.hyperbrowser.ai/pricing), seen 2026-12-14 |
| Kernel | Headless $0.06, headful $0.48, headful with GPU $2.88 (my calc from per-second rates); "no charges for idle time"; standby stops usage charges | Not priced per GB; 5 GB included on Hobbyist ($30), 20 GB on Start-up ($200) | Free $0 + $5/month credit; Hobbyist $30 + $10; Start-up $200 + $50 | 5 / 10 / 150 | Not stated | Stealth on all plans; GPU acceleration on Start-up | [pricing](https://www.kernel.sh/pricing), [docs pricing](https://www.kernel.sh/docs/info/pricing), seen 2026-12-14 |
| Anchor | Not per hour: credits, "0.1 per completed task"; overage $1 per credit. Browser Use's table reads it as $0.05/h + $0.01 per browser | $8 (per Browser Use's table) | Free 5 credits; Starter $50; Team $500; Growth $2,000 | 5 / 25 / 50 / 200 / 500+ | Not stated | Captcha bypass from Starter; BYO cloud or on-prem on Enterprise | [pricing](https://anchorbrowser.io/pricing), seen 2026-12-14 |
| Browserless | Unit = up to 30 s of browser time; ~$0.15/h (Prototyping), ~$0.09 (Starter), ~$0.08 (Scale) in plan; overage $0.0020–$0.0015 per unit ($0.18–$0.24/h) | Residential 6 units per MB, datacenter 2 units per MB (about $9–$12/GB) | Prototyping $25, Starter $140, Scale $350 a month billed annually (Scale $500 monthly) | 2 / 10 / 40 / 100 | 2 min (Free) to 60 min (Scale) | Captcha 10 units per solve; open-source image; licensed self-hosting on Enterprise | [pricing](https://www.browserless.io/pricing), seen 2026-12-14 |
| Browser Use (cloud) | $0.06, by the minute, 1-minute minimum | $5 (home IP); own proxy or direct $0.20/GB | No subscription; top-ups from $5, never expire; $1 signup credit | 10 at $0 paid, 50 after $100 total paid, 250 after $1,000, 500 after $5,000, 1,000 after $25,000 | Not stated | Agent tasks priced separately | [pricing](https://browser-use.com/pricing), seen 2026-12-14 (its competitor table was read 2026-12-08) |
| Cloudflare Browser Rendering | $0.09 per hour beyond 10 h/month on Workers Paid | n/a | Workers Paid $5; Free 10 min/day | 10 included, then $2 per extra concurrent browser (monthly average) | Not stated | Usage summed daily, rounded to the nearest hour per cycle | [pricing](https://developers.cloudflare.com/browser-rendering/pricing/), modified 2026-11-20 |
| Bright Data Browser API | Priced per GB, not per hour: about $8/GB pay-as-you-go, $499/month for 71 GB; was $15/GB in June 2026 | Included in the per-GB price | Free 5K credits and 1 GB a month | Not checked | Not checked | Unblocking built in | Third-party snapshots only ([activepieces](https://www.activepieces.com/blog/bright-data-pricing-proxies-apis-and-datasets-2026), [usagepricing](https://usagepricing.com/blueprint/activity/bright-data-2026-08-28-browser-api-slider)); vendor page not opened |

Notes:
- Kernel published a security notice dated 4 November 2026: a compromised credential for its hosting provider account reached four GPU servers, three running browser sessions; 0.28% of customers affected (a copy of the customer email on a third-party site, [sequenzy](https://www.sequenzy.com/api/email-examples/erbdiay0fhdi5vau4iav34b5/html); the headline is on [kernel.sh/pricing](https://www.kernel.sh/pricing)). Not confirmed on kernel.sh itself.
- Two patterns worth copying for a $5-top-up product: Browser Use sells prepaid credit from $5 that never expires and raises concurrency with lifetime spend; Hyperbrowser and Maritime turn the plan fee into the same amount of usage.
- Self-host: Browserless ships an open-source image; Anchor offers BYO cloud on Enterprise; Steel's browser is open source (unverified, from memory).

---

#### 4. How platforms resell compute as usage

##### 4.1 Billing units and list prices

| Platform | Billing unit | List price | Source |
|---|---|---|---|
| Replit Autoscale | Compute units: 1 CPU-second = 18 CU, 1 GB-second = 2 CU; $0.60 per million CU; $0.40 per million requests; $2/month base | = $0.0389 per vCPU-hour and $0.00432 per GB-hour (my calc) | [deployment pricing](https://docs.replit.com/billing/deployment-pricing), seen 2026-12-14 |
| Replit Reserved VM | Monthly | 0.5 vCPU/2 GB shared $15; 1/4 dedicated $35; 2/8 $50; 4/16 $130 | same |
| Replit Scheduled | Base $2/month + compute units; scheduler free | same | same |
| Replit egress | $0.05/GB (listed under static deployments) | | same |
| Lovable Cloud | Credits from one balance (Cloud and AI balances merged in June 2026); monthly grants of 20 Cloud credits, 4 AI credits, 1 connector credit, "temporary offering"; hosting of published apps free | Dollar value of a credit and per-resource rates not on the pages read | [usage and costs](https://docs.lovable.dev/features/usage-and-costs.md), [billing change](https://lovable.dev/blog/simplifying-billing), seen 2026-12-14 |
| Manus | Credits consumed by task complexity; add-on credits never expire | Official plan page gives no figures. Third-party: Standard $20 for 4,000 credits, $40 for 8,000, $200 for 40,000; add-on $20 per 2,000 | [plans](https://manus.im/docs/introduction/plans.md), [emergent.sh](https://emergent.sh/learn/manus-ai-pricing), seen 2026-12-14 |
| Devin | The pricing page no longer mentions ACUs: Free, Pro $20, Max $200, Teams $80 flat with shared on-demand credits; cost per message varies by model and task | | [pricing](https://devin.ai/pricing), seen 2026-12-14 |
| Railway | Per second on used CPU and memory: $0.0278/vCPU-h, $0.0139/GB-h; volumes ~$0.15/GB-month; egress $0.05/GB; Hobby $5 incl. $5, Pro $20 incl. $20 | | local note, 2026-12-02 |
| Fly.io Machines | Per second while running; presets priced per 30 days | shared-cpu-2x 2 GB $13.39; performance-2x 4 GB $66; +$6/GB RAM; volumes $0.15/GB-month | [pricing](https://docs.fly.io/about/pricing), seen 2026-12-14 |
| Render | Monthly instance prices prorated to the second | 2c-8g $135, 4c-8g $175 | local note, 2026-12-02 |
| Modal | Per second; sandboxes 3x function rate | see local note | local note, 2026-12-02 |
| GitHub Codespaces | Per core-hour; storage per GB-month | 2-core $0.18/h, 4-core $0.36, 8-core $0.72, 16-core $1.44, 32-core $2.88; storage $0.07/GB-month; personal Free accounts get "120 hours of compute" and 15 GB-month, Pro 180 h and 20 GB-month (with a per-machine "included usage multiplier" the page does not explain) | [Codespaces billing](https://docs.github.com/en/billing/concepts/product-billing/github-codespaces), seen 2026-12-14 |
| Ona (Gitpod) | Contact sales only; "Part of OpenAI" | | [ona.com/pricing](https://ona.com/pricing), seen 2026-12-14 |
| Cursor cloud agents | Charged at model API rates; "VM compute for cloud agents will be priced in the future"; spend limit set on first use | No VM charge today | [Cursor pricing docs](https://cursor.com/docs/account/pricing.md) and [forum](https://forum.cursor.com/t/what-is-the-pricing-structure-for-using-cloud-agents/156843), via search 2026-12-14 |
| OpenAI containers (Code Interpreter, Hosted Shell) | Per container session by memory tier; footnote: "billed by the minute, with a 5-minute minimum per session" | 1 GB $0.03, 4 GB $0.12, 16 GB $0.48, 64 GB $1.92 per 20-minute session; containers expire after 20 idle minutes | [API pricing](https://developers.openai.com/api/docs/pricing), [code interpreter guide](https://developers.openai.com/api/docs/guides/tools-code-interpreter), seen 2026-12-14 |
| Anthropic code execution | Container-hours | 1,550 free hours per organization per month, then $0.05 per hour per container, 5-minute minimum; free when used with web search or web fetch (2026-02-09 versions) | [Claude pricing](https://platform.claude.com/docs/en/about-claude/pricing.md), seen 2026-12-14 |
| Anthropic Managed Agents | Session runtime + tokens | $0.08 per session-hour, metered to the millisecond, only while `running` (idle, rescheduling, terminated not billed); replaces container-hour billing | same |
| Anthropic API credits | Prepaid | "The minimum purchase is $5 USD"; no free tier | same |
| Google Gemini code execution | Billed as model tokens (unverified, from memory) | | |
| Google Agent Engine code execution | Billing started 11 Feb 2026; runtime $0.0994/vCPU-h, $0.0105/GiB-h (release notes snippet) | | see section 2 |

##### 4.2 Multiples over raw cloud cost for the same resources

Raw cost references: AWS EC2 On-Demand x86 unit rates $0.0315/vCPU-h and $0.0031/GiB-h; c6a.large (2 vCPU/4 GiB) $0.0765; c6a.xlarge (4/8) $0.153; m6a.large (2/8) $0.0864; Fargate $0.04048/$0.004445; Oracle E4 $0.0125/$0.0015 (all local note, 2026-12-02). Multiples are my arithmetic.

| Resold product and size | Resale price per hour | Raw reference | Multiple |
|---|---|---|---|
| Codespaces 2-core (8 GB RAM, unverified from memory) | $0.18 | m6a.large $0.0864 / Oracle E4 2/8 $0.037 | 2.1x AWS / 4.9x Oracle |
| Codespaces 4-core | $0.36 | 2x m6a.large $0.173 | 2.1x |
| Codespaces storage | $0.07/GB-month | EBS gp3 $0.08 | 0.9x (below AWS) |
| Replit Reserved VM 2/8 | $50/730 = $0.0685 | m6a.large $0.0864 / Oracle E4 $0.037 | 0.79x AWS / 1.9x Oracle |
| Replit Reserved VM 4/16 | $130/730 = $0.178 | 2x m6a.large $0.173 | 1.03x |
| Replit Autoscale per vCPU-h / GB-h | $0.0389 / $0.00432 | Fargate $0.0405 / $0.0044 | 0.96x / 0.97x (Fargate parity) |
| Railway per vCPU-h / GB-h (used, not provisioned) | $0.0278 / $0.0139 | EC2 $0.0315 / $0.0031 | 0.88x / 4.5x |
| Render 4c-8g | $175/730 = $0.240 | c6a.xlarge $0.153 | 1.6x |
| Fly performance-2x 4 GB | $0.0917 | c6a.large $0.0765 | 1.2x |
| E2B or Daytona 2/4 | $0.166 | c6a.large $0.0765 / Oracle E5 $0.038 | 2.2x / 4.4x |
| Modal sandbox 2 vCPU (1 core) / 4 GiB | $0.238 | c6a.large | 3.1x |
| Vercel Sandbox 2/4 at full CPU | $0.341 | c6a.large | 4.5x |
| OpenAI container 4 GB | $0.12 per 20 min = $0.36/h | c6a.large (2 vCPU/4 GiB) | 4.7x (container CPU count not published) |
| Anthropic code execution | $0.05/container-hour | Container spec not on the page read (unverified, from memory: about 1 vCPU and 5 GiB, raw ~$0.047) | about 1.1x if that spec holds |
| Browserbase browser-hour | $0.10–$0.12 | A headless Chromium at ~0.5 vCPU + 1 GiB on EC2 unit rates ≈ $0.019 (my assumption on browser size) | 5–6x |
| Browser Use browser-hour | $0.06 | same | ~3x |

Reading: platforms that sell hosting as a feature of a bigger product (Replit, Codespaces storage, Railway CPU) price at or under AWS list and take margin on reserved-capacity discounts, memory, egress or the AI layer. Sandbox and browser specialists sit at 2x to 6x AWS list. Model vendors bundle code execution cheaply (Anthropic) or at ~5x (OpenAI) and make the money on tokens.

---

#### 5. Reusable cost model

##### 5.1 Assumptions

- Shapes: 2 vCPU / 4 GB and 4 vCPU / 8 GB, each with a 40 GB disk and 50 GB of internet egress a month.
- Duty cycles over 730 h: always on (730 h), 8 h a day (243.3 h), 2 h a day (60.8 h) with the rest stopped or suspended.
- Fixed monthly items (disk, egress) are charged in every cycle; only running time varies.
- Unit prices: Oracle E5 Flex $0.015/vCPU-h and $0.002/GiB-h, boot volume prorated from $2.13 per 50 GB, 10 TB egress free; AWS c6a.large $0.0765/h, c6a.xlarge $0.153/h, EBS gp3 $0.08/GB-month, public IPv4 $0.005/h while running, egress $0.09/GB (assumes the account's free 100 GB is used by other tenants); Fargate $0.04048/vCPU-h, $0.004445/GB-h, EFS $0.30/GB-month (all local note, 2026-12-02). Vultr $20 / $40 flat, disk and 3–4 TB transfer included, billed while stopped ([plans API](https://api.vultr.com/v2/plans?type=vc2), seen 2026-12-14). Fly Machines per-30-day presets divided by 720 h; shared-cpu-4x 8 GB derived as 4 × $0.69 + 8 × $6 = $50.78 (my derivation; matches the local note's $0.071/h); volume $0.15/GB-month; egress $0.02/GB ([pricing](https://docs.fly.io/about/pricing), seen 2026-12-14). Sprites bill used CPU and memory, hot storage while awake and cold while asleep, bandwidth unmetered ([Sprites](https://fly.io/sprites/), seen 2026-12-14).
- Sprites are shown twice: "full use" (CPU busy, all memory used) and "light" (20% CPU, 50% memory), because they bill actual use.
- Not included: taxes, support plans, load balancers, a shared front door, backups, payment fees.

##### 5.2 Monthly cost (USD)

| Candidate (role) | Shape | Per running hour | Fixed per month | Always on | 8 h/day | 2 h/day |
|---|---|---|---|---|---|---|
| Vultr vc2 (cheapest stable flat VM) | 2/4 | flat | $20 | 20.00 | 20.00 | 20.00 |
| | 4/8 | flat | $40 | 40.00 | 40.00 | 40.00 |
| Oracle E5 Flex (cheapest VM that stops billing when stopped) | 2/4 | 0.0380 | 1.70 | 29.44 | 10.95 | 4.02 |
| | 4/8 | 0.0760 | 1.70 | 57.18 | 20.20 | 6.33 |
| AWS EC2 c6a (safest hyperscaler; stop when idle) | 2/4 | 0.0815 | 7.70 | 67.20 | 27.53 | 12.66 |
| | 4/8 | 0.1580 | 7.70 | 123.04 | 46.15 | 17.31 |
| Fly Machines shared-cpu (per-second, wakes on HTTP; stop, since suspend needs ≤2 GB) | 2/4 | 0.0353 | 7.00 | 32.74 | 15.58 | 9.15 |
| | 4/8 | 0.0705 | 7.00 | 58.46 | 24.15 | 11.29 |
| Fly Machines performance (dedicated vCPU) | 2/4 | 0.0917 | 7.00 | 73.92 | 29.31 | 12.58 |
| | 4/8 | 0.1833 | 7.00 | 140.83 | 51.61 | 18.15 |
| Fly Sprites, full use (best suspend-and-wake) | 2/4 | 0.1918 | cold storage only | 140.03 | 47.20 | 12.39 |
| Fly Sprites, light use | 2/4 | 0.0865 | cold storage only | 63.12 | 21.57 | 5.98 |
| Fly Sprites, full use | 4/8 | 0.3563 | cold storage only | 260.11 | 87.23 | 22.40 |
| Fly Sprites, light use | 4/8 | 0.1456 | cold storage only | 106.30 | 35.96 | 9.58 |
| AWS Fargate (per-second container; EFS for state) | 2/4 | 0.1037 | 16.50 | 92.23 | 41.74 | 22.81 |
| | 4/8 | 0.2025 | 16.50 | 164.31 | 65.77 | 28.82 |
| Reference: DigitalOcean MicroVM (pause keeps memory) | 2/4 | 0.0780 | 4.50 | 61.44 | 23.48 | 9.25 |

Notes on the table:
- AWS with a stable Elastic IP for webhooks adds about $3.65 a month in place of the per-hour IPv4; a shared front door avoids per-customer addresses entirely.
- Oracle's per-hour price also depends on a 6-OCPU default limit for new accounts and on E5 capacity in the region (local note, 2026-12-02).
- Vultr only wins when the instance is always on; at 2 h a day Oracle is 5x cheaper and Fly shared about 2x.
- Sprites are the most expensive per busy hour but the cheapest idle (about $0.02/GB-month cold) and need no egress budget; at light load and 2 h a day they are the cheapest option after Oracle.
- Fargate is the dearest here mostly because persistent state needs EFS; it also cannot wake on HTTP without extra parts.

##### 5.3 How many hours does 5 USD buy?

Hours of running time for $5, counting the per-running-hour cost only. "30% margin" means a 30% gross margin on the price (price = cost / 0.7, so $3.50 of each $5 is cost). A 30% markup (price = cost × 1.3) would give 3.85/rate instead.

| Candidate | Shape | Hours at cost | Hours at 30% margin | Monthly price at 30% margin, 2 h/day pattern | Fixed cost the balance must also cover |
|---|---|---|---|---|---|
| Vultr (hours of existence, billed running or stopped) | 2/4 | 185 | 130 | $28.57 (flat) | none |
| | 4/8 | 91 | 64 | $57.14 | none |
| Oracle E5 Flex | 2/4 | 132 | 92 | $5.74 | $1.70/month disk |
| | 4/8 | 66 | 46 | $9.04 | $1.70/month |
| AWS EC2 c6a | 2/4 | 61 | 43 | $18.08 | $7.70/month |
| | 4/8 | 32 | 22 | $24.73 | $7.70/month |
| Fly shared-cpu | 2/4 | 142 | 99 | $13.06 | $7.00/month |
| | 4/8 | 71 | 50 | $16.13 | $7.00/month |
| Fly performance | 2/4 | 55 | 38 | $17.97 | $7.00/month |
| | 4/8 | 27 | 19 | $25.93 | $7.00/month |
| Sprites, full use | 2/4 | 26 | 18 | $17.70 | ~$0.72/month cold storage |
| Sprites, light use | 2/4 | 58 | 41 | $8.55 | ~$0.72/month |
| Sprites, full use | 4/8 | 14 | 10 | $32.00 | ~$0.72/month |
| Sprites, light use | 4/8 | 34 | 24 | $13.69 | ~$0.72/month |
| AWS Fargate | 2/4 | 48 | 34 | $32.59 | $16.50/month |
| | 4/8 | 25 | 17 | $41.17 | $16.50/month |
| DO MicroVM | 2/4 | 64 | 45 | $13.21 | $4.50/month |

Sidecar products for $5:

| Product | Rate | Hours for $5 at cost | At 30% margin |
|---|---|---|---|
| E2B or Daytona sandbox, 2 vCPU / 4 GiB | $0.166/h | 30 | 21 |
| DO MicroVM sandbox, 2 / 4 | $0.078/h | 64 | 45 |
| Cloudflare Sandbox, custom 1 vCPU / 4 GiB at full CPU | $0.072 + 4 × $0.009 = $0.108/h (my calc from local note rates) | 46 | 32 |
| Browser Use browser | $0.06/h | 83 | 58 |
| Kernel headless browser | $0.06/h | 83 | 58 |
| Cloudflare Browser Rendering | $0.09/h | 56 | 39 |
| Browserbase (Startup overage) | $0.10/h | 50 | 35 |
| Anthropic code execution after free hours | $0.05/container-h | 100 | 70 |

Two cautions for a $5 minimum top-up:
- Card fees take a large bite of small top-ups. A US card at 2.9% + $0.30 (unverified, from memory; stripe.com served its India page today) costs $0.445 on $5, 8.9% of it. Stripe's page recommends Metronome for usage billing at $0.04 per 1K events plus 0.8% of billing volume, or its own Meters API inside Stripe Billing (0.7% of volume) ([Stripe pricing](https://stripe.com/pricing), seen 2026-12-14).
- At always-on, $5 covers only 3–15% of a month on every candidate except a full Vultr month at $20, so $5 is a trial or a light-use quantum, not a month of a running instance.

---

#### 6. Where the usage meter can come from

| Source | Granularity | Delay | Per-resource attribution | Notes |
|---|---|---|---|---|
| AWS Data Exports (CUR 2.0, FOCUS 1.2) | Hourly, daily or monthly rows; resource IDs optional | Refresh cadence not on the page read; "up to three times a day" not confirmed today | Resource IDs and cost-allocation tags | [Data Exports](https://docs.aws.amazon.com/cur/latest/userguide/what-is-data-exports.html), seen 2026-12-14 |
| AWS Cost Explorer API | Hourly for the past 14 days (opt-in, $0.01 per 1,000 usage records a month); hourly data appears within 48 h of enabling | Hours | Resource-level with GetCostAndUsageWithResources | $0.01 per API request ([Cost Explorer pricing](https://aws.amazon.com/aws-cost-management/aws-cost-explorer/pricing/), via search 2026-12-14) |
| Google Cloud Billing export to BigQuery | Exported "automatically throughout the day"; hourly usage rows (unverified, from memory) | Tags "up to an hour" to propagate; backfill up to 5 days | Detailed export has "resource-level cost data"; labels | [export docs](https://docs.cloud.google.com/billing/docs/how-to/export-data-bigquery), seen 2026-12-14 |
| Azure Cost Management | Daily usage details | EA/MCA 8–24 h; pay-as-you-go up to 72 h; estimated charges updated six times a day; costs rerated until the invoice closes | Tags only when applied directly to the resource and while it runs | [Cost Management data](https://learn.microsoft.com/en-us/azure/cost-management-billing/costs/understand-cost-mgt-data), updated 2026-06-02 |
| DigitalOcean | `GET /v2/customers/my/balance` (month_to_date_usage); Billing Insights daily spend from 1 Dec 2025, estimates | Daily | Per resource in insights | Per-second billing since 1 Jan 2026, minimum 60 s or $0.01 ([billing API](https://docs.digitalocean.com/platform/billing/reference/api/), via search 2026-12-14) |
| Hetzner Cloud | Current-month usage page in the console; no official cost endpoint found | Retroactive on next month's invoice | Not available via API | Hourly, rounded up, monthly cap ([FAQ](https://docs.hetzner.com/cloud/billing/faq/), via search) |
| Vultr | `/v2/billing/pending-charges` (unverified, from memory) | | | Hourly, monthly cap |
| Oracle | Usage API (unverified, from memory: hourly granularity) | | Cost-tracking tags (unverified) | |
| Fly.io | No documented billing or per-machine usage API; staff suggest reconstructing from Machines API events; Sprites users report no per-sprite usage API | n/a | Build it yourself | [community thread](https://community.fly.io/t/programmatic-usage-tracking-for-sprites-api-or-webhook-for-billing-data/27523), via search 2026-12-14 |
| Anthropic / OpenAI | Usage in each API response (`server_tool_use.code_execution_requests`); console reporting | Immediate per call | Per request | Anthropic meters Managed Agents runtime to the millisecond |
| Vendor's own meter | Heartbeat or lifecycle events (start, stop, suspend, resume) from the vendor's control plane, priced at a rate card | Real time | Exact, per customer | Needed anyway for prepaid balances: cloud bills arrive hours to days late and cannot stop a customer at $0 |

Minimum billing increments seen: EC2 per second with 60 s minimum; Fargate per second with 1-minute minimum; DigitalOcean per second, 60 s or $0.01; Hetzner and Vultr hourly with monthly caps; Lightsail hourly with monthly cap; Fly Machines per second; Sprites hourly; Cloudflare Containers 10 ms; Vercel Sandbox memory in 1-minute increments; Browserbase per ms; Steel per second rounded up; Browser Use per minute with 1-minute minimum; Cloudflare Browser Rendering summed daily, rounded to the nearest hour per cycle; Anthropic code execution 5-minute minimum; OpenAI containers per minute with 5-minute minimum (footnote) or per 20-minute session (table).

Recommendation from the evidence: meter from the vendor's own control plane (each start, stop, suspend and resume is an API call the vendor makes) and reconcile monthly against the provider's export; do not drive a prepaid balance off provider billing data.

---

#### 7. Risks of reselling compute by the hour

##### 7.1 Idle instances nobody pays for
- Providers that bill powered-off servers (Hetzner, DigitalOcean, Vultr, Lightsail) keep costing after a balance runs out unless the vendor snapshots and destroys them.
- Oracle keeps billing if the guest OS is shut down instead of stopping through the API ([Oracle](https://docs.oracle.com/en-us/iaas/Content/Compute/Tasks/resource-billing-stopped-instances.htm)).
- Fly's autostop loop "stops at most one Machine per region per pass" and "can't keep up with thousands of Machines in one app" ([Fly](https://docs.fly.io/launch/autostop-autostart)); a per-customer fleet needs one app per customer or the vendor's own stop logic.
- Fixed storage (EBS, Fly volumes, EFS) accrues while stopped; at 2 h a day it is 50–70% of the AWS and Fly bills in section 5.

##### 7.2 Abuse and the controls hosts use
- Mining bans: DigitalOcean's AUP forbids mining without written permission and connections to hosts without permission; Azure requires prior written approval ([DigitalOcean AUP](https://www.digitalocean.com/legal/acceptable-use-policy), [Windows Central on Azure](https://www.windowscentral.com/microsoft/microsoft-quietly-bans-crypto-mining-on-its-cloud-services), via search 2026-12-14).
- Outbound mail: DigitalOcean blocks SMTP ports 25, 465 and 587 on all Droplets by default ([docs](https://docs.digitalocean.com/support/why-is-smtp-blocked/), verified 2026-04-07).
- Verification gates: Railway's unverified trial accounts have "restricted outbound network access and only a limited set of ports"; verification "is a necessary measure to prevent abuse" ([Railway trial](https://docs.railway.com/pricing/free-trial), seen 2026-12-14).
- Spend-gated limits: Daytona raises vCPU limits with top-ups ($25, $500, $2,000 every 30 days) (local note); Browser Use raises concurrency with lifetime spend; E2B by plan.
- Sandbox AUPs name escape attempts, multi-accounting around free tiers, and per-sandbox outbound network policies ([Isorun AUP](https://isorun-landing.pages.dev/aup), via search 2026-12-14).
- Render suspends free services with "unusually high service-initiated traffic" ([Render free](https://render.com/docs/free)).

##### 7.3 Noisy long-running agents
- Session caps exist mostly for this: E2B 1 h (Hobby) / 24 h (Pro), Vercel 24 h, Modal 24 h, Lambda MicroVMs and AgentCore 8 h, DigitalOcean Harness Runtime 744 active hours per session per month (local note and section 2).
- Spend limits: Cursor asks for a spend limit before cloud agents run; Hetzner's inference tokens carry a monthly consumption cap.
- Billing on used CPU (Railway, Sprites, Vercel, Cloudflare) shifts the cost of an agent that waits on LLM calls onto memory alone; billing on provisioned CPU (E2B, Daytona, VMs) does not.

##### 7.4 Data retention when a balance hits zero

| Provider | What happens | Source |
|---|---|---|
| Railway | Trial ends when 30 days pass or $5 is spent; services stop; volumes of trial accounts deleted 30 days after credits expire | [free trial](https://docs.railway.com/pricing/free-trial), seen 2026-12-14 |
| DigitalOcean | Past due, then suspended (resources powered down); official page gives no fixed timeline; staff forum replies cite deletion 14 days after suspension, and some accounts were purged early | [late payments](https://docs.digitalocean.com/platform/billing/late-payments/), forum via search 2026-12-14 |
| Vultr | "may suspend or terminate services when payment fails"; no day count published | [Vultr docs](https://docs.vultr.com/support/platform/billing/what-if-im-unable-to-pay-my-invoice), via search |
| Vast.ai (prepaid credit) | Instances stop at zero; a grace period sized by average daily spend; storage keeps billing while negative; without a saved card, instances and data "will be destroyed" | [billing](https://docs.vast.ai/guides/reference/billing.md), seen 2026-12-14 |
| Render | Free Postgres expires after 30 days, 14-day grace, then deleted | [Render free](https://render.com/docs/free) |
| GitHub Codespaces | Stopped codespaces deleted after 30 days inactive by default (30 days is also the maximum) | [Codespaces](https://docs.github.com/en/codespaces/setting-your-user-preferences/configuring-automatic-deletion-of-your-codespaces), seen 2026-12-14 |
| E2B | Paused sandboxes kept indefinitely unless a retention is set | section 2 |
| Daytona | Auto-archive after 7 days stopped (max 30); auto-delete off by default | section 2 |
| Modal | Memory snapshots expire in 7 days; filesystem snapshots 30 days by default | section 2 |
| GCE suspend / EC2 hibernate | 60-day ceilings on the suspended state, after which memory state is lost | section 1 |

A workable policy from these examples: stop compute at $0, keep the disk (or a snapshot) for a stated window such as 30 days while charging storage against a negative balance or absorbing it, warn by email, then delete.

##### 7.5 Supplier incidents in 2026 that a reseller inherits
Daytona host breach (28 Nov), Northflank API abuse (30 Oct), Railway variable decryption (20 Oct), Vercel third-party-tool incident (April) (all local note, 2026-12-02); Kernel hosting-provider credential compromise reaching browser-session servers (notice dated 4 Nov 2026, one source). Ownership changes: Blaxel to Baseten (Sep), Ona to OpenAI (June, now "Part of OpenAI"), Koyeb to Mistral (Feb), CodeSandbox in Together (since 2024).

---

#### What could not be verified

- Price of a suspended GCE instance's memory state, and GCE per-second minimum (from memory only).
- EC2 hibernate 60-day limit is from a search snippet of the AWS limitations page; the page itself did not render.
- Whether a DigitalOcean MicroVM, Maritime box or Northflank service wakes on an inbound HTTP request.
- Railway: whether volumes bill while a service sleeps; Render: what a suspended paid service costs.
- Modal: web endpoint scale-to-zero and cron behaviour (from memory); whether snapshot storage is billed.
- E2B: storage charges for paused sandboxes; self-host AWS status (secondary sources say beta).
- Morph, Freestyle, Together: paused or hibernated billing.
- Northflank sandboxes product details and its BYOC option.
- AgentCore unit prices: the local note and Fly's 5 Oct 2026 article disagree.
- Google Agent Engine code-execution price (only runtime SKUs from a release-notes snippet).
- Anthropic code-execution container size (from memory), so the 1.1x multiple is tentative; Codespaces RAM per core (from memory).
- OpenAI container billing unit: the pricing table says per 20-minute session, a footnote says per minute with a 5-minute minimum.
- Manus and Lovable dollar value of a credit; Devin's current unit (ACUs no longer on the pricing page).
- Bright Data Browser API price (third-party snapshots only); Steel self-host licence (from memory); Kernel incident (one third-party copy of the notice).
- US card processing fee (Stripe served its India page).
- AWS CUR refresh cadence ("up to three times a day" not confirmed today); Vultr and Oracle usage APIs (from memory).
- DigitalOcean's 14-day deletion after suspension rests on forum staff replies, not the official page.
- Agent37 pricing (search snippet only); Docker's purchase of Ito.ai (one source).
- Search budget ran out before checking SMTP blocks at AWS and Hetzner, and Fly's free IPv4 terms.

## Notes H. How comparable products price

### H. How comparable products price, and what went wrong or right for them

Research date: 2026-12-14. Web research only. "seen 2026-12-14" means I read the vendor's own page on that day and the page carries no date of its own. Third-party sources (blogs, trackers, review sites) are marked as such; most of them sell a competing product, so treat their figures as leads, not facts. "unverified, from memory" marks anything I did not find on a page today.

Method note: the web search budget for this session ran out partway through (shared limit). After that I only fetched pages whose addresses I already had. Topics that needed more searching are listed at the end under "Could not verify".

Sites that refused automated access (not worked around): theregister.com (redirects to a paid bot gateway, tollbit), thenewstack.io (403), bleepingcomputer.com (403). Pages that loaded without prices: manus.im/pricing (prices render in the browser only), gumloop.com/pricing, lovable.dev/pricing (table did not load), relevanceai.com/pricing (Enterprise only), continue.dev/pricing (404), help.sintra.ai plans article (404).

Two 2026 events change the landscape and are easy to miss:
- **Cursor is now Grok Build.** cursor.com/pricing answers 308 to grok.com/pricing (seen 2026-12-14). Per Wikipedia, SpaceX closed its purchase of Anysphere on 2026-08-14 (about $60B in stock) and renamed the app Grok Build on 2026-11-30. https://en.wikipedia.org/wiki/Cursor_(company)
- **Windsurf pricing now lives on Devin's page.** windsurf.com/pricing answers 308 to devin.ai/pricing (seen 2026-12-14). (Cognition bought Windsurf in July 2025: unverified, from memory.)

---

#### 1. Comparison table

Columns: **Unit** / **Entry price, minimum top-up** / **Free tier** / **Markup disclosed?** / **BYOK** / **Expiry, rollover** / **Caps, alerts** / **At zero** / **Meters** / **Always-on, triggers, hosting**. "n/s" = not stated on the page.

##### 1a. Agent and "AI employee" platforms

| Product | Unit | Entry, min top-up | Free tier | Markup | BYOK | Expiry / rollover | Caps, alerts | At zero | Meters | Always-on / triggers |
|---|---|---|---|---|---|---|---|---|---|---|
| **Lindy** [1] | Credits (tasks use 2 to 2,500) + per-user seat | $29.99/seat/mo for 3,000 credits; tiers up to 1.75M credits for $9,999.50; top-up $10 per 1,000 credits | $50 of credits for 7 days (one-time per teammate) | Opaque (credit per task, model picker) | Not mentioned | Monthly credits do not roll over; top-ups "yours until you use them" | Admin per-seat allocations | "pauses credit-using actions until the next cycle", "no surprise bill" | One credit pool + seat fee | n/s (phone calls, triggers not priced separately on page) |
| **Relevance AI** [2][3][4] | Two meters: Actions (tool runs) + Vendor Credits (model and tool cost) | Pro $29/mo ($19 annual): 2,500 Actions + $20 Vendor Credits; Team $349/mo ($234 annual): 7,000 Actions + $70. Top-ups: $80 per 1,000 Actions, $20 per 10,000 Vendor Credits | Free plan retired | **Vendor Credits at exact cost, no markup** (since 2025-09-08). Old page: "cost + 20%" (search snippet only) | Yes, skips Vendor Credits; Actions still billed | Vendor Credits roll over indefinitely while subscribed; plan Actions reset; Action top-ups roll to next cycle | n/s | n/s | Two meters | Each tool run = 1 Action; failed tool run still counts |
| **Manus** [5][6] | Credits (LLM + VM + third-party APIs) | ~$20/mo for 4,000 credits (third-party; official page did not render prices) | 300 daily refresh credits, 1,500/mo cap (third-party) | Opaque; examples: 200 credits (15 min chart), 360 (25 min webpage), 900 (80 min app) | No | Add-on credits expire after 365 days; free credits never expire; monthly refresh on subscription date | n/s | n/s (upgrade suggested) | One pool | Storing or deploying outputs costs nothing; credits only during active processing. **Refunds credits for tasks that fail from Manus's own technical issues** |
| **Genspark** [7] | Credits | Plus $24.99/mo (10,000 credits); Pro $249.99/mo (125,000); Team $40/seat (10,000/seat) | 100 credits/day up to a lifetime limit | Opaque | No | Allocation resets each cycle; no carry-over on downgrade | "Ask First" toggle before credits are used | Super Agent needs a minimum balance to start a turn | One pool + usage windows | Chat and image "unlimited" for pre-2026-09-18 members through 2026-12-31 within a 5-hour window, then credits after cap from 2027-01-01. Page updated 2026-12-14 |
| **Gumloop** [8] | Credits, **1 credit = $0.005** | Pro $37/mo incl. 20,000 credits (7,400 at list + 12,600 bonus); overage $0.005/credit | 14-day Pro trial, card required | **Model at cost + 8% orchestration fee** on chat, compute and tool calls; **16% with BYOK** | Yes (0 model credits, higher fee) | No rollover except Enterprise | Overage always capped on Pro, default 1,000,000 credits ($5,000), user can lower; per-agent budgets; emails at 75%, 90% and zero | Implied stop unless overage on; voice calls end mid-call | One credit, several components | **Compute 5 credits per session-minute** (= $0.025/min, $1.50/hr active); waiting for user free; tool call 1 credit; failed calls free |
| **Sintra** [9] | Subscription + 250 credits/mo | Third-party: $97/mo list, sale figures down to $48.50/mo; single-helper plans discontinued | No trial (third-party) | Opaque | No | n/s | n/s | n/s | Subscription | n/s |
| **Artisan (Ava)** [10] | Annual contract scoped to lead volume | Not published; third-party estimates $2K to $5K+/mo | No | Opaque | No | Credits upfront for term (third-party) | n/a | n/a | Contract | n/a |
| **11x (Alice)** [10] | Annual contract | Third-party: Growth ~$3,750/mo (~$45K/yr); contracts $50K to $90K | No | Opaque | No | n/a | n/a | n/a | Contract | n/a |
| **Dust** [11] | Credits per seat (token credits + action credits) | Pro $30/seat/mo (8,000 credits), Max $150 (40,000) (third-party prices; credit grants on docs page) | Free seat: 500 credits once | Not stated | n/s | Monthly seat credits reset, no carry-over; not transferable or refundable | **Pauses at 600 token credits per root task** (admins can turn off); action credits capped at 20 per tool per message; admin cap on programmatic usage | n/s | Seat + pool | Programmatic usage (API, Zapier, triggers) billed separately, $0.01/credit (third-party); scheduling actions 1 credit |
| **CrewAI AMP** [12] | Workflow executions | Basic free: 50 executions/mo; Enterprise custom; $25 Professional removed May 2026 (tracker) | Yes | n/a | Framework is MIT, BYO everything | n/s | n/s | n/s | Executions | $0.50/execution overage dropped June 2026 (tracker) |
| **LangSmith Deployment (ex-LangGraph Platform)** [13] | Seats + "LSU" (**1 LSU = $1**) | Plus $39/seat/mo; Developer $0 (1 seat) | 5K base traces/mo; Plus includes 1 small Agent Server | Infra meter, disclosed rates | Yes (models are yours) | n/s | n/s | n/s | Seats + usage | **Agent Server: 0.0675 LSU per vCPU-hr runtime, 0.009 per GiB-hr; database 0.177 per vCPU-hr; serverless scales to zero.** Older rates: $0.001/node, $0.0036/min prod standby (third-party, 2025) |
| **Sim (open source, Apache 2.0)** [14] | Credits, **1 credit = $0.005** | Pro $25/seat/mo (6,000 credits + 2,000/week refresh); Max $100/seat (25,000 + 4,000/week) | 1,000 one-time credits; **Free runs on your own keys only** | "Sim rate", not stated as at cost | Yes; avoids model/tool charge; **1-credit base charge per run still applies** | n/s | **On-demand off by default**: paid usage stops at allowance unless enabled; overage settled every $100 | Stops at allowance | One credit | Every run 1 credit incl. schedules and webhooks; async 90-min limit; self-host billing-disabled |
| **Marblism** [15] | "Hours of AI work" | $44/mo monthly, $24/mo yearly; 50 hours/mo; top-ups unpriced | No trial; 7-day money-back | Opaque | No | Hours reset monthly | n/s | Buy top-ups | Hours pool | "Hours only consumed by advanced AI actions" |
| **Claude Managed Agents** [16] | Tokens at API price + runtime | API minimum purchase $5 | No | At list | n/a (first-party) | Credits expire 1 yr | n/s | n/s | Two meters | **$0.08 per session-hour while `running`; idle time not billed** |

##### 1b. Automation platforms with agents

| Product | Unit | Entry | Free tier | Markup | BYOK | Expiry | Caps, alerts | At zero | Always-on / triggers |
|---|---|---|---|---|---|---|---|---|---|
| **n8n Cloud** [17] | Workflow executions + "Assistant credits" | Starter €20/mo (annual) 2.5K executions; Pro €50/mo 10K; Business self-host €667/mo | Trial with 800 Assistant credits | n/s; Starter includes "AI models without API keys" and "Gateway credits" | Self-host Assistant BYOK, "no credit limits" | n/s | Starter and Pro "Capped" | Business: "workflows will continue running", overage may apply | Execution-based, not time-based |
| **n8n self-host licence** [18] | Sustainable Use License | Free for internal business or non-commercial use; `.ee` files need an Enterprise licence | | | | | | | Reselling as a service not covered by the free licence |
| **Zapier** [19][20] | Tasks | Pro $19.99/mo annual (750 tasks), $29.99 monthly; Team $69 annual | 100 tasks/mo | Model tiers as task multipliers: Standard 1, Advanced 3, Premium 5 tasks per step and per tool call | **BYOM still 1 task per AI step and per tool call** | Allowance resets monthly | Pay-per-task overage 1.25x (annual) or 2.5x (monthly) base rate; **hard pause at 3x subscription**; off = stop at limit | Stops (Free, or pay-per-task off) | **Triggers and polling do not count**; failed actions do not count; MCP calls free until 2027-01-05 |
| **Make** [21] | Credits (1 per module action) | "Make Plan" $9/mo, billed at $1.80 per 1,000 credits | 1,000 credits/mo | AI features "may use more" credits, rates not listed | "your own LLM key (Pro+)" | Monthly-plan credits expire end of term; extra credits expire after 1 month (monthly) | Auto-purchase on some plans | **Scenarios stop; webhooks queue and run after resume** | Polling resumes from last run; code 2 credits per second |
| **Activepieces** [22] | Credits (1 per run, AI at model cost) | Plus $20/mo 10,000 credits; Team $200/mo 50,000 | 1,000 credits/mo, no card | **AI steps at the model call's actual cost** converted to credits | Plus and up: AI step = 1 credit, model on your bill | n/s | n/s | Free: runs fail until reset ("Waits for next month"); paid: $0.007/credit overage | One credit per run regardless of steps; agent tool call 1 credit |
| **Pipedream** [23] | Credits = 30 s of compute | Startup $99/mo annual ($150 monthly), 10,000 credits; overage $0.012/credit | Dev only | n/a | n/s | n/s | n/s | n/s | Deployed triggers emitting events cost 1 credit per 30 s compute ($1.44 per compute-hour) |

##### 1c. Coding agents with usage pools

| Product | Unit | Entry | Free | Markup | BYOK | Expiry | Caps | At zero | Notes |
|---|---|---|---|---|---|---|---|---|---|
| **Cursor → Grok Build** [24][25] | Was: $ of usage at API price (June 2025: Pro "$20 of frontier model usage per month at API pricing"). Now: Grok plan usage multiples | Grok Plus $8, Premium $30 (4x), Super $100 (15x), Ultra $200 (50x) | Limited agent requests | "Third-party models in Grok Build are billed separately" (Premium and up) | n/s | n/s | Cursor had user spend limits after July 2025 | n/s | See topic 3 |
| **Devin + Windsurf** [26] | Quota + on-demand at API price; Enterprise in ACUs | Pro $20/mo; Max $200; Teams $80/mo shared credits up to 100 members | Light quota | Pro: "Purchase extra usage at API pricing" | n/s | n/s | Teams: 3 usage tiers; Enterprise per team/user limits | n/s | ACU $2.25 (third-party citing docs) |
| **GitHub Copilot** [27][28][29] | **GitHub AI Credits, $0.01 each, token-metered at API rates** (since 2026-06-01; before: premium requests, $0.04 each extra) | Pro $10 ($15 credits: $10 base + $5 flex); Pro+ $39 ($70); Max $100 ($200) | 2,000 completions/mo, limited chat and agent | At published API rates; flex portion can change | Third-party agents on Pro+ and Max | Credits reset monthly | Admin budgets at enterprise, cost-centre and user level | **Fallback to a cheaper model removed**; stop until more credits or reset | Completions free; code review, cloud agent, CLI use credits |
| **Claude plans** [30][31] | Usage windows (5-hour and weekly) + prepaid "usage credits" at API rates | Pro $20 ($17 annual); Max $100 (5x Pro); Ultra $200 (no 5-hour limit for verified accounts, 10x Pro weekly, $200 API credits) | Free: limited, no Claude Code | Extra usage "billed at standard API rates" | API key route separate | **Usage credits bought on or after 2026-12-07 expire after 12 months**; earlier purchases do not | User monthly spend limit or "unlimited"; auto-reload optional | Work stops when balance runs out (auto-reload off) | Non-refundable |
| **OpenAI Codex** [32][33] | Plan allowance + credits (credits per M tokens, model-specific rate card) | Plus $20; Pro $100/$200/$500; Business $20/user annual; Go $8 | Free tier, Luna model | Rate card in credits; $ per credit "depends on plan"; e.g. GPT-6.2 Sol $2/$10 per M in USD billing | API key: CLI/SDK/IDE at API rates, no cloud features | n/s | n/s | Agent may finish the active turn; then buy credits or use API key | Token-based since 2026-04-02; "Sites hosting free through 2027-01-31", charges from 2027-02-01 |
| **Replit** [34] | Credits, effort-based per checkpoint | Core/Pro (prices not on docs page) | One-time free checkpoints; Free Mode allowance | Third-party AI "at the provider's public API rate" | n/s | **Pro credits roll over two months** | **Usage alerts at custom amounts; hard caps** | n/s | Credits also pay for hosting, storage, databases |
| **Lovable** [35] | Credits (build, Cloud, AI, connector) | Prices not loaded; third-party: top-up $15 per 50 credits on Pro | 5 build credits/day (max 30/mo), 20 Cloud credits/mo | AI gateway "based on the underlying provider model costs" | No | Monthly credits expire 2 months after issue; top-ups 12 months | Per-message cost shown on hover | n/s | 10 free "Try to fix" per 24 h, then billed; credits non-refundable |
| **Bolt** [36] | Tokens | Pro $25/mo, 10M tokens; Teams $30/seat | 1M tokens/mo, 300K/day | Opaque | No | Paid tokens stay up to 2 months | n/s | n/s | |
| **v0** [37] | $ credits at per-model token prices | Plus $30/user ($30 credits + $2/day on login); Business $100/user | 7 messages/day | Token prices published per model (v0 Mini to v0 Max Fast) | No | n/s | n/s | n/s | "$5 in one-time credits for new users" (snippet only, not confirmed) |
| **Factory** [38] | Plans with usage multiples | Pro $20; Plus $100 (~5x); Max $200 (~10x); Teams $60 + $40/seat | **Free = bring your own inference** | n/s | Free plan | n/s | n/s | n/s | |
| **Amp** [39] | Credits at provider price | Individual $20/mo with $20 inference + 45,000 orb minutes | Hobby free, orbs PAYG | **"Amp does not add a markup to providers' API prices"** (non-enterprise) | Enterprise custom | **Purchased credits expire after 12 months**; included usage resets | n/s | n/s | **Orbs (hosted sandboxes) billed per minute; paused orb costs nothing; pause 5 min after agent stops or 20 min after last interaction** |
| **Warp** [40] | $ of agent usage at API rates | Build $20 ($20 at API rates); Max $200; Business $50/user | PAYG | At API rates | Free, Build, Max (up to 10 people), Business | Add-on usage valid 12 months, rolls over | Auto-reload "subject to spend caps" | Buy more | Warp Factories Scale $250/team + usage |
| **Augment Code** [41] | Credits (since 2025-10-20) | Indie $20 (40,000); Standard $60 (130,000); Max $200 (450,000) | Trial 30,000 | Opaque | n/s | Monthly no rollover; top-ups 12 months | n/s | n/s | See topic 3 |

##### 1d. Open-source agents selling credits beside free BYOK

| Product | BYOK | Hosted credits | Markup / fee | Paid tiers | Sources |
|---|---|---|---|---|---|
| **Cline** | Free | Cline provider | "Purchase and Model Inference at Cost or BYOK" | Enterprise custom; Teams $20/user after 10 free seats (Sacra; tracker says Teams removed April 2026) | [42][43] |
| **Kilo Code** | $0/mo, "No hosted credit required" | Kilo Gateway PAYG | **"exact provider rates with no markup"; 5% processing fee on credit purchases** | Kilo Pass $19/$49/$199 with up to 40-50% bonus credits; Teams $15/user | [44][45] |
| **OpenCode** | Free | Console/Zen PAYG | "selling at cost, with markup only to cover processing fees": **4.6% + $0.31 per purchase**; 12 free models (time-limited) | Go $10/mo, Go Plus $40/mo (open-weight models, 5-hour/weekly/monthly limits) | [46][47] |
| **Roo Code** | roocode.com/pricing now 301s to roomote.dev: "free to self-host", BYOK | none shown | n/a | n/s | [48] |
| **OpenHands** | BYOK on Open Source and Teams | n/s | n/s | Teams $500/mo incl. 10 users, +$50/seat, 5,000 sessions/mo | [49] |
| **Continue** | Free extension | Models add-on (third-party: $20 to $30) | n/s | One tracker says the pricing page showed an acquisition notice from June 2026; page 404 today | [50] |
| **Goose** | Free, BYOK | none found | n/a | n/a | unverified, from memory |
| **Amp, Factory, Warp, Sim** | see 1c / 1a | | | | |

##### 1e. Model routers

| Router | Fee | BYOK | Minimum, expiry | Free tier | Source |
|---|---|---|---|---|---|
| **OpenRouter** | **5.5% on card purchases ($0.80 minimum fee)**; 5% crypto; Business tier 8% | First **$25,000/mo of list-price BYOK inference free, 5% after** | No minimums (card); crypto minimum $10; "reserve the right to expire unused credits after one year"; refunds within 24 h, fees non-refundable | Free models: 50 requests/day, **1,000/day once you have bought $10 of credits** | [51][52] |
| **Vercel AI Gateway** | **No markup, no platform fee on tokens**, incl. BYOK; you pay card fees; add-on surcharges (team allowlist $0.10/1K requests, regional endpoint 5%, BYOK without fallback $0.20/1K) | Paid tier only; needs a positive purchased balance | Auto top-up with "Maximum Monthly Auto Top-up Limit"; budgets per team, project, key, member | Free monthly credit on a model subset (amount not stated on the docs page; "$5 every 30 days" is unverified, from memory) | [53] (last_updated 2026-11-13) |
| **Requesty** | **5% on per-token price, including BYOK** | Same 5% | No minimum commitment | 200 requests/day free models | [54] |

##### 1f. Open-source products with a hosted cloud and usage billing

| Product | Entry | Included usage | Caps default | At limit | Source |
|---|---|---|---|---|---|
| **Supabase** | Pro from $25/mo | $10 compute credit | **Spend cap on by default** for Pro | Cap off = pay as you go; free projects pause after 1 week inactive | [55] |
| **PostHog** | $0 base, pay per unit | Generous monthly free tier per product; **AI: 500 free credits ($5) per org per month, 100 credits = $1** | Per-product billing limits; emails at 80% and 100% | Stops ingesting that product | [56] |
| **Sentry** | Team $29/mo | Seer AI: $5 credit per cycle; auto-reload when balance at or below $5; purchased credit expires 12 months | "Set maximum spend threshold", notifications | n/s | [57] |
| **Vercel** | Pro $20/mo | $20 credit | **Default on-demand budget $200**, optional auto-pause of all projects at 100% | Notifications, optional pause | [58] |
| **Netlify** | Personal $9/mo, Pro $20 | 1,000 / 3,000 credits; **packs: 500 credits for $5 (Personal), 1,500 for $10 (Pro)** | n/s | n/s | [59] |
| **Railway** | Hobby $5/mo **including $5 of usage** | Free: $5/mo; trial $5 one-time, 30 days, no card | No spend cap listed | **Trial: running deployments stop when credits run out**; Hobby/Pro: billed for overage | [60] |
| **Render** | Pro $25/mo + compute | Free instances | n/s | n/s | [61] |
| **Fly.io** | No platform fee | **$1 credit without card; "$5 of usage every month once you add a card"** | No user spend limit; automated scaling limits for abuse | n/s | [62] |

---

#### 2. Pricing archetypes

| # | Archetype | Who | Unit economics | Where the margin hides |
|---|---|---|---|---|
| A | **Pure pass-through at list price, fee on the money movement** | OpenRouter (5.5%, $0.80 floor), Kilo (0% + 5% processing), OpenCode (at cost + 4.6% + $0.31), Vercel AI Gateway (0%, add-on surcharges), Requesty (5% per token, incl. BYOK) | Gross margin is the fee minus card costs, minus fraud and support. OpenRouter is the scale case: Sacra estimates ~5% take, $160M annualised revenue in Aug 2026 (up from $50M end-2025) [52] | Fixed fee floors (OpenRouter's $0.80 is 16% of a $5 top-up; OpenCode's $0.31 + 4.6% is ~10.8%); provider volume discounts and cache savings the router keeps; float; expiry after a year; paid add-ons (Vercel regional 5%, allowlist fees) |
| B | **At-cost model usage plus a separate platform meter** | Relevance (Vendor Credits at cost + Actions $80/1,000), Gumloop (at cost + 8% orchestration, 16% with BYOK, + compute $1.50/hr), Sim (1 credit per run + model), Activepieces (1 credit per run, AI at cost), Claude Managed Agents (tokens + $0.08/session-hr), Vercel Agent ($0.25/M tokens + pass-through) | Model cost is visibly zero-margin; the platform charges for orchestration, runs or runtime | The platform meter. Third-party commentary on Relevance says Actions are most of the bill; Gumloop's BYOK doubles the fee percentage; Zapier and Sim still charge per step or run on BYOK |
| C | **Invented credit unit with opaque conversion** | Manus, Genspark, Lindy, Lovable, Bolt (tokens), Replit (effort), Dust, Marblism (hours), Sintra, Augment, Devin (ACU), Copilot premium requests (until 2026-06), Zapier tasks with 1/3/5 multipliers | Price per task varies with model, context length and retries; the vendor sets the exchange rate and can change it | Exchange rate, breakage (monthly credits that do not roll over: Lindy, Manus monthly, Gumloop, Make, Augment, Dust), routing to cheaper models behind "Auto", charging failed work (Relevance counts failed tool runs) |
| D | **Subscription with an included usage pool, often stated in dollars at API price, then overage** | Cursor (2025), Warp Build, Amp Individual, Copilot AI Credits (base + flex), Codex, Claude plans + usage credits, v0, Railway, Vercel, Supabase, Netlify | Subscription revenue plus breakage of unused allowance; heavy users pay overage at list | Unused allowance; the "flex" part the vendor can shrink (Copilot says flex "is designed to adapt"); list price vs the vendor's real cost (caching, negotiated rates) |
| E | **Per seat or per agent plus usage** | Dust ($30 seat + credits), Lindy (seat + credits), Sim (per seat), LangSmith ($39 seat + LSU), Kilo Teams $15, Cline Teams $20, OpenHands $500/10 users, Devin Teams $80, Factory Teams | Predictable base for budgeting; usage on top | Seats for people who barely use it; governance features (SSO, audit) reserved for higher tiers |
| F | **Flat subscription with usage windows, not a meter** | Claude Pro/Max/Ultra (5-hour + weekly), Codex Plus/Pro, OpenCode Go, Grok plans, Genspark promo | Vendor carries the variance; heavy users are rate-limited instead of billed | The gap between typical and heavy users; limits can be lowered (see topic 3) |
| G | **Outcome or contract pricing** | 11x, Artisan | Annual contracts $45K+ | Commitment, low churn; rigid contracts are the complaint |

Note for a prepaid wallet: archetype A or B is the closest fit. The cleanest public precedents are Relevance's move to at-cost Vendor Credits plus a separate meter, Gumloop's "1 credit = $0.005, model at cost + 8%", Sim's "1 credit = $0.005, 1 credit per run", and Kilo/OpenCode's "at cost, fee only for processing".

---

#### 3. Backlash, reversals, and what users praised

##### 3a. Dated cases

| When | Who | What changed | Reaction | What the vendor did next | Sources |
|---|---|---|---|---|---|
| 2025-06-16 | **Cursor** | Fixed "fast request" counts replaced by "$20 of frontier model usage per month at API pricing"; Ultra tier added | Reports of projected bills jumping; "bait-and-switch"; mid-cycle change | 2025-06-30 clarified post and pricing page; **2025-07-04 apology** ("not communicated clearly, and we take full responsibility"); refunds for unexpected usage 2025-06-16 to 07-04; admitted calling the limit "rate limits" "wasn't an intuitive way to describe" it | [63][64] |
| 2026-08-14 / 11-30 | **Cursor → Grok Build** | Acquired by SpaceX (via xAI), renamed Grok Build; pricing page now Grok's plans, third-party models billed separately | No pricing reaction found (search budget ran out) | — | [24][25] |
| 2025-06-18 to 07-02 | **Replit effort-based pricing** | $0.25 per checkpoint replaced by effort-based charges (as low as $0.06, some above $1) | Power users saw multiples of old cost | **2025-07-12 recap**: rollout "did not meet our standards"; a 2025-07-11 bug (~6 h) overcharged ~6% of paying users, all refunded; **$10 goodwill credit to every active account**; double-digit model-cost cut passed on | [65] |
| 2025-09 | **Replit Agent 3** | Longer autonomous runs | Reports of bills from $100-250/mo to $1,000 in days (search summary of The Register 2025-09-18; page blocked) | Current docs: usage alerts at custom amounts, hard caps, Pro rollover 2 months | [34] |
| 2026-01 | **Replit** | Team credit pool replacing $40/seat; seat cap 15 (per a third-party blog dated 2026-01-26) | Author questions token-to-credit mapping and markup | — | [66] |
| 2025-06-18 | **GitHub Copilot premium requests** | Billing for premium requests began; $0.04 per extra request | (reaction not gathered; search budget) | — | [27] |
| 2026-06-01 | **GitHub Copilot AI Credits** | Premium requests replaced by token-metered credits at API rates; **fallback to a cheaper model removed**; reason: premium request model "no longer sustainable" for agentic sessions (post 2026-04-27) | Third-party: "you will get less, but pay the same price"; one user reported 822 credits on one request | Base prices unchanged; promotional extra credits for Business/Enterprise June-August; later "flex" allotments added on plans page | [28][29][67] |
| 2025-07-28 / 08-28 | **Claude Code weekly limits** | Weekly limits added for Pro and Max because some users ran Claude Code "continuously in the background, 24/7"; Anthropic said under 5% affected; extra usage at API rates | Largely negative (e.g. Futurism "Thanks for ruining everything") | Extra usage sold at API rates; later changes | [68] |
| 2026-10-30 | **Claude Max 20x → Ultra** | Same $200; no 5-hour limit for verified accounts; 10x Pro weekly; $200 API credits (third-party reports; claude.com/pricing confirms plan terms today) | Some note the old "20x" was the 5-hour window, not weekly | — | [30][69] |
| 2026-12-07 | **Claude usage credits** | Credits bought on or after this date expire after 12 months | n/a | Email before expiry | [31] |
| 2025-10-06 / 10-20 | **Augment Code** | Message-based to credits; reason: one $250 Max user was "approaching $15,000 per month in cost to Augment Code" | "users protest"; anecdotes of 10x bills | **Before migration, emailed each user a forecast based on their last 7 days**; one-time migration credits equal to a month's allotment for 3 months | [41][70] |
| 2025-09-08 | **Relevance AI** | One credit split into Actions + Vendor Credits **at exact cost, no markup** ("it actually created confusion about what you were really paying for") | (no reaction found) | Free plan retired; later public self-serve prices removed from the main pricing page (Enterprise only, seen 2026-12-14) | [2][3][4] |
| 2026-04-02 | **OpenAI Codex** | Per-message to token-based credits; 2026-06-24 Business pay-as-you-go seats no longer sold | (not gathered) | Promotions on fast modes through 2026-12-31 | [32][33] |
| 2026-09-18 | **Genspark** | Unlimited chat/image for existing members kept to 2026-12-31, then credits after usage cap from 2027-01-01 | (not gathered) | "Ask First" before credits are spent | [7] |
| 2026-01-21 | **Kilo / xAI** | Free Grok Code Fast promotion ended ("free lunch has ended") | Kilo argues subscriptions are subsidised and predicts $150-300/mo for heavy users | — | [71] |
| 2026 | **Manus credit burn** | (ongoing) | Trustpilot: a looping task "consumed 3,200 of my 4,000 monthly credits in 12 minutes" (via a third-party summary); expiring credits ("You lose what you don't burn") | **Refunds credits for tasks that fail from Manus's technical issues**, by task link | [5][6][72] |
| 2025-2026 | **Lovable / Bolt token burn** | (ongoing) | Bug "doom loops" burning credits; Bolt reviewers report millions of tokens lost fixing its own errors (Trustpilot, an HN post about 10M tokens) | Lovable: 10 free "Try to fix" per 24 h, per-message cost on hover; credits still non-refundable. Bolt: 2-month rollover | [35][36][73] |
| 2026 | **Smaller repackagings** (trackers, third-party) | Gumloop merged Solo and Team into Pro (March 2026); CrewAI removed $25 Professional (May 2026) and $0.50/execution overage (June 2026); Lindy removed its free tier; Cline removed Teams (April 2026, disputed); Make moved to credits and a $9 "Make Plan" | — | — | [8][12][1][43][21] |
| 2022-08-25 | **Heroku** (older, infra) | Ended free plans: teams spent "an extraordinary amount of effort to manage fraud and abuse" | — | Low-cost paid plans | [74] |

Unverified, from memory (not checked today): Kiro (AWS) pricing reaction in Aug 2025; Warp's Oct 2025 move to a Build plan with included dollars; Windsurf credit changes; Devin 2.0 dropping from $500 to a $20 entry in April 2025.

##### 3b. Transparency features that users asked for or vendors added

| Feature | Examples |
|---|---|
| Cost shown per task or message | Lovable (hover a message to see its cost); Dust receipts per credit type; Claude Managed Agents worked examples per session; Autumn's essay argues for "billing observability": flat costs for simple tasks, estimates before expensive tasks, receipts after [66] |
| Estimate or forecast before a change | **Augment's per-user forecast email before migration** [41]; Cursor's post-backlash clarification |
| Confirm before spending | Genspark "Ask First"; Dust pauses each task at 600 credits until confirmed |
| Hard caps on by default | Supabase spend cap on by default; Sim on-demand off by default; Gumloop overage always capped (default $5,000, user can lower); Zapier pause at 3x subscription; Lindy pauses actions at zero ("no surprise bill"); Railway trial stops deployments |
| Budgets and alerts | Vercel default $200 budget, optional auto-pause; PostHog 80%/100% emails; Gumloop 75%/90%/zero emails and per-agent budgets; Replit custom alerts + hard caps; Copilot budgets per enterprise, cost centre, user; OpenAI and Vercel monthly auto-recharge limits; Claude monthly spend limit |
| Do not charge failures | Zapier (failed actions free); Gumloop (failed tool calls free); Anthropic web search errors not billed; Vercel surcharges not on unbilled requests; Manus refunds platform failures; Replit refunded the July 2025 overcharge automatically. Counter-example: Relevance charges failed tool runs |
| At-cost pass-through stated plainly | Relevance ("You pay the model's exact cost. Nothing added"), Amp, Kilo, Vercel AI Gateway, Cline, Activepieces, Gumloop (model at cost, fee separate), OpenCode |
| Credits that do not vanish | Relevance Vendor Credits roll over indefinitely; Lindy top-ups never expire; Manus free credits never expire; many top-ups last 12 months (Amp, Warp, Lovable, Sentry, OpenAI, Anthropic); Claude added a 12-month expiry for credits bought from 2026-12-07 |

---

#### 4. Free BYOK beside paid credits

How the open-source agents do it:
- **Charge nothing on BYOK, sell inference at cost, earn from teams and enterprise.** Cline: "Purchase and Model Inference at Cost or BYOK" [42]; Sacra: "passes through AI inference at cost with no markup", so revenue is licensing and enterprise; estimated **$5M ARR in Aug 2025**; installs 1M (Mar 2025) to 5M (Jan 2026); Teams $20/user after 10 free seats, free through Q1 2026 [43]. Payer share not disclosed.
- **Zero markup, fee on purchases, subscription with bonus credits.** Kilo: provider rates, **5% processing fee on purchases**; Kilo Pass $19/$49/$199 with up to 40-50% bonus credits (so the subscription is a discount on inference, financed by commitment and breakage); Teams $15/user [44]. Revenue: "$2.2M" (GetLatka via a directory; unverified) [45]; $8M seed Dec 2025 [45].
- **At cost plus card fees, plus a cheap flat plan on open-weight models.** OpenCode: 4.6% + $0.31 per purchase; Go $10, Go Plus $40 with usage windows; time-limited free models [46][47].
- **Free to self-host, paid team plans.** OpenHands Teams $500/mo for 10 users [49]; Roomote (Roo Code team) "free to self-host", BYOK [48]; Sim free self-host, cloud Free plan runs only on your keys [14].
- **BYOK allowed but the platform meter still runs.** Zapier BYOM: 1 task per step and per tool call [20]; Sim: 1 credit per run [14]; Activepieces: 1 credit per AI step [22]; Gumloop: orchestration fee rises from 8% to 16% [8]; Requesty: 5% even on BYOK [54]; OpenRouter: free up to $25,000/mo of list-price BYOK inference, then 5% [51]; Vercel: BYOK needs a positive purchased balance and pays surcharges [53].

Share of users who pay: no vendor discloses it. The only usable hints are the gap between Cline's installs and its revenue estimate, and Kilo's own statement that it "doesn't make money from developers" (third-party paraphrase) [45]. Treat both as weak.

Public revenue and margin figures:
- OpenRouter (router, ~5% take): $160M annualised revenue Aug 2026, $50M end-2025, ~$100M annualised inference spend in May 2025 (Sacra estimates) [52].
- Cline: $5M ARR Aug 2025 (Sacra estimate) [43].
- Kilo: $2.2M (secondary, unverified) [45].
- Cursor: $3B annual revenue rate (Bloomberg via Wikipedia, May 2026) [25].
- Augment: one $250/mo user cost ~$15,000/mo to serve (vendor's own example) [41], the clearest public number on why flat plans broke.

---

#### 5. The five-dollar entry point

| Product | $5 fact | Source |
|---|---|---|
| Anthropic API | "The minimum purchase is $5 USD"; no free tier or free credits; credits expire 1 year; non-refundable | [16] (platform.claude.com pricing FAQ), support article |
| OpenAI API | "The minimum purchase is $5, and the default amount is $10"; auto-recharge minimum $5; credits expire after 1 year (180 days in Japan after 2026-11-13); refunds only for billing errors or confirmed service failure | [75] |
| Railway | Hobby $5/mo includes $5 of usage; Free $5/mo; trial $5 one-time, no card, deployments stop when used | [60] |
| Fly.io | $1 credit without card; "$5 of usage every month once you add a card" (card as abuse filter) | [62] |
| Netlify | 500 credits for $5 recharge pack (Personal) | [59] |
| PostHog | 500 free AI credits = $5 per org per month | [56] |
| Sentry | $5 Seer credit per cycle; auto-reload at or below $5 | [57] |
| OpenRouter | No stated minimum, but **$0.80 minimum card fee** (16% of a $5 top-up); crypto minimum $10; free-model quota rises from 50 to 1,000 requests/day after a $10 purchase (spend threshold as abuse control) | [51][52] |
| OpenCode | Fee 4.6% + $0.31 per purchase (~10.8% of $5) | [46] |
| Kilo | 5% processing fee on purchases | [44] |
| Make | $9/mo entry plan | [21] |
| v0 | "$5 in one-time credits for new users" (search snippet, not on the page I read) | [37] |
| Vercel AI Gateway | Monthly free credit (amount "$5 every 30 days" unverified, from memory; page does not state it); BYOK needs purchased credits | [53] |

What vendors say about it: none of the pages I read explains the choice of $5. The visible reasons are (a) payment fees, which is why OpenRouter and OpenCode add a fixed fee component and Vercel says "You're responsible for any payment processing fees"; (b) abuse control: Heroku ended free plans over "fraud and abuse" [74], Fly.io and OpenRouter unlock more once a card is added or $10 is bought, Vercel requires a purchase for BYOK, Anthropic's API has no free tier. Card fee arithmetic (Stripe US standard 2.9% + $0.30 is unverified, from memory): ~$0.45 on a $5 charge, about 9%, which is why routers that sell at cost add a per-purchase fee.

Evidence on conversion or abuse at low entry prices: I found no published conversion rates for $5 entry points. The abuse evidence is indirect (Heroku 2022; card-gated free allowances at Fly.io; spend-gated quotas at OpenRouter).

---

#### 6. Pricing an always-on hosted agent

| Product | What is charged for the runtime | Rate | Notes | Source |
|---|---|---|---|---|
| Claude Managed Agents | Session runtime | **$0.08 per session-hour, only while `running`**; idle, waiting for a user reply or tool confirmation not billed | Plus tokens at API price; replaces container-hour billing ($0.05/container-hr beyond 1,550 free hours for plain code execution) | [16] |
| AWS Bedrock AgentCore Runtime | vCPU-hours and GB-hours, per second | Arm $0.1276/vCPU-hr + $0.0169/GB-hr (x86 $0.1505 / $0.0199); **CPU not billed during I/O wait**; idle memory reclaimed after 120 s; browser tool $0.0895/vCPU-hr | Gateway $0.005 per 1,000 calls; memory priced per GB and per record | [76] |
| LangSmith Agent Server | LSU per vCPU-hr and GiB-hr (1 LSU = $1) | Runtime 0.0675 LSU/vCPU-hr, 0.009/GiB-hr; DB 0.177/vCPU-hr; serverless scales to zero; Plus includes 1 small server | Seats $39 | [13] |
| Amp | Orb (sandbox) minutes | $20 Individual includes **45,000 orb minutes (750 h)**; paused orb free; auto-pause | Inference credits separate, at cost | [39] |
| Gumloop | Compute credits | 5 credits/session-minute = **$1.50 per active hour**; waiting for the user free | Plus model at cost + 8% | [8] |
| Pipedream | Compute credits | 1 credit per 30 s at $0.012 = **$1.44 per compute-hour**; deployed triggers emitting events count | | [23] |
| Sim | Per run | 1 credit ($0.005) base per run, including schedules and webhooks | | [14] |
| Railway | VM minutes while awake | vCPU $0.000926/min (~$40/vCPU-mo active), memory $20/GB-mo awake | Services $20/vCPU-mo, $10/GB-mo | [60] |
| Fly.io | Machine seconds | shared-cpu-1x 256MB **$2.19/mo always on**; stopped machine $0.15/GB rootfs | | [62] |
| Render | Instance | Smallest paid service $7/mo; cron $0.00016/min | | [61] |
| Vercel | Sandbox active CPU | $0.128/hr (Pro); Vercel Agent $0.25/M tokens + pass-through | | [58] |
| Kilo "KiloClaw" | Managed OpenClaw | $55/month (third-party only; not on kilo.ai pages I read) | | [45] |
| Zapier | Triggers and polling | **Free**; only actions count | | [19] |
| Make | Module actions | 1 credit each; webhooks queue at zero | | [21] |
| Codex | Hosted sites | Free through 2027-01-31, then usage above allowance charged | | [33] |
| Manus | Deployed outputs | "storing or deploying outputs cost nothing" | | [6] |
| Lindy | Seat | Seat fee per active user; triggers not priced separately on the page | | [1] |

Pattern: the providers closest to infrastructure (Anthropic, AWS, LangSmith, Amp, Railway) bill runtime only while work happens and let idle time cost nothing or almost nothing. Workflow tools bill per run or per action and leave triggers free (Zapier) or charge compute while a trigger emits (Pipedream). AI-employee apps fold hosting into a seat or credit and do not show it.

---

#### 7. What a buyer seems to expect in late 2026

1. **Model usage at the provider's list price, stated plainly**, with the vendor's margin on a separate, named line (run fee, orchestration %, runtime, seat). Relevance, Gumloop, Amp, Kilo, Vercel and Copilot all moved toward this.
2. **No bill shock**: a cap that is on by default (Supabase, Sim, Gumloop, Lindy), alerts before the cap (PostHog, Gumloop, Replit), and a hard stop rather than silent overage unless the user turns overage on.
3. **A price shown per task**, ideally an estimate before a long run and a receipt after (Lovable hover, Dust pause at 600 credits, Genspark "Ask First"; Autumn's "billing observability").
4. **No charge for failures caused by the platform**, and refunds when it happens (Manus, Replit 2025, Zapier, Gumloop).
5. **BYOK that is genuinely cheap**: free or a small fixed run fee. Buyers notice when BYOK still pays per step or a higher percentage (Zapier, Gumloop).
6. **Credits that do not vanish monthly**: rollover or 12-month expiry on purchased credit (Relevance, Amp, Warp, OpenAI, Anthropic, Lovable top-ups).
7. **Advance notice and a forecast before any pricing change**, with refunds if it goes wrong (Cursor's and Replit's 2025 apologies; Augment's forecast emails).
8. **Idle time free for always-on agents**; pay for active compute only (Anthropic $0.08 per running hour, AgentCore I/O wait free, Amp orbs auto-pause).
9. **Small entry**: $5 is the common floor for prepaid API credit (Anthropic, OpenAI) and hosting (Railway, Fly.io with card), with a card or a first purchase used to unlock more.
10. **Flat plans still sell**, but buyers now expect their limits to shrink when costs rise (Claude weekly limits, Copilot removing fallback); a meter with caps is less likely to cause a revolt than a limit cut on a flat plan.

---

#### Sources

[1] Lindy pricing, seen 2026-12-14. https://www.lindy.ai/pricing
[2] Relevance AI docs, new pricing (effective 2025-09-08; existing customers from 2025-12-01). https://relevanceai.com/docs/admin/subscriptions/new-pricing.md
[3] Relevance AI blog, "Splitting the bill", 2025-09-08. https://relevanceai.com/blog/splitting-the-bill-why-were-breaking-up-our-credit-system
[4] Relevance AI docs pricing (Pro, Team), seen 2026-12-14. https://relevanceai.com/docs/get-started/pricing.md ; public page Enterprise-only: https://relevanceai.com/pricing
[5] Manus prices (third-party aggregation via search; official page did not render prices). e.g. https://www.nocode.mba/articles/manus-ai-pricing
[6] Manus help, "What are credits?", seen 2026-12-14. https://manus.im/help/credits ; refund policy https://help.manus.im/en/articles/12992237-how-does-our-ai-agent-s-credit-refund-policy-work
[7] Genspark membership plans, last updated 2026-12-14. https://www.genspark.ai/helpcenter/membership-plans
[8] Gumloop docs, credits, seen 2026-12-14. https://docs.gumloop.com/core-concepts/credits.md
[9] Sintra (third-party): https://www.eesel.ai/blog/sintra-ai-pricing ; https://sintra.ai/pricing
[10] Artisan / 11x (third-party estimates): https://www.landbase.com/blog/11x-ai-pricing ; https://www.11x.ai/guides/artisan-pricing
[11] Dust docs, credits, seen 2026-12-14. https://docs.dust.tt/docs/credits ; programmatic usage https://docs.dust.tt/docs/programmatic-usage
[12] CrewAI (tracker): https://usagepricing.com/blueprint/crewai
[13] LangChain pricing, seen 2026-12-14. https://www.langchain.com/pricing
[14] Sim docs, costs, and pricing page, seen 2026-12-14. https://docs.sim.ai/execution/costs ; https://sim.ai/pricing
[15] Marblism pricing, "checked October 7, 2026". https://www.marblism.com/pricing
[16] Claude API pricing incl. Managed Agents and "$5 minimum purchase", seen 2026-12-14. https://platform.claude.com/docs/en/about-claude/pricing
[17] n8n pricing, seen 2026-12-14. https://n8n.io/pricing/
[18] n8n Sustainable Use License. https://github.com/n8n-io/n8n/blob/master/LICENSE.md
[19] Zapier pricing, last updated 2026-12-14. https://zapier.com/pricing
[20] Zapier rates (AI steps, BYOM), last updated 2026-12-14. https://zapier.com/pricing/rates
[21] Make pricing, seen 2026-12-14. https://www.make.com/en/pricing
[22] Activepieces pricing, seen 2026-12-14. https://www.activepieces.com/pricing
[23] Pipedream pricing, seen 2026-12-14. https://pipedream.com/pricing
[24] Grok pricing (cursor.com/pricing 308-redirects here), seen 2026-12-14. https://grok.com/pricing
[25] Wikipedia, Cursor (company), seen 2026-12-14. https://en.wikipedia.org/wiki/Cursor_(company)
[26] Devin pricing (windsurf.com/pricing 308-redirects here), seen 2026-12-14. https://devin.ai/pricing
[27] GitHub docs, Copilot requests (legacy premium requests, dates). https://docs.github.com/en/copilot/concepts/billing/copilot-requests
[28] GitHub Copilot plans, seen 2026-12-14. https://github.com/features/copilot/plans
[29] GitHub blog, "Copilot is moving to usage-based billing", 2026-04-27. https://blog.github.com/news-insights/company-news/github-copilot-is-moving-to-usage-based-billing/
[30] Claude pricing, seen 2026-12-14. https://claude.com/pricing
[31] Claude help, extra usage for paid plans, seen 2026-12-14. https://support.claude.com/en/articles/12429409-extra-usage-for-paid-claude-plans
[32] OpenAI help, Codex rate card, seen 2026-12-14. https://help.openai.com/en/articles/20001106-codex-rate-card
[33] Codex pricing docs, seen 2026-12-14. https://learn.chatgpt.com/docs/pricing.md
[34] Replit docs, AI billing, seen 2026-12-14. https://docs.replit.com/billing/ai-billing.md
[35] Lovable docs plans and credits, FAQ, seen 2026-12-14. https://docs.lovable.dev/introduction/plans-and-credits ; https://docs.lovable.dev/introduction/faq ; https://lovable.dev/pricing
[36] Bolt pricing, seen 2026-12-14. https://bolt.new/pricing
[37] v0 pricing, seen 2026-12-14. https://v0.app/pricing
[38] Factory pricing (factory.ai 308 to factory.com), seen 2026-12-14. https://factory.com/pricing
[39] Amp pricing docs, seen 2026-12-14. https://ampcode.com/docs/pricing
[40] Warp pricing, seen 2026-12-14. https://www.warp.dev/pricing
[41] Augment Code, "pricing is changing", posted 2025-10-06. https://www.augmentcode.com/blog/augment-codes-pricing-is-changing
[42] Cline pricing, seen 2026-12-14. https://cline.bot/pricing
[43] Sacra, Cline, seen 2026-12-14. https://sacra.com/c/cline ; tracker https://www.usagepricing.com/blueprint/cline
[44] Kilo pricing, seen 2026-12-14. https://kilo.ai/pricing
[45] Third-party Kilo profile (KiloClaw, funding). https://rywalker.com/research/kilo ; revenue claim via https://www.everydev.ai/developers/kilo
[46] OpenCode Console/Zen docs, seen 2026-12-14. https://opencode.ai/docs/zen/
[47] OpenCode Go, seen 2026-12-14. https://opencode.ai/go
[48] Roomote (roocode.com/pricing 301s here), seen 2026-12-14. https://roomote.dev/
[49] OpenHands pricing (all-hands.dev 301s here), seen 2026-12-14. https://www.openhands.dev/pricing
[50] Continue (third-party; pricing page 404 today). https://usagepricing.com/blueprint/continue
[51] OpenRouter pricing and FAQ, seen 2026-12-14. https://openrouter.ai/pricing ; https://openrouter.ai/docs/faq
[52] Sacra, OpenRouter, seen 2026-12-14. https://sacra.com/c/openrouter
[53] Vercel AI Gateway pricing docs, last_updated 2026-11-13. https://vercel.com/docs/ai-gateway/pricing
[54] Requesty pricing, seen 2026-12-14. https://www.requesty.ai/pricing
[55] Supabase pricing, seen 2026-12-14. https://supabase.com/pricing
[56] PostHog pricing, seen 2026-12-14. https://posthog.com/pricing
[57] Sentry pricing, seen 2026-12-14. https://sentry.io/pricing/
[58] Vercel pricing, seen 2026-12-14. https://vercel.com/pricing
[59] Netlify pricing, seen 2026-12-14. https://www.netlify.com/pricing/
[60] Railway pricing, seen 2026-12-14. https://railway.com/pricing
[61] Render pricing, seen 2026-12-14. https://render.com/pricing
[62] Fly.io pricing docs, seen 2026-12-14. https://docs.fly.io/about/pricing
[63] Cursor blog, June 2025 pricing (updated 2025-06-30, 2025-07-04). https://cursor.com/en/blog/june-2025-pricing
[64] TechCrunch, 2025-07-07. https://techcrunch.com/2025/07/07/cursor-apologizes-for-unclear-pricing-changes-that-upset-users/
[65] Replit, effort-based pricing recap, 2025-07-12 (updated 07-14). https://replit.com/blog/effort-based-pricing-recap
[66] Autumn blog, "usage billing bad", 2026-01-26 (third-party, sells billing software). https://www.useautumn.com/blog/usage-billing-bad
[67] Copilot AI Credits reaction (third-party guides). https://codepick.dev/en/guides/copilot-ai-credits-billing/ ; https://www.bodegaone.ai/blog/github-copilot-ai-credits-math-explained
[68] TechCrunch 2025-07-28 on weekly limits. https://techcrunch.com/2025/07/28/anthropic-unveils-new-rate-limits-to-curb-claude-code-power-users/ ; Futurism https://futurism.com/anthropic-users-melt-down-usage
[69] Ultra rename reports (third-party). https://www.datastudios.org/post/claude-max-20x-renamed-ultra-removes-5-hour-limit-verified-accounts
[70] The Register on Augment, 2025-10-15 (not read; blocked site): https://www.theregister.com/2025/10/15/augment_pricing_model/ ; Kilo test https://blog.kilo.ai/p/testing-augment-codes-new-credit
[71] Kilo blog, "free ride is really over", 2026-01-21 (vendor with an interest). https://blog.kilo.ai/p/grok-code-free-ride-is-really-over
[72] Manus complaints (Trustpilot via third-party). https://www.eesel.ai/blog/manus-ai-pricing ; https://www.trustpilot.com/review/manus.im
[73] Bolt complaints: https://www.trustpilot.com/review/bolt.new ; Lovable complaints: https://dev.to/momen_hq/the-hidden-costs-of-vibe-coding-a-practical-look-at-lovables-credit-usage-3cec
[74] Heroku blog, 2022-08-25. https://www.heroku.com/blog/next-chapter
[75] OpenAI help, prepaid billing, seen 2026-12-14. https://help.openai.com/en/articles/8264644-how-can-i-set-up-prepaid-billing
[76] AWS Bedrock AgentCore pricing, seen 2026-12-14. https://aws.amazon.com/bedrock/agentcore/pricing/

---

#### Could not verify

- Current list prices for Manus, Lovable plans, Sintra, Dust seats, Gumloop page (vendor pages did not render prices; third-party figures disagree).
- Whether Relevance's BYOK is available on every paid plan (its docs contradict each other) and what share of a typical Relevance bill is Actions.
- The Vercel AI Gateway free monthly credit amount ("$5" is from memory).
- v0's "$5 one-time credits for new users" (snippet only).
- KiloClaw $55/month (one third-party page).
- Cline Teams status in 2026 (Sacra says billed after Q1 2026; a tracker says removed April 2026).
- Continue's 2026 status (a tracker says an acquisition notice; page 404 today).
- Grok Build's on-demand pricing, spend limits and BYOK, and any user reaction to the Cursor rename.
- User reaction to Copilot premium requests in June 2025 and to Codex's April 2026 token pricing (search budget ran out).
- Kiro, Warp (2025), Windsurf and Devin 2.0 pricing histories (from memory only).
- Goose has no paid credits (from memory).
- Any published payer share for BYOK-first open-source agents, and any conversion or abuse data for $5 entry points.
- Stripe's card fee used in the $5 arithmetic (from memory).
- Claude Ultra rename date (2026-10-30) comes from third-party reports; the plan terms themselves are on claude.com/pricing.
- The Register's Replit Agent 3 article (2025-09-18) and Augment article (2025-10-15): site blocked automated access; their content is known only through search summaries.

## Notes I. Doing this from an Indian company

### I. Selling usage-based AI access from an Indian private limited company: payments, RBI, tax, FX, consumer and data law

Research notes, compiled 2026-12-14. Not legal or tax advice. Every point marked "CA/lawyer" needs a chartered accountant or lawyer to confirm before anything is built on it.

**Source markers used below**
- **[P]** primary source read on 2026-12-14 (regulator, statute, or the vendor's own pricing or docs page).
- **[S]** secondary source (law firm, CA firm, aggregator, press) read on 2026-12-14. Used only where the primary page was not reachable.
- **[M]** unverified, from memory (knowledge to mid-2026). Treat as a lead, not a fact.

**Access problems (not worked around):** paypal.com/in pages 403; pib.gov.in 403; ato.gov.au 403; cashfree.com/international-payments 403; moneylife.in 403; theprint.in served a browser check; rbidocs.rbi.org.in PDFs served a CAPTCHA, so the HTML copies on rbi.org.in were used instead; consumeraffairs.nic.in reset the connection. The web-search budget for this session ran out twice, so several points rest on direct fetches of known URLs and are marked accordingly.

**Big changes since mid-2026 that this file found (all [P] unless marked)**
1. RBI consolidated its payment rules: **Master Direction on Regulation of Payment Aggregators** (15 Sep 2025, updated 11 Nov 2026); **Digital Payments – E-mandate Framework, 2026** (21 Apr 2026); **Authentication mechanisms Directions, 2025** (25 Sep 2025, compliance by 1 Apr 2026); **Digital Payments – Card-based transaction Directions, 2026** (27 Nov 2026). Index: <https://www.rbi.org.in/Scripts/BS_ViewMasDirections.aspx?did=344>
2. New **FEMA (Export and Import of Goods and Services) Regulations, 2026** in force **1 Oct 2026**: services exports must be realised within **9 months of the invoice** (12 months if invoiced in INR); an Export Declaration Form is needed for services, but is **deemed filed for any inward remittance up to ₹10 lakh** (2nd amendment, 2 Nov 2026).
3. **FEMA Foreign Currency Accounts (7th amendment), 6/13 Oct 2025**: an exporter may keep a **foreign-currency account with a bank outside India (or in GIFT City IFSC)**, receive export proceeds there and pay for imports from it; balances must be repatriated by end of the next month (3 months for IFSC).
4. **GST**: voucher time-of-supply rules deleted from **1 Oct 2025** (Notification 16/2025-CT); **intermediary place-of-supply rule (IGST s.13(8)(b)) deleted from 30 Mar 2026** (Finance Act 2026) [S], so a commission earned from foreign parties can now be an export.
5. **Income-tax Act, 2025** replaced the 1961 Act from **1 Apr 2026**; s.195 and s.194-O now live in the tables of **s.393** [S].
6. **UPI MDR**: from **15 Oct 2026**, 0.4% MDR (cap ₹300) on P2M UPI payments **above ₹2,000**; payments up to ₹2,000 stay zero-MDR [S].
7. **Lemon Squeezy** no longer accepts new sign-ups and shuts down on **31 Mar 2027** [P]. **Dodo Payments** discontinued INR wallets and INR payouts [P]. **Razorpay** received its RBI **PA-Cross Border licence** on 2 Dec 2025 [P].

---

#### 1. Collecting card and wallet payments from customers outside India, in USD

##### 1.1 Route-by-route

All Indian payment aggregators charge **18% GST on their fee** (the GST is input tax credit for the company; for an exporter under LUT that credit accumulates and must be claimed back as a refund).

| Route | Availability (seen 2026-12-14) | Fee on foreign cards | Conversion at settlement | Settlement | Export paperwork | Saved cards / auto-recharge | Dispute fee | Sources |
|---|---|---|---|---|---|---|---|---|
| **Stripe India** | **Invite only** since May 2024: "businesses from India can't sign up for a new Stripe account through our website, and must request an invite… We currently only support a select number of businesses, with a focus on international expansion." | **3%** for cards issued outside India (INR presentment); **4.3%** "mainly international" plan with presentment in 135+ currencies (USD etc.) | **+2% "if required"** on the 4.3% plan. Payouts are **INR only**. | Intl card funds available after **T+5 business days** [S]; then daily payouts | Standard Chartered emails a **payment advice** the day of each export payout; your own bank issues the FIRC on it. Requires opting in to exports + an RBI **purpose code** (one per account) | Billing/subscriptions supported; first payment of a new recurring arrangement must pass 3DS, later ones do not | Not published on India pricing page (unverified) | [P] <https://stripe.com/in/pricing>, [P] <https://docs.stripe.com/india-accept-international-payments>, [P] <https://support.stripe.com/questions/india-faq>, [P] <https://support.stripe.com/questions/additional-pricing-information-for-indian-cross-border-sellers>, [P] <https://support.stripe.com/questions/3d-secure-authentication-for-international-card-payments-to-indian-businesses>, [S] <https://www.skydo.com/blog/stripe-india-charges-review-alternatives> |
| **Razorpay International** | Open to registered businesses with a website; activation from dashboard; needs GSTIN/Udyam, KYC, video KYC. RBI **PA-CB licence received 2 Dec 2025** (inward and outward). No merchant-of-record product found on its pricing page. | **"Up to 3%"** + GST | At "the exchange rate (according to the processing bank) on the date the payment was made"; **markup not published** | Settled in **INR**; intl cards **T+7 working days by default** [S]; reserves possible | **e-FIRA free and automatic** [S] (older reviews cite ₹500 per request) | Subscriptions supported for intl payments; card recurring 0.9% + platform fee | Not published | [P] <https://razorpay.com/pricing/>, [P] <https://razorpay.com/docs/payments/international-payments/>, [P] <https://razorpay.com/docs/payments/international-payments/currency-conversion/>, [P] <https://razorpay.com/newsroom/razorpay-secures-rbis-cross-border-license-igniting-its-push-to-redefine-global-payments-from-india>, [S] <https://www.inwardremittance.com/blog/razorpay-fees-india> (updated 27 Nov 2026) |
| **Cashfree** | Open | **2.99%** Visa/Mastercard, **2.95%** Amex, platform fee + GST | Not listed | T+1 shown as a campaign default; instant settlement +0.30% | Not listed on pricing page (international page 403) | Cards/e-mandate: ₹7.5 + ₹7.5 per mandate creation or presentation | Not listed | [P] <https://www.cashfree.com/payment-gateway-charges/> |
| **PayU India** | Open | **3%** ("International card transactions fall under the 3% slab") + GST | Not listed | T+2 standard | Not listed | Subscription product, fee not listed | Not listed | [P] <https://payu.in/pricing/> |
| **PayPal India** | Open (individuals and businesses) | **4.4% + USD 0.30** per international payment | **3% above base rate** on conversion to INR | Not published | **FIRA free, issued weekly** | Vaulting exists (not verified) | Not verified | Primary page **403** (<https://www.paypal.com/in/business/paypal-business-fees>); figures from [S] <https://www.receiveinternationalpayments.com/blog/paypal-vs-razorpay> citing PayPal, checked 18 Nov 2026 |
| **PayGlocal** | Sign-up page says "Get started for free" (looks open) | **2.75%** flat + GST | "No hidden charges, no FX markup" | "24 hours settlement in INR" | "FIRA/FIRC generated automatically" | Card standing instructions mentioned in a testimonial only | Not listed | [P] <https://www.payglocal.in/pricing> |
| **Skydo** | Open | Not a card acquirer: flat **USD 19** (≤ USD 2,000), USD 29 (to 10,000), 0.3% above, + GST | "Zero FX markup" | Not stated | Free FIRA per payment | No | n/a | [P] <https://www.skydo.com/pricing> |
| **Xflow** | Open | Not a card acquirer: **USD 12** flat up to USD 2,000 + 0.6% above (Starter) | Mid-market + the variable fee as FX markup | Next business day | Not stated | No | n/a | [P] <https://www.xflowpay.com/pricing> |
| **Wise Business (India)** | Indian Pvt Ltd/LLP/sole props listed as supported for **receiving** | No card acquiring; free USD routing/account number | Wise rate | Lands in INR bank | eFIRC by email | No | n/a | [P] <https://wise.com/in/business/> |

**Verdict on collection accounts (Skydo, Xflow, Wise):** they are built for invoices paid by bank transfer. Flat fees of USD 12 to 19 per payment rule them out for 5 to 20 USD consumer top-ups; they suit only large B2B invoices or receiving merchant-of-record payouts.

##### 1.2 Merchants of record that pay out to an Indian company

A merchant of record (MoR) sells to the end customer in its own name, handles sales tax/VAT, fraud and chargebacks, and pays the Indian company. For Indian GST the company then makes **one B2B export of services to the MoR** (CA/lawyer to confirm invoicing and EDF treatment).

| MoR | Fee | Extras | Payout | India specifics | Status | Sources |
|---|---|---|---|---|---|---|
| **Paddle** | **5% + USD 0.50**, "all-inclusive" (tax, chargebacks, fraud) | Products **under USD 10 are not covered** by the standard rate: "contact for bespoke pricing" | Monthly: balance above threshold on the 1st is paid **by the 15th**; wire or Payoneer; **USD 100 default minimum**; "for certain countries, a USD 15 SWIFT fee may apply" | India not named on the help pages; INR not a payout currency per [S] | Open | [P] <https://www.paddle.com/pricing>, [P] <https://www.paddle.com/help/manage/get-paid/when-and-how-do-i-get-paid>, [S] <https://www.winvesta.in/blog/businesses/paddle-payouts-india-fees-timing-bank-options> |
| **Dodo Payments** | **4% + USD 0.40** (US cards); **+1.5%** non-US cards/APMs; **+0.5%** subscriptions and usage-based billing | Disputes **USD 30**; adaptive currency in 80+ currencies (customer pays 2-4% FX); Indian cards/UPI 4% + 15¢ | Bi-monthly (4th and 18th), USD 100 default minimum (USD 50 lowest); **USD 5 fee per payout under USD 1,000**; **USD 25 for USD SWIFT** to non-US businesses; USD/GBP/EUR wallets | **"Support for the INR native wallet and INR-denominated payouts has been discontinued."** PAN required for FIRA | Open | [P] <https://dodopayments.com/pricing>, [P] <https://docs.dodopayments.com/features/payouts/payout-structure> |
| **Lemon Squeezy** | 5% + 50¢ | — | Twice monthly | — | **"no longer accepting new sign-ups and will shut down on March 31, 2027"**; now sold through a Stripe company | [P] <https://www.lemonsqueezy.com/pricing> |
| **Polar** | Starter (free plan) **5% + 50¢**; Pro USD 20/mo 3.8% + 40¢; Growth USD 100/mo 3.6% + 35¢; Scale USD 400/mo 3.4% + 30¢ | **+1.5% non-US cards**; disputes **USD 15** | Through **Stripe Connect Express**: USD 2/month + 0.25% + USD 0.25 per payout + **1% cross-border conversion** (non-EU) | **India listed** as a payout country: "Connect Express payouts are available in every country listed above, even where Stripe Payments is invite-only" | Open | [P] <https://polar.sh/resources/pricing>, [P] <https://polar.sh/docs/merchant-of-record/supported-countries> |
| **Creem** | **3.9% + 40¢** | "No international card fees"; MoR handles refunds and chargebacks | 1st and 15th of each month; bank or USDC | INR payout not confirmed; payout fees not published | Open (Estonian company, Armitage Labs OÜ) | [P] <https://www.creem.io/pricing> |

##### 1.3 Foreign parent or subsidiary with a normal Stripe account (brief)

- **Cost to start:** Stripe Atlas USD 500 one-time [P] <https://stripe.com/in/pricing>. Then a Delaware franchise tax, registered agent, US federal return (and, depending on ownership, Form 5472) every year [M]. A US account then pays ordinary US Stripe pricing (about 2.9% + 30¢ plus about 1.5% for international cards and 1% conversion) [M].
- **Indian company owning a foreign subsidiary (ODI):** governed by the FEMA (Overseas Investment) Rules and Regulations, 2022: investment through the AD bank, Form ODI, **Annual Performance Report** every year, financial commitment capped (400% of net worth) and a **two-layer limit on structures that invest back into India** [M]. CA/lawyer.
- **Transfer pricing:** every charge between the Indian company and its subsidiary (development fees, API usage, cost sharing) must be at arm's length, with an accountant's report each year (Form 3CEB under the old Act; new form under the 2025 Act) [M].
- **Place of effective management (POEM):** a foreign subsidiary whose key decisions are taken by founders sitting in India can be taxed as an Indian resident [M]. This is the trap that makes a "US entity run from India" less simple than it looks.
- **A foreign parent above the Indian company (a "flip")** brings LRS/ODI limits for the founders, FDI reporting for the Indian company, and has been reversed at high tax cost by several large Indian startups since 2024 ("reverse flips") [M].

##### 1.4 What reaches the bank: 5, 10 and 20 USD top-ups by a foreign card

USD-equivalent at the mid-market rate. "Cash" deducts the processor's fee **and** the 18% GST on it (the GST is creditable later). Assumptions: Indian PAs that do not publish an FX spread are shown with an assumed 0.5 to 1.5% bank spread; MoR payouts are assumed to arrive in USD (before the Indian bank converts or the money sits in a USD account); fixed payout fees (Paddle USD 15 SWIFT, Dodo USD 5/25, Polar USD 2/month) are spread over a month and ignored per transaction.

| Route | Deduction model | 5 USD | 10 USD | 20 USD |
|---|---|---|---|---|
| Stripe India, USD presentment | (4.3% + 2%) × 1.18 = 7.43% | **4.63** | **9.26** | **18.51** |
| Stripe India, INR presentment to foreign card | 3% × 1.18 = 3.54%; cardholder pays own bank's FX fee | 4.82 | 9.65 | 19.29 |
| Razorpay / PayU (3% + GST + assumed 0.5-1.5% spread) | 4.0-5.0% | 4.75-4.80 | 9.50-9.60 | 18.99-19.19 |
| Cashfree (2.99% + GST + assumed spread) | 4.0-5.0% | 4.75-4.80 | 9.50-9.60 | 19.00-19.19 |
| PayGlocal (2.75% + GST, "no FX markup") | 3.25% | **4.84** | **9.68** | **19.35** |
| PayPal (4.4% + 0.30, GST on fee assumed, 3% FX) | — | 4.25 | 8.85 | 18.05 |
| Paddle (5% + 0.50) | — | 4.25 (and < USD 10 needs bespoke pricing) | 9.00 | 18.50 |
| Dodo, US card (4% + 0.40) | — | 4.40 | 9.20 | 18.80 |
| Dodo, non-US card (5.5% + 0.40) | — | 4.33 | 9.05 | 18.50 |
| Polar Starter, US card, after Connect payout (0.25% + 1% FX) | — | 4.20 | 8.89 | 18.27 |
| Polar Starter, non-US card | — | 4.12 | 8.74 | 17.97 |
| Creem (3.9% + 0.40) | payout fees unknown | 4.41 | 9.21 | 18.82 |

Reading: on a 5 USD top-up, Indian aggregators keep about 95 to 97% and MoRs about 82 to 88%. The MoR gap closes at 20 USD (about 92 to 94%). The MoR price, however, **includes foreign VAT/sales-tax compliance** (topic 3c), which the Indian routes leave with the company.

---

#### 2. Reserve Bank of India rules

##### 2.1 (a) Prepaid Payment Instruments

Source: **Master Directions on Prepaid Payment Instruments**, 27 Aug 2021, "Updated as on September 30, 2026" [P] <https://www.rbi.org.in/Scripts/BS_ViewMasDirections.aspx?id=12156>. (The fetch tool limits verbatim quotes to short excerpts; the full sentences below marked "full text [M]" are from memory and match the excerpts read.)

- **Para 1.7:** "No entity can set up and operate payment systems for PPIs without prior approval / authorisation of RBI." [P]
- **Para 2.1, closed system PPIs:** "These PPIs are issued by an entity for facilitating the purchase of goods and services from that entity only…" [P excerpt]. Full text [M]: "…and do not permit cash withdrawal. As these instruments cannot be used for payments or settlement for third party services, the issuance and operation of such instruments are not classified as a payment system requiring approval / authorisation by RBI." The fetched summary confirmed both points: no cash withdrawal, no third-party use, and no authorisation needed.
- **Para 2.8, PPIs:** "Instruments that facilitate purchase of goods and services, financial services, remittance facilities, etc.…" [P]. Types: **(1) Small PPIs**, "issued by banks and non-banks after obtaining minimum details of the PPI holder", usable "at a group of clearly identified merchant locations / establishments…"; **(2) Full-KYC PPIs**, "issued … after completing Know Your Customer (KYC) of the PPI holder." [P]
- **"Semi-closed":** the term survives only in footnote 1 as an earlier classification ("This classification has since been modified") [P]. What used to be "semi-closed" is today a small or full-KYC PPI that needs authorisation.
- **Limits:** small PPIs ≤ ₹10,000 outstanding, ₹10,000 loading per month, ₹1,20,000 per year, no cash withdrawal or funds transfer (para 9.1); full-KYC PPIs ≤ ₹2,00,000 outstanding (para 9.2) [P].
- **What authorisation costs:** a non-bank issuer needs **₹5 crore net worth at application and ₹15 crore by the end of the third year** (para 4.5); PPIs are loaded **in INR only** (para 7.5); minimum validity one year, 45-day expiry warnings, and non-banks may not move expired balances to profit for at least three years (paras 13.1-13.3) [P].

**Application to the design**

| Design | Reading |
|---|---|
| Balance spendable only on the company's own services, never withdrawable, never transferable | Fits **para 2.1**: closed system, no RBI authorisation. Also fits the GST voucher analysis below. |
| Balance can pay **third-party sellers** on a marketplace (the seller is the legal supplier to the customer) | Falls outside para 2.1 ("cannot be used for payments or settlement for third party services"). It becomes a PPI needing **authorisation** (₹5-15 crore net worth, KYC, INR-only loading). Practically unworkable for a USD balance held by foreign users. |
| **Reseller of record**: the company buys each third-party tool use and resells it in its own name; the customer's contract, invoice and refund right are with the company only | The cautious view is that this **keeps the balance closed-system**, because the customer buys from "that entity only". It holds only if the substance matches: the company sets the price, carries the credit and refund risk, and the seller has no contract with the customer. RBI has not published guidance on this structure that I could find. **Lawyer must confirm**; this is the single most important legal question in the brief. |

##### 2.2 (b) Payment Aggregators

Source: **Master Direction on Regulation of Payment Aggregator (PA)**, 15 Sep 2025, "Updated as on November 11, 2026" [P] <https://www.rbi.org.in/Scripts/BS_ViewMasDirections.aspx?id=12896>.

- **Definitions (para 4):** PA = "an entity that facilitates aggregation of payments made by customers to the merchants"; PA-P (physical), PA-O (online), **PA-CB** = "PA that facilitates aggregation of cross-border payments for current account transactions". **Merchant (4(f))** = "an entity **or a marketplace** that sells goods, provides services, or offers investment products" (also covers exporters and overseas sellers). **Marketplace (4(e))** = an e-commerce entity providing an IT platform between buyers and sellers. [P]
- **Para 10(a):** "A PA shall aggregate funds only for the merchant with whom it has a contractual relationship." **10(b):** "A PA business shall not carry out marketplace business." **10(f):** refunds go to the original method of payment. **10(g):** a payment gateway that never handles funds is out of scope. [P]
- **Para 13(f):** "A PA shall ensure that a marketplace onboarded by it does not accept payments for a seller not onboarded" (on the marketplace). [P]
- **Escrow, Table 1:** escrow with a scheduled commercial bank; permitted debits include "Payments to onboarded merchants", refunds, payment to another PA/PA-CB in the flow, **"Payment to any other account (third party), on specific direction of a merchant"** (only for merchants above **₹40 lakh annual turnover** or **₹5 lakh export turnover**), and the PA's commission. Settlement timing is "as per the agreement between the PA and the merchant" and must be stated transparently. [P]
- **PA-CB (para 11):** inward and outward funds strictly separate ("No co-mingling … or netting off"); **₹25 lakh maximum per transaction**; foreign currency only through AD banks; **non-INR settlement only for Indian exporters directly onboarded by an inward PA-CB** (11(i)); the PA-CB gives the AD bank the documents to close EDPMS entries (11(h)). [P]
- **Small-merchant due diligence (13(b)):** a lighter process for merchants with turnover ≤ ₹40 lakh (or export turnover ≤ ₹5 lakh). [P]
- **Own sales:** there is **no licence requirement for a company that collects only for its own sales** through an authorised PA; it is simply a "merchant". [P reading]

**When does a marketplace operator need a licence?** The 2025 direction treats a marketplace as a **merchant onboarded by a PA**, and bars a PA from running a marketplace. It does not say in terms that a marketplace collecting for sellers must itself be authorised. The cautious reading, consistent with RBI's 2020 guidelines [M], is: a marketplace that **receives customers' money into its own account and later pays sellers** is aggregating payments and risks needing PA authorisation (₹15-25 crore net worth [M]). Safe options: (1) **reseller of record** (the company is the merchant; sellers are its suppliers, paid as vendors); or (2) **split settlement by a licensed PA** that pays each onboarded seller directly. Lawyer to confirm.

**Marketplace payout products**

| Product | Fee | Notes | Source |
|---|---|---|---|
| Razorpay Route | **0.25% + platform fees** per transaction | Sellers onboarded as linked accounts | [P] <https://razorpay.com/pricing/> |
| Cashfree Easy Split | **0.20% / 0.25%** platform fee (tier not specified) | "Automatically split commissions with vendors" | [P] <https://www.cashfree.com/payment-gateway-charges/> |
| Stripe Connect (India platforms) | US/global pricing n/a; India: "new connected accounts will also be supported by invite only" | | [S] <https://www.medianama.com/2024/06/223-stripe-invite-only-services-in-india-temporarily-citing-regulations/> |

These products pay **Indian** sellers in INR. Paying **foreign** sellers is an outward remittance (import of services by the company in a reseller model; or outward PA-CB flow); see 3(d).

##### 2.3 (c) Recurring and automatic payments

Source: **Digital Payments – E-mandate Framework, 2026**, 21 Apr 2026, effective immediately [P] <https://www.rbi.org.in/Scripts/BS_ViewMasDirections.aspx?id=13374>.

- **Scope (para 2):** recurring transactions "domestic or cross-border, using cards / PPI / UPI" (it binds Indian issuers and system participants).
- **Limits without additional factor of authentication (para 8):** "All recurring transactions may be authorised without AFA **up to ₹15,000/- per transaction**"; **₹1,00,000** for insurance premiums, mutual-fund subscriptions and credit-card bill payments. Not for software or AI services.
- **Pre-debit notification (para 6):** at least **24 hours before** each debit, giving merchant name, amount, date/time, mandate reference and reason; the customer can opt out of that debit or the whole mandate. **Only FASTag and NCMC auto-replenishment are exempt** (6(d)).
- **Variable amounts (4(c)):** allowed, "subject to the overall cap"; the customer may set a maximum.
- **No charge to the customer** for the e-mandate facility (10(a)).
- **Authentication Directions, 2025** [P] <https://www.rbi.org.in/Scripts/BS_ViewMasDirections.aspx?id=12898>: compliance by 1 Apr 2026; recurring debits after the first are exempt from AFA under the e-mandate framework; Indian issuers must authenticate cross-border card-not-present transactions when an overseas merchant asks (by 1 Oct 2026).
- **Card-based transaction Directions, 2026** [P] <https://www.rbi.org.in/Scripts/BS_ViewMasDirections.aspx?id=13760>: no one other than issuers and networks may store actual card data (para N(a)); token requestors may not store PANs (H(c)); Indian-issued cards start with international and card-not-present use switched off until the holder enables it (para G). Whether N(a) reaches cards **issued abroad** is not stated.

**"Recharge automatically when my balance is low"**
- **Indian cardholders/UPI:** an instant low-balance top-up does not fit. Each debit needs a 24-hour notice with the amount and date, and the exemption exists only for FASTag/NCMC. Workable patterns: (1) warn the customer when the balance is forecast to run out and schedule the debit 24+ hours later; (2) a fixed scheduled top-up (monthly); (3) an on-the-spot customer-authenticated payment. Keep each debit ≤ ₹15,000. Cautious reading; CA/lawyer.
- **Foreign cardholders:** the e-mandate framework binds Indian issuers; a card issued abroad follows its own issuer's and region's rules (for example EU strong customer authentication with merchant-initiated-transaction exemptions) [M]. Stripe India still forces **3DS on the first payment** of a new recurring arrangement for Indian accounts created after 28 Jul 2021; "Subsequent payments will not require 3DS" [P].

##### 2.4 (d) Foreign exchange

| Point | Rule | Source |
|---|---|---|
| Realisation of services export proceeds | **9 months from the date of invoice** (12 months if invoiced/settled in INR); AD bank may extend. In force **1 Oct 2026** under the FEMA (Export and Import of Goods and Services) Regulations, 2026 (amendment of 22/24 Sep 2026 cut 15→9 and 18→12 months). Before that the old Master Direction said 9 months from export, with a 15-month window between Nov 2025 and mid-2026 per its footnotes. | [P] <https://www.rbi.org.in/Scripts/BS_FemaNotifications.aspx?Id=13277>, [P] <https://www.rbi.org.in/Scripts/BS_FemaNotifications.aspx?Id=13714>, [P] <https://www.rbi.org.in/Scripts/BS_ViewMasDirections.aspx?id=10395> |
| Export declaration for services | EDF within 30 days of the end of the invoice month; **deemed filed** for non-individuals when the bank receives payment information and **the inward remittance is ≤ ₹10 lakh** (2nd amendment, 2 Nov 2026, effective 1 Oct 2026). A MoR payout above ₹10 lakh needs a real EDF. | [P] <https://www.rbi.org.in/Scripts/BS_FemaNotifications.aspx?Id=13750> |
| Purpose codes | RBI list as offered by Stripe: **P0802** software consultancy/implementation, **P0803** database or data processing charges, **P0806** other information services, **P0807** off-site software exports. An AI API resold per use is closest to P0803 or P0807; CA to pick. | [P] <https://docs.stripe.com/india-accept-international-payments> |
| EEFC account | Exporters may credit **100%** of foreign-exchange earnings; non-interest-bearing current account; per the Master Direction (A.6(iv)(a)) accruals must be converted to INR **by the last day of the following month after approved utilisation or forward commitments**, so USD can be held briefly to pay USD bills, not stockpiled. | [P] <https://www.rbi.org.in/Scripts/BS_ViewMasDirections.aspx?id=10395> |
| Foreign-currency account abroad / in GIFT City | **New (Oct 2025):** exporters "may open, hold and maintain a Foreign Currency Account with a bank outside India" for export proceeds; funds "may be utilised by the exporter for paying for its imports into India"; repatriate by **end of next month** (or **3 months** in an IFSC). Whether "imports" includes imported services like API bills: **CA/lawyer**. | [P] <https://www.rbi.org.in/Scripts/BS_FemaNotifications.aspx?Id=12916> |
| Set-off | AD bank may allow set-off of export receivables against import payables with the same overseas counterparty or its group (Reg. 7, 2026 regs). Useful only if a vendor is also a customer. | [P] Id=13277 |
| Import of services paperwork | IDPMS entry for service imports only where invoice/contract value **> ₹10 lakh** (non-individuals) (2nd amendment). | [P] Id=13750 |
| Paying foreign vendors: card vs wire | Wire through the AD bank: bank asks for invoice, purpose code and **Form 15CA** (with **15CB** from a CA for taxable payments above ₹5 lakh a year, under Rule 37BB of the 1961 Rules; the 2025 Act renumbered the forms). Corporate card: no 15CA collected in practice, but the **withholding obligation still exists** if the payment is taxable in India (topic 3b). | [M]; CA |

---

#### 3. Tax

##### 3.1 (a) GST on sales

| Point | Rule | Source |
|---|---|---|
| **Export of services** (IGST Act s.2(6)) | All of: supplier in India; recipient outside India; place of supply outside India; **payment received in convertible foreign exchange** (or INR where RBI permits); supplier and recipient not merely establishments of one person. Zero-rated under s.16; supply **under a Letter of Undertaking (LUT, Form GST RFD-11, Rule 96A) without IGST**, or with IGST and refund. Invoices must carry the export legend. | [M] statute text stable since 2017; CA |
| **Place of supply, online services to foreign consumers** | Online information and database access or retrieval (OIDAR) services to a non-taxable online recipient: **location of the recipient** (IGST s.13(12)); B2B: location of recipient (s.13(2)). Both → outside India → export, if paid in foreign exchange. | [M] |
| **Intermediary trap (marketplace commissions)** | IGST s.13(8)(b) (place of supply of intermediary services = supplier's location) **omitted by s.157 Finance Act 2026, effective 30 Mar 2026** (assent). A commission earned as agent for foreign parties now follows s.13(2) and can be an export. | [S] <https://www.grantthornton.in/insights/articles/gst-on-intermediary-services/> (4 Apr 2026) |
| **Indian customers** | GST **18%** on the service; for an unregistered (consumer) buyer, price display should be tax-inclusive (see 5 and 6). | [M] |
| **When tax is due on a top-up** | Services: time of supply = earlier of invoice or **receipt of payment** (CGST s.13(2)), so **an advance for services is taxed on receipt** (the advance-payment relief exists only for goods). **Vouchers:** CBIC Circular 243/37/2024-GST (31 Dec 2024): "the transactions in voucher themselves cannot be considered either as a supply of goods or as a supply of services. However, supply of underlying goods and/or services, for which vouchers are used as consideration … may be taxable"; **breakage is not taxable** (para 6.2). The voucher time-of-supply rules (CGST s.12(4), 13(4)) were **omitted from 1 Oct 2025** (Finance Act 2025 ss.122-123; Notification 16/2025-CT of 17 Sep 2025). | [P] Circular text: <https://gstcouncil.gov.in/sites/default/files/2025-01/circular-no-243-2024.pdf>; [S] notification: <https://taxo.online/latest-news/18-09-2025-cbic-notifies-1st-october-2025-as-effective-date-for-key-gst-provisions-of-finance-act-2025/> |
| **Which applies to a credit balance?** | A "voucher" is an instrument the supplier must accept as consideration where the supply or supplier is indicated "in related documentation, including the terms and conditions" (s.2(118), quoted in the circular). A credit balance fits the words. But a top-up of a balance spendable only on the seller's own metered service also looks like an **advance**. **Cautious reading: treat every Indian top-up as an advance, pay GST when the money arrives, issue a receipt voucher (Rule 50) and a refund voucher (Rule 51) if refunded.** The voucher reading (GST at consumption, none on breakage) saves cash-flow but needs a CA's written view. For export top-ups the difference is small (zero-rated under LUT either way). | CA |
| **Documents per top-up** | Receipt voucher for an advance (Rule 50) or tax invoice (Rule 46); the ₹200 consolidated-daily-invoice relief for unregistered buyers does not cover ₹400+ top-ups [M]. | [M] |
| **E-invoicing** | Mandatory for B2B and export invoices once aggregate turnover exceeds **₹5 crore** (from 1 Aug 2023); B2C invoices excluded. | [M]; CA |

##### 3.2 (b) GST and income tax on costs

- **Reverse charge on imported API and cloud services:** a registered Indian business buying services from a supplier outside India pays **IGST 18% under reverse charge** (IGST s.5(3), Notification 10/2017-IGST (Rate)) [M]. The credit is available, but RCM tax must be **paid in cash** first. Give foreign vendors the **GSTIN** so they do not charge Indian OIDAR GST, which would not appear as claimable credit [M].
- **Recoverable for an exporter?** Yes in principle: accumulated input tax credit on zero-rated (LUT) supplies is refundable (IGST s.16(3), CGST s.54(3), Rule 89(4)) [M]. In practice this is a **working-capital drag of about 18% of vendor costs** until each refund is processed. Ask the CA whether exporting **with IGST paid from credit and then refunded** shortens the cycle.
- **Withholding (old s.195, now Income-tax Act 2025 s.393(2), serial 17 [S]):** payments to non-residents are subject to TDS if the sum is chargeable to tax in India.
  - **Engineering Analysis Centre of Excellence v CIT** (Supreme Court, 2 Mar 2021): payments for software licences/resale are **not royalty** under the treaties, so no TDS [M].
  - API and SaaS access is usually argued to be **neither royalty nor fees for technical services** under treaties (no transfer of copyright; no "make available" under the India-US treaty), but domestic law defines royalty widely and this is litigated case by case [M].
  - Treaty relief needs the vendor's **tax residency certificate, Form 10F** and a no-PE declaration [M]. Many card payments to large AI vendors happen with no TDS; that is a risk, not a rule.
- **Equalisation levy:** 2% levy on e-commerce supplies **ended for consideration from 1 Aug 2024**; 6% levy on online advertising **abolished from 1 Apr 2025** (Finance Act 2025) [S] <https://digitalpolicyalert.org/event/28853>, <https://www.business-standard.com/industry/news/india-equalisation-levy-removed-tax-impact-2025-125040100810_1.html>. Side effect [M]: the s.10(50) exemption that kept levy-covered income out of income tax also falls away, so the royalty/FTS question on payments to foreign platforms matters again.
- **New Act mapping** [S] <https://myfinancialadvisory.com/blog/tds-section-393-crosswalk-old-new>, <https://shahiandco.in/blog-tds-new-income-tax-act-2025.html>: s.195 → s.393(2) Sl.17; s.194-O → s.393(1) Sl.8(v) at 0.1%; returns now use payment codes (194-O = 1035). Check the Act text before filing.

##### 3.3 (c) Indirect tax abroad on direct sales to consumers

| Jurisdiction | Rule for a non-resident selling digital services to consumers | Source |
|---|---|---|
| **EU** | VAT due at the customer's rate from the **first euro**: the EUR 10,000 threshold is only for suppliers established in a single Member State, and those established outside the EU "cannot make use of the threshold". **Non-Union OSS**: register in one Member State, quarterly returns. | [P] <https://vat-one-stop-shop.ec.europa.eu/one-stop-shop_en> |
| **UK** | Non-established taxable persons must register "regardless of taxable turnover" (the £90,000 threshold does not apply). Location evidence: billing address, IP address, bank details. | [P] <https://www.gov.uk/vat-registration/when-to-register>, <https://www.gov.uk/guidance/the-vat-rules-if-you-supply-digital-services-to-private-consumers> |
| **US states** | Economic nexus mostly **USD 100,000** sales (some states also 200 transactions; CA, NY, TX USD 500,000; Illinois dropped the transaction test 1 Jan 2026, Kentucky 1 Aug 2026). **SaaS taxability varies by state** (e.g. taxable in NY, partly in TX; not in CA) and prepaid credits are taxed when the taxable service is delivered in most analyses [M]. | [S] <https://www.salestaxinstitute.com/resources/economic-nexus-state-guide> (as of 1 Aug 2026) |
| **Canada** | Simplified GST/HST registration once sales to Canadian consumers exceed **CAD 30,000** in 12 months. | [S] search summary; CRA page 404 on fetch: <https://www.canada.ca/en/revenue-agency/services/tax/businesses/topics/gst-hst-businesses/digital-economy-gsthst/register-get-ready.html> |
| **Australia** | GST registration at **AUD 75,000** of Australian sales; simplified registration. | [S]; ato.gov.au 403 |
| **Singapore** | Overseas vendor registration if global turnover **> SGD 1m** and B2C digital sales to Singapore **> SGD 100,000**. | [S] <https://www.avalara.com/vatlive/en/global-vat-gst-on-e-services.html> |
| **Japan** | Foreign B2C electronic-service providers taxable under JCT; registration relevant above **JPY 10m** of Japanese taxable sales. | [S]; verify with the National Tax Agency |

**What very small sellers do in practice:** charge tax-exclusive prices, ignore the long tail until a threshold bites, and either register in the EU non-Union OSS and UK from day one (because there is no threshold) or **sell through a MoR**. A MoR takes registration, rate lookup, collection, filing, location evidence, and audit exposure off the company's hands in every country, plus chargebacks [P Paddle page]. This is the main thing the 5% + 50¢ buys.

##### 3.4 (d) Marketplace taxes

- **GST TCS by e-commerce operators (CGST s.52):** an operator that collects consideration for supplies **made by other suppliers through it** must collect TCS, now **0.5%** (0.25% CGST + 0.25% SGST, or 0.5% IGST) from 10 Jul 2024, and register even below the threshold [M].
- **Income-tax s.194-O (now s.393(1) Sl.8(v)):** 0.1% on gross sales of **resident** e-commerce participants [S]. Does not apply to non-resident sellers [M].
- **Does a resale structure avoid operator status?** Yes, if the company is the supplier (buys and resells): the third-party seller supplies the company, not the customer, so there is no "supply through the operator" by another supplier for s.52, and no e-commerce participant sale for s.194-O [M]. The company then deals with: RCM IGST on what it buys from foreign sellers, TDS under s.393(2) on what it pays them, and normal GST on Indian sellers' invoices. CA to confirm.
- **Payouts to foreign tool sellers (reseller model):** treat as import of services. RCM IGST 18% (creditable); TDS under s.393(2) unless treaty relief documents are on file (TRC, Form 10F, no-PE); Form 15CA/15CB equivalent for wires; IDPMS entry only above ₹10 lakh per invoice/contract [P Id=13750]. A W-8BEN-style onboarding form with tax residency fields is the practical minimum [M].
- **Agency model instead:** the company earns a commission (now exportable after 30 Mar 2026 if the principal is abroad and paid in foreign exchange), but becomes an e-commerce operator for Indian sellers (TCS, 194-O) and its balance would pay third parties (PPI problem in 2.1).

---

#### 4. FX economics of reselling USD-priced usage from India

##### 4.1 Component costs

| Leg | Typical cost | Source / basis |
|---|---|---|
| Inbound, Stripe India USD presentment | **2%** conversion (explicit) + 4.3% fee | [P] Stripe |
| Inbound, Indian PA settling INR | Processing bank's rate; spread **not published** (assume 0.5-1.5%) | [P] Razorpay docs say bank rate; spread [M] |
| Inbound, PayPal | **3%** above base rate | [S] citing PayPal |
| Inbound, PayGlocal / Skydo / Wise | "No FX markup" / mid-market | [P] |
| Inbound, MoR payout in USD to an EEFC or foreign-currency account | No conversion; SWIFT USD 15-25 per payout | [P] Paddle, Dodo |
| Outbound, Indian corporate card billed in INR | **Foreign currency markup ~1.5-3.5%** + 18% GST on the markup (creditable) | [M]; HDFC page timed out |
| Outbound, wire from INR | Bank spread ~0.25-1% + SWIFT charges + GST on currency conversion (18% on a deemed value of 1% for the first ₹1 lakh, min ₹250, so about 0.18%) | [M] Rule 32(2)(b) CGST Rules |
| Outbound, wire from EEFC / foreign-currency account | SWIFT charges only | [M] |

**Round trip (USD in → INR → USD out):** Stripe India 2% + card 3.5% ≈ **5.5-6%** of the cost base; Indian PA (~1%) + bulk wire (~0.75%) ≈ **1.5-2%**; USD kept in USD (MoR payout → EEFC or foreign-currency account → wire to vendor) ≈ **0.2-0.5%** plus fixed SWIFT fees. **Ways to avoid it:** take payouts in USD (MoR, or PA-CB non-INR settlement which para 11(i) allows for Indian exporters directly onboarded by an inward PA-CB, if a PA offers it [P]); hold them in EEFC (convert within roughly one month after use) or in a foreign-currency account abroad/IFSC (Oct 2025 rule); pay vendors by wire or a USD-funded card rather than an INR card; batch vendor top-ups monthly.

##### 4.2 What is left of a 5 USD top-up

Vendor cost = 5 / (1 + markup). GST on fees is treated as recovered (it is creditable, but locks cash), and the 18% RCM on vendor bills is ignored for the same reason, though it is a real cash-flow cost. Not counted: foreign VAT/sales tax (only MoR routes include it), refunds, fraud, infrastructure.

| Inbound / outbound route | Net in | Markup 10% (cost 4.55) | Markup 20% (cost 4.17) | Markup 30% (cost 3.85) |
|---|---|---|---|---|
| Stripe India USD (6.3%) / INR corporate card (3.5%) | 4.69 | **-0.02 (loss)** | 0.37 (7.5%) | 0.70 (14.1%) |
| Indian PA ~3% + ~1% FX / bulk INR→USD wire (0.75%) | 4.80 | 0.22 (4.4%) | 0.60 (12.0%) | 0.93 (18.5%) |
| PayGlocal 2.75% / bulk wire 0.75% | 4.86 | 0.28 (5.7%) | 0.66 (13.2%) | 0.99 (19.7%) |
| Dodo MoR, US card (12%) / wire from USD account (0.2%) | 4.40 | **-0.15 (loss)** | 0.23 (4.5%) | 0.55 (10.9%) |
| Paddle MoR (15%) / wire from USD account | 4.25 | **-0.30 (loss)** | 0.08 (1.5%) | 0.40 (7.9%) |

Percentages are of the 5 USD top-up. At 20 USD the fixed 40-50¢ MoR fee shrinks to 2-2.5%, and the MoR rows improve by roughly 9 to 10 points.

**Reading:** with a 5 USD minimum, a 10% markup loses money on Stripe India and on every MoR; 20% works only through an Indian aggregator with cheap FX; 30% leaves 8-20% depending on the route. The direct Indian routes also still owe foreign VAT/sales tax where thresholds are met (from the first euro in the EU and first pound in the UK), which can be 20% of the price if prices are tax-inclusive. Raising the minimum top-up, or pricing top-ups tax-exclusive with a visible processing charge, moves these numbers more than choosing between aggregators.

---

#### 5. Selling inside India in INR

| Item | Fact | Source |
|---|---|---|
| Domestic cards | Razorpay **2%** (corporate cards 2.15%); Cashfree **1.95%**; PayU **2%**; Stripe India **2%**; all + GST | [P] pricing pages above |
| UPI MDR | Zero MDR for UPI P2M **up to ₹2,000**; from **15 Oct 2026** 0.4% MDR on P2M above ₹2,000, capped at ₹300 (announced 14-15 Sep 2026). Whether it applies to online aggregator flows: not stated in the article. | [S] <https://www.businesstoday.in/personal-finance/story/upi-payments-to-remain-free-for-p2p-transactions-0-4-mdr-applicable-only-on-merchant-payments-above-rs2000-555715-2026-09-15> |
| Aggregator fees on UPI anyway | Razorpay pricing lists UPI as "Zero MDR — 2% platform fee applies"; Cashfree "as per the applicable law"; PayU "varies by business type". Ask for a written UPI rate. | [P] |
| UPI AutoPay / e-mandates | ≤ ₹15,000 per debit without AFA; 24-hour pre-debit notice; variable amounts allowed under a cap. Cashfree UPI Autopay: ₹7.5 + ₹7.5 per mandate; per debit ₹7.5 + ₹5 below ₹1,000 (about 2.8% on a ₹450 debit). Razorpay card subscriptions 0.9% + platform fee; UPI/NACH "on request". | [P] RBI e-mandate framework; [P] Cashfree, Razorpay |
| Is ₹400-450 a sensible minimum? | Yes for UPI (no MDR below ₹2,000; card fee about ₹9 at 2%). For auto top-up by UPI AutoPay the fixed ₹12.5 per debit is 2.8% at ₹450, so a ₹500-1,000 minimum for automatic top-ups is cheaper. | computed |
| GST-inclusive pricing | Show consumers the **all-in price including 18% GST**; the Central Consumer Protection Authority's Guidelines for Prevention and Regulation of Dark Patterns (30 Nov 2023) list **drip pricing** (charges revealed late) as a dark pattern [M]. Business buyers with a GSTIN need a tax invoice showing GST to claim credit. | [M] |

---

#### 6. Consumer, prepaid and data law

##### 6.1 Consumer Protection (E-Commerce) Rules, 2020 (notified 23 Jul 2020)
- Apply to e-commerce entities, **including those outside India systematically offering goods or services to consumers in India** [M, rule 2].
- Display return, refund, exchange, cancellation and grievance information and payment methods; appoint a **grievance officer** who acknowledges complaints within **48 hours** and resolves them within **one month** [S] <https://www.legal500.com/intelligence/india/consumer-protection/e-commerce-rules-2020>, <https://www.lkslaw.com/insights/news/e-commerce-consumer-protection-e-commerce-rules-2020-notified>.
- No cancellation charge unless the entity bears similar charges when it cancels; refunds within a reasonable period [M, rule 4].
- Marketplace entities must obtain seller undertakings and show seller details [S].

##### 6.2 Refunding unspent balance and expiry
- **No Indian statute sets refund or expiry rules for a closed-system balance** (the PPI expiry rules in 2.1 bind authorised PPIs only) [P reading of PPI MD]. Use the PPI rules as the benchmark of "fair": at least 12 months' validity from last top-up, warnings before expiry, refund of unspent balance on account closure. Under GST, breakage of a voucher is not taxable (Circular 243, para 6.2) [P]; if instead top-ups are treated as advances, refunds need refund vouchers and GST adjustments [M].
- Foreign consumers: their own law applies (e.g. EU 14-day withdrawal right for digital services, lost only with express consent to immediate performance [M]).

##### 6.3 Digital Personal Data Protection Act, 2023 and Rules, 2025
- Rules notified **13 Nov 2025** (PIB says 14 Nov). **Phase I** 13 Nov 2025 (Board, definitions); **Phase II** 13 Nov 2026 (consent managers); **Phase III 13 May 2027**: notice and consent, fiduciary obligations, children's data, rights, breach duties, cross-border transfer requirements. [S] <https://www.legal500.com/intelligence/india/privacy/update-%E2%80%93-india%27s-digital-personal-data-protection-framework-comes-into-effect>
- **Breach:** notify the Board and affected people without delay; detailed report **within 72 hours**; separately report cyber incidents to CERT-In within 6 hours [S].
- **Cross-border:** permitted except to countries the government restricts (none notified that I found [M]); the government may require certain data of significant data fiduciaries to stay in India and may require disclosure to foreign states [S].
- **Logs:** a one-year minimum retention of personal data, traffic data and processing logs for specified government purposes [S].
- **Gateway processing prompts and third-party account data (Gmail and similar):** for its own users the company is a **data fiduciary** (notice, specific consent per purpose, withdrawal as easy as giving consent, security safeguards, erasure when purpose ends). Data pulled from a user's Gmail also contains **other people's** personal data; consent of the account holder is the practical basis, plus minimisation and short retention [M]. Section 17(1)(d) exempts most obligations for processing **data of persons outside India** under a contract with a person outside India [M]; foreign users' data is then governed mainly by GDPR/UK GDPR/US state laws. Google's own API user-data policy and security assessment apply to Gmail scopes (not India-specific) [M]. Until Phase III, the IT Act s.43A and the 2011 SPDI Rules remain the operative Indian standard [M].

##### 6.4 CERT-In Directions of 28 Apr 2022 (IT Act s.70B(6))
- Apply to "service providers, intermediaries, data centres, body corporate and Government organisations": a private limited company running a gateway is a body corporate. [P] <https://www.cert-in.org.in/PDF/CERT-In_Directions_70B_28.04.2022.pdf>
- **(i)** sync clocks to NIC/NPL NTP servers; **(ii)** report listed cyber incidents **within 6 hours**; **(iv)** "enable logs of all their ICT systems and maintain them securely for a **rolling period of 180 days** and the same shall be maintained **within the Indian jurisdiction**." [P]
- **(v)** "Data Centres, Virtual Private Server (VPS) providers, **Cloud Service providers** and VPN Service providers" must register and keep **for 5 years** validated subscriber names, hire periods, IPs, email/IP at sign-up, purpose, address, ownership pattern [P]. **Relevant to the later plan to resell cloud compute:** reselling sandboxes/VMs could make the company a cloud or VPS provider under this clause. Lawyer.

---

#### 7. Precedents: how India-founded dev-tool and AI-infra companies are structured

Few primary statements could be fetched this session; treat this section as leads.

| Company | Structure (public statement where found) | Marker |
|---|---|---|
| Zoho | Indian parent **Zoho Corporation Private Limited** contracts with customers in India; "IF YOU ARE NOT BASED IN INDIA, OUR GLOBAL TERMS OF SERVICE WILL APPLY" (separate global entities) | [P] <https://www.zoho.com/terms.html> |
| Postman | US parent (footer "© 2026 Postman, Inc.") | [P] footer only, <https://www.postman.com/legal/terms/> |
| Freshworks | Delaware parent, Nasdaq-listed since 2021, Indian operating subsidiary | [M] |
| BrowserStack | Contracting entity not named on its terms page | [P] <https://www.browserstack.com/terms> |
| Razorpay, Groww, PhonePe, Zepto | Moved holding companies back to India ("reverse flips") in 2023-2025 to list in India, at a tax cost | [M] |
| Dodo Payments | India-founded merchant of record now serving Indian sellers abroad (its own INR payouts discontinued) | [P] docs; founding [M] |

Pattern [M]: companies selling mainly to US enterprises historically flipped to a Delaware parent; small API businesses increasingly use a MoR (Paddle, Dodo) from an Indian entity; companies planning an Indian listing stay or return Indian.

---

#### (i) What I could not verify

1. Stripe India's dispute fee; Razorpay's, Cashfree's and PayU's card conversion spread and dispute fees (not published).
2. PayPal India fees from PayPal itself (403); figures come from a secondary site citing PayPal on 18 Nov 2026.
3. Whether Paddle and Creem pay out to Indian bank accounts without restriction and at what wire cost (India not named on Paddle's help pages).
4. Full verbatim text of PPI MD para 2.1 (tool returns short excerpts; the meaning was confirmed).
5. Whether a "reseller of record" marketplace keeps a balance closed-system: no RBI guidance found.
6. Whether the RBI card-data storage rule (Card-based Directions 2026, para N(a)) and tokenisation apply to cards issued abroad.
7. Whether "imports" in the Oct 2025 foreign-currency-account rule covers imported **services** (API and cloud bills).
8. GST: statutory text of IGST s.2(6), s.13(12), RCM notification, e-invoice threshold, s.52 TCS rate and Rule 46/50 details were not re-read this session [M].
9. Income-tax Act 2025 section and form numbers (s.393 tables, 15CA/15CB successors): secondary sources only.
10. Canada and Australia primary pages (404/403); Japan and Singapore from aggregators.
11. Whether the Oct 2026 UPI MDR applies to online aggregator transactions; NPCI's own page did not render.
12. DPDP Rule 15 text; the s.17(1)(d) non-resident exemption wording.
13. Indian corporate-card forex markups (bank page timed out).

#### (ii) Five questions to put to the CA or lawyer first

1. **Closed-system status.** If we sell every third-party tool use as our own supply (reseller of record: our price, our invoice, our refund liability, sellers paid as our vendors), is the prepaid balance a closed-system PPI under para 2.1 of the PPI Master Directions, and do we stay a plain merchant under the 2025 PA Master Direction? What facts would make RBI see it as a PPI or as payment aggregation for sellers?
2. **GST timing and credits.** For Indian customers, is a top-up an advance (GST at receipt) or a voucher under s.2(118) and Circular 243 (GST on consumption, none on breakage) after the 1 Oct 2025 deletion of s.13(4)? For foreign customers, confirm export status under LUT, the purpose code and invoice format, and the fastest way to recover the 18% reverse-charge GST we will pay on imported API and cloud bills.
3. **Withholding on foreign vendors and sellers.** Under the Income-tax Act 2025 (s.393(2)), must we deduct tax on payments to foreign LLM/API/cloud vendors and to foreign marketplace sellers, what treaty documents do we collect, and which 15CA/15CB-successor forms apply to card versus wire payments?
4. **Holding USD.** Can we receive USD (from a merchant of record or a PA-CB with non-INR settlement) into an EEFC account or the new foreign-currency account abroad / in GIFT City, and pay USD vendor bills (imports of services) from it without converting twice? What are the EDF, EDPMS and 9-month realisation duties for thousands of small card receipts and for monthly MoR payouts above ₹10 lakh?
5. **Route and foreign tax exposure.** Comparing (a) direct sales via an Indian aggregator with our own EU OSS/UK VAT/US state registrations, (b) a merchant of record, and (c) a US subsidiary with ordinary Stripe: which minimises total cost and risk at our size, including ODI reporting, transfer pricing and the place-of-effective-management risk for a subsidiary run from India?

## Notes J. Tool and API marketplaces

### J. Tool and API marketplaces: how they work commercially, and build or partner

Research date: 2026-12-14. Web only; no code repository read. "Seen 2026-12-14" means the figure was on the page that day and the page carried no date of its own. Anything marked **(unverified, from memory)** did not come from a page fetched today. Two limits shaped this file: the shared web-search budget ran out twice, so many items come from fetching vendors' own pages directly; and several pages refused automated access (listed at the end).

---

#### 0. The short version

1. **Two commercial shapes dominate.** *Resellers* buy a supplier's output on their own keys and resell it from the buyer's prepaid balance: OpenRouter, Hugging Face Inference Providers, treg.to, Poe, and Replicate's proprietary models. Most charge 0% markup and earn on a buyer-side fee or on vendor volume discounts. *Agent marketplaces* collect money for the seller and pay it out: Apify, RapidAPI, Atlassian, the cloud marketplaces and Shopify. Their cut ranges from 1.5% (big cloud private deals) to 25% (RapidAPI).
2. **For a small team in India, the agent shape is mostly closed.** In India, holding money for other merchants is payment aggregation. That needs RBI authorisation with ₹15 crore net worth at application. Stripe's cross-border Connect payouts and Global Payouts are not offered to India-based platforms. Razorpay Route is a domestic split product with turnover proofs. The workable shape is the **reseller** shape: buy from the seller, resell under the platform's own price, and pay sellers as ordinary vendors in monthly batches.
3. **Per-call cuts work only as ledger entries.** Nobody settles a $0.01 call as its own payment. Card tokens have a $0.50 floor. Stripe settles in whole cents. The Coinbase x402 facilitator charges $0.001 per on-chain transaction, which is 10% of a 1-cent call. So every marketplace meters in micro-dollars against a prepaid balance and settles in batches with a payout minimum ($10 to $500).
4. **The existing registry (treg.to) already allows this.** Its terms allow "using the hosted treg.to API inside your own product — with your own billing layer". It also has per-customer usage tags and tag budgets. Its API lists "Publish Hub Tool", "Set Hub Tool Price" and per-tool "earnings" endpoints, so third-party selling may already exist on treg's side. Its seller and payout terms are not published, and it promises no uptime.
5. **Agent-native rails (x402, Stripe MPP, AWS AgentCore payments) are real but small and noisy.** TRM Labs screened about half of x402's $52.7M settled volume out as non-commerce. It estimates agent spend at roughly $5,000 to $11,000 a month. A prepaid-balance platform can use these rails as a buyer today, paying sellers from its own wallet. Using them as the payout backend for its own marketplace is a poorer fit, mainly because of crypto custody and India's tax rules on virtual digital assets.

---

#### 1. Comparison of marketplaces that sell metered tools, APIs, agents or models

##### 1a. Tool, API and agent marketplaces

| Marketplace | Who prices, unit | Platform take | Seller of record to buyer | Payout method, minimum, schedule | Refunds, failed calls | Seller vetting | Published scale |
|---|---|---|---|---|---|---|---|
| **Apify Store** | The developer sets prices. The unit is pay per event (PPE): any event the Actor code charges, such as a result or a start. There is also "pay per usage", where the developer earns nothing. Rental Actors were retired on 1 Oct 2026 ([imisofts, secondary](https://imisofts.com/blog/apify-rental-actors-retired/)). | **20%** of revenue. The developer gets `0.8 × revenue − platform costs`. Only paid-plan users count, and the developer bears compute ([PPE docs](https://docs.apify.com/platform/actors/publishing/monetize/pay-per-event), [monetize docs](https://docs.apify.com/platform/actors/publishing/monetize), seen 2026-12-14). | The creator. The terms say the contract for using an Actor is "established between you and the User", and Apify is not a party ([Store Publishing Terms §4.1, updated 15 Sep 2026](https://docs.apify.com/legal/store-publishing-terms-and-conditions)). | **$20 via PayPal, $100 for other methods**. Amounts below roll over and are forfeited after 12 months under the minimum or 12 months of failed KYC (§10.3.2, §10.1.6). Invoice on the 11th of the next month, auto-approved on the 14th ([seller's account, Nov 2026](https://dev.to/fade97/three-months-of-selling-scrapers-on-the-apify-store-with-the-real-numbers-5fd0)). | Users set a maximum cost per run, and the platform aborts at the cap. Payout stops while an Actor is "Faulty" (§10.2.2). Clawback for fraudulent user payments (§10.4.4). Price increases: one a month, effective after 14 days (§9.4). | KYC before payout. Faulty Actors are marked under maintenance, then deprecated, then removed after 30 days (§7.1). Apify may block Actors that route payment around it (§10.4.1). | $2M "paid out last month", 10,100 community developers, 158,009 Actors ([apify.com/partners/actor-developers](https://apify.com/partners/actor-developers), seen 2026-12-14). Press figures: 100,000 Actors by 4,500 developers in Oct 2026, and creators earning "over US$1.7 million a month" ([Sulat news, 14 Nov 2026](https://news.sulat.com/2026/11/14/apify-marketplace-breach/)). |
| **RapidAPI hub** (owner: **Nokia**, which bought Rapid's technology and R&D unit on 13 Nov 2024; [Nokia release](https://www.nokia.com/about-us/news/releases/2024/11/13/nokia-acquires-rapid-technology-and-rd-unit-to-strengthen-development-of-network-api-solutions-and-ecosystem/)) | The provider sets plans: subscription tiers with quotas and overage, plus pay-per-use. | **25%** flat on all payments, effective **15 Nov 2025** (was 20%). The fee excludes PayPal payout fees ([Payouts and Finance, updated 6 Nov 2025](https://docs.rapidapi.com/docs/payouts-and-finance)). | Not stated. Rapid "processes developer payments and issues payouts". | **PayPal only**. A month's charges are paid at the end of the following month. No minimum is stated. | Refunds and chargebacks are offset against the provider's payout. Overages are not refunded without the provider's permission. | Not documented on that page. | No current counts published. TechCrunch: once valued at $1B, with layoffs cutting headcount by 82% before the sale ([TechCrunch, 13 Nov 2024](https://techcrunch.com/2024/11/13/nokia-acquires-rapid-the-api-company-once-valued-at-1b/)). Nokia is steering it towards network APIs. "40,000 APIs / 4M developers" is an old figure **(unverified, from memory)**. |
| **treg.to** | **Resold catalogue.** treg holds the vendor subscriptions and charges "the provider's own rate". Units are per call, per result row, or per item (keyword, domain, target) ([skill.md](https://treg.to/skill.md), seen 2026-12-14). | **0% markup** ("provider rate + $0.000 markup"). treg says it earns "on volume pricing with vendors — not on you" ([treg.to](https://treg.to/)). A cache hit costs 10% of the full price ([skill.md](https://treg.to/skill.md)). | treg (a reseller), operated by Superdesign Dev Pty Ltd under Delaware law ([Terms, updated 20 Nov 2026](https://treg.to/terms)). | Hub sellers: `GET /hub/tools/{tool_id}/earnings` exists, but payout terms are not published ([API reference](https://treg.to/docs)). Affiliates: 20% of referred top-ups for 6 months, held 30 days, paid by Dub at $100 ([Terms §08](https://treg.to/terms)). | Relayed provider 4xx/5xx errors are free. Some 2xx "misses" are billed. Timeouts are "maybe" charged, so retry with an `Idempotency-Key`. Async tasks reserve funds and refund in full on failure ([skill.md](https://treg.to/skill.md)). No general refund policy for the balance ([Terms](https://treg.to/terms)). | treg curates its own catalogue. Third-party "hub tools" can be published (API). Teams can register their own keys, and those calls are never metered. | 4,300+ endpoints across 150+ providers ([treg.to](https://treg.to/), seen 2026-12-14). Earlier counts: 2,896 endpoints across 60 providers ([PyPI tools-registry 0.18.0 readme](https://pypi.org/project/tools-registry/0.18.0/)). |
| **Smithery** | Directory and hosting for MCP servers. No paid-tool mechanism seen. | None seen. | n/a | n/a | n/a | n/a | **Acquired by Arcade.dev, 5 Aug 2026** ([Arcade blog](https://www.arcade.dev/blog)). Smithery's MCP proxy and managed identity service "shut down on October 31" ([smithery.ai](https://smithery.ai/), seen 2026-12-14). |
| **Glama** | Directory, gateway and hosting. Individual servers advertise their own prices; one x402 server lists $0.004 to $0.01 per tool call. | No marketplace fee published ([glama.ai/pricing](https://glama.ai/pricing)). | n/a | n/a | n/a | Listing only. | **144,232 servers** ("Updated 2026-12-14 13:00", [glama.ai/mcp/servers](https://glama.ai/mcp/servers)). |
| **Official MCP Registry** | Metadata registry only, with no payment fields. | None. | n/a | n/a | n/a | Namespace verification by GitHub login or DNS/HTTP challenge, OSV.dev malware checks, and a community flag-and-denylist process ([GitHub](https://github.com/modelcontextprotocol/registry); [preview post, 8 Sep 2025](https://blog.modelcontextprotocol.io/posts/2025-09-08-mcp-registry-preview/)). | Preview since 8 Sep 2025. v0.1 API frozen on 24 Oct 2025. **Monetization:** the official SEP index lists no payments SEP among Final or Accepted ones ([SEP index](https://modelcontextprotocol.io/seps/index.md), seen 2026-12-14). A draft "SEP-2009" for payments is reported only by a secondary blog ([wikidocs](https://wikidocs.net/blog/@jaehong/8286/)). Paid MCP tools today run on x402 or MPP wrappers ([Cloudflare paidTool](https://developers.cloudflare.com/agents/agentic-payments/x402/charge-for-mcp-tools), [x402 MCP transport spec](https://raw.githubusercontent.com/coinbase/x402/main/specs/transports-v2/mcp.md)). |
| **OpenAI apps / ChatGPT checkout** | The merchant prices goods. Apps monetize by **external checkout** (recommended, generally available), saved payment methods, or a **ChatGPT payment sheet** (private beta, "limited to select marketplaces"). Approval is "limited to plugins for physical goods purchases" ([Apps SDK monetization](https://developers.openai.com/apps-sdk/build/monetization), seen 2026-12-14). | Instant Checkout: "a small fee on completed purchases", amount undisclosed ([OpenAI, 29 Sep 2025](https://openai.com/index/buy-it-in-chatgpt/)). Shopify merchants were reported at **4%** from 26 Jan 2026 ([PYMNTS](https://www.pymnts.com/news/ecommerce/2026/shopify-merchants-to-pay-4percent-fee-on-sales-made-through-chatgpt-checkout), secondary). | The **merchant** stays merchant of record ([OpenAI, 29 Sep 2025](https://openai.com/index/buy-it-in-chatgpt/)). | The merchant's own processor. | The merchant handles refunds. | Approval process. | GPT Store builder revenue: a 2024 US pilot paid by engagement; current status unknown **(unverified, from memory)**. A secondary guide says OpenAI reworked Instant Checkout in March 2026 ([eesel](https://www.eesel.ai/blog/chatgpt-merchant-fees), unverified). |
| **Poe (Quora)** | The creator sets a **price per message**, a flat rate or a dynamic one through the Bot Monetization API. Users spend Poe "points" ([How we cover your costs](https://creator.poe.com/docs/resources/how-we-cover-your-costs); [TechCrunch, 9 Apr 2024](https://techcrunch.com/2024/04/09/poe-introduces-a-price-per-message-revenue-model-for-ai-bot-creators)). | Undisclosed. Quora "reserves the right to retain all other revenues" ([Earnings ToS, updated 21 Aug 2026](https://poe.com/pages/earnings-tos)). | Poe/Quora is the seller to users (reseller). | Paid by **Stripe as payment agent**. **$10** minimum, with rollover. Paid 30 to 45 days after month end. The payment account must be set up within 90 days or earnings are forfeited. | Earnings are adjusted for refunds and chargebacks. Nothing is paid for "inauthentic engagement or coordinated activity". | Country list (not retrieved; help page returned 403). | Not published. |

##### 1b. Model marketplaces (the provider side)

| Marketplace | Pricing | Take | Seller of record | Supplier payout | Quality rules | Scale |
|---|---|---|---|---|---|---|
| **OpenRouter** | Each provider sets USD per SKU (`cost_usd`, e.g. `"0.000008"` per token). An optional `discount_to_user` lowers the price users see ([For providers](https://openrouter.ai/docs/use-cases/for-providers), seen 2026-12-14). | **No markup** on providers. Buyers pay **5.5% (minimum $0.80)** on card credit purchases and 5% on crypto. Bring-your-own-key usage is free up to $25,000 a month, then 5% ([FAQ](https://openrouter.ai/docs/faq), seen 2026-12-14). | OpenRouter (reseller: "we must be able to pay for inference automatically", by auto top-up or invoicing). | OpenRouter pays providers. No schedule published. | Uptime ≥95% routes normally, 80–94% gets lower priority, below 80% is used only as a fallback. Endpoints are hidden after a week with no successes and deleted 30 days later. | 15M+ users, 1000T+ tokens a month, 700+ models, 100+ providers ([About](https://openrouter.ai/about)). The providers page lists 95 ([providers](https://openrouter.ai/providers), seen 2026-12-14). Started "early 2023 as the first LLM marketplace". |
| **Hugging Face Inference Providers** | Pass-through provider prices. | **"No markup"**. PRO users and Team/Enterprise seats get $2.00 a month in credits ([pricing](https://huggingface.co/docs/inference-providers/pricing), seen 2026-12-14). | Hugging Face (reseller of provider inference). | Not documented. | Org admins can disable providers and set spending limits. | Routing is now "powered by OpenRouter" ([Inference Providers docs](https://huggingface.co/docs/inference-providers/register-as-a-provider), seen 2026-12-14), so this is an aggregator built on an aggregator. |
| **Replicate** (joined **Cloudflare**; post dated 17 Nov 2025) | Per second of compute or per output. | Not published. Model authors get no published revenue share **(unverified, from memory)**. | Replicate. | n/a | n/a | 50,000+ models, plus a "marketplace" reselling GPT-5 and Claude ([Cloudflare blog](https://blog.cloudflare.com/replicate-joins-cloudflare/)). |
| **fal** | Per output (image, second of video, megapixel, and so on) or per GPU-second, drawn from prepaid credits ([fal pricing](https://fal.ai/pricing), seen 2026-12-14). | Not published. | fal. | No author or partner payout programme on the page. | n/a | 123 models listed on the pricing page. |

##### 1c. Automation and agent platforms (do they pay third-party authors?)

| Platform | Author payouts? | Notes |
|---|---|---|
| **Composio** | None seen. | Free tier of 10,000 tool calls a month; Standard (coming soon) at $0.005 a call after 10,000 per seat; Google Maps from $0.01 a call; 2,000+ apps ([pricing](https://composio.dev/pricing), seen 2026-12-14). Composio sells calls itself (reseller). |
| **Pipedream** | None seen. Its tool registry is open source on GitHub. | 3,000+ APIs and 10,000+ prebuilt tools ([pipedream.com](https://pipedream.com/), seen 2026-12-14). Acquisition by Workday: **(unverified, from memory)**; the page does not mention it. |
| **Zapier** | No payments mentioned. The partner programme is "free" and its benefits are marketing ([Zapier partner program](https://zapier.com/developer-platform/partner-program)). | |
| **Make** | **Not verified.** An affiliate programme exists **(unverified, from memory)**. | |
| **n8n** | The Verified Creator page lists badges and Discord access, but no payouts ([n8n creators](https://n8n.io/creators/)). Top creators have 160 to 392 templates each. | Paid templates are sold off-platform **(unverified, from memory)**. |
| **Dify Marketplace** | None mentioned. Plugins get automated plus human review and "Verified by a Dify partner" badges ([marketplace](https://marketplace.dify.ai/), [listing docs](https://docs.dify.ai/en/develop-plugin/publishing/marketplace-listing/release-overview)). | |
| **Coze** | **Not verified** (search budget exhausted). | |

##### 1d. Cloud marketplaces (AI agent and tool categories)

| Marketplace | Fee | Seller of record | Metering | Agent-specific |
|---|---|---|---|---|
| **AWS Marketplace** | SaaS public offers **3%**, which "also applies to Agentic Commerce products". Server products (AMI, container, ML) 20%. Private offers: 3% under $1M, 2% for $1M–10M, 1.5% at $10M or more and on all renewals. Channel partner offers add 0.5%. South Korea adds 1% ([listing fees](https://docs.aws.amazon.com/marketplace/latest/userguide/listing-fees.html), seen 2026-12-14). | India: "AWS India facilitates issuing GST tax invoices to buyers with you as the seller on record". Indian sellers may sell only to Indian buyers and are paid in INR minus **0.1% withholding tax and 0.5% TCS** ([India seller FAQ](https://docs.aws.amazon.com/marketplace/latest/userguide/india-seller-faq.html)). | Metering service for SaaS **(API details unverified, from memory: BatchMeterUsage)**. | "AI Agents and Tools" category. **AgentCore payments**: since **19 Nov 2026**, agents buy x402-enabled listings on the developer's AWS bill (`AWS_BILLING_X402`). Only the `exact` scheme. Seller quotes are signed, which blocks altered prices. Sessions have budgets. Each payment is above $0 and at most $10,000 ([ppc.land](https://ppc.land/ai-agents-can-now-pay-aws-marketplace-sellers-per-request-in-dollars/), [AWS category page](https://aws.amazon.com/marketplace/solutions/ai-agents-and-tools/)). |
| **Microsoft Marketplace** | **3%** standard store service fee, with a 50% discount on private-offer renewals ([transact capabilities, updated 18 Aug 2026](https://learn.microsoft.com/en-us/partner-center/marketplace-offers/marketplace-commercial-transaction-capabilities-and-considerations)). | Microsoft is the **agent**. The publisher retains "the designation as the seller, provider, distributor, and licensor". | Marketplace metering service: up to 30 dimensions per offer, with usage reported within an hour. "Offers that are billed according to consumption … aren't eligible for refunds." | Dragon Copilot "Apps and Agents" offer type. |
| **Google Cloud Marketplace** | Vendor Net Revenue Schedule from **21 Apr 2025**: standard offers 3%; private offers 3% under $1M, 2% for $1M–10M, 1.5% at $10M or more; renewals and migrations 1.5% (search summary of [schedule](https://cloud.google.com/terms/marketplace-revenue-share-schedule); fees page not fetchable). | **Not verified.** | **Not verified.** | Not verified. |

##### 1e. App stores, for scale comparison

| Store | Take | Payout rules | Scale |
|---|---|---|---|
| **Shopify App Store** | **0% on the first $1M** of lifetime app revenue (counted from 1 Jan 2025), then 15%, plus a 2.9% processing fee. One-time $19 registration ([revenue share](https://shopify.dev/docs/apps/launch/distribution/revenue-share), seen 2026-12-14). | Not stated. | **$1.3B paid to partners in 2025**, 100,000+ partners ([shopify.com/partners](https://www.shopify.com/partners)). This counts all partner types, not only app developers. |
| **Atlassian Marketplace** | Partner share: Forge **84%** from 1 Apr 2026, then **83%** from 1 Oct 2026. Connect 80%, then 75%. Data Center 75%. 100% up to $1M of lifetime Forge revenue (from 1 Jan 2026) ([pricing, payment and billing](https://developer.atlassian.com/platform/marketplace/pricing-payment-and-billing/), seen 2026-12-14). | Paid within 30 days after the month in which **$500 of profit** accrues. Full refunds in the first 30 days; partner approval needed above $1,500 of refunds per partner in days 31–60. | **$6B lifetime sales, 6,000+ apps** ([developer.atlassian.com/platform/marketplace](https://developer.atlassian.com/platform/marketplace/)). |
| **Slack Marketplace** | No payments through Slack. "You should handle payments securely and provide transparent information on your billing policy." | n/a | Listing requires at least 10 active workspaces and 20 monthly active users, and a support response within 2 business days ([guidelines](https://docs.slack.dev/slack-marketplace/slack-marketplace-app-guidelines-and-requirements)). |

---

#### 2. Seller of record: the two structures

##### 2a. Structure (i): reseller of record (the platform buys and resells)

- **Contract and price.** The platform sells its own service to the customer at its own price and buys from the tool seller under a supply agreement. Seen at OpenRouter (pays providers by top-up or invoice), Hugging Face, treg ("carries the subscriptions"), Poe (users buy points from Poe; creators are paid by Quora), Replicate's proprietary-model marketplace, and Composio's Google Maps add-on.
- **Tax.** The platform charges and remits the customer-side tax: EU/UK VAT on digital services, US sales tax where SaaS is taxable, and India GST at 18% for Indian customers. Sales abroad can be exports of services. On the buy side, the platform deals with the seller's invoices (in India, reverse charge on imported services) **(India specifics unverified, from memory)**.
- **Refunds and chargebacks.** These fall entirely on the platform's merchant account. Whether the seller absorbs a failed call depends on the supply contract; treg passes provider-side charges through to the buyer ([skill.md](https://treg.to/skill.md)).
- **Licences and partners.** An ordinary merchant account is enough, because the platform collects only its own revenue. Seller payments are accounts payable.
- **Cost.** The platform carries inventory-style risk: it pays the seller even if the customer charges back. It also must hold the sellers' upstream terms ("Some providers restrict reselling, redistributing, or storing their data", [treg Terms §05](https://treg.to/terms)).

##### 2b. Structure (ii): agent or marketplace facilitator (collect for the seller, pass money on)

- **Contract.** The seller contracts with the buyer. Seen at Apify (§4.1: contract "between you and the User"), Microsoft ("you authorize Microsoft to act as an agent"; the publisher stays the seller) and OpenAI checkout (merchant of record). AWS India issues GST invoices "with you as the seller on record". RapidAPI collects and offsets refunds without saying who the seller of record is. Atlassian customers "purchase them directly from Atlassian" (ambiguous). Shopify bills merchants for apps.
- **Tax law often treats the facilitator as the supplier anyway:**
  - **EU:** for electronically supplied services sold through a portal or app marketplace, the platform is presumed to act in its own name, which makes it the deemed supplier. It cannot rebut this if it authorises the charge, the delivery or the general terms (Art. 9a, Implementing Regulation 282/2011) **(unverified, from memory; EUR-Lex returned an empty page)**.
  - **India:** an e-commerce operator collects **TCS of 0.5%** (GST s.52) and **withholds 0.1%** (Income Tax s.194-O) on Indian sellers' supplies. Both appear as deductions in AWS India's disbursement formula ([AWS India FAQ](https://docs.aws.amazon.com/marketplace/latest/userguide/india-seller-faq.html)). GST s.9(5) makes the platform the deemed supplier only for notified services such as transport and lodging ([caclubindia explainer](https://www.caclubindia.com/articles/when-the-platform-pays-understanding-section-95-of-the-cgst-act-54807.asp)). For a foreign supplier selling online services to unregistered Indian consumers, the operator is the deemed supplier under IGST s.14 **(unverified, from memory)**.
  - **US:** state marketplace-facilitator laws **(unverified, from memory)**.
- **Refunds and chargebacks.** The facilitator's account takes them first and recovers from the seller. RapidAPI offsets payouts, Apify claws back fraud payouts (§10.4.4), and Poe adjusts earnings for refunds and chargebacks.
- **Licences: the blocker in India.** An Indian non-bank entity that receives buyers' money and later settles it to merchants is a **payment aggregator**. It needs RBI authorisation: ₹15 crore net worth at application and ₹25 crore by the end of the third financial year, an escrow account at a scheduled commercial bank, and settlement within T+1. Marketplaces offering PA services had to "separate" the PA business and apply for authorisation ([RBI circular, 17 Mar 2020](https://www.rbi.org.in/Scripts/NotificationUser.aspx?Id=11822)). These rules were consolidated, with cross-border aggregators (PA-CB) folded in, into the **RBI Payment Aggregators Directions of 15 Sep 2025**, updated to 11 Nov 2026 ([RBI master direction](https://rbi.org.in/Scripts/BS_ViewMasterDirections.aspx?Id=12896), via search summary). A small team can run the agent model only on top of a licensed aggregator's split product, which is effectively domestic (below).

##### 2c. Payout rails for a platform in India paying sellers worldwide

| Rail | Available to an India-based platform paying abroad? | Fees | Minimums, tax forms |
|---|---|---|---|
| **Stripe Connect** | India pricing exists: **₹150 per monthly active account, 0.25% + ₹20 per payout** ([Connect pricing, India page](https://stripe.com/connect/pricing), seen 2026-12-14). **Cross-border payouts** only for platforms in the US, UK, EEA, Canada or Switzerland ([docs](https://docs.stripe.com/connect/cross-border-payouts)). **Global Payouts** only from GB and US, with EU countries in private preview ([docs](https://docs.stripe.com/global-payouts)). Stripe India's page shows both a "Request an invite" button and "Create an account instantly", so whether onboarding is open is unclear ([stripe.com/in](https://stripe.com/in)). **So: no worldwide payouts from India.** | See left. | Not applicable. |
| **Razorpay Route** | Split payments to "linked accounts", available in India and Malaysia. Requires FY25/26 turnover above ₹40 lakh domestic or ₹5 lakh exports, and the linked account must "deal directly with your customers". Access was disabled for users without proofs after 31 Dec 2025 ([Route docs](https://razorpay.com/docs/payments/route/)). Domestic in practice (foreign linked accounts not documented). | 0.25% plus the platform fee, plus 18% GST ([pricing](https://razorpay.com/pricing/)). | KYC for linked accounts. |
| **PayPal Payouts** | Whether senders in India can use it is not stated ([fees page, updated 14 Sep 2026](https://developer.paypal.com/docs/payouts/standard/reference/fees)). PayPal stopped domestic payments in India in 2021 **(unverified, from memory)**. | Typically 2% with a cap; the sender pays. | Up to $20,000 per item. |
| **Tipalti** | Mass payments to 200+ countries ([pricing](https://tipalti.com/pricing/)). Indian payer eligibility not stated. | **From $249/month** plus per-payment fees (quote). | Collects W-9/W-8 and validates tax IDs in 62 countries. |
| **Payoneer** | Marketplace payout fees are "Varies by marketplace" and negotiated ([Payoneer fees](https://www.payoneer.com/about/fees/), via search summary). Mass-payouts page returned **403**. | Payee-side 1–4% (secondary). | n/a |
| **Wise** | **Not verified** whether an Indian company can open a Wise Business account. | n/a | n/a |
| **Plain bank SWIFT** (the reseller model's natural rail) | Always available to an Indian company paying foreign vendors through its bank. Form 15CA/15CB and s.195 withholding unless a tax treaty applies **(unverified, from memory)**. | Payees report $10 to $50 receiving-side SWIFT fees ([Apify seller's account](https://dev.to/fade97/three-months-of-selling-scrapers-on-the-apify-store-with-the-real-numbers-5fd0)). | Needs a seller invoice. Batch monthly. |

##### 2d. Why marketplaces set a minimum payout (with examples)

- **Fixed costs per payout.** Stripe charges ₹20 per payout. SWIFT receiving fees run $10 to $50. PayPal takes about 2%. A $3 payout can cost more than it is worth.
- **Refund and fraud windows.** Atlassian pays only once $500 of profit has accrued and refunds 30 to 60 days back. treg holds affiliate commissions for 30 days. Apify and Poe claw back fraud.
- **Per-payee compliance.** KYC, tax forms and tax reporting are a fixed cost per payee per year.
- **Observed minimums:** Poe $10; Apify $20 (PayPal) or $100 (other); treg affiliate $100; Atlassian $500 profit. Apify and Poe also have **forfeiture** rules: 12 months under the minimum at Apify, 90 days without a payment account at Poe.

---

#### 3. Metering and trust

##### 3a. How a tool declares its price (real field names)

| System | Declaration |
|---|---|
| treg catalogue | `usd_per_call`, `usd_range`, `price_varies`. Cost blocks are `per_call`, or `type: per_result` with `unit: row` / `target` / `domain` / `keyword`. Routed tools show `usd_per_call: null` because misses can be billed. Charge reported in `X-Treg-Cost-Micro` (integer micro-USD) ([skill.md](https://treg.to/skill.md)). |
| Apify PPE | Named events with prices, charged through the SDK or charging API. A synthetic `apify-actor-start` event defaults to $0.00005. `minimalMaxTotalChargeUsd` sets the minimum run budget ([PPE docs](https://docs.apify.com/platform/actors/publishing/monetize/pay-per-event)). |
| OpenRouter provider | `cost_usd` string per SKU. Conditional, cache and peak/off-peak prices. `discount_to_user` ([for providers](https://openrouter.ai/docs/use-cases/for-providers)). |
| x402 over MCP | A tool result with `isError: true` carries `PaymentRequired` with `accepts[]` entries of `scheme`, `network`, `amount`, `asset`, `payTo`, `maxTimeoutSeconds` and `extra`. Payment goes in `_meta["x402/payment"]`, the receipt in `_meta["x402/payment-response"]` ([spec](https://raw.githubusercontent.com/coinbase/x402/main/specs/transports-v2/mcp.md)). Cloudflare: `server.paidTool(name, description, 0.01 /*USD*/, schema, annotations, handler)` ([docs](https://developers.cloudflare.com/agents/agentic-payments/x402/charge-for-mcp-tools)). |
| Stripe MPP sessions | `mppx.session({ amount: "0.001", unitType: "row", suggestedDeposit: "0.05" })` with `settlementSchedule: { amount: "0.01" }` ([docs](https://docs.stripe.com/payments/machine/mpp/sessions)). |
| AWS AgentCore x402 | The seller's 402 carries a **signed quote**, checked against the seller's registered key. Quotes range from 0 to 100,000 with up to eight decimals and stay valid for at most 30 days ([ppc.land](https://ppc.land/ai-agents-can-now-pay-aws-marketplace-sellers-per-request-in-dollars/)). |
| Coinbase Agentic Market | Per-request price, network, asset, scheme and `payTo`. Search filter `maxUsdPrice` ([CDP docs](https://docs.cdp.coinbase.com/x402/bazaar)). |

##### 3b. Caller-side spending ceilings

- **treg:** `X-Treg-Route-Max-Cost: <usd>` (MCP: `max_cost_usd`). Over the ceiling the call is refused with 402 `route_max_cost` and nothing is charged. It applies per request. Routed calls default to $1. The reservation is "rounded up to the provider's billing block, plus treg's margin" ([skill.md](https://treg.to/skill.md)). treg also has per-member daily call caps and tag budgets ([Terms §07](https://treg.to/terms), [API](https://treg.to/docs)).
- **Apify:** a maximum cost per run, enforced by aborting the run (`ACTOR_MAX_TOTAL_CHARGE_USD`).
- **Stripe:** Shared Payment Tokens carry usage and expiry limits. MPP sessions lock a deposit. AgentCore sessions have budgets.
- **Nevermined:** a "spend mandate" with an amount, a purchase count and an expiry ([nevermined.ai](https://nevermined.ai/)).
- **AP2:** a Payment Mandate sets a budget and allowed payment instruments ([ap2-protocol.org](https://ap2-protocol.org/)).

##### 3c. Failed and timed-out calls

- **treg:** relayed provider errors are free; some 2xx misses are billed; 424 may be charged; timeouts are "maybe", so retry with the same `Idempotency-Key` (a replay costs 0); async tasks are charged only on success and refunded on failure.
- **x402 over MCP:** the server verifies the payment, runs the tool, then settles. If settlement fails it returns no content. The spec does not say what happens when the tool itself errors.
- **Apify:** pay per event charges only for events the code fires. Payout stops while an Actor is "Faulty".
- **Microsoft:** no refunds on consumption billing.
- **RapidAPI:** refunds are offset against payouts; overages are not refunded without provider consent.
- **Atlassian:** full refund within 30 days.
- **Stripe MPP:** sub-cent remainders when a session closes are forfeited.

##### 3d. Quality and uptime signals; review and takedown

- **OpenRouter:** measured uptime decides routing (95% and 80% thresholds); tool-call success rates feed routing; dead endpoints are hidden, then deleted.
- **Coinbase Agentic Market:** a `quality` field with 30-day calls, unique payers and last-called time.
- **Apify:** "Faulty Actor" status, deprecation after 30 days, unpublishing without notice.
- **MCP Registry:** a denylist for spam, malware and impersonation.
- **Slack:** usage thresholds before listing; resubmission after substantial changes.
- **Dify:** automated plus human review; partner-verified badges.

##### 3e. Keeping sellers' vendor keys away from buyers

- **Reseller pattern:** the key lives only on the intermediary's server. treg: "credentials stay on the server"; buyers' own keys are used only when they register them. OpenRouter and Hugging Face call the provider with their own accounts.
- **Seller-hosted pattern:** the seller runs the code and holds its own keys. Apify creators bear all third-party API costs (§5.1). The platform authenticates to the seller, and the buyer never sees the seller's credentials. RapidAPI's proxy-secret header is an example **(unverified, from memory)**.

##### 3f. Fraud patterns marketplaces report

- **Self-dealing and wash volume** (x402): a TRM Labs screen (self-payment, one or two bulk payers, sellers with fewer than 10 buyers) removed about half of **$52.7M across 198.9M settlements** ([TRM Labs, 9 Sep 2026](https://www.trmlabs.com/trm-tech-blog/whos-actually-paying-measuring-ai-agent-payments-onchain)). Artemis-linked analyses put gamed volume at 81% (Dec 2025) to 89% of dollars (secondary, [forkast](https://forkast.news/half-of-x402s-transaction-volume-is-artificial-the-infrastructure-layer-keeps-building-anyway/), [The Defiant](https://thedefiant.io/converge/infrastructure/visa-s-sheffield-pegs-adjusted-x402-volume-at-19m)). Pay-to-mint memecoins (PING) drove late-2025 counts.
- **Review manipulation and multiple accounts:** prohibited at Apify (§2.2.4.2).
- **Inauthentic engagement and coordinated activity:** earnings voided at Poe.
- **Off-platform payment routing (disintermediation):** Apify can block such Actors (§10.4.1).
- **Price changes mid-run:** Apify allows one increase a month with 14 days' notice. AWS signs quotes so an altered price is rejected. treg reserves the price at call time.
- **Account takeover risk:** the Apify breach of Nov 2026 exposed 2FA recovery codes and OAuth tokens ([Sulat](https://news.sulat.com/2026/11/14/apify-marketplace-breach/)). No payout fraud was reported.

---

#### 4. Agent-native payment and discovery layers in 2026

| Layer | What it is | Adoption and volume | Fees | Usable as a prepaid platform's marketplace backend today? |
|---|---|---|---|---|
| **x402** (Linux Foundation x402 Foundation, operational launch **14 Jul 2026**, about 40 members including AWS, Google, Visa, Mastercard, Stripe, Shopify, Coinbase and Cloudflare; [announcement](https://x402.org/linux-foundation-announces-operational-launch-of-x402-foundation-to-standardize-internet-native-payments-for-ai-agents-and-applications/)) | HTTP 402 with stablecoin settlement. Schemes: `exact`, `upto`, `batch-settlement`. | Coinbase's facilitator: **100M+ payments, $28M volume** on Base and Solana ([CDP facilitator](https://docs.cdp.coinbase.com/x402/seller/facilitator.md), seen 2026-12-14). Screened agent spend is about $5k–11k a month (TRM). Directory: **Agentic Market** (CDP). | Protocol: "Zero protocol fees" ([x402.org, updated 7 Dec 2026](https://www.x402.org/)). CDP facilitator: **1,000 transactions a month free, then $0.001 per on-chain transaction**; batch-settlement **$0.0001 per voucher**; OFAC/KYT screening. | **As a buyer: yes.** The platform holds a USDC wallet, pays x402 sellers and debits the customer's balance plus markup (reseller). **As a seller-payout backend: partly.** Sellers are paid directly on-chain, so the platform runs no payouts, but it would have to custody crypto. Indian rules on virtual digital assets (30% tax, 1% TDS, FIU registration) are a hurdle **(unverified, from memory)**. |
| **Stripe machine payments (MPP + x402)** | MPP, co-authored by Stripe and Tempo, takes cards (via Shared Payment Tokens) and stablecoins. Stripe also accepts x402 USDC on Base ([docs](https://docs.stripe.com/payments/machine), [mpp.dev](https://mpp.dev/)). | Not published. Listing in the "Stripe Directory" for agents. | Card SPT **minimum $0.50**. Stablecoin minimum 0.01 USDC. **Sessions accrue from $0.000001 and settle in whole cents.** Stablecoins for US businesses except New York; 30+ other countries on request. Connect supported for all charge types. | Best fit for US/EU sellers. Not shown as available to an India-based platform: India onboarding is unclear (an invite button is on the page), stablecoin access outside the US is by request, and cross-border Connect is limited to US/UK/EEA/CA/CH platforms. |
| **Agentic Commerce Protocol** (OpenAI + Stripe) | Checkout inside ChatGPT. The merchant is the merchant of record. | Etsy at launch; "over a million Shopify merchants coming soon" ([OpenAI, 29 Sep 2025](https://openai.com/index/buy-it-in-chatgpt/)). | "Small fee", reported as 4% for Shopify (secondary). | No. It is for physical goods. |
| **Google AP2** | Mandates as verifiable credentials (Checkout and Payment Mandates). Extends A2A and UCP. | v0.2, donated to the **FIDO Alliance**. Cards first; UPI/PIX and digital currencies on the roadmap ([ap2-protocol.org](https://ap2-protocol.org/)). | n/a | Not a payment rail. It is an authorisation and evidence layer. |
| **Visa Intelligent Commerce / Trusted Agent Protocol** | Tokenised credentials for agents plus an agent registry (VARS). Sandbox, then certification, then production ([Visa developer](https://developer.visa.com/capabilities/visa-intelligent-commerce)). | Not published. | Not published. | No; it is for agent builders paying card merchants. Mastercard Agent Pay page: **403**. |
| **AWS AgentCore payments + Marketplace** | x402 products paid on the AWS bill in USD (19 Nov 2026). | Number of products undisclosed. | **3%** listing fee on SaaS, which "also applies to Agentic Commerce products". | Only if the platform's sellers list on AWS. An Indian seller account can sell only to Indian buyers. |
| **Skyfire** | KYA ("Know Your Agent") tokens carrying a tokenised card and the shopper's approval ([skyfire.xyz](https://www.skyfire.xyz/)). | Not published. | Not published. | No. |
| **Nevermined** | Spend mandates, an AI Services Catalog of **156 services** paid per call over x402 or MPP; card and crypto settlement ([nevermined.ai](https://nevermined.ai/), seen 2026-12-14). | One sample receipt. | Merchant listing **from $50/month**. | Possibly, as a catalogue and billing layer, but the scale is small. |
| **Apify agentic payments** | Buy an Apify prepaid token over x402 (USDC on Base or Solana). **Minimum $1.** The token expires after 14 days; unused balance is non-refundable. Experimental ([docs](https://docs.apify.com/platform/integrations/x402)). | n/a | n/a | Shows a marketplace accepting an agent rail at the front door while keeping its own balance inside. |

**Take-away for Topic 4.** None of these replaces a prepaid balance. The pattern that works today keeps the customer's prepaid balance as the source of truth and uses x402 or MPP only on the **supply side**: the platform pays each seller per call (or per batch) from its own wallet or Stripe balance, and the cut is the markup between the price charged and the price paid. For an Indian entity, the crypto side needs legal advice first.

---

#### 5. Build or partner

##### 5a. What running your own marketplace requires

1. **Seller onboarding and KYC.** Apify withholds payouts until KYC is done and forfeits after 12 months (§10.1.5–10.1.6). Tooling: Stripe Identity and similar, priced per check **(price unverified)**.
2. **Tax forms and reporting.** W-9 and W-8 for any US-sourced activity (Tipalti collects these). For an Indian payer: s.195 withholding, Form 15CA/CB, TRC/10F from foreign sellers **(unverified, from memory)**. For Indian sellers: 0.5% TCS and 0.1% TDS if the platform is an e-commerce operator (AWS India deducts exactly these).
3. **Payout infrastructure.** Tipalti from $249/month plus per-payment fees. Stripe Connect cannot pay cross-border from India (2c). SWIFT fees mean monthly batching with a minimum.
4. **Money-holding regulation.** Agent model: RBI payment aggregator authorisation (₹15 crore net worth), or a licensed partner's domestic split product. Reseller model: none.
5. **Disputes and refunds.** A refund window (Atlassian 30 days), a refund offset (RapidAPI), and a rule for failed calls (treg's is the most precise public example).
6. **Review and takedown.** Automated plus human review (Dify), a faulty-tool lifecycle (Apify), a moderation denylist (MCP Registry).
7. **Support.** Slack requires sellers to answer within 2 business days; the platform needs its own first-line support.
8. **Price-change policy** (Apify: one increase a month, 14 days' notice) and **anti-fraud** (self-dealing screens of the kind TRM applied to x402; review rules; clawback).
- **Published effort or cost figures:** none found for "cost to run a marketplace". The proxies are the fees above: Tipalti from $249/month; Stripe Connect ₹150 per active account per month plus 0.25% + ₹20 per payout (domestic); and the forfeiture and minimum rules, which exist because small payees cost more to serve than they earn.

##### 5b. What aggregating an existing registry (treg.to) requires instead

- **Permission.** Terms §07 and §11 allow "Using the hosted treg.to API inside your own product — with your own billing layer"; "that is calling our API, not reselling it". They forbid redistributing treg's open-source code "as a competing hosted, managed, or embedded registry service" ([Terms, updated 20 Nov 2026](https://treg.to/terms)).
- **Upstream terms pass through.** "Some providers restrict reselling, redistributing, or storing their data" (§05).
- **No wholesale price.** Prices are at 0% markup with no published volume or reseller tier. The platform's cut would be its own markup on top. treg's affiliate programme (20% of referred top-ups for 6 months) pays only when customers hold *their own* treg accounts, which is the current setup with separate sign-in and balance. It does not pay when the platform holds the account.
- **Attribution to end customers.** Tag calls with `X-Treg-Meta` and read `GET /orgs/{org_id}/usage/by-tag` and `tag-keys`. Tag budget endpoints exist; a 503 `tag_budget_unavailable` means a spend limit could not be read and nothing was sent ([API](https://treg.to/docs), [skill.md](https://treg.to/skill.md)). The per-call charge comes back in `X-Treg-Cost-Micro`, so the platform can debit its own customer balance call by call.
- **Risks.** Early access ("features can be added, altered, or withdrawn"), no uptime or support commitment (§08), Delaware jurisdiction, an operator entity of undisclosed country (Pty Ltd suggests Australia), and no published refund or expiry policy for balances.
- **Optional upside.** treg's API has "Publish Hub Tool", "Set Hub Tool Price" and `GET /hub/tools/{tool_id}/earnings` ([API reference](https://treg.to/docs)). If treg pays hub sellers, a third party could list on treg and the platform's agents would reach the tool through the same integration, leaving payouts to treg. The terms for this are not published, so ask treg.

##### 5c. Platforms that began by aggregating someone else's catalogue

- **OpenRouter:** "Started in early 2023 as the first LLM marketplace", reselling existing provider APIs. Now 100+ providers and 15M+ users ([About](https://openrouter.ai/about)).
- **Hugging Face Inference Providers:** pass-through resale of partners' inference, now routed by OpenRouter.
- **treg.to:** resells 150+ providers' APIs on its own subscriptions, and added a self-publish hub later.
- **Replicate:** sells GPT-5 and Claude alongside community models.
- **Coinbase Agentic Market:** builds its directory from the facilitator's indexing of x402 traffic.
- **Glama:** indexes 144,232 MCP servers.
- **Composio and Pipedream:** built thousands of connectors first-party rather than paying authors.

---

#### 6. Cold start: four cases

| Marketplace | Supply over time | First-party vs third-party | How supply was seeded |
|---|---|---|---|
| **Apify** | End 2025: ARR $31M (from about $13M a year earlier), 27,000 paying customers. Oct 2026: 100,000 Actors from 4,500+ developers; weekly runs 267M (from 50M at end 2025). Nov 2026: creators earn about $1.7M a month ([Sulat, citing Apify](https://news.sulat.com/2026/11/14/apify-marketplace-breach/)). Dec 2026 page: $2M last month, 10,100 developers, 158,009 Actors. | Share not published. | Creator plan with **$500 of prepaid usage** for the first 6 months ([docs](https://docs.apify.com/platform/actors/publishing/monetize)). Moved sellers from rental to pay-per-event (forced, 1 Oct 2026). Agentic payments for pay-per-event Actors. One seller's real numbers: 20 Actors, about $220–280/month profit after 2 months ([dev.to](https://dev.to/fade97/three-months-of-selling-scrapers-on-the-apify-store-with-the-real-numbers-5fd0)). |
| **OpenRouter** | Early 2023 start; now 700+ models, 1000T+ monthly tokens. | All supply is third-party providers. OpenRouter adds no first-party models. | Supply was free: it aggregated public provider APIs, then recruited providers by form, with uptime-based routing as the quality lever. |
| **treg.to** | 2,896 endpoints / 60 providers (PyPI 0.18.0) → 4,100+ / 127 (secondary) → **4,300+ / 150+** (homepage, seen 2026-12-14). | Mostly first-party resale on treg's own vendor accounts. Hub tools are third-party. | Resold existing APIs at 0% markup, $1 free credit, a 20% affiliate programme, and a $5 bonus for referred teams once their top-ups reach $10. |
| **x402 / Agentic Market** | CDP: 100M+ payments, $28M. TRM: $52.7M / 198.9M settlements since May 2025. | Agent share only 0.6% to 7.5% of screened commerce (TRM). | Foundation with 40 members, free protocol, 1,000 free facilitator transactions a month, AWS and Stripe adoption. Early volume was dominated by memecoin minting and wash activity. |
| *For scale:* Atlassian | $6B lifetime, 6,000+ apps. | n/a | Revenue-share incentives: Forge 100% up to $1M lifetime. |
| *For scale:* Shopify | $1.3B paid to partners in 2025. | n/a | 0% revenue share on the first $1M. |

---

#### 7. Typical economics

##### 7a. Take-rate ranges by category

| Category | Range (sources in §1) |
|---|---|
| Cloud marketplaces (SaaS, API, agent listings) | **1.5–3%** (20% for AWS server images) |
| App stores (developer platforms) | Shopify 0% to $1M, then 15% (+2.9% processing); Atlassian 16–25%; Slack 0% (no payments) |
| API marketplaces | RapidAPI **25%** (20% before 15 Nov 2025) |
| Tool or scraper stores | Apify **20%**, with the seller paying compute |
| Model and tool resellers | **0% markup**, earning instead on a buyer fee (OpenRouter 5.5%, minimum $0.80), vendor volume discounts (treg), or cache resale (treg: 10% of price) |
| Chat creator programmes | Undisclosed (Poe) |
| Agentic checkout | "Small fee", reported at 4% (ChatGPT, Shopify merchants) |
| Agent payment rails | Protocol 0%; facilitator $0.0001–0.001 per settlement; Nevermined listing $50/month |

##### 7b. What a platform nets on a 5 USD top-up

Card fees on the $5 top-up (the payment fee is paid once, on the top-up, not per call):

| Payment route | Fee on $5 | Share |
|---|---|---|
| Stripe India, domestic card (2%) + 18% GST on the fee | $0.118 | 2.4% |
| Stripe India / Razorpay, international card (3%) + 18% GST on the fee ([Stripe India](https://stripe.com/in/pricing), [Razorpay](https://razorpay.com/pricing/)) | $0.177 | 3.5% (plus any FX fee, not listed) |
| Stripe US card, 2.9% + $0.30 **(rate unverified, from memory; the page geo-redirected to India)** | $0.445 | 8.9% |
| OpenRouter's own buyer fee, for comparison (5.5%, minimum $0.80) | $0.80 | 16%, which OpenRouter passes to the buyer |

**Reseller model, $0.01 seller price, 20% markup** (customer pays $0.012), card fee 3.5%:
- Per call: gross margin $0.002; share of the payment fee $0.00042; **net about $0.0016 (13% of customer spend)**.
- A full $5 balance buys about 417 such calls. The platform nets about **$0.66**, before seller payout costs and the platform's own GST/VAT obligations.
- At a $0.0005 call (treg's email lookup price): net about $0.00008 per call. The **cut is fine as a percentage, but invisible per call**. It works only because the balance is one payment.

**If each call were settled separately** (no balance):
- Card: impossible below the **$0.50** SPT minimum.
- Coinbase facilitator: $0.001 per transaction is **10%** of a $0.01 call. Batch vouchers at $0.0001 are 1%.
- Stripe MPP sessions: accrue sub-cent, settle in whole cents, forfeit the sub-cent remainder.

**Seller side:** a seller earning $0.008 × 417 = $3.33 from one $5 balance is below every payout minimum (Poe $10, Apify $20/$100, Atlassian $500). Payouts must batch across many customers and months.

##### 7c. Is a per-call cut workable? How marketplaces handle small amounts

- **Yes, as a ledger entry; no, as a payment.** Every marketplace above meters per call in micro-units and settles in batches:
  - **Prepaid balances:** OpenRouter, Hugging Face, treg, fal, Composio credits, Apify's prepaid token.
  - **Micro-USD integer ledgers:** treg's `X-Treg-Cost-Micro`.
  - **Minimum event prices:** Apify's start event is $0.00005.
  - **Rounding up at reservation:** treg rounds to the provider's billing block. **Rounding down at settlement:** Stripe MPP rounds to cents. **Reporting rounded to cents:** Hugging Face usage rows.
  - **Minimum top-ups or fees:** OpenRouter's $0.80 minimum fee; Coinbase's $10 crypto minimum; Apify's $1 x402 minimum.
  - **Monthly payout cycles with minimums and forfeiture.**
- **Spread the fixed card fee.** A $5 minimum top-up is near the floor where a fixed card fee (about $0.30 in the US) stops dominating. The India-acquired cards above carry no fixed fee, which favours small top-ups.

---

#### Could not verify

- Payoneer mass-payout fees and whether an India-based company can use it to pay worldwide (page returned 403). Wise Business eligibility for Indian companies.
- EU Article 9a deemed-supplier wording (EUR-Lex returned empty pages); India IGST s.14 deemed supplier for online services; s.195 / Form 15CA-CB mechanics; India's tax rules on virtual digital assets (all from memory).
- The exact current text of the RBI Payment Aggregators Directions 2025, including any marketplace exemption (seen only through a search summary).
- Google Cloud Marketplace fee page (404); figures come from a search summary of the Vendor Net Revenue Schedule.
- The Coze plugin store and Make partner or creator payouts (search budget exhausted).
- Poe's Creator Monetization FAQ (403) and its eligible-country list; Poe's revenue split.
- The current status and fee of OpenAI's Instant Checkout after its reported March 2026 rework; the 4% figure is from secondary reporting.
- The fee AWS keeps on AgentCore x402 sales beyond the generic 3% "Agentic Commerce" listing fee; the number of x402-enabled AWS listings.
- Mastercard Agent Pay (403). Skyfire and Visa fees and volumes (not published).
- treg's hub seller terms (cut, payouts), minimum top-up, balance expiry and refund policy; the country of its operating entity.
- Draft MCP payments "SEP-2009" (secondary source only; not in the official index of Final or Accepted SEPs).
- Replicate and fal author or partner revenue share; whether Pipedream was acquired by Workday; Smithery's server count; RapidAPI's current API and developer counts.
- Stripe US card pricing (the page geo-redirected to India); Stripe Identity per-check price; RapidAPI's proxy-secret header.
- Any published figure for the staff or annual cost of running a marketplace's seller operations.

## Notes K. Consumer law on prepaid credits and auto-recharge

### K. Consumer-protection and payments rules for a prepaid credit balance with automatic top-up

Research notes, compiled 2026-12-14. Not legal advice. Anything marked "lawyer" needs a lawyer in that jurisdiction to confirm before it is built.

**Source markers (same scheme as file I)**
- **[P]** primary source read on 2026-12-14: statute, regulation, gazette, regulator guidance or press release, or a card network's own document. When the copy came from a mirror (PRS India, Cornell LII, FindLaw, a law site hosting a PIB PDF), the mirror is named.
- **[S]** secondary source (law firm, press, or a search engine's summary of a primary document) used because the primary was unreachable. **Treat as unverified.**
- **[M]** unverified, from memory (knowledge to mid-2026).

**What this file builds on (not repeated):** file I covers RBI's closed-system PPI rule, the RBI e-mandate framework (24-hour pre-debit notice, ₹15,000 limit; Indian cards cannot do instant threshold top-ups), PA licensing, GST and the DPDP Act. File E covers vendor credit practices, Reg E 1005.20's reloadable exclusion as a bare rule, FinCEN's closed-loop rule, EU VAT on vouchers, and refund practice at AI vendors. Cross-references below read "see I 2.3" and so on.

**Access problems (not worked around):** consumeraffairs.nic.in reset the connection; pib.gov.in returned 403 (one PIB release was read from a copy hosted by livelaw.in); consumerhelpline.gov.in and jsalaw.com returned 403; indiacode.nic.in failed TLS; egazette.gov.in failed certificate validation; leginfo.legislature.ca.gov and law.justia.com returned 403 (the California code was read on FindLaw); EUR-Lex HTML and PDF came back empty; legislation.gov.uk came back empty for EU directives and the Consumer Rights Act 2015; federalregister.gov redirected to an "unblock" page (the FTC's own PDF was used instead); a Mastercard developer page and the FTC's 2026 ANPRM press-release URL returned 404. I used 16 web searches in total.

**The design under test:** an Indian company sells a prepaid USD balance (5 USD minimum top-up) through a merchant of record (MoR). The balance is spent only on the company's own service: AI model calls and tools at a markup, and later hosted-server hours. It is non-withdrawable and non-transferable. Customers can opt in to an automatic top-up that charges a saved card when the balance drops below a threshold they set. Later the balance may pay for third-party tools in a marketplace.

---

#### 0. Where each feature is exposed

| Feature | India | United States | European Union | United Kingdom | Card networks |
|---|---|---|---|---|---|
| **Automatic top-up** | Dark patterns: *SaaS billing* (debits without notice) and *subscription trap* (an off-switch that is hard to find; card or auto-debit required for a free tier). E-Commerce Rule 4(9) bans pre-ticked consent. Rule 7(1)(c) requires showing how to cancel regular payments. RBI e-mandate for Indian cards (I 2.3) | ROSCA (negative option feature): disclose, get express informed consent, give a simple way to stop. California ARL ("continuous service"). EFTA for debit cards | CRD Art 22 if pre-ticked; information duties; 14-day withdrawal | DMCCA subscription regime **from 1 Jan 2027**, if an auto top-up counts as a "subscription contract" (likely; lawyer) | Visa/Mastercard "unscheduled credential-on-file" (UCOF) rules: an agreement stating the trigger and amount; records; stop on cancellation or decline; Visa Europe notices |
| **Preselected top-up amount** | *Interface interference*; *basket sneaking* if the total charged exceeds what the user chose; Rule 4(9) | FTC: "A 'pre-checked box' does not constitute affirmative consent"; ARL affirmative consent | Art 22 if an extra payment is added by default | CCRs reg 40 [M]; DMCCA express consent | The amount, or how it is set, must be in the cardholder agreement |
| **Per-use prices with an undisclosed markup** | A markup is not unlawful in itself. It becomes *drip pricing* if price elements are hidden or the amount deducted exceeds the amount shown, and misleading if the company claims to charge cost | FTC Act s.5 deception if the amount deducted differs from the amount shown, or if a false "no markup" claim is made. California all-in pricing law [M] | CRD Art 6(1)(e) (price or how it is calculated); CPC 2025 Principle 1 (show prices in real money) | DMCCA drip-pricing rules [M] | — |
| **Non-withdrawable balance (and any expiry)** | CPA 2019 s.2(46) "unfair contract" [M]; refunds under Rules 4(10) and 7(4) | California Civil Code 1749.5 if the balance counts as a "gift certificate" (unlikely; lawyer); unclaimed property | 14-day withdrawal for unused credit; UCTD Annex 1(d) to (f); German case law on prepaid phone credit | Same, plus CRA 2015 Sch 2 [M] | — |
| **Later: balance pays third-party sellers** | Becomes a PPI needing authorisation (I 2.1); 2026 marketplace duties | Reg E "prepaid account"; money transmission [M] | E-money or a payment service unless an exclusion applies; PSD3/PSR pending | Same under the UK EMRs and PSRs [M] | Marketplace and staged-wallet registration [M] |

---

#### 1. India

##### 1(a) CCPA Guidelines for Prevention and Regulation of Dark Patterns, 2023 [P]

**Source:** Gazette of India Extraordinary, Part III—Sec. 4, No. 783, 30 Nov 2023, CG-DL-E-30112023-250339, F. No. CCPA-1/1/2023-CCPA (Reg.), issued under s.18 of the Consumer Protection Act 2019. PDF on the CCPA's own site: <https://ccpa.doca.gov.in/files/The%20Guidelines%20for%20Prevention%20and%20Regulation%20of%20Dark%20Patterns,%202023_1732707717.pdf> (read 2026-12-14). The CCPA guidelines index (<https://ccpa.doca.gov.in/guidelines.php>, "last updated 29-09-2026") lists **no amendment** to these guidelines.

**Scope and force (verbatim)**
- cl.1(2): in force "on the date of its publication in the Official Gazette" (30 Nov 2023).
- cl.2(1)(e): "'dark patterns' shall mean any practices or deceptive design pattern using user interface or user experience interactions on any platform that is designed to mislead or trick users to do something they originally did not intend or want to do, by subverting or impairing the consumer autonomy, decision making or choice, amounting to misleading advertisement or unfair trade practice or violation of consumer rights;"
- cl.3: "These guidelines shall apply to - (i) all platforms, systematically offering goods or services in India; (ii) advertisers; (iii) sellers." "Platform" takes its meaning from the E-Commerce Rules: "an online interface in the form of any software including a website or a part thereof and applications including mobile applications".
- cl.4: "No person, including any platform, shall engage in any dark pattern practice." cl.5: engaging in any practice in Annexure 1 is deemed engaging in a dark pattern. cl.2(1)(i): the list includes "any other dark pattern that Central Consumer Protection Authority may specify from time to time or otherwise". cl.7: "the decision of the Central Consumer Protection Authority shall be final" on interpretation.
- Annexure 1 preamble: the practices and illustrations "provide only guidance and shall not be construed as an interpretation of law or as a binding opinion or decision as different facts or conditions may entail different interpretations".

**The five definitions requested (verbatim, Annexure 1)**

> **(2) "Basket sneaking"** means inclusion of additional items such as products, services, payments to charity or donation at the time of checkout from a platform, without the consent of the user, such that the total amount payable by the user is more than the amount payable for the product or service chosen by the user:
> Provided that the addition of free samples or providing complimentary services or addition of necessary fees disclosed at the time of purchase, shall not be considered as basket sneaking.
> *Explanation-* The term "necessary fees" means, the fees which is necessary to fulfill the completion of the order such as delivery charges, gift wrapping, additional taxes on the product charged by the government or any other charges which are explicitly disclosed to the consumer at the time of purchase.
> *Illustrations:* (a) automatic addition of paid ancillary services with a pre-ticked box or otherwise to the cart when a consumer is purchasing a product or service; (b) a user purchases a single salon service, but while checking out, a subscription to the salon service is automatically added; (c) automatically adding travel insurance while a user purchases a flight ticket.

> **(5) "Subscription trap"** means the process of- (i) making cancellation of a paid subscription impossible or a complex and lengthy process; or (ii) hiding the cancellation option for a subscription; or (iii) forcing a user to provide payment details or authorization for auto debits for availing a free subscription; or (iv) making the instructions related to cancellation of subscription ambiguous, latent, confusing, cumbersome.

> **(6) "Interface interference"** means a design element that manipulates the user interface in ways that (a) highlights certain specific information; and (b) obscures other relevant information relative to the other information; to misdirect a user from taking an action as desired.
> *Illustrations:* (a) designing a light colored option for selecting "No" in response to a pop-up asking a user if they wish to make a purchase or concealing the cancellation symbol in tiny font or changing the meaning of key symbols to mean the opposite; (b) A 'X' icon on the top-right corner of a pop-up screen leading to opening-up of another advertisement rather than closing it; (c) [the same as (a), printed with a duplication error].

> **(8) "Drip pricing"** means a practice whereby- (i) elements of prices are not revealed upfront or are revealed surreptitiously within the user experience; or (ii) revealing the price post-confirmation of purchase, i.e. charging an amount higher than the amount disclosed at the time of checkout; or (iii) a product or service is advertised as free without appropriate disclosure of the fact that the continuation of use requires in-app purchase; or (iv) a user is prevented from availing a service which is already paid for unless something additional is purchased.
> *Explanation-:* A marketplace e-commerce entity shall not be liable for price fluctuations to the extent attributable to price changes by third party sellers or due to other factors beyond their control.
> *Illustrations:* (a) a flight shown at price X at checkout and charged at a higher Y; (b) a chess app advertised "free" that demands payment after 7 days without disclosure; (c) a gym membership that needs undisclosed special shoes or gloves bought from the gym. [illustrations summarised]

> **(12) "Saas billing"** refers to the process of generating and collecting payments from consumers on a recurring basis in a software as a service (SaaS) business model by exploiting positive acquisition loops in recurring subscriptions to get money from users as surreptitiously as possible.
> *Illustrations:* (a) no notification is given to the user when free trial is converted to paid; (b) silent recurring transactions whereby the user's account is debited without being notified or simply stated auto-renewing monthly subscriptions without telling users; (c) charging customers for features and services they don't use; (d) using shady credit card authorization practices to deceive consumers.

**Application to the design (my reading; lawyer)**

| Feature | Could be caught by | What triggers it | What avoids it |
|---|---|---|---|
| **Automatic top-up** | *SaaS billing* ill. (b) and (d); *subscription trap* (i), (ii), (iii) and (iv); *basket sneaking* ill. (a) and (b) | Auto top-up switched on at checkout by default or through a pre-ticked box; debits with no notice; an off-switch hidden, multi-step or confusingly worded; free credits that require a card and auto-debit authorisation | Off by default; a separate opt-in in which the user sets threshold and amount; a notice for each debit (for Indian cards, 24 h before under RBI, see I 2.3); an off-switch next to the on-switch with plain instructions; free credits without card capture |
| **Preselected top-up amount** | *Interface interference*; *basket sneaking* if the total exceeds the amount the user chose; E-Commerce Rule 4(9) | A larger amount highlighted and the 5 USD option greyed or hidden; any pre-ticked "extra" (bonus pack, fee, donation) | All amounts shown equally; no default, or the minimum as default; the amount confirmed by the user's own click |
| **Per-use prices with an undisclosed markup** | *Drip pricing* (i) and (ii); *SaaS billing* (c) | Deducting more than the per-use price displayed; a "platform fee" or "processing fee" revealed only at checkout; usage billed without visible prices | Show the per-use price actually deducted before use; prices all-in for consumers (GST included, see I 5); no "at cost" or "provider price" claim unless true. A markup that is part of the displayed price is not a hidden "price element" in my reading |
| **Expiring or forfeited unused balance** (if adopted) | *SaaS billing* ill. (c), arguably | Breakage taken silently | No expiry, or a clearly disclosed expiry with warnings and refund on closure (lawyer) |

**Enforcement direction**
- CCPA Advisory of **5 June 2025** (CCPA-1/1/2023-CCPA) [P] <https://ccpa.doca.gov.in/files/Advisory-7.pdf>: "all e-commerce platforms are advised to conduct **self-audits** to identify dark patterns, within 3 months of the issue of this advisory", and are "encouraged to give self-declarations". It restates Rule 4(9) (below).
- PIB release titles seen only in search results (pages returned 403) [S]: "26 Leading E-Commerce Platforms Declare Compliance with Self-Audit to Eliminate Dark Patterns" (PRID 2191948, Nov 2025); "CCPA Acts Against Dark Patterns on Digital Platforms" (PRID 2268302).
- From **1 Jan 2027** a yearly self-audit and a displayed certificate become a rule (1(b) below).

##### 1(b) Consumer Protection (E-Commerce) Rules, 2020 [P]

**Source:** G.S.R. 462(E), 23 Jul 2020, Gazette of India Extraordinary Part II—Sec. 3(i), No. 358 (CG-DL-E-23072020-220661); gazette copy hosted by PRS India: <https://prsindia.org/files/bills_acts/bills_parliament/2021/Consumer%20Protection%20(E-Commerce)%20Rules,%202020.pdf> (read 2026-12-14).

**Who is covered**
- r.2(1)(a): "all goods and services bought or sold over digital or electronic network including digital products". r.2(2): the rules also reach "a e-commerce entity which is not established in India, but systematically offers goods or services to consumers in India".
- r.3(1)(f): an "inventory e-commerce entity" is one "which owns the inventory of goods or services and sells such goods or services directly to the consumers". A company selling its own metered service fits this. A marketplace for third-party tools would also make it a "marketplace e-commerce entity" (r.3(1)(g)).
- r.4(1): must be a company incorporated under the Companies Act and must "appoint a nodal person of contact or an alternate senior designated functionary who is resident in India" (the second limb is printed as a second "(a)").

**Consent: the pre-ticked box rule (verbatim)**
- r.4(9): "Every e-commerce entity shall only record the consent of a consumer for the purchase of any good or service offered on its platform where such consent is expressed through an explicit and affirmative action, and no such entity shall record such consent automatically, including in the form of pre-ticked checkboxes."

**Grievance officer (verbatim)**
- r.4(2)(d): display "contact details like e-mail address, fax, landline and mobile numbers of customer care as well as of grievance officer" (along with legal name, headquarters and branch addresses, and website details).
- r.4(4): "Every e-commerce entity shall establish an adequate grievance redressal mechanism having regard to the number of grievances ordinarily received by such entity from India, and shall appoint a grievance officer for consumer grievance redressal, and shall display the name, contact details, and designation of such officer on its platform."
- r.4(5): "...ensure that the grievance officer referred to in sub-rule (4) acknowledges the receipt of any consumer complaint within forty-eight hours and redresses the complaint within one month from the date of receipt of the complaint."
- r.7(1)(f) (inventory entities): "a ticket number for each complaint lodged, through which the consumer can track the status of their complaint."

**Refunds and charges (verbatim)**
- r.4(8): "No e-commerce entity shall impose cancellation charges on consumers cancelling after confirming purchase unless similar charges are also borne by the e- commerce entity, if they cancel the purchase order unilaterally for any reason."
- r.4(10): "Every e-commerce entity shall effect all payments towards accepted refund requests of the consumers as prescribed by the Reserve Bank of India or any other competent authority under any law for the time being in force, within a reasonable period of time, or as prescribed under applicable laws."
- r.7(1) (inventory entities): show "in a clear and accessible manner, displayed prominently": **(a)** "accurate information related to return, refund, exchange, warranty and guarantee, delivery and shipment, cost of return shipping, mode of payments, grievance redressal mechanism..."; **(c)** "information on available payment methods, the security of those payment methods, **the procedure to cancel regular payments under those methods**, any fees or charges payable by users, **charge back options, if any**, and the contact information of the relevant payment service provider"; **(e)** "total price in single figure of any good or service along with the breakup price for the good or service, showing all the compulsory and voluntary charges, such as delivery charges, postage and handling charges, conveyance charges and the applicable tax". Marketplaces have the same duties under r.5(3)(c)-(d).
- r.7(4): no refusal "to refund consideration, if paid, if such goods or services are defective, deficient spurious, or ... not of the characteristics or features as advertised or as agreed to".
- r.4(11): no entity shall "(a) manipulate the price ... to gain unreasonable profit by imposing on consumers any unjustified price having regard to the prevailing market conditions...; (b) discriminate between consumers of the same class or make any arbitrary classification of consumers affecting their rights under the Act." Reading: a normal markup is fine, but per-customer markups should follow a published rule.
- r.8: the Consumer Protection Act 2019 applies to any violation.

**Amendments to 2026**
- **Consumer Protection (E-Commerce) (Amendment) Rules, 2026**, PIB release "Posted On: 10 SEP 2026" (Release ID 2308759) [P via copy: <https://www.livelaw.in/pdf_upload/2026/09/15/press-release-press-information-bureau-700276.pdf>]. **In force 1 January 2027.** Points that touch this design:
  - "every e-commerce entity to become a partner in the convergence process of the National Consumer Helpline" (r.4(7) was previously "best effort");
  - "Every e-commerce entity shall provide the complainant with a copy of the complaint as recorded by its grievance officer";
  - "E-commerce entities shall comply with the Guidelines for Prevention and Regulation of Dark Patterns, 2023, undertake a yearly self-audit and prominently display a certificate of compliance";
  - "Where a price reduction is announced, the reduced price and prior price shall both be displayed. The 'prior price' means the lowest price at which the goods or services were offered during the 30 days preceding the announcement" (relevant to "bonus credit" promotions);
  - for the later marketplace: seller and product information, no use of consumer information "for specified purposes without express and affirmative consent", and no "bundled fees for services unrelated to the e-commerce platform".
- Gazette reference G.S.R. 789(E) dated 9 Sep 2026 comes from secondary sources only (SCC Online, Bar & Bench, Khaitan) [S]. **The amendment's gazette text was not read.**
- The June 2021 draft amendments (flash sales, chief compliance officer and others) were never notified as drafted [M].

**Related Consumer Protection Act 2019 provisions [M]** (India Code and e-gazette were unreachable)
- s.2(46) "unfair contract": terms "which cause significant change in the rights of such consumer", including "(vi) imposing on the consumer any unreasonable charge, obligation or condition which puts such consumer to disadvantage".
- State and National Commissions can declare such terms null and void (ss.49(2), 59(2)).
- s.2(7): "consumer" excludes a person who obtains services "for any commercial purpose", so business buyers are largely outside.

**Topic 1 verdict.** *Violates:* auto top-up on by default or through a pre-ticked box; debits without notice; an off-switch that is hidden or slow; fees revealed only at checkout or deductions above displayed prices; a larger amount nudged over the minimum; no grievance-officer details, no 48-hour acknowledgement, or no display of how to cancel regular payments and chargeback options; from 2027, no yearly self-audit or certificate. *Keeps it compliant:* a separate explicit opt-in with a user-chosen threshold and amount, a notice for each debit (24 h ahead for Indian cards), an off-switch beside the on-switch, all-in prices and visible per-use prices equal to what is deducted, the r.4 and r.7(1) disclosures, and the 2027 audit and certificate.

---

#### 2. United States

##### 2(a) Restore Online Shoppers' Confidence Act (ROSCA)

**Statute [P]** — 15 U.S.C. §8403, Cornell LII copy <https://www.law.cornell.edu/uscode/text/15/8403> (Pub. L. 111-345, §4, 29 Dec 2010):
> "It shall be unlawful for any person to charge or attempt to charge any consumer for any goods or services sold in a transaction effected on the Internet through a negative option feature (as defined in the Federal Trade Commission's Telemarketing Sales Rule in part 310 of title 16, Code of Federal Regulations), unless the person— (1) provides text that clearly and conspicuously discloses all material terms of the transaction before obtaining the consumer's billing information; (2) obtains a consumer's express informed consent before charging the consumer's credit card, debit card, bank account, or other financial account for products or services through such transaction; and (3) provides simple mechanisms for a consumer to stop recurring charges from being placed on the consumer's credit card, debit card, bank account, or other financial account."

**Definition [P]** — 16 CFR §310.2(w), Cornell copy <https://www.law.cornell.edu/cfr/text/16/310.2>:
> "Negative option feature means, in an offer or agreement to sell or provide any goods or services, a provision under which the customer's silence or failure to take an affirmative action to reject goods or services or to cancel the agreement is interpreted by the seller as acceptance of the offer."

**FTC Enforcement Policy Statement Regarding Negative Option Marketing (2021) [P]** — FTC PDF <https://www.ftc.gov/system/files/documents/public_statements/1598063/negative_option_policy_statement-10-22-2021-tobureau.pdf>. The FTC's page gives the Federal Register date as 4 Nov 2021 (Matter P064202); federalregister.gov blocked the fetch. Key text:
- "Typically, negative option arrangements include, but are not limited to, automatic renewals, **continuity plans**, free-to-pay or fee-to-pay conversions, and prenotification plans." "Continuity plans allow consumers to agree in advance to receive periodic shipments of goods or provision of services ..., which they continue to receive until they cancel the agreement."
- **Disclosures** (at minimum): that the consumer will be charged, "and, if applicable, that the charges will be on a recurring basis, unless the consumer timely takes steps to prevent or stop such charges"; "Each deadline (by date or frequency) by which the consumer must act in order to stop the charges"; "The amount (or range of costs) the consumer will be charged or billed and, if applicable, the frequency of such charges"; "The date (or dates) each charge will be submitted for payment"; "All information necessary to cancel the contract". Written disclosures about the negative option should "appear immediately adjacent to the means of recording the consumer's consent", and "A disclosure is not clear and conspicuous if a consumer needs to take any action, such as clicking on a hyperlink or hovering over an icon, to see it."
- **Consent:** "obtain the consumer's acceptance of the negative option feature offer separately from any other portion of the entire transaction"; "obtain the consumer's unambiguously affirmative consent"; "be able to verify the consumer's consent". Footnote 46: "A 'pre-checked box' does not constitute affirmative consent. In addition, the seller should clearly disclose the name of the billing entity authorized by the consumer's consent." With an MoR, that means naming the MoR as the entity that charges.
- **Cancellation:** "cancellation mechanisms that are at least as easy to use as the method the consumer used to initiate the negative option feature", "at least through the same medium (such as website or mobile application)", and no save offers "that impose unreasonable delays".
- **Reach:** footnote 7: the FTC Act covers practices "involving foreign commerce that cause or are likely to cause reasonably foreseeable injury within the United States" (15 U.S.C. §45(a)(4)(A)). This reaches an Indian seller.
- **Debit cards:** "EFTA prohibits sellers from imposing recurring charges on a consumer's debit cards or bank accounts without written authorization."

**Is an automatic reload a "negative option feature"?** I found no FTC rule, statement or case that names balance-triggered auto-reload. On the definition's words it fits: once the customer has opted in, the seller treats the customer's failure to cancel as acceptance of each later credit purchase. It resembles a "continuity plan" with irregular timing. Safe course: treat ROSCA as applying (lawyer). For a usage-triggered top-up, the "date each charge will be submitted" cannot be known in advance, so disclose the trigger event and amount instead and send a receipt for each charge.

**Status of the 2024 "click-to-cancel" rule**
- Vacated in full by the 8th Circuit on **8 July 2025** on procedural grounds: the FTC skipped the preliminary regulatory analysis that FTC Act s.22 requires [S] (WilmerHale <https://www.wilmerhale.com/en/insights/client-alerts/20250801-eighth-circuit-vacates-the-ftcs-click-to-cancel-rule-but-federal-and-state-regulators-likely-to-remain-active>, Greenberg Traurig, and others). Case name *Custom Communications, Inc. v. FTC* [M].
- The FTC's own rule page [P] <https://www.ftc.gov/legal-library/browse/rules/negative-option-rule> lists a **12 Feb 2026** Federal Register notice, "Revision of the Negative Option Rule, Withdrawal of the CARS Rule, Removal of the Non-Compete Rule To Conform These Rules to Federal Court Decisions", and an **ANPRM of 13 Mar 2026** (press release 11 Mar 2026) seeking "public comment on the need for amendments".
- Position in Dec 2026: no click-to-cancel rule is in force. ROSCA, FTC Act s.5, the TSR and the old Prenotification Plan Rule (which covers only book-of-the-month-style plans) apply. The ANPRM's contents were not read (the press-release URL returned 404).

**EFTA / Regulation E (debit cards) [P]** — Cornell copies <https://www.law.cornell.edu/cfr/text/12/1005.2>, <https://www.law.cornell.edu/cfr/text/12/1005.10>
- §1005.2(k): a "Preauthorized electronic fund transfer" is "an electronic fund transfer authorized in advance to recur at substantially regular intervals." A top-up triggered by a balance threshold is arguably *not* at regular intervals, so §1005.10 may not apply strictly. A *scheduled* monthly top-up would be covered.
- §1005.10(b): such transfers "may be authorized only by a writing signed or similarly authenticated by the consumer. The person that obtains the authorization shall provide a copy to the consumer."
- §1005.10(d): where amounts vary, "written notice of the amount and date of the transfer at least 10 days before the scheduled date", unless the consumer chooses notice only when a transfer "falls outside a specified range of amounts".
- §1005.10(c): stop payment up to three business days before.
- Practical course: get an e-signed authorisation and email a copy (it costs nothing). If a scheduled top-up is ever offered, apply §1005.10(d).

##### 2(b) California Automatic Renewal Law (Bus. & Prof. Code §17600 onward)

**Text** [S: FindLaw copies of the statute, "Current as of January 01, 2026" <https://codes.findlaw.com/ca/business-and-professions-code/bpc-sect-17601/>, <https://codes.findlaw.com/ca/business-and-professions-code/bpc-sect-17602/>; leginfo returned 403. Verbatim fragments are quoted; the rest is the fetch tool's paraphrase.]
- §17601(a)(1) "'Automatic renewal' means a plan, arrangement, or provision of a contract that contains a free-to-pay conversion" or in which a paid subscription or purchasing agreement is automatically renewed **at the end of a definite term** for a subsequent term.
- §17601(a)(5) "'Continuous service' means a plan, arrangement, or provision of a contract that contains a free-to-pay conversion" or in which a paid subscription or **purchasing agreement continues until the consumer cancels the service**.
- §17601(a)(2) offer terms that must be disclosed clearly and conspicuously: (A) "That the subscription or purchasing agreement will continue until the consumer cancels." (B) "The description of the cancellation policy that applies to the offer." (C) "The recurring charges that will be charged to the consumer's credit or debit card or payment account with a third party", whether the amount may change and to what. (D) "The length of the automatic renewal term or that the service is continuous". (E) "The minimum purchase obligation, if any."
- §17601(a)(4): "Consumer" means an individual acquiring goods or services "for personal, family, or household purposes". **Business customers are outside the law.**
- §17601(b): the 2024 amendments (AB 2863 [M]) apply to contracts entered into, amended or extended **on or after 1 July 2025**.

**Requirements (§17602)** [S, same copy]: present the offer terms before the agreement is fulfilled and "in visual or temporal proximity" to the consent request (a)(1); no charge without affirmative consent (a)(2); an acknowledgment containing the offer terms, the cancellation policy and how to cancel, "in a manner that is capable of being retained by the consumer" (a)(3); "express affirmative consent" to the offer terms (a)(4); nothing that undermines consent (a)(5); **keep verification of consent for at least three years, or one year after termination if longer** (a)(6); online sign-up requires online cancellation "exclusively online, at will", through "A prominently located direct link or button" (d)(1); retention offers allowed only alongside a "click to cancel" button (e)(2); cancellation available in the same medium (f); notice of material changes (g)(1) and of price changes "no less than 7 days and no more than 30 days" before they take effect (g)(2); annual reminder for annual plans (h).

**Does an automatic top-up fit?** Not "automatic renewal", because it is not renewed at the end of a definite term. Probably **"continuous service"**: a purchasing agreement (buy X dollars of credit whenever the balance is below Y) that continues until the consumer turns it off. I found no case applying the ARL to auto-reload (lawyer). If it applies: disclose the offer terms beside the toggle, get a separate affirmative consent, send an acknowledgment email, offer one-click off online, keep consent records for at least three years, and give 7 to 30 days' notice before any change in the top-up amount or prices that the company makes. A business that charges without the required consent risks having what it supplied treated as an unconditional gift (§17603) [M].

**Other states:** "more than half the states now have automatic-renewal laws, and many of those laws are as strict or stricter than the FTC's now-vacated Click-to-Cancel Rule" [S] (WilmerHale alert, above).

**California all-in pricing [M]:** SB 478, in force 1 Jul 2024, added Civil Code §1770(a)(29), which makes it unlawful to advertise a price that excludes mandatory fees other than government taxes and shipping. A separate mandatory "processing fee" on top-ups would breach it. A markup built into the per-use price would not.

##### 2(c) Gift-card rules: Regulation E §1005.20 and California Civil Code §1749.5

**Regulation E official interpretation [P]** — CFPB <https://www.consumerfinance.gov/rules-policy/regulations/1005/interp-20/> (the bare exclusion is already in file E 4.4):
- Comment 20(b)(2)-1: a card, code or other device is "'reloadable' if the terms and conditions of the agreement permit funds to be added ... after the initial purchase or issuance".
- Comment 20(b)(2)-2: "'marketed or labeled as a gift card or gift certificate' means directly or indirectly offering, advertising, or otherwise suggesting the potential use of a card, code or other device, as a gift for another person", and it applies "even if it is only occasionally marketed as a gift card". Examples (20(b)(2)-3): using "gift" or "present", or suggesting it "can be given to another person".
- Comment 20(b)(2)-4: the exclusion holds if the issuer and others "maintain policies and procedures reasonably designed to avoid such marketing".
- Comment 20(b)(2)-5: online sales can make "all prepaid products sold on the Web site" look like gift cards.
- Comment 20(a)-1: the section applies "to an account number or bar code that can be used to access underlying funds", so a balance with no physical card is not exempt merely for that reason.
- **Reading:** a reloadable, non-transferable balance that is never offered as a gift is outside §1005.20. A "gift credits" or "buy credits for a friend" feature would bring in the five-year minimum expiry and the dormancy-fee and disclosure rules for those products.

**Reg E "prepaid account" [P]** — §1005.2(b)(3)(i)(D): an account "Whose primary function is to conduct transactions with **multiple, unaffiliated merchants** for goods or services or at automated teller machines, or to conduct person-to-person transfers". A balance spent only with the issuer is outside. **A future marketplace balance spent with many unaffiliated sellers could become a Reg E prepaid account**, with Reg E disclosure, error-resolution and liability duties (lawyer).

**California Civil Code [S: FindLaw copies, "Current as of January 01, 2026"]** <https://codes.findlaw.com/ca/civil-code/civ-sect-1749-45/>, <https://codes.findlaw.com/ca/civil-code/civ-sect-1749-5/>:
- §1749.45(a): "As used in this title, 'gift certificate' includes gift cards and electronic gift cards, but does not include any gift card usable with multiple sellers of goods or services, provided the expiration date, if any, is printed on the card. This exemption does not apply to a gift card usable only with affiliated sellers..."
- §1749.5(a): "It is unlawful for any person or entity to sell a gift certificate to a purchaser that contains any of the following: (1) An expiration date. (2) A service fee, including, but not limited to, a service fee for dormancy, except as provided in subdivision (f)."
- §1749.5(b)(2) (version operative **1 April 2026**): a certificate with "a cash value of less than fifteen dollars ($15) is redeemable in cash for its cash value". The previous figure was $10 [M].
- **Does it reach the design?** The statute does not define "gift certificate" beyond "includes gift cards and electronic gift cards". A non-transferable account balance bought for the buyer's own use is not a gift certificate in the ordinary sense, but class-action plaintiffs have pressed broad readings and I found no controlling case (lawyer). If it applied, any expiry and any dormancy fee would be unlawful for California buyers, and balances under $15 would be cash-redeemable on request. The cheapest hedge is not to expire consumer balances.

##### 2(d) Unclaimed property (one paragraph) [M]
US state unclaimed-property laws commonly make credit balances, customer overpayments and stored-value obligations reportable after 3 to 5 years without owner-initiated activity. Many states exempt gift certificates or stored-value cards (California exempts gift certificates that carry no expiry or fees, Code Civ. Proc. §1520.5) or business-to-business credits. Which state may claim is set by federal common law: first the state of the owner's last known address in the holder's records, then the holder's state of incorporation (*Texas v. New Jersey*, 379 U.S. 674 (1965); *Delaware v. New York*, 507 U.S. 490 (1993)). An Indian holder has no US state of incorporation, so for owners with unknown or foreign addresses the second-priority claim fails. But a state where a US customer lives can claim that customer's dormant balance if the company is within its jurisdiction (doing business there). Some statutes, including the 2016 Revised Uniform Unclaimed Property Act, add rules for foreign or unknown addresses, and contract auditors enforce aggressively. Expiring a balance does not by itself remove exposure where a state treats the forfeited amount as still owed. If the MoR is the seller and holds the funds, it may be the "holder"; the MoR contract should say so. Needs US counsel.

**Topic 2 verdict.** *Violates:* enrolling a US customer in auto top-up without disclosure beside the consent of the trigger, amount, billing entity and how to stop; using a pre-checked box; making turning it off harder than turning it on; charging a debit card without a signed or e-signed authorisation; for California consumers, no acknowledgment, no consent records or no online cancellation; selling "gift" credits that expire. *Keeps it compliant:* the ROSCA and California ARL flow (adjacent disclosures, separate affirmative consent, acknowledgment email, online one-click off, three-year records, notice before changes) plus a balance that is never marketed as a gift and does not expire.

---

#### 3. European Union and United Kingdom

##### 3(a) Consumer Rights Directive 2011/83/EU (as amended by Directive (EU) 2019/2161)

EUR-Lex was unreachable, so the article texts below are **[M]**. For each I verified the **substance in German implementing law** [P, gesetze-im-internet.de, read 2026-12-14; quoted through the fetch tool in short segments or paraphrase].

- **Article 22 (additional payments) [M]:** "Before the consumer is bound by the contract or offer, the trader shall seek the express consent of the consumer to any extra payment in addition to the remuneration agreed upon for the trader's main contractual obligation. If the trader has not obtained the consumer's express consent but has inferred it by using default options which the consumer is required to reject in order to avoid the additional payment, the consumer shall be entitled to reimbursement of this payment."
  German implementation, BGB §312a(3) [P] <https://www.gesetze-im-internet.de/bgb/__312a.html>: an agreement to a payment beyond the price of the main performance "kann ein Unternehmer mit einem Verbraucher nur ausdrücklich treffen" (can be made only expressly); in e-commerce it binds only "wenn der Unternehmer die Vereinbarung nicht durch eine Voreinstellung herbeiführt" (if the trader did not obtain it through a default setting).
  *Application:* a pre-ticked "enable auto top-up", "add bonus pack", "add processing fee" or "add donation" is an Art 22 breach, and the consumer gets the payment back. The top-up amount itself is the main obligation, so a pre-filled amount that the consumer confirms is not an "extra payment". Neutral defaults are still safer.
- **Article 16(a) (services) [M], as amended:** no withdrawal right for "service contracts after the service has been fully performed but, if the contract places the consumer under an obligation to pay, only where the performance has begun with the consumer's prior express consent and acknowledgement that he will lose his right of withdrawal once the contract has been fully performed by the trader".
- **Article 16(m) (digital content) [M], as amended:** no withdrawal right for "the supply of digital content which is not supplied on a tangible medium if the performance has begun and, where the contract places the consumer under an obligation to pay, where: (i) the consumer has provided prior express consent to begin the performance during the right of withdrawal period; (ii) the consumer has provided acknowledgement that he thereby loses his right of withdrawal; and (iii) the trader has provided confirmation in accordance with Article 8(7) or Article 7(2)."
  German implementation, BGB §356 [P] <https://www.gesetze-im-internet.de/bgb/__356.html>: for services (Abs. 5) the right ends once the service is "vollständig erbracht" (fully performed), and, where the consumer must pay, only if the consumer "ausdrücklich zugestimmt hat" (expressly agreed) to an early start and "seine Kenntnis davon bestätigt hat" (confirmed awareness) that the right lapses on full performance. Digital content is in Abs. 6 (express consent, plus confirmation under §312f).
- **Article 10 (information not given) [M]:** if the trader omits the withdrawal information required by Art 6(1)(h), "the withdrawal period shall expire 12 months from the end of the initial withdrawal period". If the information is given within those 12 months, the period ends 14 days after the consumer receives it. BGB §356(3)-(4) [P]: the period does not start before proper information, and the right expires at the latest "zwölf Monate und 14 Tage" (twelve months and 14 days) after the start date.
- **Articles 14(3) and 14(4) [M]:** a consumer who asked for the service to start during the withdrawal period pays a proportionate amount for what was supplied (14(3)). But the consumer "shall bear no cost" for services supplied during the withdrawal period if the trader failed to give the Art 6(1)(h) or (j) information, or if the consumer did not expressly request an early start (14(4)(a)). For digital content, no cost without prior express consent, acknowledgement and confirmation (14(4)(b)).

**Which rule fits AI credits?** A prepaid balance spent on model calls is most naturally a contract for **services** (digital services), not digital content [M; lawyer]. The regulators' closest statement is the **CPC Network's Key Principles on In-game Virtual Currencies, published 21 March 2025** [P] <https://commission.europa.eu/document/download/8af13e88-6540-436c-b137-9853e7fe866a_en?filename=Key+principles+on+in-game+virtual+currencies.pdf>:
- Principle 5, practices to avoid: "Exempting the purchase of in-game virtual currency, **which is not digital content**, from the right of withdrawal" and "Denying consumers' right to withdraw from a contract for the purchase of in-game virtual currency within 14 days **for any in-game virtual currency that remains unused**".
- Principle 1: "their price in real-world money should be clearly and prominently displayed". The design's USD balance already does this.
- Principle 3, practices to avoid: "Offering in-game virtual currencies only in bundles mismatching the value of purchasable ... content and services" and "Denying consumers the possibility to choose the specific amount ... to be purchased". A 5 USD minimum with free choice above it looks fine. Fixed packs that leave unusable remainders do not.
- Principle 6, terms to avoid: "Terms granting traders a right to unilaterally modify the value of in-game virtual currencies"; "Terms granting traders the ability to ban, suspend or remove consumers' access to their accounts or purchased digital content or services without the ability to contest the reason for this action".
- Footnote 1: the principles do not bind authorities or courts.

**Consequences for the design (EU consumers only; business customers are outside the CRD)**
1. A "non-refundable" balance cannot override the **14-day withdrawal right for unused credit**. Refund the unused part on request within 14 days of each top-up, and of enrolling in auto top-up.
2. To charge for credit **used** within those 14 days, the checkout needs (a) the withdrawal information, (b) the consumer's express request for immediate start, with acknowledgement, and (c) confirmation on a durable medium (email).
3. **If the withdrawal information is missing**, the period can run about 12 months longer, and under Art 14(4)(a) the consumer may owe nothing for services used in that period. A consumer could then reclaim the whole top-up.
4. Related duties [M]: Art 6(1)(e) total price including taxes, "or ... the manner in which the price is to be calculated" (per-use rates); Art 6(1)(ea) a statement if the price is personalised by automated decision-making (for example markups that differ per user); Art 8(2) the order button must indicate an obligation to pay ("order with obligation to pay"), or the consumer is not bound.
5. **MoR:** the MoR is the seller of the credit pack and so the "trader" for that sale, and the company is the trader for its own service terms. Both carry duties, and the MoR contract should allocate withdrawal refunds (lawyer).

##### 3(a-UK) United Kingdom

**Subscription contracts regime (DMCCA 2024, Part 4 Chapter 2) — in force for contracts entered into on or after 1 January 2027 [P]**
Source: DBT, *Guidance on the subscription contracts rules (DMCCA and SCRs)*, published 10 December 2026, <https://assets.publishing.service.gov.uk/media/6acf97da2de3184ccf8b814e/subscription-contracts-rules-guidance.pdf>. Regulations: Consumer Subscription Contracts (Cancellation and Information) Regulations 2026, <https://www.legislation.gov.uk/ukdsi/2026/9780348287912> [S: title and date from search; legislation.gov.uk pages came back empty].
- Definition (guidance §2): a contract "between a trader and a consumer, for the supply of goods, services or digital content in return for the consumer's payment, **which will auto-renew (and the consumer automatically charged) unless the consumer takes action to stop it**, and which is not an excluded contract" (statutory definition in DMCCA s.254, not read).
- "Renewal payment" (glossary, DMCCA s.258(7)): "A payment for which the consumer automatically becomes liable under a subscription contract and which the consumer could avoid by exercising a contractual right to bring the contract to an end". "Bringing a contract to an end" means stopping it "continuing or renewing automatically".
- FAQ 3: business-to-business contracts are not covered. FAQ 9: "traders who sell to UK consumers need to comply". FAQ 11: duties fall on "the trader with whom the consumer enters into the subscription contract" (relevant to MoR and app-store sales). FAQ 7: express consent "cannot be inferred from silence, a pre-ticked box, or merely accepting the trader's general terms and conditions."
- **Does an automatic top-up fit?** Probably. Each automatic charge is a payment the consumer becomes liable for automatically and could avoid by switching the feature off. The guidance does not mention top-ups, and s.254 was not read (lawyer). If it fits:
  - **Key pre-contract information** in the checkout flow itself, not behind a link (FAQ 17). Annex A includes "The frequency of payments ... and the minimum amount ... (**or how that amount is to be calculated if the amount cannot reasonably be calculated in advance**)", the minimum total amount, how to end the contract, when reminder notices will be sent, and a summary of cooling-off rights.
  - Full information on a durable medium after the contract is made. The last step must expressly acknowledge an obligation to pay, or "the consumer is not bound".
  - **Reminder notices** on a durable medium (email, SMS; not in-app pop-ups) "roughly every six months" for rolling contracts, sent before the relevant renewal payment, within a period stated in the key information that is "reasonable". Usage-triggered timing makes this awkward. A periodic reminder that the arrangement is active, plus a receipt for each charge, is the likely practical answer (lawyer).
  - **Exit online** that is "straightforward"; email alone is not enough. An **end-of-contract notice within 24 hours** if ended online.
  - **14-day initial cooling-off.** For services the consumer pays proportionately only if the trader gave the cooling-off information and the consumer gave "express consent for the trader to begin the supply"; otherwise the consumer pays nothing for services used. Missing information extends the period by up to 12 months. Refunds within 14 days, to the original payment method.
  - Breach of four "relevant implied terms" (key information, reminders, a reasonable reminder period, straightforward exit) lets the consumer cancel and recover payments from the relevant date. CMA direct enforcement can bring "financial penalties ... (up to £300,000 or 10% of global turnover, whichever is higher)".
- One-off top-ups outside the regime stay under the Consumer Contracts (Information, Cancellation and Additional Charges) Regulations 2013 (guidance p.7 [P]). Their regs 36-37 (services and digital content) and reg 40 (no default-option additional payments) mirror CRD Arts 16 and 22 [M].
- Unfair commercial practices under DMCCA Part 4 Chapter 1, in force 6 April 2025 [M], require the headline price to include unavoidable fees. The CMA's guidance (CMA207) treats drip pricing as unlawful [M].

##### 3(b) Payments law: PSD2 and the E-Money Directive

- **PSD2 Art 62(4) (surcharge ban) [M]:** "In any case, Member States shall ensure that the payee shall not request charges for the use of payment instruments for which interchange fees are regulated under Chapter II of Regulation (EU) 2015/751 and for those payment services to which Regulation (EU) No 260/2012 applies."
  German implementation, BGB §270a [P] <https://www.gesetze-im-internet.de/bgb/__270a.html>: "Eine Vereinbarung, durch die der Schuldner verpflichtet wird, ein Entgelt für die Nutzung einer SEPA-Basislastschrift ... [oder] einer Zahlungskarte zu entrichten, ist unwirksam" (an agreement to pay a fee for using SEPA debit, SEPA transfer or a payment card is void). For cards this applies "nur bei Zahlungsvorgängen mit Verbrauchern" (only to consumer transactions) covered by the Interchange Fee Regulation.
  CRD Art 19 [M] / BGB §312a(4) [P]: any fee for a means of payment is void if there is no common, reasonable free option, or if it exceeds the trader's cost.
  The UK bans consumer-card surcharges under the Consumer Rights (Payment Surcharges) Regulations 2012 as amended in 2018 [M].
  *Application:* a separate "card processing fee" line on top-ups (as OpenRouter charges, file E) is unlawful for EU and UK consumers using consumer cards. A **markup built into per-use prices is not a surcharge.** When the MoR is the payee, the rule binds the MoR's checkout too.
- **PSD2 Art 3(k) (limited-network exclusion) [M]:** excludes "services based on specific payment instruments that can be used only in a limited way, that meet one of the following conditions: (i) instruments allowing the holder to acquire goods or services only in the premises of the issuer or within a limited network of service providers under direct commercial agreement with a professional issuer; (ii) instruments which can be used only to acquire a very limited range of goods or services; (iii) [single-Member-State social or tax instruments]". Art 37(2) requires notifying the regulator once transactions exceed EUR 1 million over 12 months.
  German implementation [P]: ZAG §2(1) Nr. 10 <https://www.gesetze-im-internet.de/zag_2018/__2.html>, with (a) "für den Erwerb von Waren oder Dienstleistungen in den Geschäftsräumen des Emittenten" or "innerhalb eines begrenzten Netzes von Dienstleistern" (on the issuer's premises, or within a limited network of service providers), and (b) "eines sehr begrenzten Waren- oder Dienstleistungsspektrums" (a very limited range of goods or services). §2(2): notify BaFin if 12-month volume exceeds "1 Million Euro".
- **E-Money Directive 2009/110/EC Art 2(2) [M]:** "'electronic money' means electronically, including magnetically, stored monetary value as represented by a claim on the issuer which is issued on receipt of funds for the purpose of making payment transactions ..., and **which is accepted by a natural or legal person other than the electronic money issuer**". Art 1(4) excludes value stored on Art 3(k) instruments.
  German implementation [P]: ZAG §1(2) Satz 3 <https://www.gesetze-im-internet.de/zag_2018/__1.html> ("der auch von anderen natürlichen oder juristischen Personen als dem Emittenten angenommen wird": that is also accepted by persons other than the issuer) and Satz 4 ("Kein E-Geld ist ein monetärer Wert, der auf Instrumenten im Sinne des § 2 Absatz 1 Nummer 10 gespeichert ist": value stored on limited-network instruments is not e-money).
- **Reading:** a balance accepted only by the company, for the company's own services, is **not e-money** (no acceptance by anyone else) and is not a payment instrument. It needs no licence. **If the balance pays third-party sellers**, it is accepted by persons other than the issuer and becomes e-money issuance or a payment service, unless (i) the limited-network or very-limited-range exclusion fits and is notified above EUR 1m, or (ii) the company is truly the reseller (it buys each tool use and sells it in its own name, so sellers are paid as suppliers). The commercial-agent exclusion in PSD2 Art 3(b) helps only an agent acting for one side alone [M]. A marketplace collecting for many sellers should use a licensed PSP's split-payment product (lawyer; same structure question as I 2.1).
- **PSD3/PSR status [S]:** an EBA speech of October 2026 (seen via search: <https://www.eba.europa.eu/sites/default/files/2026-10/76bb7c6b-29df-4211-b827-2e6b35225067/Payments%20Tomorrow%20Conference%20speech.pdf>) says Official Journal publication "has been delayed several times" and is "estimated to take place in December 2026 or January 2027". Council documents show the Council's position adopted on 28 Oct 2026. PSD3 repeals the E-Money Directive (e-money institutions become payment institutions). How the PSR reshapes the limited-network exclusion was not verified; my recollection [M] is that it keeps the exclusion with tighter conditions and EBA guidelines (EBA/GL/2022/02 already apply). The UK keeps the same exclusions in the PSRs 2017 and EMRs 2011, with FCA guidance in PERG [M].

##### 3(c) Unfair terms: expiring or non-refundable prepaid credit

- **Unfair Contract Terms Directive 93/13/EEC [M]:** a non-negotiated term is unfair if it causes a significant imbalance contrary to good faith (Art 3(1)). The Annex's indicative list includes (d) permitting the trader "to retain sums paid by the consumer where the latter decides not to conclude or perform the contract, without providing for the consumer to receive compensation of an equivalent amount from the seller or supplier where the latter is the party cancelling the contract"; (e) disproportionately high compensation; and **(f)** "authorizing the seller or supplier to dissolve the contract on a discretionary basis where the same facility is not granted to the consumer, or **permitting the seller or supplier to retain the sums paid for services not yet supplied by him where it is the seller or supplier himself who dissolves the contract**".
  *Application:* keeping unused balances when the company closes, bans or suspends an account (other than for proven fraud), or discontinues the service, is squarely grey-listed. CPC Principle 6 (3(a)) says the same for virtual currencies.
- **UK, Consumer Rights Act 2015 Sch 2 Part 1 [M]:** paras 4, 5 and 7 mirror UCTD (d), (e) and (f), including a term "permitting the trader to retain the sums paid for services not yet supplied by the trader where it is the trader who dissolves the contract". The CMA's unfair-terms guidance (CMA37, 2015) discusses prepayment and forfeiture terms [M; not fetched].
- **German decisions on prepaid phone credit [S]** (search summaries and press reports; judgments not read):
  - BGH, judgment of 12 Jun 2001, **XI ZR 274/00**: an expiry clause for remaining prepaid value (telephone cards) was invalid under former §9 AGBG (now §307 BGB); "no sufficient justification for the forfeiture of remaining credit without replacement" (<https://www.ra-kotz.de/telefonkarten2.htm>, <https://www.rechtslupe.de/zivilrecht/unverfallbare-prepaid-guthaben-3902>).
  - OLG München, judgment of 22 Jun 2006, **29 U 2294/06** (affirming LG München I, 12 O 16098/05; mobile operator O2): invalid were a clause letting prepaid credit lapse after 365 days unless topped up within a month, and a clause forfeiting any remaining credit at contract end (<https://www.teltarif.de/arch/2006/kw25/s22087.html>, <https://www.computerwoche.de/article/2638685/gericht-untersagt-verfall-von-prepaid-guthaben-fuer-handys.html>).
  - OLG Schleswig, 2012, **2 U 2/11**: a fee for paying out remaining credit at contract end was invalid (<https://winfuture.de/news,68900.html>; date reported as 27 or 29 Mar 2012).
  - BGH, 9 Oct 2014, **III ZR 33/14**: a prepaid clause letting delayed roaming and premium charges push the balance negative is **valid if clearly explained**. The court accepted that prepaid customers normally expect their cost risk to be capped at the credit loaded (<https://www.haufe.de/id/entscheidung/bgh-urteil-vom-09102014-iii-zr-3314-HI7435241.html>, opened). This matters for the small negative balances that metering lag creates (file E 6.4): disclose them clearly, or cap them by reserve-then-settle.
- **UK CMA guidance on in-game currency or prepaid balances:** none found. The OFT's 2014 Principles for online and app-based games exist [M] but were not fetched. The EU CPC principles above are the nearest regulator text.

**Topic 3 verdicts.**
*EU consumer law — violates:* refusing refunds of unused credit within 14 days; omitting withdrawal information (risk of a period about 12 months longer and of owing nothing for services used); no express-consent-and-acknowledgment step before credits are used; pre-ticked extras. *Keeps it compliant:* a 14-day refund of unused credit, an explicit "start now" consent with acknowledgment, email confirmation, and per-use prices shown in real money.
*UK, from 1 Jan 2027 — violates:* an auto top-up without in-flow key information, six-monthly reminders, online exit and 24-hour end notices. *Keeps it compliant:* building those notices into the toggle.
*Payments — violates:* a separate card fee for EU or UK consumers; letting the balance pay third-party sellers without a licence or exclusion. *Keeps it compliant:* the markup inside prices, and a closed loop (or reseller-of-record or a licensed PSP for the marketplace).
*Unfair terms — violates:* expiry, forfeiture on closure or termination, unilateral repricing of the balance, account bans without appeal. *Keeps it compliant:* no expiry for consumers (or long expiry with warnings and refund on request), refund of the balance when the company closes the account or ends the service, and an appeal route.

---

#### 4. Card networks: charging a stored card for an automatic top-up

**Visa [P]** — *Improving Authorization Management for Transactions with Stored Credentials* (Visa, © 2017, "VBS 10.MAY.17"), <https://usa.visa.com/dam/VCOM/global/support-legal/documents/stored-credential-transaction-framework-vbs-10-may-17.pdf>. **This guide dates from 2017.** The current Visa Core Rules and Visa Product and Service Rules govern and were not read.
- An automatic top-up is the textbook **Unscheduled Credential-on-File (UCOF)** transaction: "A transaction using a stored credential for a fixed or variable amount that does not occur on a scheduled or regularly occurring transaction date, where the cardholder has provided consent for the merchant to initiate one or more future transactions. **An example of such transaction is an account auto-top up transaction.**" UCOF transactions "are triggered by events that do not occur at a scheduled interval—for example, a cardholder sets up a reload of their account with the merchant based on usage thresholds". They are flagged "C" in the POS Environment field, with POS Entry Mode "10".
- On first storage: follow Visa's disclosure and consent rules; submit the payment, or an Account Verification if nothing is due, flagged as storage. "If either the first payment or the Account Verification authorization is declined, the credential cannot be considered a stored credential, and the merchant must not use the credential for any subsequent transactions."
- **Consent agreement provisions**, made before storing. "Basic requirements": "Truncated version of the stored credentials (i.e., last four digits of PAN)"; "How the cardholder will be notified of any changes to the consent agreement"; "The expiration date of the consent agreement, if applicable"; "How the stored credential will be used". When the merchant will initiate transactions, also: "Cancellation and refund policies"; "Location of merchant"; "**Transaction amount or how it will be calculated**"; "Convenience fee or surcharge (if permitted and applicable)"; "**The frequency (recurring) or event (unscheduled) that will prompt the transaction**".
- **Handling:** "Notify the cardholder in the event of a change to the agreement"; "Retain the agreement for duration of the consent; provide it to the issuer upon request"; "Where required by applicable laws or regulations, provide to the cardholder a record of the consent".
- **Do not complete a transaction:** "Beyond the duration expressly agreed by the cardholder", "If the cardholder requests that the merchant ... change the payment method", "If the cardholder cancels according to the agreed cancellation policy", or "**If the merchant ... receives a decline response**".
- **Europe:** "Provide notification ... for Unscheduled COF transactions (**two business days**) before any of the following: End of trial period; **More than six months have elapsed since the previous transaction in the series**; Any change to the agreement including date, amount, or how it is calculated."
- Retry limits [M]: Visa's excessive-reattempt rules (about 15 retries per card in 30 days) and decline-code categories that forbid retrying. Mastercard has merchant advice codes to the same effect.

**Mastercard [S: search-engine quotation of the primary rules; PDF not opened]** — *Transaction Processing Rules* <https://www.mastercard.com/content/dam/mccom/shared/business/support/rules-pdfs/transaction-processing-rules.pdf>:
- "A Credential-on-file Transaction occurs when a Cardholder **expressly authorizes** a Merchant to store the Cardholder's Mastercard or Maestro Account data (meaning PAN and expiration date) for subsequent use."
- The acquirer must "ensure that the Merchant **retains the Cardholder's written agreement** to the terms of a Credential-on-file Transaction arrangement".
- Merchant-initiated "unscheduled" COF transactions carry indicator **M101**; the initial cardholder transaction carries **C101**.
- For MITs on or after **23 Oct 2026**, the acquirer must pass a transaction-link identifier from the original cardholder-initiated transaction.
- Mastercard Gateway documentation [P] <https://na.gateway.mastercard.com/api/documentation/integrationGuidelines/supportedFeatures/pickAdditionalFunctionality/storedCredentials.html>: "the first transaction must be a CIT which provides the cardholder's approval for the entire series"; unscheduled payments need "a payment agreement with the payer that authorizes you to initiate subsequent unscheduled payments" (agreement.type UNSCHEDULED, described as a "Standing instruction agreement").

**Related [M]**
- **Strong customer authentication:** in the EU and UK, merchant-initiated top-ups are outside SCA if the mandate was set up with SCA (EBA Q&As). India: see I 2.3.
- **Surcharges:** in the US, Visa and Mastercard allow credit-card surcharges up to 3% with prior notice and disclosure, never on debit, and some states ban them. In the EU and UK they are banned for consumer cards (3(b)).
- **MoR:** the MoR is the merchant for network purposes. Its checkout must capture the stored-credential agreement and flag initial and subsequent top-ups (C/"10" for Visa; C101/M101 for Mastercard). The company should confirm the MoR supports UCOF top-ups and sends or allows the required notices, and that the descriptor and the consent screen name the billing entity (also an FTC point, 2(a)).

**Topic 4 verdict.** *Violates:* charging the saved card for top-ups without a prior agreement stating the trigger event, amount (or how it is set), cancellation and refund policy and merchant location; continuing after the cardholder cancels, changes card, or after a decline; in Europe, no two-business-day notice after six months without a top-up or when terms change; no record of consent. *Keeps it compliant:* a consent screen showing the last four digits, "charge $X when the balance falls below $Y", how to turn it off, the refund policy and the merchant location; stored consent records; receipts; stopping on decline with limited retries; an MoR that flags UCOF correctly.

---

#### 5. One design that satisfies all four areas (practical checklist; lawyer to confirm)

1. **Auto top-up off by default.** Turn it on only in a separate step after a completed purchase (never a pre-ticked box at checkout). The customer chooses threshold and amount; any default is the minimum, with all amounts shown equally. An optional monthly cap helps both consumers and fraud control (file E 5.3).
2. **Disclosure beside the switch** (US ROSCA and ARL, UK key information, Visa and Mastercard): "Charges $X to card ending 1234 whenever your balance falls below $Y, until you turn this off. Charged by [MoR] on behalf of [company]. Turn off any time in Billing. Refund policy: [link]." For UK consumers, also the minimum total amount, when reminders will come, and a cooling-off summary, all in the flow (not behind a link).
3. **The button says what it does** ("Turn on auto top-up — charges $X each time"). Log the consent: timestamp, text version, IP. Keep it at least three years after the arrangement ends (California) and for the life of the consent (Visa).
4. **Email confirmation** (California acknowledgment, UK durable-medium full information, EU confirmation, Reg E copy for debit cards). **A receipt for each top-up.** For Indian-issued cards, the RBI's 24-hour pre-debit notice (I 2.3). For Visa Europe cards, notice two business days ahead if six months have passed since the last top-up or the terms change. For UK consumers, a reminder at least every six months.
5. **Off-switch on the same page as the on-switch**, working immediately and online, with a confirmation email within 24 hours (UK). No retention flow that delays, and no feedback form required. Stop automatically when a charge is declined, and ask the customer.
6. **Prices:** all-in top-up price (taxes included for consumers where required); per-use prices shown before use and exactly what is deducted; balance in real currency; **no separate card or processing fee** (a markup inside prices instead); no "at cost" or "no markup" claim unless true; promotions show the prior 30-day price (India from 2027).
7. **Refunds and expiry:** refund unused credit on request within 14 days of each top-up and of enrolling in auto top-up (EU and UK; simplest to offer worldwide). Refund the balance when the company closes an account without fraud or ends the service. **No expiry for consumer balances**, or, if expiry is wanted, at least 12 months with warnings and refund on request (lawyer per country). No dormancy fees. Word "non-withdrawable" as "not redeemable for cash except where the law or these terms say otherwise", and honour it in practice.
8. **India operations:** grievance officer published (48-hour acknowledgement, one-month resolution, a ticket number, and from 2027 a copy of the complaint as recorded); a nodal officer resident in India; the r.7(1) payment, refund and chargeback disclosures; NCH convergence; a yearly dark-pattern self-audit and displayed certificate from 1 Jan 2027.
9. **Never market credits as a gift** (Reg E §1005.20, California Civil Code §1749.5).
10. **Marketplace (later):** keep the balance closed-loop (company as reseller of record), or route third-party payments through a licensed PSP. Re-check PPI (I 2.1), e-money and payment services (3(b)), the Reg E prepaid account (2(c)), state money transmission, and card-network marketplace and staged-wallet registration before launch.

#### 6. Questions for a lawyer

1. Is a threshold-triggered auto top-up a "negative option feature" (ROSCA), a "continuous service" (California ARL) and a "subscription contract" (DMCCA s.254)? If it is the last, how are the reminder-notice timing rules met when payments are triggered by usage?
2. Under the CRD and the UK CCRs and DMCCA, is a purchase of AI credits a service contract (withdrawal until fully performed)? How is the "proportionate amount" for credits used during the 14 days computed? With an MoR, who owes the withdrawal refund?
3. Can a 12-month expiry or a non-refundable clause survive in the EU (UCTD, German case law), the UK (CRA Sch 2), California (Civil Code §1749.5, if the balance is a "gift certificate") and India (CPA s.2(46))? Is "SaaS billing" illustration (c) a risk for breakage?
4. For the marketplace: does the reseller-of-record structure keep the balance outside e-money and payment services (EU/UK), the Reg E prepaid account and money transmission (US), and PPI and PA rules (India)?
5. Unclaimed property: is an Indian holder with US customers exposed, and is the holder the company or the MoR?
6. Does the Consumer Protection (E-Commerce) (Amendment) Rules, 2026 gazette text (not read) add anything on subscriptions, auto-debit or refunds beyond the PIB summary?

#### 7. What I could not verify

1. **EU texts** of CRD Arts 10, 14, 16, 22 (as amended by 2019/2161), PSD2 Arts 3(k), 37(2), 62(4), EMD2 Arts 1(4) and 2(2), and the UCTD Annex: EUR-Lex returned empty pages. Quoted from memory; substance checked against German implementing law only (BGB §§270a, 312a, 356; ZAG §§1, 2), read through the fetch tool's short excerpts and translations.
2. **UK statutory texts:** DMCCA s.254 and ss.256-266, the 2026 Subscription Regulations, CRA 2015 Sch 2, CCRs 2013 regs 36, 37 and 40, and the Payment Surcharges Regulations (legislation.gov.uk empty). The DMCCA analysis rests on DBT's December 2026 guidance.
3. **India:** the gazette text of the E-Commerce (Amendment) Rules, 2026 (G.S.R. number and date from secondary sources; only the PIB release read); CPA 2019 ss.2(7), 2(46), 49(2), 59(2) (India Code TLS failure, e-gazette certificate failure); CCPA enforcement actions on dark patterns (PIB 403).
4. **California:** statute text read on FindLaw, not leginfo (403), partly paraphrased by the fetch tool; whether any court has applied the ARL to auto-reload; whether "gift certificate" reaches a non-gift prepaid account balance; the former $10 cash-out threshold and the bill that raised it to $15; SB 478 / Civil Code §1770(a)(29) (from memory).
5. **FTC:** whether the FTC or any court has treated auto-reload of prepaid balances as a negative option; the contents of the March 2026 ANPRM (press release 404); the Federal Register citation of the 2021 policy statement; the case name of the 8th Circuit decision.
6. **Card networks:** the current Visa Core Rules (only the 2017 Visa guide read); Mastercard's Transaction Processing Rules text (search quotation only); the retry limits and surcharge rules (from memory).
7. **German judgments** (secondary reports only; BGH XI ZR 274/00's facts as reported); the date of OLG Schleswig 2 U 2/11.
8. **UK CMA guidance** on in-game currency or prepaid balances: none found; OFT 2014 principles not fetched; CMA37 and CMA207 not fetched.
9. **PSD3/PSR:** final text, publication date and changes to the limited-network exclusion; EBA GL 2022/02 contents.
10. **Unclaimed property:** entirely from memory.
11. **EBA Q&A on SCA for merchant-initiated transactions:** from memory.
12. A **2026 Commission notice in the Official Journal** (reference C/2026/3601) reported in a search result as citing the CPC principles on withdrawal for unused in-game currency: not opened; status and title unknown.
13. The status of the EU **Digital Fairness Act** proposal: not checked.

## Notes L. India: a balance loaded by hand (2026-12-19)

### India check: manual prepaid top-up design vs dark-pattern and consumer law

Date of research: 2026-12-19. Verification task (an earlier answer said "not a dark pattern").

Labels: [P] primary text read today (official site, or a named mirror of the official text);
[S] secondary (press, law-firm note, search-result snippet); [M] from memory, not verified today.

Web searches used: 8 of 8. Fetches are listed per source.

---

#### 1. Guidelines for Prevention and Regulation of Dark Patterns, 2023

Source [P]: official CCPA PDF, https://ccpa.doca.gov.in/files/The%20Guidelines%20for%20Prevention%20and%20Regulation%20of%20Dark%20Patterns,%202023_1732707717.pdf
(Gazette of India Extraordinary, Part III Sec. 4, No. 783, 30 Nov 2023; F. No. CCPA-1/1/2023-CCPA-(Reg); ADVT.-III/4/Exty./569/2023-24; signed Nidhi Khare, Chief Commissioner). Read in full (Hindi and English).

Enabling power: "In exercise of the powers conferred by section 18 of the Consumer Protection Act, 2019 (35 of 2019), the Central Consumer Protection Authority hereby issues the following guidelines to provide for the prevention and regulation of dark patterns".

Clause 1(2): "It shall come into force on the date of its publication in the Official Gazette."

Clause 2 definitions (relevant):
- (d) "“commercial gains” mean monetary gain or financial advantage of any kind;"
- (e) "“dark patterns” shall mean any practices or deceptive design pattern using user interface or user experience interactions on any platform that is designed to mislead or trick users to do something they originally did not intend or want to do, by subverting or impairing the consumer autonomy, decision making or choice, amounting to misleading advertisement or unfair trade practice or violation of consumer rights;"
- (g) "“platform” under these guidelines shall have the same meaning as defined under Consumer Protection (E-Commerce) Rules, 2020;"
- (i) "“specified dark patterns” mean the dark patterns as listed and defined in Annexure 1 and shall include any other dark pattern that Central Consumer Protection Authority may specify from time to time or otherwise;"
- (j) "“user” shall mean any person who accesses or avails any computer resource of a platform."
- (2) "The words and expressions used in these guidelines but not defined, and defined in the Act, shall have the same meaning as respectively assigned to them in the Act."

Clause 3: "Application. - These guidelines shall apply to - (i) all platforms, systematically offering goods or services in India; (ii) advertisers; (iii) sellers."
Clause 4: "Prohibitions against engaging in dark patterns. - No person, including any platform, shall engage in any dark pattern practice."
Clause 5: "Conditions for dark patterns. - Any person, including any platform, shall be considered to be engaging in a dark pattern practice if it engages in any practice specified in Annexure 1 of the guidelines."
Clause 6: "Guidelines not in derogation of other laws. –– Where a dark pattern practice is regulated under any other law for the time being in force or the rules or regulations made thereunder, the provisions contained in these guidelines shall be in addition to and not in derogation of such other laws."
Clause 7: "Interpretation- In case of any ambiguity or dispute in interpretation of the guidelines, the decision of the Central Consumer Protection Authority shall be final."

Penalty/enforcement: the Guidelines contain NO penalty clause. Enforcement is through the Act (ss.18-22, 88-89, below). [P]

Annexure 1 preamble: "The dark pattern practices and illustrations specified below provide only guidance and shall not be construed as an interpretation of law or as a binding opinion or decision as different facts or conditions may entail different interpretations:"

NOTE: clause 4 prohibits "any dark pattern practice" (the general definition in 2(1)(e)), and clause 2(1)(i) lets CCPA specify more "from time to time or otherwise". So a design outside the 13 entries can still be caught by the general definition. This is the main reason "not a dark pattern" is too broad as a conclusion.

Annexure 1 entries requested (verbatim, English text):

(1) "“False Urgency” means falsely stating or implying the sense of urgency or scarcity so as to mislead a user into making an immediate purchase or taking an immediate action, which may lead to a purchase, including -
(i) showing false popularity of a product or service to manipulate user decision;
(ii) stating that quantities of a particular product or service are more limited than they actually are.
Illustrations:
(a) presenting false data on high demand without appropriate context. For instance, “Only 2 rooms left! 30 others are looking at this right now”;
(b) falsely creating time-bound pressure to make a purchase, such as describing a sale as an ‘exclusive’ sale for a limited time only for a select group of users."

(3) "“Confirm shaming” means using a phrase, video, audio or any other means to create a sense of fear or shame or ridicule or guilt in the mind of the user so as to nudge the user to act in a certain way that results in the user purchasing a product or service from the platform or continuing a subscription of a service, primarily for the purpose of making commercial gains by subverting consumer choice.
Illustrations:
(a) a platform for booking flight tickets using the phrase “I will stay unsecured”, when a user does not include insurance in their cart;
(b) a platform that adds a charity in the basket without user’s consent and uses a phrase such as “charity is for rich, I don’t care” when a user prefers to opt out of contributing towards charity."

(4) "“Forced action” mean forcing a user into taking an action that would require the user to buy any additional goods or subscribe or sign up for an unrelated service or share personal information in order to buy or subscribe to the product or service originally intended by the user.
Illustrations:
(a) prohibiting a user from continuing with the use of product or service for the consideration originally paid and contracted for, unless they upgrade for a higher rate or fees;
(b) forcing a user to subscribe to a newsletter in order to purchase a product;
(c) forcing a user to download an unintended or unrelated separate app to access a service originally advertised on another app e.g. A user downloads app, X, meant for listing houses for renting. Once the user downloads X, they are forced to download another app, Y, for hiring a painter. Without downloading Y, the user is unable to access any services on X;
(d) forcing a user to share personal information linked with Aadhar or credit card, even when such details are not necessary for making the intended purchase;
(e) forcing a user to share details of his contacts or social networks in order to access products or services purchased or intended to be purchased by the user;
(f) Making it difficult for consumers to understand and alter their privacy settings, thereby encouraging them to give more personal information than they mean to while making the intended purchase."

(6) [re-quoted because it bears on (iii) and (ix)] "“Interface interference” means a design element that manipulates the user interface in ways that (a) highlights certain specific information; and (b) obscures other relevant information relative to the other information; to misdirect a user from taking an action as desired.
Illustrations:
(a) designing a light colored option for selecting “No” in response to a pop-up asking a user if they wish to make a purchase or concealing the cancellation symbol in tiny font or changing the meaning of key symbols to mean the opposite;
(b) A ‘X’ icon on the top-right corner of a pop-up screen leading to opening-up of another advertisement rather than closing it;
(c) designing a virtually less prominent designing a light colored option for selecting “No” in response to a pop-up asking a user if they wish to make a purchase." (sic)

(7) "“Bait and switch” means the practice of advertising a particular outcome based on the user’s action but deceptively serving an alternate outcome.
Illustrations:
(a) a seller offers a quality product at a cheap price but when the consumer is about to pay or buy, the seller states that the product is no longer available and instead offers a similar looking product but more expensive;
(b) a product is unavailable but is falsely shown as available to lure the consumer to move it to the shopping cart. Once the consumer moves it to the shopping cart, it is revealed that the product is ‘out of stock’ and instead, a higher-priced product is now available."

(8) [re-quoted: decides (iv), (ix), (x)] "“Drip pricing” means a practice whereby-
(i) elements of prices are not revealed upfront or are revealed surreptitiously within the user experience; or
(ii) revealing the price post-confirmation of purchase, i.e. charging an amount higher than the amount disclosed at the time of checkout; or
(iii) a product or service is advertised as free without appropriate disclosure of the fact that the continuation of use requires in-app purchase; or
(iv) a user is prevented from availing a service which is already paid for unless something additional is purchased.
Explanation-: A marketplace e-commerce entity shall not be liable for price fluctuations to the extent attributable to price changes by third party sellers or due to other factors beyond their control.
Illustrations: ... (b) A consumer has downloaded a mobile application for playing chess, which was advertised as ‘play chess for free’. However, after 7 days, the app asked for a payment to continue playing chess. The fact that the free version of the game is available only for a limited time, i.e., 7 days in this case, was not disclosed to the consumer at the time of downloading the mobile application; ..."

(9) "“Disguised advertisement” means a practice of posing, masking advertisements as other types of content such as user generated content or new articles or false advertisements, which are designed to blend in with the rest of an interface in order to trick customers into clicking on them.
Explanation-
(a) for the purposes of this paragraph, the expression “disguised advertisement” shall also include misleading advertisement as defined in clause 2(28) of the Act and the “Guidelines for Prevention of Misleading Advertisements and Endorsements for Misleading Advertisements, 2022” shall also be applicable to it.
(b) in relation to content posted by a seller or an advertiser on a platform, the responsibility of making the disclosure that such content is an advertisement shall be on such seller or advertiser."

(10) "“Nagging” means a dark pattern practice due to which a user is disrupted and annoyed by repeated and persistent interactions, in the form of requests, information, options, or interruptions, to effectuate a transaction and make some commercial gains, unless specifically permitted by the user.
Illustrations:
(a) websites asking a user to download their app, again and again;
(b) platforms asking users to give their phone numbers or other personal details for supposedly security purposes;
(c) constant request to turn on or accept notifications or cookies with no option to say “NO”."

(11) "“Trick Question” means the deliberate use of confusing or vague language like confusing wording, double negatives, or other similar tricks, in order to misguide or misdirect a user from taking desired action or leading consumer to take a specific response or action
Illustrations:
(a) while giving a choice to opt, “Do you wish to opt out of receiving updates on our collection and discounts forever?” using phrases like, “Yes. I would like to receive updates” and “Not Now”, instead of the option, “Yes”."

(12) [re-quoted: illustration (c) is the closest text to forfeited unused balance] "“Saas billing” refers to the process of generating and collecting payments from consumers on a recurring basis in a software as a service (SaaS) business model by exploiting positive acquisition loops in recurring subscriptions to get money from users as surreptitiously as possible.
Illustrations:
(a) no notification is given to the user when free trial is converted to paid;
(b) silent recurring transactions whereby the user’s account is debited without being notified or simply stated auto-renewing monthly subscriptions without telling users;
(c) charging customers for features and services they don’t use;
(d) using shady credit card authorization practices to deceive consumers."

(13) "“Rogue Malwares” means using a ransomware or scareware to mislead or trick user into believing there is a virus on their computer and aims to convince them to pay for a fake malware removal tool that actually installs malware on their computer.
Illustrations:
(a) when a pirating website/app promises the consumer to provide free content (audio or audio-visual or others) but actually leads to an imbedded malware when the link is accessed;
(b) when consumers gain access to the content on pirated platforms but keep getting pop-ups that have advertisements on them which are imbedded with malware;
(c) when consumers are prompted to click on an advertisement or are automatically redirected to an advertisement, but instead find their personal filed locked up, followed by a demand to make a payment to regain access."

##### Amendments / additions since 2023
Source [P]: https://ccpa.doca.gov.in/guidelines.php (footer "Last Updated: 29-09-2026"). Lists 6 guidelines and 7 advisories. No amendment to the 2023 Dark Patterns Guidelines and no added dark pattern is listed. Nothing on wallets, refunds, prepaid balances or advance payments.

Advisory of 5 June 2025 [P] https://ccpa.doca.gov.in/files/Advisory-7.pdf (scanned; read as image):
- para 2: the Guidelines "categorically encompasses 13 types of Dark Patterns."
- para 4: "the Consumer Protection (E-Commerce) Rules, 2020 clearly stipulates under Rule 4(9) that every e-commerce entity shall only record the consent of a consumer for the purchase of any good or service offered on its platform where such consent is expressed through an explicit and affirmative action, and no such entity shall record such consent automatically, including in the form of pre-ticked checkboxes."
- para 5: "Therefore, all e-commerce platforms are advised to take necessary steps to ensure that their platforms do not engage in such deceptive and unfair trade practice which are in the nature of Dark Patterns. Inter-alia, all e-commerce platforms are advised to conduct self-audits to identify dark patterns, within 3 months of the issue of this advisory, and take necessary steps to ensure that their platforms are free from such dark patterns. The e commerce platforms, based on the self-audit reports, are also encouraged to give self-declarations that their platform is not indulging in any dark patterns."

---

#### 2. Consumer Protection Act, 2019 (35 of 2019)

Source [P, named mirror]: PRS India copy of the Gazette of India Extraordinary, Part II Sec. 1, No. 54, 9 Aug 2019:
https://PRSINDIA.org/files/bills_acts/bills_parliament/2021/Consumer Protection Act 2019.pdf
(Act as enacted; later amendments to these sections, if any, not checked. [M] I know of none.)
India Code / e-gazette not tried (failed TLS last time); consumeraffairs.nic.in reset the connection.

s.2(7): "“consumer” means any person who—
(i) buys any goods for a consideration which has been paid or promised or partly paid and partly promised, or under any system of deferred payment and includes any user of such goods other than the person who buys such goods for consideration paid or promised or partly paid or partly promised, or under any system of deferred payment, when such use is made with the approval of such person, but does not include a person who obtains such goods for resale or for any commercial purpose; or
(ii) hires or avails of any service for a consideration which has been paid or promised or partly paid and partly promised, or under any system of deferred payment and includes any beneficiary of such service other than the person who hires or avails of the services for consideration paid or promised, or partly paid and partly promised, or under any system of deferred payment, when such services are availed of with the approval of the first mentioned person, but does not include a person who avails of such service for any commercial purpose.
Explanation.—For the purposes of this clause,—
(a) the expression "commercial purpose" does not include use by a person of goods bought and used by him exclusively for the purpose of earning his livelihood, by means of self-employment;
(b) the expressions "buys any goods" and "hires or avails any services" includes offline or online transactions through electronic means or by teleshopping or direct selling or multi-level marketing;"

s.2(9)(ii): "the right to be informed about the quality, quantity, potency, purity, standard and price of goods, products or services, as the case may be, so as to protect the consumer against unfair trade practices;"

s.2(11): "“deficiency” means any fault, imperfection, shortcoming or inadequacy in the quality, nature and manner of performance which is required to be maintained by or under any law for the time being in force or has been undertaken to be performed by a person in pursuance of a contract or otherwise in relation to any service and includes— (i) any act of negligence or omission or commission by such person which causes loss or injury to the consumer; and (ii) deliberate withholding of relevant information by such person to the consumer;"

s.2(16): "“e-commerce” means buying or selling of goods or services including digital products over digital or electronic network;"

s.2(28): "“misleading advertisement” in relation to any product or service, means an advertisement, which—
(i) falsely describes such product or service; or
(ii) gives a false guarantee to, or is likely to mislead the consumers as to the nature, substance, quantity or quality of such product or service; or
(iii) conveys an express or implied representation which, if made by the manufacturer or seller or service provider thereof, would constitute an unfair trade practice; or
(iv) deliberately conceals important information;"

s.2(41)(ii) (restrictive trade practice includes): "any trade practice which requires a consumer to buy, hire or avail of any goods or, as the case may be, services as condition precedent for buying, hiring or availing of other goods or services;"

s.2(42): "“service” means service of any description which is made available to potential users and includes, but not limited to, the provision of facilities in connection with banking, financing, insurance, transport, processing, supply of electrical or other energy, telecom, boarding or lodging or both, housing construction, entertainment, amusement or the purveying of news or other information, but does not include the rendering of any service free of charge or under a contract of personal service;"

s.2(46): "“unfair contract” means a contract between a manufacturer or trader or service provider on one hand, and a consumer on the other, having such terms which cause significant change in the rights of such consumer, including the following, namely:—
(i) requiring manifestly excessive security deposits to be given by a consumer for the performance of contractual obligations; or
(ii) imposing any penalty on the consumer, for the breach of contract thereof which is wholly disproportionate to the loss occurred due to such breach to the other party to the contract; or
(iii) refusing to accept early repayment of debts on payment of applicable penalty; or
(iv) entitling a party to the contract to terminate such contract unilaterally, without reasonable cause; or
(v) permitting or has the effect of permitting one party to assign the contract to the detriment of the other party who is a consumer, without his consent; or
(vi) imposing on the consumer any unreasonable charge, obligation or condition which puts such consumer to disadvantage;"

s.2(47) (relevant parts): "“unfair trade practice” means a trade practice which, for the purpose of promoting the sale, use or supply of any goods or for the provision of any service, adopts any unfair method or unfair or deceptive practice including any of the following practices, namely:—
(i) making any statement, whether orally or in writing or by visible representation including by means of electronic record, which— ... (f) makes a false or misleading representation concerning the need for, or the usefulness of, any goods or services; ... (i) materially misleads the public concerning the price at which a product or like products or goods or services, have been or are, ordinarily sold or provided, and, for this purpose, a representation as to price shall be deemed to refer to the price at which the product or goods or services has or have been sold by sellers or provided by suppliers generally in the relevant market unless it is clearly specified to be the price at which the product has been sold or services have been provided by the person by whom or on whose behalf the representation is made; ...
(iii) permitting— (a) the offering of gifts, prizes or other items with the intention of not providing them as offered or creating impression that something is being given or offered free of charge when it is fully or partly covered by the amount charged, in the transaction as a whole; ...
(vi) manufacturing of spurious goods or offering such goods for sale or adopting deceptive practices in the provision of services;
(vii) not issuing bill or cash memo or receipt for the goods sold or services rendered in such manner as may be prescribed;
(viii) refusing, after selling goods or rendering services, to take back or withdraw defective goods or to withdraw or discontinue deficient services and to refund the consideration thereof, if paid, within the period stipulated in the bill or cash memo or receipt or in the absence of such stipulation, within a period of thirty days;"
(The full s.2(47) list (i)(a)-(j), (ii)-(ix) is in the PDF; only (viii) concerns refunds and it is limited to defective goods and deficient services. There is no general right to a refund of unused prepaid value in the Act.)

s.20: "Where the Central Authority is satisfied on the basis of investigation that there is sufficient evidence to show violation of consumer rights or unfair trade practice by a person, it may pass such order as may be necessary, including— (a) recalling of goods or withdrawal of services which are dangerous, hazardous or unsafe; (b) reimbursement of the prices of goods or services so recalled to purchasers of such goods or services; and (c) discontinuation of practices which are unfair and prejudicial to consumers' interest: Provided that the Central Authority shall give the person an opportunity of being heard before passing an order under this section."

s.21(1): "Where the Central Authority is satisfied after investigation that any advertisement is false or misleading and is prejudicial to the interest of any consumer or is in contravention of consumer rights, it may, by order, issue directions to the concerned trader or manufacturer or endorser or advertiser or publisher, as the case may be, to discontinue such advertisement or to modify the same in such manner and within such time as may be specified in that order."
s.21(2): "... it may, by order, impose on manufacturer or endorser a penalty which may extend to ten lakh rupees: Provided that the Central Authority may, for every subsequent contravention by a manufacturer or endorser, impose a penalty, which may extend to fifty lakh rupees."
s.21(4): "Where the Central Authority is satisfied after investigation that any person is found to publish, or is a party to the publication of, a misleading advertisement, it may impose on such person a penalty which may extend to ten lakh rupees."
s.21(7) factors: population/area affected, frequency and duration, vulnerability, "(d) the gross revenue from the sales effected by virtue of such offence."
s.24: appeal against ss.20/21 orders to the National Commission within thirty days.
s.39(1) (Commission orders) includes "(c) to return to the complainant the price, or, as the case may be, the charges paid by the complainant along with such interest ...", "(d) ... compensation ... Provided that the District Commission shall have the power to grant punitive damages", "(g) to discontinue the unfair trade practice ...".
s.49(2) and s.59(2): the State / National Commission "may also declare any terms of contract, which is unfair to any consumer, to be null and void."
s.88: "Whoever, fails to comply with any direction of the Central Authority under sections 20 and 21, shall be punished with imprisonment for a term which may extend to six months or with fine which may extend to twenty lakh rupees, or with both."
s.89: "Any manufacturer or service provider who causes a false or misleading advertisement to be made which is prejudicial to the interest of consumers shall be punished with imprisonment for a term which may extend to two years and with fine which may extend to ten lakh rupees; and for every subsequent offence, be punished with imprisonment for a term which may extend to five years and with fine which may extend to fifty lakh rupees."
s.92: no cognizance of ss.88/89 offences "except on a complaint filed by the Central Authority or any officer authorised by it".
s.94: Central Government may take measures to prevent unfair trade practices in e-commerce (basis of the E-Commerce Rules); s.101(2)(zg).

---

#### 3. Consumer Protection (E-Commerce) (Amendment) Rules, 2026

Official gazette PDF: NOT read. What was read:
- [P, named mirror] PIB release of 10 Sep 2026 (Release ID 2308759), as a PDF print copy hosted by LiveLaw:
  https://www.livelaw.in/pdf_upload/2026/09/15/press-release-press-information-bureau-700276.pdf
  (pib.gov.in itself returned HTTP 403 to a different release; not retried.)
- [P, named mirror; third-party reproduction of the gazette text, not checked against the official PDF] taxguru.in:
  https://taxguru.in/corporate-law/consumer-protection-commerce-amendment-rules-2026.html
- [S] Khaitan & Co Ergo note, 18 Sep 2026: https://www.khaitanco.com/sites/default/files/2026-09/Ergo_E-Commerce%20Amendment%20Rules_18%20September%202026.pdf
- [S] search snippets naming it G.S.R. 789(E) of 9 Sep 2026 under s.101(2)(zg) (taxheal.com returned 403).

Verbatim (taxguru reproduction):
- 1(1): "These rules may be called the Consumer Protection (E-Commerce) (Amendment) Rules, 2026."
- 1(2): "They shall come into force with effect from 1st January, 2027."
- Inserted rule 4(15): "(15) Every e-commerce entity shall comply with the Guidelines for Prevention and Regulation of Dark Patterns, 2023 and also conduct yearly self-audit to ensure that its platform is free from dark patterns and a certificate to this effect shall be displayed prominently."
- Inserted rule 4(13): "(13) Where an e-commerce entity or the seller announces a price reduction for any goods or services on its platform, it shall indicate the prior price of such goods or services along with reduced price. Explanation – For the purposes of this sub-rule, "prior price" means the lowest price of a good or service thirty days prior to the announcement of price reduction."
- Signed "ANUPAM MISHRA, Addl. Secy."; F. No. "J-10/3/2018-CPU". Enabling clause: "In exercise of the powers conferred by clause (zg) of sub-section (2) of section 101".
- Per the same page (paraphrased by the fetch tool): no provision on refunds as such, cancellation, prepaid instruments, wallets, store credit, advance payment or total-price display; refund/return items appear only as disclosure items in amended rules 5(3)(c), 6(5)(d), 7(1)(a).

PIB release verbatim:
- "Dark patterns: E-commerce entities shall comply with the Guidelines for Prevention and Regulation of Dark Patterns, 2023, undertake a yearly self-audit and prominently display a certificate of compliance."
- "Price reductions: Where a price reduction is announced, the reduced price and prior price shall both be displayed. The “prior price” means the lowest price at which the goods or services were offered during the 30 days preceding the announcement."
- "The Consumer Protection (E-Commerce) (Amendment) Rules, 2026 shall come into force from January 1, 2027."
- Other items: NCH convergence mandatory; copy of recorded complaint; no manipulated search results; sponsored listing disclosure; seller/product info for marketplaces incl. "return/refund"; bundled fees ban for marketplaces.

Khaitan [S]: "The 2026 Amendment does not specify the audit methodology, scope, reporting format or who is qualified to conduct it. There is also no stated consequence for a certificate that later proves inaccurate." and "Contraventions of the E-Commerce Rules attract the same penalties as those under the Consumer Protection Act, 2019."

Who it binds: "Every e-commerce entity". Definition (2020 Rules, below): any person who owns, operates or manages a digital platform for electronic commerce. A company selling its own credit on its own website/app is an e-commerce entity (inventory model) on the plain text. Rule 2(1)(a) covers "digital products". The merchant of record running checkout does not obviously take the company outside the definition.

##### Consumer Protection (E-Commerce) Rules, 2020 (base text, pre-2026 wording)
Source [P, named mirror; not checked against gazette G.S.R. 462(E) of 23 Jul 2020]: https://www.legitquest.com/act/consumer-protection-e-commerce-rules-2020/91C8
- 2(1): "Save as otherwise expressly provided by the Central Government by notification, these rules shall apply to: (a) all goods and services bought or sold over digital or electronic network including digital products; (b) all models of e-commerce, including marketplace and inventory models of e-commerce; (c) all e-commerce retail, including multi-channel single brand retailers and single brand retailers in single or multiple formats; and (d) all forms of unfair trade practices across all models of e-commerce: Provided that these rules shall not apply to any activity of a natural person carried out in a personal capacity not being part of any professional or commercial activity undertaken on a regular or systematic basis."
- 2(2): "Notwithstanding anything contained in sub-rule (1), these rules shall apply to a e-commerce entity which is not established in India, but systematically offers goods or services to consumers in India."
- 3(1)(b): "“e-commerce entity” means any person who owns, operates or manages digital or electronic facility or platform for electronic commerce, but does not include a seller offering his goods or services for sale on a marketplace e-commerce entity;"
- 3(1)(f): "inventory e-commerce entity means an e-commerce entity which owns the inventory of goods or services and sells such goods or services directly to the consumers and shall include single brand retailers and multi-channel single brand retailers;"
- 3(1)(i): "“platform” means an online interface in the form of any software including a website or a part thereof and applications including mobile applications;"
- 4(8): "No e-commerce entity shall impose cancellation charges on consumers cancelling after confirming purchase unless similar charges are also borne by the e- commerce entity, if they cancel the purchase order unilaterally for any reason."
- 4(9): "Every e-commerce entity shall only record the consent of a consumer for the purchase of any good or service offered on its platform where such consent is expressed through an explicit and affirmative action, and no such entity shall record such consent automatically, including in the form of pre-ticked checkboxes."
- 4(10): "Every e-commerce entity shall effect all payments towards accepted refund requests of the consumers as prescribed by the Reserve Bank of India or any other competent authority under any law for the time being in force, within a reasonable period of time, or as prescribed under applicable laws."
- 4(11)(a): "No e-commerce entity shall. manipulate the price of the goods or services offered on its platform in such a manner as to gain unreasonable profit by imposing on consumers any unjustified price having regard to the prevailing market conditions, the essential nature of the good or service, any extraordinary circumstances under which the good or service is offered, and any other relevant consideration in determining whether the price charged is justified;"
- 7(1): "Every inventory e-commerce entity shall provide the following information in a clear and accessible manner, displayed prominently to its users: (a) accurate information related to return, refund, exchange, warranty and guarantee, delivery and shipment, cost of return shipping, mode of payments, grievance redressal mechanism, and any other similar information which may be required by consumers to make informed decisions; ... (c) information on available payment methods, the security of those payment methods, the procedure to cancel regular payments under those methods, any fees or charges payable by users, charge back options, if any, and the contact information of the relevant payment service provider; ... (e) total price in single figure of any good or service along with the breakup price for the good or service, showing all the compulsory and voluntary charges, such as delivery charges, postage and handling charges, conveyance charges and the applicable tax; and"
- 7(4): "No inventory e-commerce entity shall refuse to take back goods, or withdraw or discontinue services purchased or agreed to be purchased, or refuse to refund consideration, if paid, if such goods or services are defective, deficient spurious, or if the goods or services are not of the characteristics or features as advertised or as agreed to, or if such goods or services are delivered late from the stated delivery schedule: Provided that in the case of late delivery, this sub-rule shall not apply if such late delivery was due to force majeure."
(7(1)(a) was amended in 2026 per taxguru; the amended wording was not read.)

---

#### 4. Enforcement on wallets / prepaid balances

(a) Refund forced into coupon/credit:
- [S] PIB release title (via search result; pib.gov.in returned 403, not retried): "Central Consumer Protection Authority directs Ola to develop mechanism providing choice to consumers regarding refund mode", https://www.pib.gov.in/PressReleasePage.aspx?PRID=2064519 . Search summary: CCPA directed the platform "to implement a mechanism allowing consumers to choose their preferred method of refund, either directly to their bank account or via coupon, during the grievance redressal process"; it had "only provided a coupon code which could be used for the next ride without providing a clear choice." Statutory basis not read.
- [S] Later dark-pattern penalties (search results only): ₹10 lakh on the same ride-hailing operator for a pre-ride "tip" feature held an unfair trade practice and a dark pattern (PRID=2335741); ₹10 lakh on another ride-hailing platform "for Misleading Tipping Prompts and Dark Patterns" (PRID=2310526).
- [S] CCPA found a restaurant chain guilty of unfair trade practice for refusing to refund a service charge as "non-refundable" per company policy; ₹50,000 penalty (LiveLaw, https://www.livelaw.in/consumer-cases/ccpa-holds-chaayos-guilty-of-unfair-trade-practice-for-levying-mandatory-service-charge-imposes-50000-penalty-542426).

(b) Forced or minimum wallet top-ups: no CCPA/DoCA order or advisory found (2 searches, official domains + LiveLaw).
(c) Non-refundable or expiring prepaid balances: no CCPA order found. Closest Commission decision:
- [S] LiveLaw, 10 Nov 2026, https://www.livelaw.in/consumer-cases/country-clubs-no-refund-clause-for-holiday-membership-is-one-sided-unfair-ncdrc-upholds-90000-refund-557952 : NCDRC (Justice A.P. Sahi, President; Bharat Kumar Pandya, Member) dismissed a revision petition and upheld a refund of ₹90,000 paid for a holiday membership whose benefits were never used; the "no refund" clause was "one-sided and unfair", refusal was "patently unfair and unjust", and keeping the fee would cause "unjust and disproportionate enrichment of the companies." Article names no statutory section.
- [S] search summary: a Hyderabad District Commission treated refusal to refund advance payments under a "fees are non-refundable" clause as deficiency and unfair trade practice (not read).
(d) "Advance" payments: [S] CCPA directed an online travel platform to refund booking amounts for Covid-lockdown cancellations (PRID=2031663; title only).

##### Not read, from memory [M] (flag for counsel)
- RBI Master Direction on Prepaid Payment Instruments: closed-system PPIs (usable only for the issuer's own goods/services, no cash-out) are not payment systems needing RBI authorisation. Expiry/notice rules for authorised PPIs would not bind a closed-system balance but could be used as a benchmark.
- Companies (Acceptance of Deposits) Rules, 2014, rule 2(1)(c)(xii)(a): an advance for goods/services is not a "deposit" if appropriated against supply within 365 days. An Indian company holding unexpiring, non-refundable customer balances beyond 365 days may raise a deposits question. This pulls the opposite way from "never expire" and is an argument for refundability.
- Whether the "manner" of bills under s.2(47)(vii) has been prescribed: unknown.

---

#### 5. Application to the design

Verdict: The confirmed core (one-time, user-started top-up; no saved card, no auto-recharge, no subscription; closed-loop balance) matches none of the 13 Annexure entries. Basket sneaking, subscription trap and SaaS billing all need either an unconsented add-on or recurring charges; none present. So "the top-up mechanism is not a dark pattern" holds on the text. "The design is not a dark pattern" does NOT hold yet: (1) the Guidelines prohibit "any dark pattern" under the general 2(1)(e) definition, and Annexure 1 is "only guidance"; (2) at least five undecided choices map onto Annexure entries (drip pricing (iii)/(iv), forced action ill.(a), nagging, false urgency ill.(b), confirm shaming, interface interference); (3) the biggest exposures (non-refundable, expiry, credit-only refunds) sit outside the Guidelines, in s.2(46) unfair contract, s.2(47)(viii), E-Commerce Rules 4(10) and 7(4), and the CCPA's refund-mode direction. From 1 Jan 2027, rule 4(15) makes a yearly self-audit and a displayed certificate mandatory for every e-commerce entity, which on the definitions includes this company's own website/app sale of credit.

Feature table:
| # | Feature | Text it could breach | Design that avoids it |
|---|---|---|---|
| i | One-time top-up | Low. E-Com R.4(9) (explicit consent), R.7(1)(e) total price incl. tax in single figure, Drip (i)/(ii) if GST/FX added late; s.2(47)(vii) receipt | Show total incl. taxes and the INR estimate before pay; MoR receipt each top-up; no pre-selected add-ons |
| ii | 5 USD minimum | No direct text. s.2(46)(vi) "unreasonable ... condition" only in combination with no-refund/expiry | Disclose minimum and typical per-task costs upfront; make unused balance refundable so the minimum is not a forfeit |
| iii | Fixed amounts + custom box | Interface interference; R.4(9) (pre-selection); False urgency (i) "false popularity" labels | No default above minimum; equal visual weight; only true "popular" labels; custom box as easy as presets |
| iv | Undisclosed markup | No duty to disclose margin. Risk if per-use prices not shown before use: Drip (i); s.2(9)(ii); s.2(28)(iv)/s.2(11)(ii) if marketed as "vendor price"/"at cost"; R.4(11)(a) weak | Publish per-model/per-tool prices in the balance currency; show cost per run; never claim vendor/list price |
| v | "Non-refundable" | s.2(46)(vi); s.2(47)(viii) and R.7(4) (mandatory refund for deficient service, cannot be contracted out); R.7(1)(a) accuracy; NCDRC no-refund analogy [S]; s.49(2)/59(2) term void | Refund unused paid balance on request to original method; always refund failed/deficient calls; say so plainly |
| vi | 12-month expiry | No direct text found. s.2(46)(vi); unjust-enrichment analogy [S]; s.2(28)(iv) if not disclosed at purchase. [M] deposits rule pulls the other way | No expiry, or expiry only after long inactivity with advance notice and refund of the remainder; disclose before payment |
| vii | Bonus credit, deadline | False urgency ill.(b) if deadline false/resetting; s.2(47)(iii)(a) if "free" bonus funded by higher prices; R.4(13) if framed as a price cut | Genuine extra credit; real fixed end dates; state how bonus is treated on refund; if "x% off", show 30-day prior price |
| viii | Low-balance prompts | Nagging ("repeated and persistent ... unless specifically permitted"); Confirm shaming (fear copy) | One notice per threshold crossing; user-set threshold; easy off switch; dismissible; neutral copy |
| ix | Stop at zero, "top up" screen | Drip (iv) if paid-for results are withheld; Forced action ill.(a) if a pre-priced task stops mid-way; Interface interference if BYOK option buried; Drip (ii) if balance goes negative | Stop at a step boundary; deliver and save all paid results; estimate before start; equal-weight "use my own key" option; no overdraft without consent |
| x | "Free app" | Drip (iii) + chess illustration; s.2(28)(iv); s.2(47)(iii)(a); s.21/s.89 penalties | "Free app. Bring your own AI keys (billed by your provider) or buy credit from us" next to every "free" claim; nothing paywalled behind credit without saying so |
| xi | Failed/disputed charge refunded as credit only | s.2(47)(viii); R.4(10); R.7(4); CCPA refund-mode direction [S] (coupon-only refund) | Refund to original payment method by default; credit only if the user chooses it |

Also relevant to an AI agent product: Bait and switch if a user picks model A at price X and the service silently routes to a pricier model; Disguised advertisement if the agent recommends paid tools/partners as neutral output.

Strongest regulator argument (text it rests on): The company takes cash and converts it into a US-dollar balance that is non-refundable and expires, sets a minimum several hundred times a single use, adds bonuses to make users prepay more, prices each use at a markup the user cannot see until after the work runs, and then halts the user's work with a top-up screen. Each step is defensible alone; together a regulator would call it "an unfair method" under s.2(47) and an "unreasonable charge, obligation or condition which puts such consumer to disadvantage" under s.2(46)(vi), with the forfeited balance framed through SaaS billing ill.(c) "charging customers for features and services they don't use" (weak: that entry's chapeau is recurring billing) and Drip pricing (i)/(iv); it would cite its own refund-mode direction (coupon-only refunds) and the NCDRC's "unjust and disproportionate enrichment" finding on a no-refund clause; remedies s.20(c) discontinuation, s.39(1)(c) refund with interest, s.49(2)/59(2) voiding the term, and s.88 if a direction is ignored.

#### What could not be read
- Official gazette PDF of G.S.R. 789(E) (relied on taxguru reproduction + PIB release copy).
- Any PIB page directly (403); CCPA ride-hailing refund-mode order text and its statutory basis.
- Official 2020 E-Commerce Rules gazette (relied on legitquest mirror; 2026-amended rule 7(1) wording not read).
- RBI PPI Master Direction; Companies (Acceptance of Deposits) Rules 2014 (memory only).
- Any CCPA/DoCA action on minimum top-ups or expiring balances: none found in 2 searches.
- Original NCDRC order (only LiveLaw report).

## Notes M. EU and UK: a balance loaded by hand (2026-12-19)

### EU and UK consumer law against a manual prepaid top-up design: verification notes

Written 2026-12-19. Not legal advice.

Labels: [P] primary text read today (mirror named where used); [S] secondary, or a search-engine
snippet of a primary page that could not be opened; [M] from memory, not verified today.

How the texts were read:
- PDFs on commission.europa.eu were downloaded and their text read whole (CPC key principles; DFA
  proposal and annexes). These quotes are exact.
- gov.uk pages and the DSA mirror were read through a fetch tool that returns quotes of at most
  125 characters. Long provisions are therefore given as consecutive exact fragments.
- EUR-Lex returned empty pages on every try (consolidated CRD PDF, CRD ELI 2022-05-28, UCPD
  Guidance redirect, ELI C/2026/3601 xhtml). legislation.gov.uk returned empty pages (CRD art 6
  HTML, art 16 plain HTML, chapter III PDF). europarl.europa.eu (TA-8-2019-0399) was empty.
  lexparency.org failed the certificate check; lexparency.de reset the connection. None of these
  was retried further.
- Web searches used: 8 of 8.

The design under test: an Indian company sells a desktop AI app worldwide. The app is free when
the user brings their own model keys. Optionally the user buys prepaid credit in USD by a one-time
card payment they start themselves (minimum 5 USD; tiles 5/10/20/50 and a custom amount) through a
merchant of record. No automatic recharge, no subscription. The credit is spent only on the
company's metered services (model calls and tool calls), each priced per use at a markup over the
vendor's list price. The credit cannot be withdrawn as cash or transferred. Undecided: refunds,
expiry, bonus credit, low-balance prompts, and what happens at zero balance mid-task.

---

#### 1. EU Digital Fairness Act: published as a proposal

[P] Commission news item, 11 November 2026:
https://commission.europa.eu/news-and-media/news/making-your-online-experience-fairer-2026-11-11_en
- Calls it the "newly proposed" Digital Fairness Act. Short quotes the fetch tool returned: "a ban on
  manipulative marketing tactics" (so-called "dark patterns"); "free trials turning into
  subscription traps"; "clear and transparent pricing". The page does not mention virtual
  currencies.

[P] Commission review page (links the proposal, annexes, Q&A, factsheet, impact assessment):
https://commission.europa.eu/law/law-topic/consumer-protection-law/review-eu-consumer-law_en
- Says the Commission adopted the proposal "on 11 November". Quotes: "unwanted conversion of free
  trials into paid subscriptions"; "obscure dynamic pricing and misleading pricing practices".

[P] Proposal text (PDF, read whole):
https://commission.europa.eu/document/download/0575d59f-554f-4a9e-b54b-e6b717175809_en?filename=Proposal%20for%20a%20Digital%20Fairness%20Act_0.pdf
- Cover: "Brussels, 11.11.2026 COM(2026) 1100 final 2026/0356 (COD) Proposal for a REGULATION OF
  THE EUROPEAN PARLIAMENT AND OF THE COUNCIL on promoting fair business-to-consumer commercial
  practices in the offline and digital single market, and repealing Directive 2005/29/EC (Digital
  Fairness Act)".
- Same package: COM(2026) 1110 final (directive simplifying the CRD) and COM(2026) 1120 final (new
  CPC Regulation).
- Status: a proposal only. Art 40: "1. This Regulation shall enter into force on the twentieth day
  following its publication in the Official Journal of the European Union. 2. It shall apply from
  [12 months after the entry into force]." I found no later legislative step. Not binding today.
- Territorial reach (explanatory memorandum, describing the UCPD it carries over): "It applies to
  any trader targeting consumers in the EU, including when these traders are established outside
  the EU."

##### DFA on dark patterns [P]
- Art 10(1): "Traders shall not design, organise or operate their online interfaces, including
  visual, auditory and other components thereof, in a manner that is likely to deceive or
  manipulate consumers, or in a manner that is likely to otherwise materially distort the economic
  behaviour of consumers."
- Art 10(2): "Part III of Annex I contains a list of dark patterns which shall in all circumstances
  be regarded as unfair."
- Art 3(11): "'online interface' means any software, including a website, part of a website or an
  application, including a mobile application, that is operated by or on behalf of a trader and
  serves to give consumers access to products;" This covers a desktop app and the company's own
  website.
- Recital 52: "Exploitative design features that materially distort the economic behaviour of
  consumers by directing consumers to choices or actions that benefit the trader, but which may not
  be in the consumer's interests, including, for example, by giving more prominence to choices that
  benefit the trader, decreasing the prominence of material information or forcing consumers to
  click through too many steps to access it, or making the choice indicated by the consumer lead to
  an unexpected result, should be deemed unfair."
- Recital 51: "While Regulation (EU) 2022/2065 prohibits intermediary service providers operating
  online platforms from using dark patterns in the design and organisation of their online
  interfaces, that prohibition does not apply to dark patterns covered by this Regulation, which
  relate exclusively to business-to-consumer commercial practices."
- Recital 16: "this Regulation should not affect accepted advertising and marketing practices, such
  as legitimate product placement, brand differentiation or the offering of incentives which may
  legitimately affect consumers' perceptions of products and influence their behaviour without
  impairing the consumer's ability to make an informed decision."
- Annexes (read whole): https://commission.europa.eu/document/download/a0539d90-2758-48e5-9010-1e856030d166_en?filename=Annexes%20to%20the%20Proposal%20for%20a%20Digital%20Fairness%20Act.pdf
  Annex 1 Part III "Dark patterns":
  - 53. "Making false claims about the availability or the popularity of a product, or not clearly
    and unambiguously disclosing relevant qualifications about the availability or the popularity
    of that product."
  - 54. "Persistently displaying statements throughout the ordering process about the availability
    or popularity of a product or promotional offer to create an impression of scarcity."
  - 55. "Using default options which the consumer is required to reject or otherwise inferring the
    consent of the consumer to payment for an additional product, a different quantity of the
    product or a different product."
  - 56. "Presenting the option to decline an invitation to purchase or to continue the supply of a
    product as the wrong choice."
  - 57. "Creating the false impression that the consumer does not have any other option apart from
    the prominently featured option."
  - 58. "Persistently requesting that consumers make a choice or change their choice where that
    choice has already been made, where this is not necessary for the trader to comply with legal
    requirements."
  - 59. "Using misleading or ambiguous language in the presentation of choices to consumers,
    including by reversing the linguistic or framing logic within a list of choices, or using double
    negatives."
  - 60. "Presenting the price or, where applicable, information about the duration of the contract
    and its automatic renewal, in an invitation to purchase with less prominence than other items of
    material information."
  - 61. "Sending or displaying to the consumer notifications that falsely suggest that another
    consumer, the trader or a third party has contacted the consumer, or that a matter requires the
    consumer's attention."
  - 62. "Making the steps required to refuse, withdraw or change a choice disproportionately more
    numerous, complex or time-consuming than is reasonably necessary."
  Annex 1 Part I, also relevant:
  - 11. A price comparison against a reference price is banned "where the reference price for the
    comparison is not a current price charged for the product by a clearly identified competitor on
    the market."
  - 12. "Presenting a price to the consumer for a product without including, in the price displayed
    at the first stage at which pricing information is given to the consumer, all foreseeable fees,
    taxes, charges or other payments that the consumer will unavoidably incur if the consumer
    purchases the product."
  - 13. "Falsely stating that a product will only be available for a very limited time, or that it
    will only be available on particular terms for a very limited time, in order to elicit an
    immediate decision and deprive consumers of sufficient opportunity or time to make an informed
    choice."
  - 14. "Stating that a product will only be available for a very limited time, or that it will only
    be available on particular terms for a very limited time, without disclosing the duration of the
    promotional offer."
  - 17. "Presenting rights given to consumers in law as a distinctive feature of the trader's offer."
  - 29. "Describing a product as 'gratis', 'free', 'without charge' or similar if the consumer has to
    pay anything other than the unavoidable cost of responding to the commercial practice and
    collecting or paying for delivery of the item."
  - 47. "Making persistent and unwanted solicitations by telephone, fax, e-mail or other remote media
    except in circumstances and to the extent justified under national law to enforce a contractual
    obligation. This is without prejudice to Regulation (EU) 2016/679."
  The correlation table (Annex 2) maps UCPD Annex I "Point 20" to DFA "Point 29", and UCPD
  "Article 7(4)" to DFA "Article 7(4)".

##### DFA on virtual currencies and prepaid credit [P]
- Art 3(17): "'paid-for virtual currencies' means virtual currencies acquired through payment
  transactions within the meaning of Article 3, point 8 of Regulation (EU) [Payment Services
  Regulation] or, where applicable, in exchange for another paid-for virtual currency;" (Art 3 does
  not define "virtual currency" itself.)
- Art 14(1): "A trader offering or making available to consumers paid-for virtual currencies that
  are used for the purpose of purchasing virtual items or other products offered by that trader,
  shall indicate the corresponding monetary value of those virtual items or other products, or their
  estimated monetary value in the currency in which the consumer acquired the first virtual
  currency."
- Art 14(2): "Where a trader's products are directed at minors or where the trader is aware with
  reasonable certainty that the product is used by minors, the trader shall ensure that paid-for
  virtual currencies are disabled by default for minors and shall ensure that paid-for virtual
  currencies can only be activated upon parent or guardian approval."
- Recital 61 (extracts): "Such spending-maximising commercial practices include the use of virtual
  currencies, making available variable reward systems or making available pay-to-progress or
  pay-to-win mechanisms. The use of virtual currencies or other tokens or coins that can be acquired
  in full or in part through payment transactions ... to purchase virtual items or other products,
  makes it more difficult for consumers to assess the true cost of an economic transaction. Virtual
  currencies that are locked inside a specific video game, gaming platform or app, hold no external
  cash value and cannot be cashed out or traded outside the video game, gaming platform or app, do
  not fall within the scope of Regulation (EU) [Payment Services Regulation] or Regulation (EU)
  2023/1114 ..." ... "the real-world monetary value of such products in the currency used to purchase
  the virtual currency should be indicated to them in a prominent, clear and comprehensible manner,
  irrespective of any legal classification or definition of in-game currencies in Union law. Where
  the monetary value cannot be directly determined, it may be estimated based on what the consumer
  would have to pay in full, directly or indirectly through another virtual currency without
  applying quantity discounts or other promotional offers. Points or other items collected or
  obtained through loyalty programmes do not amount to virtual currency in the meaning of this
  Regulation."
- Note: "or other products" and "app" mean Art 14 is not limited to games.
- The DFA proposal has no rule on expiry or refund of unused prepaid currency. I searched both
  documents; there is none.

##### DFA, other articles relevant to the design [P]
- Art 7(4)(c), material in an invitation to purchase: "the price inclusive of taxes, or where the
  nature of the product means that the price cannot reasonably be calculated in advance, the manner
  in which the price is calculated, as well as, where appropriate, all additional freight, delivery
  or postal charges or, where these charges cannot reasonably be calculated in advance, the fact
  that such additional charges may be payable;"
- Art 7(4)(e): "for products and transactions involving a right of withdrawal or cancellation, the
  existence of such a right;"
- Art 6(1)(g), misleading action as to "the consumer's rights, including the right to replacement
  or reimbursement under Directive (EU) 2019/771, or the risks that the consumer may face."
- Art 9: account is to be taken of "(a) its timing, location, nature or persistence;" ... "(c) the
  exploitation by the trader of any vulnerability within the meaning of Article 5(3), or any
  specific misfortune or circumstance of such gravity as to impair the consumer's judgement, of
  which the trader is aware, to influence the consumer's decision with regard to the product;"
  "(d) any onerous or disproportionate non-contractual barriers imposed by the trader where a
  consumer wishes to exercise rights under the contract, including rights to terminate a contract or
  to switch to another product or another trader;"
- Art 13 (personalised pricing): "Traders shall not personalise the price based on profiling ... in
  a manner that is reasonably likely to cause harm to the consumer where: (a) the trader is aware
  with reasonable certainty that the consumer is a minor; (b) the trader is aware with reasonable
  certainty that the consumer is vulnerable ..."
- Art 17(1): traders whose products are designed "in a manner that is intended, or can reasonably be
  foreseen to encourage compulsive or excessive use" must offer tools to disable "(b) notifications
  not triggered by, or not directly related to, the consumer's interaction or activity on the
  service;" and "(c) features incentivising engagement at regular times or with greater frequency,
  including through penalties or loss of benefits for failing to engage regularly or within
  specified time intervals;"
- Art 28(1): "Traders shall not use automated calling systems without human intervention (automatic
  calling machines), SMS, MMS or electronic mail for the purposes of direct marketing without the
  consumer's prior consent within the meaning of Article 4, point (11) of Regulation (EU) 2016/679."
  Art 28(2) allows email marketing of the trader's "own similar products" to existing customers
  only if "consumers clearly and distinctly are given the opportunity to object, free of charge and
  in an easy manner".
- Art 29: "Traders shall not engage in any conduct that undermines effective compliance with their
  obligations in Chapter III, regardless of whether that conduct is of a contractual, commercial,
  technical or any other nature, or consists in the use of behavioural techniques or interface
  design."
- Recital 22: "payment" is "any consideration of an asset value", including where "the consumer
  does not pay with money but provides personal data to the trader".
- Explanatory memorandum, simplification measures (COM(2026) 1110, not read whole): "Traders no
  longer need to provide mandatory pre-contractual information about the right of withdrawal when
  the consumer explicitly agrees to receive immediate access to online digital content."
- Explanatory memorandum: the proposal is "consolidating into binding provisions the interpretation
  set out in the Commission Notice of 17 December 2021".

##### DFA on "free" claims [P]
- Annex 1 item 29 (above) carries over UCPD Annex I point 20 word for word, per the correlation
  table.
- Art 20 regulates free trials that convert into paid contracts. It does not apply to a
  one-time top-up.

---

#### 2. CPC Network, "Key principles on in-game virtual currencies" (21 March 2025) [P]

URL (worked today): https://commission.europa.eu/document/download/8af13e88-6540-436c-b137-9853e7fe866a_en?filename=Key+principles+on+in-game+virtual+currencies.pdf
Reference: "Ref. Ares(2025)2303808 - 21/03/2025"; "Published 21 March 2025".

What it covers: "These key principles apply to in-game virtual currencies understood as digital
representations of value that are purchased with real-world monetary value and then used by
consumers to pay a price in exchange for the supply of in-game digital service or content within a
video game." It is written for "traders in the gaming sector". Footnote 2 excludes cryptocurrencies
and currencies that can only be earned through gameplay.

Legal status, footnote 1: "These key principles and the recommendations contained in it are without
prejudice to the applicable European consumer protection legislation ... Implementing the
recommendations contained in this document is therefore no guarantee for compliance with the legal
requirements. Likewise, not respecting the recommendations contained in this document cannot be
automatically considered unlawful. The present document does therefore by no means bind the
national authorities or the European Commission. Solely the competent authorities and courts can
finally decide on the legality of commercial practices". The legal bases it cites: UCPD, CRD, UCTD.

General statement (price section): "Exploiting cognitive biases in a manner that causes consumers to
either overspend (compared to what they otherwise would have) or to be left with unneeded amounts of
in-game virtual currency, is likely to unfairly impact consumers' transactional decisions."

Principles, verbatim headings and the parts relevant to a money-denominated balance:
- PRINCIPLE 1: "Price indication should be clear and transparent". Legal basis: "Articles 6 (1) (d)
  and 7 of the UCPD, and Article 6 (1) (e) of the CRD." Action points: "When in-game virtual
  currency or in-game digital content or services are offered for sale, their price in real-world
  money should be clearly and prominently displayed"; "The price should be indicated based on what
  the consumer would have to pay in full, directly or indirectly via another in-game virtual
  currency, the required amount of in-game virtual currency, without applying quantity discounts or
  other promotional offers".
- PRINCIPLE 2: "Practices obscuring the cost of in-game digital content and services should be
  avoided". Practices to avoid: "Offering for purchase and mixing different in-game virtual
  currencies in one video game for purchasing in-game digital content or services"; "Requiring
  several exchanges of in-game virtual currencies before making any in-game purchase".
- PRINCIPLE 3: "Practices that force consumers to purchase unwanted in-game virtual currency should
  be avoided". Legal basis: "Articles 5, 8 and 9 of the UCPD." Text: "Traders should not engage in
  practices distorting the economic behavior of consumers by designing video games in ways that
  force the consumers to spend more real-world money on in-game currency than they need to buy the
  selected in-game content or services." Practices to avoid: "Offering in-game virtual currencies
  only in bundles mismatching the value of purchasable in-game digital content and services";
  "Denying consumers the possibility to choose the specific amount of in-game virtual currency to be
  purchased".
- PRINCIPLE 4: "Consumers should be provided with clear and comprehensible pre-contractual
  information". Legal basis: "Article 6 of the CRD." Required items include "The price in real-world
  monetary value" and "The existence and conditions of the consumer's right of withdrawal".
- PRINCIPLE 5: "Consumers' right of withdrawal should be respected". Legal basis: "Articles 9 to 16
  of the CRD." Text: "For digital content to be exempted from the right of withdrawal, the consumer
  must give their express consent to begin using the content or service immediately (before the
  14-day period expires) and acknowledge that their right of withdrawal will be lost. The consent and
  acknowledgement can be requested and provided together in a single click but separately from the
  click to purchase the digital content, e.g. the "buy" button. In addition, the trader must provide
  the consumer with confirmation of the respective contract including confirmation of the consumer's
  express consent and acknowledgment." Practices to avoid: "Exempting the purchase of in-game virtual
  currency, which is not digital content, from the right of withdrawal"; "Denying consumers' right to
  withdraw from a contract for the purchase of in-game virtual currency within 14 days for any
  in-game virtual currency that remains unused"; "Denying consumer's right to withdraw from contracts
  for the purchase of in-game digital content or services, regardless of whether the player pays
  with real-world money, in-game virtual currencies, or provides personal data to the trader".
- PRINCIPLE 6: "Contractual terms should be fair and written in plain and clear language". Legal
  basis: "Article 3 (1) and (3) of the UCTD." Text: "Contract terms cannot limit the consumers'
  statutory rights when making purchases with virtual currencies." Terms to avoid: "Terms that give
  the trader the unilateral right to cease, modify or withdraw the purchased digital content or
  services or the purchased in-game virtual currencies at any moment in an unfair manner"; "Terms
  which deny or limit consumers their legal rights or their ability to exercise those rights,
  including when making purchases using in-game virtual currencies"; "Terms granting traders a right
  to unilaterally modify the value of in-game virtual currencies"; "Terms granting traders the
  ability to ban, suspend or remove consumers' access to their accounts or purchased digital content
  or services without the ability to contest the reason for this action".
- PRINCIPLE 7: "Game design and gameplay should be respectful of different consumer
  vulnerabilities". Legal basis: "Articles 5-8 and Point 28 of Annex I of the UCPD." It names
  'whales' as possibly vulnerable: "video games that base their business model on targeting 'whales'
  are likely to target a vulnerable group of consumers."
- The document says nothing about expiry of unused currency.

##### C/2026/3601
NOT VERIFIED. A web search for "C/2026/3601" found nothing. EUR-Lex (ELI xhtml) returned an empty
page. I cannot say what the notice is or whether it addresses unused prepaid currency.

---

#### 3. Consumer Rights Directive 2011/83/EU as amended by (EU) 2019/2161

Could not read any copy today: EUR-Lex PDF and ELI empty; lexparency.org certificate error;
lexparency.de connection reset; legislation.gov.uk (original text) empty; europarl.europa.eu
empty. The texts below are [M] unless marked otherwise.

- Art 6(1)(e) [M]: "the total price of the goods or services inclusive of taxes, or where the nature
  of the goods or services is such that the price cannot reasonably be calculated in advance, the
  manner in which the price is to be calculated, as well as, where applicable, all additional
  freight, delivery or postal charges and any other costs or, where those charges cannot reasonably
  be calculated in advance, the fact that such additional charges may be payable. ..."
  [P, as cited] The CPC principles cite Art 6(1)(e) as the basis for showing the real-money price.
- Art 8(2) [M]: before the order, the trader must show points (a), (e), (o), (p) of Art 6(1)
  "clearly and prominently"; the order button must be "labelled in an easily legible manner only with
  the words 'order with obligation to pay' or a corresponding unambiguous formulation"; otherwise
  "the consumer shall not be bound by the contract or order."
- Art 10 [M]: if information on the withdrawal right is missing, "the withdrawal period shall expire
  12 months from the end of the initial withdrawal period"; it ends 14 days after the information is
  given within those 12 months.
- Art 14(3) [M]: a consumer who withdraws after asking for performance to begin pays "an amount which
  is in proportion to what has been provided until the time the consumer has informed the trader of
  the exercise of the right of withdrawal, in comparison with the full coverage of the contract".
- Art 14(4) [M]: the consumer bears no cost for services performed in the withdrawal period where the
  trader failed to give the Art 6(1)(h)/(j) information, or the consumer did not expressly request
  performance to begin; and none for digital content not on a tangible medium where prior express
  consent, acknowledgement, or confirmation is missing.
- Art 16(a) as amended [M]: "service contracts after the service has been fully performed and, if
  the contract places the consumer under an obligation to pay, where the performance has begun with
  the consumer's prior express consent and acknowledgement that he will lose his right of withdrawal
  once the contract has been fully performed by the trader;"
- Art 16(m) as amended [M]: digital content not on a tangible medium "if the performance has begun
  and, where the contract places the consumer under an obligation to pay, where: (i) the consumer has
  provided prior express consent to begin the performance during the right of withdrawal period;
  (ii) the consumer has provided acknowledgement that he thereby loses his right of withdrawal; and
  (iii) the trader has provided confirmation in accordance with Article 7(2) or Article 8(7)."
  [S] Search-engine snippet of the original 2011 text (legislation.gov.uk, page itself refused): "the
  supply of digital content which is not supplied on a tangible medium if the performance has begun
  with the consumer's prior express consent and his acknowledgment that he thereby loses his right of
  withdrawal."
- Art 22 [M]: "Before the consumer is bound by the contract or offer, the trader shall seek the
  express consent of the consumer to any extra payment in addition to the remuneration agreed upon
  for the trader's main contractual obligation. If the trader has not obtained the consumer's express
  consent but has inferred it by using default options which the consumer is required to reject in
  order to avoid the additional payment, the consumer shall be entitled to reimbursement of this
  payment."
- Not asked but decisive for feature (xi): Art 13(1) [M] requires reimbursement "using the same means
  of payment as the consumer used for the initial transaction, unless the consumer has expressly
  agreed otherwise and provided that the consumer does not incur any fees". Digital Content Directive
  2019/770 Art 18 [M] has the same rule for refunds after non-conformity.

---

#### 4. Unfair Commercial Practices Directive 2005/29/EC and the 2021 Guidance

- The UCPD text itself was not read (EUR-Lex refused). [P, through the DFA] DFA Annex 1 item 29
  carries over UCPD Annex I point 20 (per the correlation table); its wording is quoted in section 1.
  DFA Art 7(4)(c) carries over UCPD Art 7(4)(c) (same table). [M] The UCPD wording is the same as
  the DFA text quoted.
- [P] Commission UCPD page:
  https://commission.europa.eu/law/law-topic/consumer-protection-law/unfair-commercial-practices-and-price-indication/unfair-commercial-practices-directive_en
  It lists the 2021 Guidance (CELEX 52021XC1229(05)). Its download link redirects to EUR-Lex, which
  refused. The page states Directive (EU) 2024/825 "entered into application on 27 September 2026."
- Guidance 2021/C 526/01, section 4.2.7: NOT READ. [M] Its definition, as I remember it: "Dark
  patterns are a type of malicious nudging, generally incorporated into digital design interfaces.
  Dark patterns could be data-driven and personalised, or implemented on a more general basis,
  tapping into heuristics and behavioural biases, such as default effects or scarcity and social
  proof biases." [M] I remember examples of visual prominence, pre-selection, nagging, and hidden
  information. I do not remember an example on prepaid credit, minimum purchases or nudged amounts,
  and I could not check.
- [S] Secondary (cuatrecasas.com summary): the Guidance gives pre-ticked boxes and fake
  timers/limited-stock claims as examples, and it is "merely guidance".

---

#### 5. Digital Services Act Art 25

Mirror read: eu-digital-services-act.com (the page links to Cyber Risk GmbH; it does not claim to
reproduce the Official Journal). Quotes are exact fragments [P, mirror].
- Art 25(1): "Providers of online platforms shall not design, organise or operate their online
  interfaces" "in a way that deceives or manipulates the recipients of their service" "or in a way
  that otherwise materially distorts or impairs the ability of the recipients of their service" "to
  make free and informed decisions."
- Art 25(2): "The prohibition in paragraph 1 shall not apply to practices covered by Directive
  2005/29/EC" "or Regulation (EU) 2016/679."
- Art 25(3): guidelines may address "(a) giving more prominence to certain choices when asking the
  recipient of the service for a decision; (b) repeatedly requesting that the recipient of the
  service make a choice where that choice has already been made, especially by presenting pop-ups
  that interfere with the user experience; (c) making the procedure for terminating a service more
  difficult than subscribing to it."
- Art 3(i): "'online platform' means a hosting service that, at the request of a recipient of the
  service," "stores and disseminates information to the public," "unless that activity is a minor and
  purely ancillary feature of another service" "or a minor functionality of the principal service"
  ...
- Art 3(g)(iii): "a 'hosting' service, consisting of the storage of information" "provided by, and
  at the request of, a recipient of the service."
- Art 19(1): "This Section, with the exception of Article 24(3) thereof, shall not apply to providers
  of online platforms" "that qualify as micro or small enterprises as defined in Recommendation
  2003/361/EC." (Art 25 sits in that Section [M].)
- Conclusion: a company selling its own software and credit from its own website is not a hosting
  service that disseminates users' information to the public, so it is not an online platform.
  Art 25 does not bind it. Even for an online platform, Art 25(2) excludes practices the UCPD
  covers, and Art 19 exempts micro and small enterprises. The only opening: if the product adds a
  public gallery where users publish content, that part could be an online platform, unless it is
  minor and ancillary. Even then the small-enterprise exemption applies.

---

#### 6. United Kingdom

##### CMA207, Unfair commercial practices (gov.uk) [P]
https://www.gov.uk/government/publications/unfair-commercial-practices-cma207 (first published 4
April 2025, updated 18 November 2025); HTML guidance:
https://www.gov.uk/government/publications/unfair-commercial-practices-cma207/unfair-commercial-practices
- Drip pricing: "The practice of showing consumers an initial headline price for a product" "and
  subsequently introducing additional mandatory charges as consumers proceed with a purchase or
  transaction" "sometimes called 'drip pricing' – is prohibited."
- Footnote 5: "'Drip pricing' occurs when consumers are shown an initial price for a product" "and
  additional fees are introduced as consumers proceed with a purchase or transaction."
- Material information in an invitation to purchase: "the total price of the product (including any
  mandatory fees, taxes, charges or other payments" "that the consumer must pay if they purchase the
  product);" and "where the total price cannot be reasonably calculated in advance, because of the
  nature of the product," "the way the total price will be calculated, to enable the consumer to
  calculate the price". Source of the rule: "is set out in section 230(2) of the DMCC Act".
- "a single price figure inclusive of all mandatory charges will be able to fit on or within all
  types of devices and media"; "The price of a product is usually material information."
- Banned practice 23: "Describing a product as 'gratis', 'free', 'without charge' or similar if the
  consumer has to pay" "anything other than the unavoidable cost of responding to the commercial
  practice" "and collecting or paying for delivery of the item."
- Pressure example: a countdown clock used "in order to pressure them into making an immediate
  decision to buy."
- Status: "This guidance is not a substitute for, or definitive interpretation of, the law".
- It does not mention virtual currencies, tokens, prepaid balances, minimum spend or bundles.

##### CMA209, Price transparency (gov.uk) [P]
https://www.gov.uk/government/publications/price-transparency-cma209 (18 November 2025, updated 7
January 2026). Summary page quotes: "It's illegal to hide additional fees, taxes or other charges"
"(sometimes called 'drip pricing')"; "In the invitation to purchase, you must give the customer the
total price of the product."; "The total price should normally include any unavoidable or
'mandatory' charges."; "you must provide prominent information about how the customer can calculate
the charge". It does not mention credits, tokens, virtual currency or prepaid balances. The full
58-page PDF was downloaded but not read.

##### UK government on virtual currency [P]
https://www.gov.uk/guidance/loot-boxes-in-video-games-update-on-improvements-to-industry-led-protections
(18 July 2023), paragraph 15: "Consumer law requires that businesses do not act unfairly when dealing
with consumers." ... "which requires that traders are meaningfully transparent about what they are
offering." ... "for example the purchase and use of in-game currency which can be purchased with
real-world money."
[S] Search snippet of the Consumer Rights Act 2015 explanatory notes (legislation.gov.uk, refused):
for in-game currency, a trader must give back the money originally paid "using the means of payment
that the consumer used to buy that in-game currency, unless the consumer agrees otherwise."
[S] Search snippet, CMA209 consultation summary: "there are well-established means of presenting
foreign currency prices in pounds sterling" (travel context).
I found nothing from the CMA or the UK government specifically on prepaid credit balances.

##### Consumer Contracts Regulations 2013, regs 36, 37, 40
legislation.gov.uk refused. [S] Search-engine snippets of reg 37: "37.—(1) Under a contract for the
supply of digital content not on a tangible medium, the trader must not begin supply of the digital
content before the end of the cancellation period provided for in regulation 30(1), unless—"; "(b)
the consumer gave that consent but did not acknowledge when giving it that the right to cancel would
be lost"; "the copy or confirmation must include confirmation of the consent and acknowledgement."
[M] Reg 36: service supply in the cancellation period only on the consumer's express request; a
consumer who then cancels pays a proportionate amount; nothing if the request or information was
missing. [M] Reg 40: no payment beyond the main price without express consent obtained before the
consumer is bound; consent is not inferred from default options. Otherwise the payment is
refundable.

---

#### 7. Applying the texts to the design

Characterisation (my analysis): the purchase of credit is a distance contract for future digital
services. The balance is spent as services are performed. Under the CRD and the UK CCR, services
attract the 14-day right to withdraw. The right ends only when the service is fully performed (Art
16(a) [M]), which for a credit balance means when it is used up. The CPC treats paid virtual currency
as "not digital content", which closes off the Art 16(m) digital-content route for the credit itself.

| Feature | Text it could breach | Design that avoids it |
|---|---|---|
| (i) One-time top-up | Nothing bans it. Duties: CRD 6(1)(e), 6(1)(h), 8(2) button, 8(7) confirmation [M]; DFA Annex 1 item 12 and CMA drip pricing if VAT or fees are added after the headline amount [P]; DFA Art 14 if the user pays in EUR/GBP while balance and prices are in USD [P]. | Show the VAT-inclusive total on every tile. Label the button as an order with obligation to pay. Charge in the balance's currency, or show prices in the purchase currency. Send a confirmation email. Restrict accounts to adults (DFA Art 14(2)). |
| (ii) 5 USD minimum vs cents per use | CPC Principle 3 by analogy; UCPD Art 5/8/9 general clause. A risk mainly if combined with no refund and expiry (stranded paid value). | Keep the minimum, say why (card fees), refund unused balance on request, no expiry. |
| (iii) Tiles plus custom box | The custom box answers CPC Principle 3's second practice. Risk only from design: a pre-selected larger tile (DFA item 55; CRD 22 [M]); unequal prominence (DFA recital 52, item 57); false "most popular" (item 53). | No preselection, or preselect the minimum. Equal visual weight. Custom box as visible as the tiles. No popularity badges unless true. |
| (iv) Undisclosed markup | No text requires disclosure of cost or margin. Breach only if marketing implies pass-through or "at cost" pricing (DFA/UCPD Art 6(1)(d)), if the vendor price is shown as a reference "saving" (item 11), or if price per task cannot be estimated (Art 7(4)(c); CMA "the way the total price will be calculated"). Personalised markups would need CRD 6(1)(ea) disclosure [M] and DFA Art 13. | Publish per-unit prices before use, give a pre-run estimate and a running cost, and use one price list for everyone. Never claim "vendor prices". |
| (v) "Credits are non-refundable" | CRD Art 9-14 [M]; CPC Principle 5 ("within 14 days for any ... currency that remains unused") [P]; misleading statement of rights (DFA/UCPD Art 6(1)(g)); UCTD Art 3 (CPC Principle 6) [P]. UK: CCR regs 29-36 [M]. The strongest single breach. | "Unused credit is refundable within 14 days of purchase; used credit is not." Before first use, get an express request (separate from the buy click) to start services at once. Confirm it by email. Better still: refund unused balance on account closure. |
| (vi) 12-month expiry | No EU or UK text read bans it. Risks: UCTD Art 3 unfairness, and the CPC "left with unneeded amounts" statement, especially with the minimum. If expiry is tied to inactivity, it arguably fits DFA Art 17(1)(c) "loss of benefits for failing to engage". Must be disclosed before purchase (UCPD Art 7). National gift-card rules [M] unchecked. | No expiry. If you must: a long term, disclosed on the purchase screen, a reminder before expiry, and a refund of the residue. |
| (vii) Bonus credit | Volume incentives are accepted (DFA recital 16). Fake or undisclosed deadlines: DFA items 13 and 14 [P], UCPD Annex I [M], CMA countdown example [P]. Overspend: CPC general statement [P]. A bonus makes the balance no longer equal to money paid, so it becomes a virtual currency under DFA Art 14 and CPC Principle 1. | Small bonus. If time-limited, state the real end date. No countdown pressure. Keep per-use prices at full price (as recital 61 says). On a refund, return the paid portion and forfeit the bonus pro rata, and disclose this. |
| (viii) Low-balance prompts | Promotional emails without consent or opt-out: DFA Art 28, ePrivacy [M]. Repeated nags after dismissal: DFA item 58, Art 25(3)(b)-type conduct. False urgency: item 61. Item 47 if persistent. | A user-set threshold, one notice per crossing, dismissal respected, an email opt-out, factual wording. |
| (ix) Zero balance mid-task, "top up to continue" | DFA items 56, 57, 62; DFA/UCPD Art 8-9 (timing; exploiting the sunk-cost moment); Art 9(d) barriers; DCD retrieval of the user's content [M]. | Estimate before the run and warn if the balance may not cover it. Pause, never discard. Keep partial output. Offer equal-weight choices: top up, switch to own key, save and stop, cancel. Never bill past zero without express consent (CRD 22 [M]). |
| (x) "Free" app | Black list: UCPD Annex I point 20 [M] = DFA item 29 [P] = CMA banned practice 23 [P]. "anything other than the unavoidable cost" is not limited to payments to the trader, so if normal use needs a paid third-party key, a bare "free" claim is exposed. Data as payment: DFA recital 22. | Qualify it in the same place and size: "Free app. Use your own AI keys (provider charges apply), free local models, or buy credit." Or "free to download". |
| (xi) Credit-only refunds | CRD Art 13(1) same means of payment unless expressly agreed [M]; DCD Art 18 [M]; UK CRA 2015 (explanatory notes on in-game currency) [S]; a failed charge must be reversed. | Refund to the original card by default. Offer credit only as an option the user picks. |

Strongest case a regulator would make: the undecided choices together (5 USD floor against
cent-level prices, "non-refundable", 12-month expiry, tiered bonus) form a model that profits when
paid balances go unused. The CPC network says such practices are "likely to unfairly impact
consumers' transactional decisions", and Principle 5 names "Denying consumers' right to withdraw ...
within 14 days for any ... currency that remains unused". Add a bare "free" claim (black-listed, no
materiality test) and a mid-task paywall whose only prominent button is "top up" (DFA item 57). The
core design (a user-started one-time top-up in real money, custom amount, no auto-recharge) is not
itself attacked by any text read.

#### 8. Could not verify
- CRD consolidated text (all CRD quotes are [M]); UCPD original text; UCPD Guidance 4.2.7; CCR 2013
  regs 36, 37, 40 (only reg 37 snippets [S]); C/2026/3601 (not found at all); the DFA's progress
  after 11 November 2026; CMA209 full PDF (downloaded, not read); national expiry rules for prepaid
  credit; whether the merchant of record is the "trader" for the sale (likely both are, in law [M]).

## Notes N. United States: a balance loaded by hand (2026-12-19)

### N. US check: manual one-time prepaid top-up (dark pattern? consumer law)

Research notes, 2026-12-19. Not legal advice.
Tags: [P] primary text read today (mirror named), [S] secondary, [M] from memory, unverified.
Search budget: 4 of 8 web searches used. No company, product or person names in any search.

#### Design under test (as given)
Desktop AI app, free with own model keys. Optional website account; prepaid USD balance bought by a
one-time card payment the user starts (5 USD minimum; 5/10/20/50/custom) through a merchant of record.
No saved-card auto-recharge, no subscription. Spent only on the company's metered services (model and
tool calls, per-use price = vendor list price + markup). Not withdrawable, not transferable, never sold
as a gift. Undecided: refundability, expiry, bonus credit, low-balance prompts, zero-balance behaviour.

---

#### 1. FTC staff report "Bringing Dark Patterns to Light" (Sept 2022)

Source [P]: https://www.ftc.gov/system/files/ftc_gov/pdf/P214800%20Dark%20Patterns%20Report%209.14.2022%20-%20FINAL.pdf
(fetched; PDF saved locally and read in full, 48 pages)

Definition (p.2): "the term “dark patterns” has been used to describe design practices that trick or
manipulate users into making choices they would not otherwise have made and that may cause harm."
Appendix A (p.21): "Digital Dark Patterns are design practices that trick or manipulate users into making
choices that they might not otherwise have made."
Fn 6: "There are certain dark patterns that the FTC has consistently found to be unlawful, while others
would depend on a case-by-case evaluation of all the attendant facts."

Four categories (body headings):
- I. "Design Elements that Induce False Beliefs" - "Some dark patterns manipulate consumer choice by
  inducing false beliefs."
- II. "Design Elements that Hide or Delay Disclosure of Material Information" - "Some dark patterns
  operate by hiding or obscuring material information from consumers, such as burying key limitations of
  the product or service in dense Terms of Service documents that consumers don’t see before purchase."
- III. "Design Elements that Lead to Unauthorized Charges" - "Another common dark pattern involves
  tricking someone into paying for goods or services that they did not want or intend to buy, whether the
  transaction involves single charges or recurring charges."  (NB: single charges are in scope.)
- IV. "Design Elements that Obscure or Subvert Privacy Choices".
Appendix A types: Endorsements (Social Proof), Scarcity, Urgency, Obstruction, Sneaking or Information
Hiding, Interface Interference, Coerced Action, Asymmetric Choice.

Virtual currency / prepaid / fees (verbatim):
- Appendix A, "Intermediate Currency": "Hiding the real cost by requiring consumers to buy things with
  virtual currency  Example: “coins” or “acorns” in kids’ apps"
- p.11 (Amazon): "a child may be prompted to use or acquire seemingly fictitious currency, including a
  ‘boatload of doughnuts, a can of stars, and bars of gold,’ but in reality the child is making an in-app
  purchase using real money."
- p.10: "The company advertised kids gaming apps as “free” while burying in fine-print on app description
  pages the fact that app users could make in-app purchases."
- p.7: "some dark patterns trick people into paying hidden fees."
- p.8-9: "“drip pricing,” in which firms advertise only part of a product’s total price to lure in
  consumers, and do not mention other mandatory charges until late in the buying process."
- p.9: "companies should include any unavoidable and mandatory fees in the upfront, advertised price, and
  failure to do so has the potential to deceive consumers in violation of the FTC Act."
  "Relatedly, companies must not mislead consumers to believe that fees are mandatory when they are not."
- Appendix A, "Hidden Costs": "Adding hidden fees or other charges that people don’t know about"
- Appendix A, "Drip Pricing": "Advertising only part of a product’s total price initially and then
  imposing other mandatory charges late in the buying process  Example: a “convenience fee” that appears
  only when a shopper reaches the check-out screen"
- Appendix A, "Price Comparison Prevention": "Keeping shoppers from easily comparing prices by bundling
  things, using different measures (price per unit v. price per ounce), or listing the price per payment
  ... without disclosing the total number of payments or overall cost"
- Appendix A, "Hidden Subscription or Forced Continuity": "... Offering a product for a small one-time
  fee, then automatically enrolling people into a subscription or continuity plan without their consent"
- Appendix A, "Nagging": "Asking repeatedly and disruptively if a user wants to take an action OR Making a
  request that doesn’t let the user permanently decline – and then repeatedly prompting them with the
  request"
- Appendix A, "Pay-to-Play or Grinding": "Saying that things are available with a purchase or download,
  but then charging users to actually obtain those things OR Making the free version of a game so
  cumbersome and labor-intensive that the player is induced to unlock new features with in-app purchases"
- Appendix A, "Forced Registration or Enrollment": "Making users create an account or share their
  information to complete a task  Example: “Create an account to continue with your purchase”"
- Appendix A, "False Limited Time Message": "... saying the offer is good only for a limited time or that
  the deal ends soon – but without a deadline or with a meaningless deadline that just resets when reached"
- Appendix A, "Bait and Switch": "A choice or interaction leads to an unexpected, undesirable outcome"
- p.14: "companies looking to stay on the right side of the law should make sure their procedures for
  obtaining consent include an affirmative, unambiguous act by the consumer."
- p.6: "businesses should look not just at the effect their design choices have on sales, click-through
  rates, or other profit-based metrics, but also on how those choices affect consumers’ understanding of
  the material terms of the transaction."
Nothing in the report on minimum purchase amounts or on a balance denominated in dollars.

##### Epic Games (Dec 2022)
Source [P]: https://www.ftc.gov/news-events/news/press-releases/2022/12/fortnite-video-game-maker-epic-games-pay-more-half-billion-dollars-over-ftc-allegations
(WebFetch summariser returned fragments; quotes are sentence fragments as returned)
- "deployed design tricks, known as dark patterns, to dupe millions of players into making unintentional
  purchases."
- "Fortnite's counterintuitive, inconsistent, and confusing button configuration led players to incur
  unwanted charges…"
- "Up until 2018, Epic allowed children to purchase V-Bucks by simply pressing buttons without requiring
  any parental…"
- "Using internal testing, Epic purposefully obscured cancel and refund features to make them more
  difficult to find."
- "The FTC alleged that Epic locked the accounts of customers who disputed unauthorized charges with their
  credit card companies." / "Consumers whose accounts have been locked lose access to all the content they
  have purchased…" / "…consumers were warned that they could be banned for life if they disputed any
  future charges."
- Order: "the order prohibits Epic from charging consumers through the use of dark patterns or from
  otherwise charging… …without obtaining their affirmative consent." "The order also bars Epic from
  blocking consumers from accessing their accounts for disputing unauthorized charges." $245 million
  refunds.
Did not read the order PDF itself.

##### Cognosphere / Genshin Impact (Jan 17 2025)
Press release [P]: https://www.ftc.gov/news-events/news/press-releases/2025/01/genshin-impact-game-developer-will-be-banned-selling-lootboxes-teens-under-16-without-parental
(fragments as returned)
- "Players must exchange real dollars for bundles of virtual currency" "with exchange rates in unusual
  denominations"
- "obscured real costs and misled all players about the odds of obtaining prizes"
- Order: "Prohibited from selling loot boxes using virtual currency without providing an option for
  consumers" "to purchase them directly with real money;" "Prohibited from misrepresenting loot box odds,
  prices and features;" "Required to disclose loot box odds and exchange rates for multi-tiered virtual
  currency;" $20M penalty; under-16 parental consent; COPPA.
Business blog [P]: https://www.ftc.gov/business-guidance/blog/2025/01/level-tips-businesses-ftcs-settlement-genshin-impact-developer-hoyoverse
- "The process of trading real money for virtual money involves various steps and exchange rates."
- "without an option for people to buy them directly with U.S. dollars."
Complaint [P], read in full: https://www.ftc.gov/system/files/ftc_gov/pdf/cognosphere_complaint.pdf
(Case 2:25-cv-00447, C.D. Cal., filed 01/17/25)
- ¶18/¶21: Singapore parent; "Plaintiff’s claims ... arise from or relate to Defendants’ acts or
  practices aimed at or taking place in the United States."  (foreign incorporation no shield)
- ¶56: "These multiple layers of currency create abstraction between the real money spent and the
  player’s purchases in the game."
- ¶57: "If a player has fewer than 160 Primogems, the amount needed to exchange for a single Wish token,
  the game prompts the player to “top-up,” or spend real money to buy Genesis Crystals"
- ¶58: bundles $0.99-$99.99; "the true cost to open a loot box is generally between $2 to $3, depending on
  the virtual currency bundle purchased, with larger bulk purchases required to get a more favorable
  rate."
- ¶59: "confusing series of real andvirtual currency rates, from dollars to Genesis Crystals to Primogems
  to Wish tokens to loot boxes, in mismatched and unintuitive denominations, serves to mislead consumers,
  especially children and teenagers, about the amount of money that players spend"
- ¶85: "Genshin Impact’s multi-tier virtual currency system permeates the design of the game, for example,
  through prompts urging players to “top up” their supplies of virtual currency by spending real money."
- ¶86: "Nor does the design of Genshin Impact’s multi-tier virtual currency system generate any offsetting
  benefits to consumers or competition. To the contrary, HoYoverse could have transparently priced
  virtual goods within the game to make clear to players the true amounts that they spend within the game
  and the true cost of loot box prizes."
- ¶88: "the Genshin Impact game interface allows users of all ages to easily and frictionlessly buy and
  spend hundreds of dollars worth of virtual currency within moments."
- Count IV: "Unfair Selling and Offering a Multi-Tier Virtual Currency System to Children and Teenagers";
  ¶114 "Defendants’ practice of selling bundles of virtual currency in a multi-tiered system to children
  and teenagers obscures the amount that these consumers spend".
- Count III "Misrepresentations of Cost of Loot Box Prizes".

Does any of it reach a balance shown in dollars? The Genshin theory rests on conversion through
non-dollar units ("unusual denominations", "multiple tiers"); ¶86 names transparent pricing as the
non-deceptive alternative, which a USD balance with USD per-use prices is. The order's real-money and
exchange-rate terms have nothing to bite on. The Genshin unfairness count is also expressly about
children/teens. Epic's order terms (affirmative consent for charges; no account lock for disputes) are
currency-neutral and reach any design. Residual hook: per-use prices shown only in tokens or "credits"
rather than dollars would recreate the abstraction (Intermediate Currency / Price Comparison
Prevention). Also: Genshin ¶57/¶85 cited top-up prompts at insufficient balance as part of the scheme.

---

#### 2. All-in pricing laws

California SB 478 / Civ. Code 1770(a)(29). leginfo not fetched (known to refuse).
AG FAQ [P]: https://oag.ca.gov/hiddenfees (fragments)
- Rule: "[a]dvertising, displaying, or offering a price for a good or service that does not include all
  mandatory fees or charges"
- "Fees that are contingent on certain later conduct by a consumer... are not mandatory"
- "a credit card processing fee is not a mandatory fee if the customer can avoid the fee by paying a
  different way" / "if a business only accepts credit cards as a form of payment, then the credit card fee
  is mandatory"
- "Fees for optional services or features do not need to be included in the advertised price."
- "It applies equally to online and brick-and-mortar businesses"
- Excludable: "taxes and/or fees that the government imposes on the transaction"; "reasonable shipping
  costs for physical goods".
- FAQ does not address digital services specifically, minimum purchases, or prepaid/gift.
[M] caution: CLRA reaches "goods or services"; Fairbanks v. Superior Court (2009) 46 Cal.4th 56 held an
intangible (insurance) outside CLRA; a Santa Clara tentative ruling read today (Vaca v. Google,
25CV460041, 12/17/2026, [P] courts.ca.gov PDF) cites Fairbanks: "The existence of ancillary platform
services does not automatically bring an intangible product within the CLRA." Whether prepaid service
credit is a CLRA "service" is unverified; do not rely on that to escape 1770(a)(29).

FTC Rule on Unfair or Deceptive Fees, 16 CFR Part 464 [P] (Cornell LII):
- 464.1: "Covered good or service means: (1) Live-event tickets; or (2) Short-term lodging, ..."
- 464.2(a): "It is an unfair and deceptive practice ... for any business to offer, display, or advertise
  any price of a covered good or service without clearly and conspicuously disclosing the total price."
- 464.3: "In any offer, display, or advertisement for a covered good or service ... misrepresent any fee or
  charge, including: the nature, purpose, amount, or refundability of any fee or charge"
=> Does not reach AI credit top-ups. Section 5 drip-pricing theory (staff report p.9) still does.
URLs: https://www.law.cornell.edu/cfr/text/16/464.1 , /464.2 , /464.3

Massachusetts 940 CMR 38.00 [P] (Cornell LII mirror; mass.gov returned 403, not retried). LII numbering
appears shifted (38.02 = scope, 38.03 = definitions, 38.04 = rule):
- Scope: applies "In connection with any Advertising or marketing, solicitation, or offer of Sale" that is
  targeted to or results in a sale in Massachusetts.
- "Product": "A good, whether tangible or intangible, or service available for Sale or included as part of
  a Sale" "for personal, family, or household use."
- "Total Price. The maximum price a consumer must pay for a Product, inclusive of all fees, charges, or
  other expenses." "Total Price may exclude Government Charges or Shipping Charges."
- 38.04(1): violation to misrepresent or fail to disclose clearly and conspicuously "at the time of the
  initial presentation of the price" the Total Price; (2) fees' nature/purpose/amount; optional or
  waivable fees flagged with instructions to avoid them; (4) Total Price before requiring billing info;
  (6) Total Price more prominent.
=> A separate processing fee on a top-up must be in the Total Price unless genuinely optional and flagged.
URLs: https://www.law.cornell.edu/regulations/massachusetts/940-CMR-38-02 , -38-03 , -38-04

Minnesota Stat. 325D.44 subd. 1a [P] (revisor.mn.gov, 2026 Statutes):
- (a) deceptive to advertise, display or offer "a price for goods or services that does not include all
  mandatory fees or surcharges."
- (b) "mandatory fee" includes a fee that "(1) must be paid in order to purchase the goods or services
  being advertised; (2) is not reasonably avoidable by the consumer; or (3) a reasonable person would
  expect to be included"; excludes government taxes.
- (g) "A person offering services where the total cost of a service is determined by consumer selections
  and preferences, or where the total cost of the service relates to distance or time, is compliant with
  this subdivision if the person discloses in a clear and conspicuous manner (1) the factors that
  determine the total price, (2) any mandatory fees associated with the transaction, and (3) that the
  total cost of the services may vary."
=> A card processing fee with no fee-free payment path is mandatory. Subd. (g) is a direct requirement for
metered per-use pricing: disclose the pricing factors and that cost varies.
URL: https://www.revisor.mn.gov/statutes/cite/325D.44 (exemptions in subd. 1b not read)

---

#### 3. Gift certificate law

California Civ. Code 1749.45 [P] (FindLaw mirror): "As used in this title, "gift certificate" includes
gift cards and electronic gift cards" "but does not include any gift card usable with multiple sellers of
goods or services," "provided the expiration date, if any, is printed on the card."
URL: https://codes.findlaw.com/ca/civil-code/civ-sect-1749-45/
Civ. Code 1749.5 [P] (FindLaw; version operative April 1, 2026):
- (a) unlawful to sell a gift certificate that contains "An expiration date." or "A service fee,
  including, but not limited to, a service fee for dormancy, except as provided in subdivision (f)."
- (b)(1) redeemable in cash or replaced; (b)(2) cash value under "fifteen dollars ($15)" redeemable in cash.
- (d) "A gift certificate sold without an expiration date is valid until redeemed or replaced."
- (e)(1) exception for certificates given free through awards/loyalty/promotional programs (expiry printed).
- (i) "For purposes of this section, "cash" includes, but is not limited to, currency or check."
URL: https://codes.findlaw.com/ca/civil-code/civ-sect-1749-5/
No definition of "gift card"; the text contains no "bought as a gift" element. That is the strongest
textual argument that an own-use single-seller electronic balance is covered.

Court/regulator statements (3 searches allowed; 2 used):
- No decision found applying or refusing 1749.5 to an own-use prepaid account balance or app credit.
- Freeman v. Wal-Mart Stores (2003) 111 Cal.App.4th 660 [P, vlex excerpt, truncated]: card labelled
  "Shopping Card", receipts called it "gift card"; Wal-Mart demurred that "the shopping card is not a gift
  certificate"; held only that the cards "do not contain expiration dates and therefore do not violate
  section 1749.5" (pre-2004 dormancy-fee law). Excerpt cut off before the gift-certificate analysis.
  https://case-law.vlex.com/vid/freeman-v-wal-mart-893297364
- Search snippet [S] described a Santa Clara tentative ruling where a platform argued its "store credit"
  falls in an exemption; the current tentative PDF no longer contains it; not verified.
- SB 1272 (2024) Senate Judiciary analysis [P] read in full: no statement on scope (own-use, accounts).
  https://sjud.senate.ca.gov/sites/sjud.senate.ca.gov/files/sb_1272_laird_sjud_analysis.pdf

Federal, 12 CFR 1005.20 [P] (consumerfinance.gov):
- (a)(1) "“Gift certificate” means a card, code, or other device that is:" issued on a prepaid basis
  "primarily for personal, family, or household purposes to a consumer in a specified amount that may not
  be increased or reloaded"; (a)(2) "store gift card": "whether or not that amount may be increased or
  reloaded"; redeemable "at a single merchant or an affiliated group of merchants".
- (b) excluded: "(2) Reloadable and not marketed or labeled as a gift card or gift certificate."
- Comment 20(b)(2)-2: "“marketed or labeled as a gift card or gift certificate” means directly or
  indirectly offering, advertising," "or otherwise suggesting the potential use of a card, code or other
  device, as a gift for another person." ... "even if it is only occasionally marketed as a gift card".
- Comment 20(a)-1: applies "even if it is not issued in card form" ... "to an account number or bar code
  that can be used to access underlying funds."
URL: https://www.consumerfinance.gov/rules-policy/regulations/1005/20/
=> Reloadable, never marketed as a gift: outside Reg E 1005.20. One "gift credit" feature or "give to a
friend" copy flips it.

---

#### 4. Unclaimed property

RUUPA (2016) final text: NJ State Library copy behind a bot check; not retried. Used one enacting state
instead: Washington, chapter 63.30 RCW (RUUPA-based, 2022 c 225) [P] app.leg.wa.gov.
- RCW 63.30.010(31) "Stored value card" means "a record evidencing a promise made for consideration by the
  seller or issuer of the record" "that goods, services, or money will be provided to the owner of the
  record to the value or amount shown in the record." Includes a record "which is prefunded and whose value
  or amount is decreased on each use and increased by payment of additional consideration"; "Does not
  include a loyalty card, gift certificate, or game-related digital content."
- 63.30.010(25) "Property" includes "A credit balance, customer's overpayment, stored value card, security
  deposit, refund, credit memorandum, ..."; does not include "Game-related digital content;" "A loyalty
  card;" "A gift certificate complying with chapter 19.240 RCW;" "Store credit for returned merchandise".
- 63.30.010(10) "Game-related digital content" includes "Game-play currency such as a virtual wallet, even
  if denominated in United States currency" - exists only in an electronic game; an AI service balance is
  not that.
- RCW 63.30.090(1): "the net card value of a stored value card, other than a payroll card, is presumed
  abandoned" "on the latest of three years after:" issue/deposit, last indication of interest, or balance
  verification. (2) "The amount presumed abandoned in a stored value card is the net card value".
- RCW 63.30.040(6): "Money or a credit owed to a customer as a result of a retail business transaction,
  three years after the obligation arose;" (17) catch-all three years.
- No business-to-business exemption among section titles (63.30.010-.925); full text not searched.
- No exemption found for balances redeemable only for the issuer's own services.
URLs: https://app.leg.wa.gov/RCW/default.aspx?cite=63.30.010 , .090 , .040 , chapter list ?cite=63.30
[M] RUUPA and most states treat a contractual expiry/forfeiture as not defeating the state's custodial
claim; Washington's anti-forfeiture/dormancy-charge text (63.30.330) not read.
[M] Who is the "holder" when a merchant of record sells the credit is not verified.

---

#### 5. ROSCA

15 U.S.C. 8403 [P] (LII): "It shall be unlawful for any person to charge or attempt to charge any consumer
for any goods or services" "sold in a transaction effected on the Internet through a negative option
feature" "(as defined in the Federal Trade Commission's Telemarketing Sales Rule in part 310 of title 16,"
"Code of Federal Regulations)" unless disclosure / express informed consent / simple mechanism to stop
recurring charges.
16 CFR 310.2(w) [P] (LII, fragment): negative option feature is "a provision under which the customer's
silence or failure to take an affirmative action to reject goods or services" [or to cancel] is
interpreted by the seller as acceptance. Staff report fn 83 quotes it in full: "Negative option feature
means, in an offer or agreement to sell or provide any goods or services, a provision under which the
customer's silence or failure to take an affirmative action to reject goods or services or to cancel the
agreement is interpreted by the seller as acceptance of the offer."
=> A top-up the user starts and confirms each time has no provision treating silence as acceptance, so
no negative option feature and ROSCA does not apply. A saved-card auto-recharge would add one.

---

#### Other text read
16 CFR 251.1 "Free" guide [P] (LII): "all such offers must be made with extreme care so as to avoid any
possibility that consumers will be misled or deceived." Conditions "should be set forth clearly and
conspicuously at the outset of the offer" "so as to leave no reasonable probability that the terms of the
offer might be misunderstood." "should appear in close conjunction with the offer".
URL: https://www.law.cornell.edu/cfr/text/16/251.1

---

#### Application (feature by feature)

(i) One-time top-up: no text prohibits it. ROSCA out (no negative option). Risk only from the charge
flow: Epic order "affirmative consent"; staff report category III covers "single charges". Design:
explicit confirm screen showing amount charged, total incl. any fee, what it buys; no pre-filled amount
above the minimum.

(ii) 5 USD minimum: no statute read addresses minimums. Exposure comes from combination with (v)/(vi):
minimum far above typical need + no refund + expiry = forced breakage, a Section 5 unfairness argument
(substantial injury, not reasonably avoidable, no countervailing benefit beyond processing cost). Design:
state why (card fees), show "about N typical tasks", keep balance non-expiring and refundable on request.

(iii) Fixed amounts + custom box: fine. Avoid preselecting a larger amount (Appendix A "Preselection":
"the site automatically shows shoppers the most expensive option") or false-hierarchy styling.

(iv) Undisclosed markup: no US text read requires disclosing a markup over a vendor's price. Deceptive
only if copy implies pass-through, "at cost" or "same as provider" pricing. Real requirements: per-use
price in dollars before use (staff report p.6 material terms; "Price Comparison Prevention"); Minnesota
subd. 1a(g) requires disclosing the factors that set the total and "that the total cost of the services
may vary". Design: dollar price per call/token unit, running cost, estimate before long tasks.

(v) "Credits are non-refundable": strongest legal risk if California treats the balance as an "electronic
gift card" - 1749.5(b)(2) requires cash redemption under $15; no court ruling either way found. Also a
Section 5 hidden-limitation risk if only in terms. Design: refund unused balance on request (at least
under $15 for CA users), disclose before purchase.

(vi) 12-month expiry: 1749.5(a)(1) bans expiration dates on gift certificates (same coverage question);
Reg E 5-year rule avoided only by reloadable + never-gift; Washington treats a stored value card as
abandoned after 3 years and reportable to the state, so expiry at 12 months conflicts with the custodial
model [M on anti-forfeiture]. Design: no expiry of paid balance.

(vii) Bonus credit: lawful if real. Deadline must be real (Appendix A "False Limited Time Message",
"Baseless Countdown Timer"). Genshin ¶58 cites "larger bulk purchases required to get a more favorable
rate" inside the obscured-cost theory; in dollars this is a plain volume discount. Disclose whether bonus
expires (1749.5(e)(1) allows expiry only for certificates given without "money or other thing of value"
in exchange - bonus tied to a purchase may not qualify) and spend order (paid vs bonus) affecting refunds.

(viii) Low-balance emails/prompts: "Nagging" if repeated with no permanent off; Genshin ¶57/¶85 treats
"top up" prompts as part of the unfair scheme (children, multi-tier). Design: user-set threshold, one
alert per crossing, opt-out, no in-flow modal that blocks work.

(ix) Stop at zero with "top up to continue": risk if work in progress is lost or held until paid
("Bait and Switch", "Pay-to-Play", sunk-cost pressure). Design: warn before a task likely exceeds
balance, pause and save state, let user resume later or switch to own keys, no countdown.

(x) Advertising "free": staff report p.10 Amazon "free" with buried in-app purchases; 16 CFR 251.1(c)
conditions "in close conjunction". Design: "Free with your own model keys; optional prepaid credit for
built-in models" next to every "free".

(xi) Refund failed/disputed charge as credit only: Epic order bars blocking accounts "for disputing
unauthorized charges"; converting a failed charge into store credit keeps money for undelivered service
(unfairness) and, if credit, may itself be unclaimed property ("refund, credit memorandum" in RCW
63.30.010(25)). Design: refund to original payment method; never restrict accounts for chargebacks.

Separate processing fee on top-up: CA (AG FAQ card-only = mandatory), MN (not reasonably avoidable =
mandatory), MA (Total Price at first presentation) all require it in the headline price; FTC 464 does not
apply (tickets/lodging only) but staff report drip-pricing guidance does.

Strongest case against the design: a California UCL "unlawful" claim that the dollar balance is an
"electronic gift card" (1749.45 has no gift-intent element) so any expiry violates 1749.5(a) and a
"non-refundable" term violates 1749.5(b)(2), pleaded together with Section 5 unfairness (minimum
purchase far above unit cost + forfeiture = breakage the consumer cannot avoid) and, if a fee is added
at checkout, 1770(a)(29) drip pricing. Without expiry, non-refundability, a separate fee or credit-only
refunds, none of these has a clear hook.

#### Not verified / not read
- RUUPA 2016 official text (bot check); any B2B or issuer-services exemption in RUUPA.
- Epic and Genshin order PDFs themselves (press-release summaries only).
- leginfo text of Civ. Code 1770(a)(29) (AG FAQ used); MN 325D.44 subd. 1b exemptions; MA full text
  (LII summaries via fetcher, not raw).
- Any court decision on 1749.5 and own-use prepaid balances; whether a merchant of record changes who is
  the gift-certificate issuer or unclaimed-property holder.
- Washington 63.30.330 dormancy charge / anti-forfeiture; RCW 19.240 (WA gift certificate law, which
  separately bans expiry) not read.
