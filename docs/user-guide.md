# User guide

End-user guide for the Portfolio Intelligence System SPA and the human-in-the-loop (HITL) flow.  
This document is for people who **use** the product — not for people who change the code.  
**Proposals only — no automatic trades.**

Operators and developers: [README.md](../README.md), [docs hub](README.md), [architecture.md](architecture.md#philosophy-checklist-30-final-review), [api.md](api.md), [configuration.md](configuration.md), [deploy.md](deploy.md).

---

## What is this product?

**Portfolio Intelligence System (PIS)** helps you understand a portfolio and remember decisions. It:

- Keeps your **holdings** and market prices in one place
- Computes **risk and allocation numbers** with Python (Sharpe, drawdown, exposures, and related metrics)
- Offers a **text proposal** from an Advisor (LLM or stub) that you can accept or reject
- Stores those decisions (and later outcomes) in a **journal** you can search later
- Can **notify** you when an alert rule is breached

It does **not** connect to a broker to place orders. You stay in control of every change to holdings.

---

## HITL philosophy (plain language)

Four ideas shape every screen and API call:

1. **Python does the math** — risk and weights are calculated by code, not by the language model.
2. **The LLM only writes insight** — advice is prose that interprets numbers you already have; it does not invent Sharpe or rebalance weights.
3. **You decide (human-in-the-loop)** — the system proposes; you accept or reject. Nothing trades on your behalf.
4. **Memory first** — accepted/rejected decisions and outcomes are stored so similar situations can be recalled later.

In practice: ask for advice → read the proposal → **accept** or **reject** → optionally record an **outcome**. Holdings change only when **you** edit them (forms, CSV apply, or an explicit broker sync confirm) — never because advice ran.

---

## HITL disclaimer (proposals only)

**This product does not place trades or send broker orders.** There is no automatic trade execution, no auto-rebalance, and no trade-execution or order-placement path in the SPA or API. **Proposals only — no automatic trades.**

| You can | You cannot |
|---------|------------|
| Ask for an Advisor **proposal** and **accept** or **reject** it (journal memory only) | Execute an order or change holdings via advise / confirm / reject / outcome |
| Change holdings via explicit CRUD, CSV **apply**, or broker sync **confirm** | Skip the dry-run / preview step and still call that “automatic trading” |
| Get **alerts** when a rule breaches (notify only) | Let alerts trade or rebalance for you |

Numbers (Sharpe, drawdown, exposures, beta, …) always come from **Analytics (Python)**. The LLM only writes insight text. Full operator checklist: [`architecture.md`](architecture.md#philosophy-checklist-30-final-review).

---

## SPA pages

The React SPA (`/app` when served by the API, or the Vite dev server) has six routes. Use the **portfolio switcher** in the nav to scope holdings, metrics, decisions, and alerts. **Advise** lives in the nav bar (proposal only) and is available on every page.

| Route | Page | What you do there |
|-------|------|-------------------|
| `/` | [Overview](#overview-) | Snapshot of cash / base currency / benchmark, holdings count, latest metrics, and the current Advise proposal |
| `/holdings` | [Holdings](#holdings-holdings) | CRUD positions + CSV **dry-run → confirm apply** |
| `/metrics` | [Metrics](#metrics-metrics) | Read Analytics numbers (Sharpe, drawdown, exposures, history) — no recalculation in the browser |
| `/journal` | [Journal](#journal-journal) | Similarity search over past decisions (memory only) |
| `/decisions` | [Decisions](#decisions-decisions) | Advise → **accept** / **reject** → optional **outcome**; filterable timeline |
| `/alerts` | [Alerts](#alerts-alerts) | View notify-only rules and breach events — **no trade CTA** |

### Overview (`/`)

Home for the selected portfolio. Shows:

- Portfolio context: **cash**, **base currency**, and optional **benchmark** (from the portfolio entity / latest metrics)
- Holdings count and a short metrics summary (values from Analytics — display only)
- The latest **Advise** proposal text after you click Advise in the nav; use **Conferma o rifiuta** to go to Decisions

Overview does not place trades or change quantities.

### Holdings (`/holdings`)

Catalogue write path for the selected portfolio — the only SPA page that edits positions (besides optional broker sync confirm via API).

1. **Upsert (CRUD)** — form for ticker / quantity / avg cost → `POST /holdings/upsert`. **Remove** deletes a row. Creates or updates bookkeeping only; does not place a broker order.
2. **Import CSV (HITL dry-run → apply)** — upload a holdings CSV, then:
   - **Preview (dry-run)** — `POST /holdings/import?dry_run=true` returns a planned report. Holdings are **not** changed.
   - **Confirm apply** — enabled only after a successful dry-run with planned rows; calls `dry_run=false` to upsert. This is an explicit human confirm, not automatic trading.

CSV columns: `ticker`, `quantity`, `avg_cost` (optional `portfolio_id`). See the [docs hub CSV format](README.md#holdings-csv-format-26).

Read-only **data export** (`GET /export/holdings`, `/export/metrics/history`, `/export/journal`) can return JSON or CSV. CSV downloads use a sanitized file name derived from the portfolio id (letters, digits, hyphen, and underscore only) in the `Content-Disposition` header — the file contents still include the real `portfolio_id`. Export never changes holdings.

### Metrics (`/metrics`)

Read-only view of the latest Analytics snapshot and history for the portfolio:

- Sharpe, drawdown, exposures (by asset / sector / type), optional depth fields (HHI, beta, …)
- Cash / base currency / benchmark echoed from the API
- History charts from stored snapshots — the SPA **never** recomputes risk numbers in TypeScript. `GET /analytics/metrics/{id}/history` returns the **newest 50** snapshots by default (`limit`; `offset` pages older points; max 200).

Refresh metrics after holdings or price fetch via `POST /analytics/metrics/{id}/compute` (operators; requires `X-API-Key` when the API key gate is on). If compute cannot finish because FX rates are missing, price/return series are empty, or invested **market value is zero** (all quantities or last prices at zero — weights cannot be formed), the API returns **HTTP 422** (not a server crash) — fix data (fetch prices / FX / holdings with a positive mark) and retry. The SPA Metrics page is **read-only** display of the latest snapshot.

### Journal (`/journal`)

Vector **search** over past decision text (`GET /journal/search`). Enter a query to recall similar reasoning. Memory only — no holdings mutation and no trade execution. When `PIS_API_KEY` is set, search requires `X-API-Key` (same as other gated routes). With **multi-user** on, results stay limited to your portfolios (plus unowned/legacy books); optional `portfolio_id` must be a book you can see. **Advise** uses the same vector search but always scoped to the selected portfolio (other books’ decisions are not sent to the Advisor).

Creating an entry (`POST /journal/entries`) or recording an **outcome** (`PATCH /journal/entries/{id}/outcome`) never changes holdings. With **multi-user** on, create is ownership-scoped when you pass `portfolio_id`, and outcome patch is scoped to the entry’s portfolio — another user’s book returns **404** (not found).

### Decisions (`/decisions`)

HITL decision lifecycle for the selected portfolio:

1. Run **Advise** in the nav → proposal appears here (and on Overview). The Advisor prompt includes similar past decisions from **this portfolio only** (not other books).
2. **Accept** (`POST /decisions/confirm`) or **Reject** (`POST /decisions/reject`) — journal memory only; **quantities unchanged**. The API checks holdings for **this portfolio** (the request `portfolio_id`, or the default book if omitted) and does not scan every book’s positions.
3. Optionally record an **outcome** later (`PATCH /journal/entries/{id}/outcome`).
4. Browse the filterable **timeline** (`GET /decisions`) by status / date. The API returns at most **50** rows by default (`limit`); older pages use `offset` (max `limit` 200). With **multi-user** on, the list stays limited to your portfolios (plus unowned/legacy books); optional `portfolio_id` must be a book you can see.

There is no execute-trade or order button on this page.

### Alerts (`/alerts`)

Notify-only surface for the selected portfolio:

- **Rules** — thresholds from `GET /alerts/rules` (display)
- **Events** — breach records from `GET /alerts/events` (default **50** newest; `offset` pages older events)

A breach may notify (in-app event, optional webhook/email configured by operators). Operator email uses STARTTLS and **fails closed** if encryption cannot be established (no cleartext send unless they set `ALERT_SMTP_ALLOW_INSECURE` — not for production). Operator webhooks must be **https** to a public host (`http` and private/link-local URLs are refused). Alerts **never** auto-rebalance, place orders, or change holdings. There is **no trade CTA** on this page.

---

## End-to-end user walkthrough

Same product path as the operator [README quick start end-to-end](../README.md#quick-start-end-to-end): **portfolio → holdings → fetch → metrics → advise → accept/reject → outcome** (optional alerts). This section is the SPA narrative; the README lists the matching `curl` calls. Defaults (`EMBEDDING_PROVIDER=fake`, `LLM_PROVIDER=stub`) need **no** OpenAI key. **Proposals only — no automatic trades** at any step.

Prerequisites: API + DB up, SPA at `/app/` (or Vite dev). Use the **portfolio switcher** in the nav so every page scopes to the same book.

| Step | Where | What you do | HITL / mutations |
|------|-------|-------------|------------------|
| 1. Portfolio context | **Overview** (`/`) | Confirm **cash**, **base currency**, and optional **benchmark** under *Portfolio context* (values from the portfolio entity / latest metrics — display only in the SPA). Operators set them via `PATCH /portfolios/{id}` (see README curl). | Display only; no trade |
| 2. Holdings | **Holdings** (`/holdings`) | Add or update positions (CRUD / upsert), or CSV **Preview (dry-run)** then **Confirm apply**. | Explicit write only; dry-run does not mutate |
| 3. Fetch prices | API / scheduled job (not a SPA button) | Refresh OHLCV with `POST /market/fetch` (README step 3) or `scripts/fetch_prices.py`. Fetch stores prices only. | **No** holdings change; **no** orders |
| 4. Metrics | **Metrics** (`/metrics`) and Overview *Latest metrics* | Open Metrics to read Sharpe, drawdown, exposures, history, plus echoed **cash / base currency / benchmark**. Numbers come from Analytics (Python) — the browser never recomputes them. Refresh after fetch via `POST /analytics/metrics/{id}/compute` if needed (README). | Read-only display; compute is an explicit API write |
| 5. Advise | Nav **Advise** CTA | Click **Advise** → a textual proposal appears on Overview (and Decisions). Stub or LLM prose only. | **No** holdings mutation |
| 6. Accept or reject | **Decisions** (`/decisions`) | From Overview use *Conferma o rifiuta*, or open Decisions. **Conferma** (`accepted`) or **Rifiuta** (`rejected`) — journal memory only. | **No** trades; quantities unchanged |
| 7. Outcome | **Decisions** | After accept, optionally submit an **outcome** note (`outcome_json`). Still memory only. | **No** holdings mutation |
| 8. Alerts (optional) | **Alerts** (`/alerts`) | Review notify-only rules/events. A breach notifies; it never trades. | Notify only |

**Cash / benchmark / base currency in the UI:** Overview and Metrics show these fields when the portfolio (or metrics response) has them. They are **context for reading Analytics**, not trade inputs. Changing cash/base/benchmark is an explicit portfolio update (API), not a side effect of advise, confirm, reject, or outcome.

**Coherence with README:** the curl sequence (patch portfolio → upsert holding → fetch → metrics → advise → confirm/reject → outcome → alerts) is the same loop. Neither path executes orders or mutates holdings via advise/confirm/reject/outcome.

Optional side paths (still HITL): CSV import dry-run→apply, broker sync preview→confirm. Full method/path matrix: [`api.md`](api.md).

---

## Asset types (holdings catalog)

When you create or upsert an **asset** / holding, set `type` to one of:

| Type | Meaning | Price fetch notes |
|------|---------|-------------------|
| `ETF` | Exchange-traded funds | Usual Yahoo-style tickers (e.g. `VWCE`, `SPY`) |
| `STOCK` | Equities | Usual exchange tickers (e.g. `AAPL`) |
| `BOND` | Bond / fixed-income instruments | Prefer **bond ETF** tickers when fetching prices; individual bond identifiers are often missing or incomplete in the default data source |
| `CRYPTO` | Crypto assets | Use Yahoo-style symbols such as `BTC-USD` / `ETH-USD` (not bare `BTC`) when fetching market prices |
| `CASH` | Cash sleeve | Portfolio **cash balance** is the primary cash representation — not a Yahoo OHLCV series |

`POST /market/fetch` (and `scripts/fetch_prices.py`) upsert the asset with the type you pass, then store OHLCV via the price adapter. See [agents.md](agents.md) for yfinance adapter limits (delayed/unofficial data, rate limits, empty history for unknown tickers).

**Product limit:** options, futures, and other derivatives are **out of scope** for this tranche — they are not valid `AssetType` values and have no holdings/metrics support. Supported types only: `ETF`, `STOCK`, `BOND`, `CRYPTO`, `CASH` (see also [`docs/schema.md`](schema.md) and the README product limits).

---

## Metrics & exposures

On the **Metrics** page (and `GET /analytics/metrics/{portfolio_id}`), numbers come only from Analytics snapshots — the SPA does not recompute weights.

`exposures_json` has three weight maps (each summing to ~100% of portfolio value including cash):

| Group | What you see |
|-------|----------------|
| **By asset** | Weight per ticker (plus synthetic `CASH` when the portfolio has a cash balance) |
| **By sector** | Weight per sector label on the asset (cash → `Cash`) |
| **By type** | Weight per asset type: `ETF`, `STOCK`, `BOND`, `CRYPTO`, and `CASH` for cash balance |

A mixed book (for example equity + bond ETF + crypto) shows the new types under **By type** without changing how ETF/STOCK appear under **By asset** / **By sector**.

---

## Auth (`X-API-Key`)

Practical guide for when the SPA or API asks for a key. **Placeholders only in the repo** — never commit a real secret. Full method/path matrix: [`api.md`](api.md). Operator knobs: [`configuration.md`](configuration.md).

### When you need a key

| Situation | What happens |
|-----------|----------------|
| Operator left `PIS_API_KEY` **empty** with `PIS_ENV=development` (typical laptop / Quick start) | Auth gate **off**. SPA and curl work without a key. |
| Operator set `PIS_API_KEY` (non-empty) | Protected **write / advise / confirm / import / broker sync / metrics compute** calls **and** sensitive **GET** reads (holdings, export, metrics, journal search, alerts) require header **`X-API-Key`** with that value (or a per-user key when multi-user is on). Missing/wrong key → **HTTP 401**. |
| Operator set `PIS_ENV=production` with empty `PIS_API_KEY` | **Fail-closed:** the API **refuses to start** unless `PIS_ALLOW_OPEN_API=true` (operators only — not for shared hosts). End users see the service down until a key is configured. |
| `PIS_MULTI_USER=true` | Same header; a per-user key can also unlock the gate and scope portfolios to that owner. |

Typical gated actions in the SPA: holdings list / upsert / remove, CSV **Confirm apply**, metrics views, journal search, alerts list, Advise, accept / reject, market fetch (via API), broker sync preview / confirm, and data export. **`GET /health`** and SPA static under `/app` stay public even when the gate is on — see the Auth column in [`api.md`](api.md).

Auth does **not** place trades. A valid key only unlocks the same HITL write/advise surfaces and portfolio-scoped reads; advise → accept/reject still never mutates holdings.

### `/health` stays public

**`GET /health` is always public** — no `X-API-Key`, even when `PIS_API_KEY` is set. Use it for readiness probes (DB up / degraded). SPA static files under `/app` are also public. Health is never rate-limited.

Swagger / ReDoc (`/docs`, `/redoc`) and `/openapi.json` are **operator tooling** for local development. On a production profile they return **404** (unless the operator sets `PIS_EXPOSE_OPENAPI=true`, which is not for shared hosts). End users work in the SPA under `/app`, not the OpenAPI UI.

### Frontend: how to set the key

The SPA sends `X-API-Key` automatically when a key is configured. Two ways (either is enough; local UI overrides empty env):

1. **Vite env (preferred for fixed local setups)** — in `frontend/.env` (copied from [`frontend/.env.example`](../frontend/.env.example)), set:
   ```bash
   VITE_PIS_API_KEY=
   ```
   Use the **same value** the operator put in root `.env` as `PIS_API_KEY`. Leave empty when the API gate is off. Restart Vite after changing env. **Never commit a real key** — `frontend/.env` is gitignored (as are `*.pem`, `*.key`, and `credentials.json`); the example file keeps an empty placeholder.

2. **Local UI setting (this browser only)** — on **Overview** (`/`), use **API key (local)** (`ApiKeySettings`): paste the key → **Save key**. Stored in browser `localStorage` only; **Clear** removes it. Prefer this when you do not want a key in `frontend/.env`.

Resolution order for the client: explicit option → local UI setting → `VITE_PIS_API_KEY`. If both are empty, no auth header is sent (correct for open local mode).

If Advise or a write fails with **401**, set the FE key to match the operator’s `PIS_API_KEY` (or your per-user key), then retry. Still **proposals only — no automatic trades**.

If Advise fails with **422** or **502**, the Advisor model returned text that was not valid proposal JSON (or did not match the schema). Retry; holdings stay unchanged and no decision is recorded. This is not a trade and not a server crash (**500**).

Metric citations on a proposal (`metric_references`) come from Analytics, not from the Advisor model. If the model invents a number or cites a value that does not match the latest metrics, that citation is **omitted** from the proposal you see (and from the journal snapshot). The textual recommendation can still mention figures in prose — treat only the listed metric references as Analytics facts.

---


## Current product limits

What this release **supports** and what it **does not** do. These are product boundaries, not temporary UI gaps.

| Limit | What it means |
|-------|----------------|
| **Asset types** | Holdings and Analytics support **`ETF`**, **`STOCK`**, **`BOND`**, **`CRYPTO`**, and **`CASH`** only. Options, futures, and other derivatives are **out of scope** (not in the enum, not first-class fetch targets, not in exposures). Catalog detail: [Asset types](#asset-types-holdings-catalog). |
| **No trade / no orders** | The product **never** places broker orders, auto-rebalances, or executes trades. Advise, accept/reject, alerts, and journal are **proposals / memory / notify only**. Holdings change only via explicit CRUD, CSV apply, or broker sync **confirm**. See [HITL disclaimer](#hitl-disclaimer-proposals-only). |
| **Stub LLM / fake embeddings (default)** | Safe defaults need **no** OpenAI key: `LLM_PROVIDER=stub` (static Advisor JSON text) and `EMBEDDING_PROVIDER=fake` (local deterministic vectors). You can still complete the full HITL loop. Operators may switch to `openai` with a local key — see configuration. |

### System docs for operators

This guide is for **end users**. Operators who run or configure the system should use:

- [`docs/README.md`](README.md) — documentation hub (catalog + reading order for operators / contributors)
- [`configuration.md`](configuration.md) — env / Settings (`LLM_*`, `EMBEDDING_*`, `PIS_API_KEY`, …)
- [`architecture.md`](architecture.md) — philosophy checklist, agents, and HITL boundaries

---

## Rate limits (429)

Operators can enable a **write/advise rate limit** (`RATE_LIMIT_REQUESTS` / `RATE_LIMIT_WINDOW_SECONDS` — see [`configuration.md`](configuration.md)). When on, rapid `POST` / `PUT` / `PATCH` / `DELETE` calls (advise, confirm, holdings writes, broker sync, …) may return **HTTP 429**. Wait for `Retry-After` (or the window) and retry. **`/health` is never rate-limited** and stays available for probes. Reads (GET) are not limited by this gate. The limiter stores a SHA-256 digest of your `X-API-Key` as the bucket id — not the plaintext key. Details: [`api.md`](api.md).

---

## Portfolio ownership (multi-user)

Default mode is **single-tenant** (`PIS_MULTI_USER=false`): one shared API key, no ownership filter.

With **`PIS_MULTI_USER=true`**, each user has a key stored as a hash. Portfolios can have an **owner**; list/get/mutate paths scope to that ownership so one user’s books stay isolated. CSV **Confirm apply** also checks ownership on **every** CSV row’s `portfolio_id` (not only the selected portfolio default). Journal **create**, **outcome patch**, **search**, and the Decisions **timeline** (`GET /decisions`) use the same ownership gate on `portfolio_id` / entry→portfolio / owned books. Details: [`configuration.md`](configuration.md) and [`api.md`](api.md).

---

## Audit trail

Advise, confirm/reject, and holdings mutations can write rows to **`audit_log`** (who / what / when). This is an operator/compliance trail — it does not execute trades. Schema: [`schema.md`](schema.md).

---

## Backup & restore (operators)

End users of the SPA do not run backups. Operators who run the local Docker DB should:

1. Take periodic **logical dumps** of Postgres (`pg_dump` via Compose) — see copy-paste commands in [`README_SETUP.md`](../README_SETUP.md#backup-and-restore).
2. After a wipe or restore onto an empty volume, re-apply schema with **`alembic upgrade head`** when the dump does not already match this checkout (same doc covers Alembic cases).
3. Treat dump files like secrets (holdings + journal text); keep them out of git.

A cold **volume** archive of `pis_pgdata` is optional and documented in the same setup page. Backup/restore never executes trades — it only copies or reloads database state.

---

## Deploy & beyond-laptop (operators)

Exposing the API beyond a trusted laptop is an **operator** task, not an SPA end-user flow. Follow the checklist in [`deploy.md`](deploy.md): healthy **DB**, **`alembic upgrade head`** (migrations), strong **`PIS_API_KEY`**, deliberate **LLM / embeddings** providers (`fake`/`stub` vs `openai`), rate limits, reverse proxy / TLS, OpenAPI UI hidden in production (`/docs` 404 unless `PIS_EXPOSE_OPENAPI=true`), and the standing **no automatic trade** boundary. Secrets stay in local `.env` (placeholders only in the repo). End users still only advise → accept/reject — never place orders through PIS.

---

## Product Definition of Done

This guide (plus the SPA [end-to-end user walkthrough](#end-to-end-user-walkthrough) and the API quick start) is enough to **use** the product for the HITL loop — portfolio → holdings/fetch → Analytics metrics → advise → accept/reject → outcome → alerts — **without** automatic trades.

| Check | Status |
|-------|--------|
| Local unit suite (`pytest -q`) with `EMBEDDING_PROVIDER=fake` / `LLM_PROVIDER=stub` | Required green — **no** `OPENAI_API_KEY` |
| Local integration suite (`pytest -m integration`) with Docker DB | Required green — same fake/stub defaults |
| CI (`.github/workflows/ci.yml`) unit + integration jobs | Same fake/stub env; no OpenAI key in Actions |
| Operator/contributor notes | [`contributing.md`](contributing.md#product-definition-of-done-tests--ci), [`deploy.md`](deploy.md), [`README.md`](../README.md#ci) |

You can run the full path with stub Advisor text and fake embeddings. Optional live LLM/embeddings need a key in local `.env` only — never required for “product usable.” Contributor gate details: [`contributing.md`](contributing.md).

## HITL reminder

See also the [HITL disclaimer](#hitl-disclaimer-proposals-only) above. Advise → confirm/reject → journal outcome never changes holding quantities. Holdings change only through explicit portfolio CRUD, CSV import confirm, or broker sync **confirm** (never from advise or from a broker preview alone).

### Broker sync preview → confirm (HITL)

1. A **broker position reader** lists normalized open positions (developers: [`agents.md`](agents.md) `BrokerPositionReader`; tests use a fake via dependency override).
2. Call **`POST /brokers/sync/preview`** with `portfolio_id` (and optional `account_id`). PIS compares broker positions to holdings in Python and returns a **preview report** (`would_create` / `would_update` / `would_delete` / `unchanged`). Preview **does not** change holdings.
3. Call **`POST /brokers/sync/confirm`** with the same scope to **apply** the plan: create/update holdings from broker quantities, and delete holdings missing at the broker. Confirm is the only sync path that writes holdings.
4. The product does **not** place broker orders or auto-trade from this path — there is no order-placement or trade-execution endpoint.

**Credentials:** broker API keys / secrets / base URL (if a live reader is configured later) come **only** from local `.env` / `Settings` (`BROKER_PROVIDER`, `BROKER_API_KEY`, `BROKER_API_SECRET`, `BROKER_BASE_URL`, `BROKER_ACCOUNT_ID`). Default `BROKER_PROVIDER=fake` needs no credentials. An unknown `BROKER_PROVIDER` (anything other than `fake` today) makes preview/confirm return **HTTP 400** with an explicit “unsupported broker_provider” message — it does **not** silently look like an empty account. Never put real broker secrets in the repo — see [configuration.md](configuration.md) and [`.env.example`](../.env.example).

**Adapter isolation (no trading methods):** the broker reader used for sync is **read-only** — it can list positions for preview/confirm, but adapters never expose a path to send orders to the broker. Confirm only updates holdings inside PIS.
