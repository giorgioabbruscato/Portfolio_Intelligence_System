# System Architecture

## Philosophy

Four binding principles:

1. **Python = Math** — returns, risk, allocations, FX conversion, beta, and related numbers are computed only in Python (Pandas/NumPy). Never via LLM.
2. **LLM = Insight** — the language model interprets already-computed metrics and journal context; it synthesizes text recommendations only.
3. **Human-in-the-Loop (HITL)** — the system proposes; the user decides. There is no automatic trade or order execution.
4. **Memory First** — every decision (and later outcome) is stored with a vector embedding for similarity retrieval.

### Philosophy checklist (§30 final review)

Machine-checkable mapping of the four principles to product flows §12–§29. End-user HITL disclaimer: [`user-guide.md`](user-guide.md#hitl-disclaimer-proposals-only).

| Principle | Must hold | Where it shows (§12–§29) |
|-----------|-----------|---------------------------|
| **Python = Math** | Sharpe, drawdown, exposures, HHI, beta, FX conversion, rolling/risk depth, alert evaluation, broker/CSV **diff** math are Python/Pandas only | §13 Analytics depth; §14 cash/FX/benchmark; §25 `AlertEvaluator`; §26 CSV parse; §29 `broker_sync_diff` |
| **LLM = Insight** | Advisor prompt numbers come from Analytics/DB; `metric_references` that do not match context are dropped; news/fundamentals are **text context only**; LLM never recalculates metrics | §16 market intelligence → Advisor context; §7/§15/§32.3 advise path |
| **HITL** | No `/trade`, `/order`, or `execute_trade`; advise/confirm/reject/outcome/alerts never mutate holdings; holdings change only via explicit CRUD, CSV **apply**, or broker sync **confirm** | §12 portfolios; §15 decision lifecycle; §17 SPA (no trade CTA); §25 notify-only; §26 dry-run→apply; §28 auth/ownership (no auto-trade); §29 preview→confirm |
| **Memory First** | Decisions (proposed/accepted/rejected/outcome) persist with embeddings; similarity search feeds Advisor **for the advised portfolio only** | §15 journal lifecycle + timeline; Journal search on advise |

**Fail closed:** if a change would let the LLM invent numbers, place an order, auto-rebalance, or skip a confirm step, it violates this checklist — do not ship.

## Stack

| Layer | Choice |
|-------|--------|
| Runtime | Python 3.11 |
| API | FastAPI + Uvicorn |
| Config | pydantic-settings (`.env`) |
| Data / ORM | SQLAlchemy (sync), Alembic migrations |
| Analytics math | Pandas / NumPy |
| LLM / embeddings | LangChain + provider adapters (OpenAI or stub/fake) |
| Database | PostgreSQL + TimescaleDB (hypertables) + PGVector |
| UI | React + TypeScript SPA (`frontend/`, Vite); FastAPI may mount `frontend/dist` at `/app` |

## Package layout (`src/pis/`)

Application code lives under `src/pis/`. Follow paths named in `TODO.md`; do not invent alternate layouts.

| Path | Responsibility |
|------|----------------|
| `config.py` | `Settings` / `get_settings()` — env knobs (`DATABASE_URL`, LLM/embeddings, CORS, SPA serve, API key) |
| `db/` | Engine, session helpers, `check_db_ready()`, Timescale hypertable helpers |
| `models/` | SQLAlchemy ORM: portfolios, assets, holdings, market prices, FX, metrics snapshots, journal, news/fundamentals, alert rules/events (§25 notify-only), enums |
| `agents/market/` | MarketAgent: prices (`PriceFetcher`), FX (`FxFetcher`), news/fundamentals, read-only `BrokerPositionReader`; **no LLM** |
| `agents/analytics/` | Pure metrics (`metrics.py`) + `AnalyticsAgent.compute_and_persist` / snapshot reads + `AlertEvaluator` (`alerts.py`, notify-only) + optional `AlertNotifier`; **no LLM** |
| `agents/advisor/` | Context assembly, LLM factory, structured `AdvisorProposal`; proposes only |
| `agents/journal/` | Embeddings protocol/factory, save/search/list, outcome updates |
| `api/` | FastAPI app (`main.py`), deps/auth, Pydantic schemas, `routes_*.py`, SPA mount helper |
| `api/spa.py` | Resolve/mount Vite `frontend/dist` under `/app` (prod same-origin) |
| `services/` | Non-agent helpers: holdings CSV parse/import; **broker sync** (`broker_sync_diff.py`) — preview report + HITL apply |

Tests live in `tests/`; Docker/init in `docker/`; operator scripts in `scripts/`. Frontend source is `frontend/` (not under `src/pis/`).

## Agents — Must / Must-not

| Agent | Must | Must not |
|-------|------|----------|
| **Market** | Fetch/upsert assets; persist OHLCV, FX, optional news/fundamentals; support benchmark price fetch for a portfolio | Import or call LLM / LangChain; place orders |
| **Analytics** | Compute returns, vol, Sharpe, drawdown, exposures, HHI, beta, rolling/risk depth; persist `metrics_snapshot`; honor cash / FX base / benchmark from portfolio; evaluate alert rules (`AlertEvaluator`) → `alert_events` only | Import or call LLM / LangChain; mutate holdings; place orders / auto-rebalance |
| **Advisor** | Build prompt from Python metrics + **same-portfolio** journal retrieval (`search_similar(..., portfolio_id=)`); return structured proposal; optionally persist `proposed` journal row; drop `metric_references` that do not match Analytics context | Recalculate numbers; execute trades; change holding quantities; mix another book’s journal into the prompt |
| **Journal** | Embed and store decisions; similarity search; list/filter; update outcomes / lifecycle status | Mutate holdings; place orders |

## Data flow

Primary path: **Market → Analytics → Advisor → HITL → Journal**.

```
Market Data → DB → Analytics (Python) → Advisor (LLM + Journal retrieval)
    → User Decision (HITL) → Journal
```

1. **Market** loads prices (and optionally FX / news / fundamentals / benchmark bars) into Postgres/Timescale.
2. **Analytics** reads portfolio holdings + prices (+ cash, FX rates, benchmark series) and writes `metrics_snapshot` rows (pure Python/Pandas). Holding bars are batch-loaded from `market_prices` with a single `asset_id IN (...)` query (not N+1 per holding). Optional: `AlertEvaluator` compares active rules to a snapshot and persists `alert_events` (**notify, don’t trade** — never mutates holdings); optional `AlertNotifier` may deliver after persist.
3. **Advisor** receives metrics and similar journal entries as context (journal similarity is scoped to the advised `portfolio_id`); returns a structured proposal only (may persist status `proposed`).
4. **User** accepts or rejects via API/UI (HITL). Confirm/reject write journal memory only.
5. **Journal** stores the decision (and later outcome via PATCH) with embedding for future retrieval.

Holdings change only through explicit portfolio CRUD (or HITL import/broker confirm paths) — never through advise/confirm/reject. CSV holdings parsing (`pis.services.holdings_csv`) is **parse-only**; apply requires an explicit user confirm (dry-run → apply) — see [docs/README.md](README.md) Holdings CSV format and [api.md](api.md) `POST /holdings/import`.

### Broker sync preview → confirm (HITL, §29)

Read-only preview: `BrokerPositionReader.list_positions` → Python diff in `pis.services.broker_sync_diff` (`diff_broker_positions_vs_holdings`) against portfolio holdings → **report** of proposed `would_create` / `would_update` / `would_delete` (and `unchanged`). Exposed as `POST /brokers/sync/preview` — **never** writes holdings, never places broker orders, never auto-trades. Default `BROKER_PROVIDER=fake`; an unknown provider fails closed with **HTTP 400** (not a silent empty fake).

Apply: `POST /brokers/sync/confirm` re-diffs then upserts/deletes holdings via `apply_broker_sync` (explicit HITL only). Math/diff stays in Python; no LLM; no order placement. Unknown `BROKER_PROVIDER` → **400** and holdings unchanged.

**Alert ≠ trade:** §25 alerts are notify-only. Breach evaluation writes `alert_events` (and may call an optional `AlertNotifier` / notifier). Alerts **never** place orders, mutate holdings, or auto-rebalance — **nessun auto-rebalance**. Rebalancing or position changes remain explicit HITL / CRUD (or HITL import/broker confirm) actions only. Email delivery (`ALERT_NOTIFIER=email`) **fails closed** if STARTTLS fails — no cleartext login/send unless `ALERT_SMTP_ALLOW_INSECURE=true` (explicit override; not for production). Webhook delivery (`ALERT_WEBHOOK_URL`) requires **https** and refuses private / link-local / loopback targets (disallowed URL → stub, persist only).

## API flow (product path)

The architecture is realizable via FastAPI without automatic trade execution. Representative flow covering **§12–§29** (docs hub §24 is documentation-only; UI is §17):

| Step | Endpoint | Effect |
|------|----------|--------|
| Portfolios (§12) | `GET/POST /portfolios`, `GET/PATCH/DELETE /portfolios/{id}` | Named portfolio entity: `base_currency`, `cash_balance`, `benchmark_ticker`; scopes holdings/metrics |
| Holdings / assets (§12, §27) | CRUD under `/assets`, `/holdings` (incl. upsert) | Explicit user writes only; asset types `ETF`/`STOCK`/`BOND`/`CRYPTO`/`CASH`; FK to portfolio |
| Fetch prices | `POST /market/fetch` | Upserts asset + OHLCV only |
| FX / benchmark (§14) | MarketAgent FX + `fetch_benchmark_for_portfolio` (used by analytics path; portfolio fields via PATCH) | FX rates and benchmark bars support conversion / beta; **no** trade |
| Metrics (latest) | `GET /analytics/metrics/{portfolio_id}` | Reads latest `metrics_snapshot` (Python); response includes cash / base_currency / benchmark |
| Metrics (recompute) | `POST /analytics/metrics/{portfolio_id}/compute` | Compute+persist snapshot (Python; **not** holdings); requires API key when gate on; missing FX / empty series / **zero invested market value** → **422** (not 500 / `ZeroDivisionError`) |
| Metrics history (§13) | `GET /analytics/metrics/{portfolio_id}/history` | Time-ordered snapshots + chart `series` (sharpe, drawdown, hhi, beta); default `limit=50` newest window (`offset` pages older); extended fields when persisted |
| News / fundamentals (§16) | `POST /market/news/fetch` (+ fundamentals storage/context) | Persist headlines/fundamentals for Advisor **text** context; Market **no LLM**; numbers stay Analytics |
| Advise | `POST /advisor/advise` | Returns `AdvisorProposal`; may persist journal `proposed`; malformed LLM JSON → **422**/ **502** (not 500); `metric_references` that do not match Analytics context are dropped; similar journal memory is **the advised portfolio only**; **does not** change holdings |
| Accept (HITL, §15) | `POST /decisions/confirm` | Journal `accepted`; **does not** change holding quantities. Before/after fingerprint is scoped to the request `portfolio_id` (default book when omitted), like `AlertEvaluator` — not a table-wide holdings scan |
| Reject (HITL, §15) | `POST /decisions/reject` | Journal `rejected`; **does not** change holding quantities. Same portfolio-scoped fingerprint as confirm |
| Outcome (§15) | `PATCH /journal/entries/{id}/outcome` | Updates `outcome_json` / lifecycle toward `outcome_recorded`; **does not** change holdings |
| Timeline (§15) | `GET /decisions` | List journal decisions (filters: portfolio, status, date); default `limit=50` + `offset`; multi-user ownership-scoped; read-only |
| CSV import (§26) | `POST /holdings/import` | `dry_run=true` (default) report only; `dry_run=false` upserts holdings (**HITL apply**); **no** orders |
| Export (§26) | `GET /export/holdings`, `/export/metrics/history`, `/export/journal` | Read-only export JSON/CSV; **never** mutates. CSV `Content-Disposition` filenames use a sanitized ASCII token from `portfolio_id` |
| Alerts (§25) | `GET/POST /alerts/rules`, `GET /alerts/events` | Portfolio-scoped notify thresholds + breach events (`events` default `limit=50` + `offset`); **no** trade / holdings mutation |
| Auth / ownership (§28) | `X-API-Key` + optional multi-user ownership | Gates write/advise; scopes portfolios; **no** trade path |
| Broker sync preview (§29) | `POST /brokers/sync/preview` | Diff broker vs holdings; report only; **no** DB mutate / orders. Unknown `BROKER_PROVIDER` → **400** |
| Broker sync confirm (§29) | `POST /brokers/sync/confirm` | Apply upsert/delete holdings (HITL); **never** place orders. Unknown `BROKER_PROVIDER` → **400** |
| Recall | `GET /journal/search` | Vector similarity over past decisions; API-key gated when configured; multi-user ownership-scoped |
| Health | `GET /health` | DB readiness; no auth required for liveness |
| UI entry (§17) | `GET /dashboard` → `302` `/app/` | React SPA product UI (Overview/Holdings/Metrics/Journal/Decisions/Alerts); **no** trade CTA |

There is no `/trade`, `/order`, or `execute_trade` endpoint. Advisor, confirm, reject, and outcome paths are proposal/memory only. Alert routes persist rules/events only (**notify, don’t trade**). CSV import and broker sync write holdings only after an explicit confirm (never from preview/dry-run alone).

Optional: when `PIS_API_KEY` is set, write/advise/confirm routes require `X-API-Key` (see [`docs/configuration.md`](configuration.md); full method/path matrix in [`docs/api.md`](api.md)).

## UI note (Jinja legacy vs React §17)

- **Product UI** is the React + TypeScript SPA in `frontend/` (Vite). Design tokens and layout rules live in `DESIGN.md`.
- **Dev**: run Vite on its own origin; enable CORS via `CORS_ORIGINS`. Methods and request headers are an explicit allowlist in `pis.api.main` (not `*`).
- **Prod**: optional same-origin mount of `frontend/dist` at `/app` when `SERVE_FRONTEND` is enabled (`pis.api.spa`). API JSON routes and `/health` stay outside that mount.
- **Legacy**: the Jinja MVP dashboard template is removed. `GET /dashboard` only redirects (`302`) to `/app/`. Do not add new Jinja surfaces.

## Deploy / operability (§30 / §32)

Beyond local laptop use, operators follow [`docs/deploy.md`](deploy.md): Compose DB health, Alembic migrations, `PIS_API_KEY`, LLM/embeddings provider choice, reverse proxy in front of uvicorn, backups, and the same HITL **no trade** boundary. DB bootstrap and dump/restore remain in [`README_SETUP.md`](../README_SETUP.md).

The API always attaches browser security headers (`SecurityHeadersMiddleware` in `pis.api.security_headers`, wired from `pis.api.main`): CSP with `frame-ancestors 'none'`, `X-Content-Type-Options: nosniff`, `Referrer-Policy`, and `X-Frame-Options: DENY` on every response including `/health` and the SPA.

OpenAPI UI (`/docs`, `/redoc`, `/openapi.json`) is unmounted in `PIS_ENV=production` / `prod` (HTTP **404**) unless `PIS_EXPOSE_OPENAPI=true`. Development still serves the FastAPI defaults. See [`configuration.md`](configuration.md#openapi-ui-322).

Write/advise rate limiting (`RateLimitMiddleware` in `pis.api.rate_limit`) keys in-memory buckets by SHA-256 digest of `X-API-Key` (or client IP when the header is absent) so plaintext API keys are not retained as counter keys.

Root [`.gitignore`](../.gitignore) excludes secret-bearing files: `.env`, `frontend/.env`, `*.pem`, `*.key`, and `credentials.json`. Placeholders stay in `.env.example` / `frontend/.env.example`.

## Feature workflow

Schema → Code → Test → Integration. Read this doc and `docs/schema.md` before generating schema or agent code. From §24 onward, every behavioral/API/schema/config change must update the relevant docs before the TODO item is marked done.
