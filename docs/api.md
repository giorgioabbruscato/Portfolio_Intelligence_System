# HTTP API

Catalog of public FastAPI routes in Portfolio Intelligence System. Source of truth: `src/pis/api/main.py` and `src/pis/api/routes_*.py`. Proposals and memory only — **no** trade or order execution endpoints.

## Auth

| Rule | Detail |
|------|--------|
| Header | `X-API-Key` |
| When enforced | Only if `PIS_API_KEY` is set (non-empty) in env / `Settings.pis_api_key` |
| Dependency | `require_api_key` / `get_current_user` in [`src/pis/api/deps.py`](../src/pis/api/deps.py) |
| When unset | Auth disabled in `PIS_ENV=development` (default; local/dev/tests); all routes below remain reachable |
| Production fail-closed (§32.1) | `PIS_ENV=production` (or `prod`) with empty `PIS_API_KEY` and `PIS_ALLOW_OPEN_API=false`: `create_app` **refuses to start**; if settings are somehow open, gated routes return **503**. Set a non-empty key, or explicit `PIS_ALLOW_OPEN_API=true` (not for shared hosts). |
| Always public | `GET /health` and SPA static under `/app` never require the key |
| Multi-user | With `PIS_MULTI_USER=true`, a per-user key matching `users.api_key_hash` resolves the owner via `get_current_user`; portfolio routes apply ownership scoping (`require_portfolio`). Journal create/patch/search and Decisions list use the same gate (see HITL below). |
| Sensitive GETs (§32.1) | When `PIS_API_KEY` is set, holdings list/get, export (`/export/*`), analytics metrics (+ history), journal search, and alerts rules/events require `X-API-Key`. `/health` and SPA static stay public. |

See [`configuration.md`](configuration.md) for the `PIS_API_KEY` / `PIS_ENV` / `PIS_ALLOW_OPEN_API` / `PIS_EXPOSE_OPENAPI` / `PIS_MULTI_USER` knobs. End-user SPA setup (`VITE_PIS_API_KEY` / local UI key, public `/health`): [`user-guide.md`](user-guide.md#auth-x-api-key).

Vite cross-origin preflight allows `X-API-Key` (plus `Accept` / `Content-Type`) via the hardcoded CORS header allowlist — not `allow_headers=["*"]`. See [`configuration.md`](configuration.md#cors-allowlists-322).

## Rate limiting (§30)

| Rule | Detail |
|------|--------|
| Scope | Write/advise-style methods: `POST`, `PUT`, `PATCH`, `DELETE` (same surface as Auth=yes routes) |
| Excluded | `GET /health` is **never** rate-limited (and other read methods are not limited) |
| When on | `RATE_LIMIT_REQUESTS` > 0 (sliding window of `RATE_LIMIT_WINDOW_SECONDS`) |
| When off | `RATE_LIMIT_REQUESTS=0` (default) — no limit (local/dev/tests) |
| Response | Exceeding the window → **HTTP 429** with body `{"detail":"Rate limit exceeded"}` and `Retry-After` |
| Bucket id (§32.2) | When `X-API-Key` is present, the in-memory bucket is `key:` + **SHA-256 hex digest** of the header (same helper as `users.api_key_hash`). Plaintext keys are never stored as counter keys. Without a header, the bucket is `ip:` + client host. |
| Implementation | [`RateLimitMiddleware`](../src/pis/api/rate_limit.py) mounted from [`main.py`](../src/pis/api/main.py) |

See [`configuration.md`](configuration.md) for knobs and [`user-guide.md`](user-guide.md) for operator notes.

## HITL / holdings

- `POST /advisor/advise`, `POST /decisions/confirm`, `POST /decisions/reject`, and journal outcome updates **must not** mutate holdings (quantity / avg_cost / create / delete).
- Holdings change only via explicit portfolio CRUD under `/holdings`, HITL CSV import apply (`POST /holdings/import?dry_run=false`), or HITL broker sync confirm (`POST /brokers/sync/confirm`).
- `POST /holdings/import` with `dry_run=true` (default) **never** writes the DB — it returns a plan report only. Apply upserts run only when `dry_run=false` (explicit user confirm).
- CSV import ownership (§32.1): query `portfolio_id` is checked with `require_portfolio`. When multi-user resolves an owner, **every CSV row’s** `portfolio_id` is ownership-scoped the same way (`import_holdings_csv(..., owner=…)`). Rows targeting another user’s portfolio are reported as errors (`portfolio not found`) and **skipped** — no write for those rows.
- Journal create/patch ownership (§32.1): `POST /journal/entries` runs `require_portfolio` on body `portfolio_id` when set. `PATCH /journal/entries/{id}/outcome` loads the entry then scopes via entry→`portfolio_id` (`require_portfolio`). Another user’s portfolio → **404** (`portfolio not found`); no create/update.
- Journal search ownership (§32.1): `GET /journal/search` requires `X-API-Key` when `PIS_API_KEY` is set. Optional query `portfolio_id` is ownership-checked via `require_portfolio`. When multi-user resolves an owner and `portfolio_id` is omitted, results are limited to entries whose portfolio is owned by the caller (or unowned/legacy). Another user’s journal rows are never returned.
- Decisions list ownership (§32.1): `GET /decisions` optional query `portfolio_id` is ownership-checked via `require_portfolio`. When multi-user resolves an owner and `portfolio_id` is omitted, the timeline is limited to entries whose portfolio is owned by the caller (or unowned/legacy). An unscoped list never returns another user’s journal rows.
- Sensitive GETs (§32.1): when `PIS_API_KEY` is set, `GET /holdings`, `GET /holdings/{id}`, `GET /export/*`, `GET /analytics/metrics/{id}` (+ `/history`), `GET /journal/search`, and `GET /alerts/rules` / `GET /alerts/events` require `X-API-Key`. `GET /health` and SPA static under `/app` stay public.
- Analytics compute domain errors (§32.2–§32.3): `POST /analytics/metrics/{portfolio_id}/compute` maps Analytics typed failures (`MissingFxRateError`, `EmptySeriesError` including `BenchmarkAbsentError`, `ZeroMarketValueError`) to **HTTP 422** with the error message in `detail`. Zero invested market value (all quantities or marks at zero) raises `ZeroMarketValueError` before weight normalization — never `ZeroDivisionError`. Missing snapshot on GET remains **404**; unexpected server errors remain **5xx**.
- Advisor LLM JSON errors (§32.3): `POST /advisor/advise` maps `AdvisorProposalValidationError` (JSON present, schema fail) to **HTTP 422** and `AdvisorJsonParseError` (unparseable text after fence strip) to **HTTP 502**. Malformed LLM output is never a **500**. Advise still **does not** mutate holdings and does not persist a journal row on parse/schema failure. After a valid parse, `metric_references` that do not match Analytics context metrics are **dropped** from the response and from any persisted `proposal_json` (invented numbers are not returned as facts). Similar journal memory in the advise prompt is retrieved with `search_similar(..., portfolio_id=)` for the requested book only — other portfolios’ decisions are not included.
- List pagination (§32.3): `GET /decisions`, `GET /analytics/metrics/{portfolio_id}/history`, and `GET /alerts/events` cap rows with query `limit` (default **50**, max **200**) and `offset` (default **0**). Overflow past the cap requires another request with `offset` (or a larger `limit` up to the max). Decisions and history responses echo `limit` / `offset`; alert events remain a JSON array. Export (`GET /export/*`) is unpaged. `limit` outside `1…200` → **HTTP 422**.
- Confirm/reject holdings fingerprint (§32.3): `POST /decisions/confirm` and `POST /decisions/reject` still **must not** mutate holdings. The before/after guard loads `(id, quantity, avg_cost)` for the request `portfolio_id` only (seed `"default"` when omitted) — the same `WHERE holdings.portfolio_id = …` scope as `AlertEvaluator`. It is **not** a table-wide scan of every holding.
- `POST /brokers/sync/preview` **never** writes the DB — it returns a proposed create/update/delete report only. `POST /brokers/sync/confirm` applies that plan to holdings (upsert/delete). Neither endpoint places broker orders. Unknown `BROKER_PROVIDER` (anything other than shipped `fake`) → **HTTP 400** with an explicit `unsupported broker_provider` message — **not** a silent empty fake that looks like “no broker positions.”
- Alerts (`/alerts/rules`, `/alerts/events`) are **notify only** — they never place orders, auto-rebalance, or mutate holdings.
- No automatic trade or broker-order execution endpoints exist (Advisor/confirm/reject are proposal/memory only; broker sync never exposes order-placement or trade-execution routes).

## Export (§26)

Read-only, portfolio-scoped downloads. Query `portfolio_id` (default `default`) and `format=json|csv` (default `json`). CSV holdings use the same columns as import (`ticker,quantity,avg_cost,portfolio_id`) for round-trip. Export never mutates holdings.

CSV responses set `Content-Disposition: attachment; filename="…csv"`. The filename token is a **sanitized ASCII** form of `portfolio_id` (`[A-Za-z0-9_-]` only; other characters become `_`, empty result → `portfolio`) so quotes, path separators, and CR/LF cannot break the header. The JSON/CSV **body** still uses the real `portfolio_id`.

| Method | Path | Auth | Notes |
|--------|------|------|-------|
| `GET` | `/export/holdings` | yes | Holdings for one portfolio |
| `GET` | `/export/metrics/history` | yes | Metrics snapshots (+ optional `start`/`end`) |
| `GET` | `/export/journal` | yes | Journal entries (no embeddings) |

## Route matrix

Aligned to routers included from `create_app` in [`main.py`](../src/pis/api/main.py): app-level routes, `routes_portfolio`, `routes_market`, `routes_analytics`, `routes_advisor`, `routes_journal`, `routes_decisions`, `routes_alerts`, `routes_export`, `routes_brokers`, `routes_dashboard`. Optional SPA files under `/app` (when `SERVE_FRONTEND`) are static UI, not JSON API.

Auth column: **yes** = requires `X-API-Key` when `PIS_API_KEY` is set; **no** = public even when the key is configured.

| Method | Path | Auth | DB / side effect | Source |
|--------|------|------|------------------|--------|
| `GET` | `/` | no | None (service stub JSON) | `main.py` |
| `GET` | `/health` | no | Read-only DB readiness check; `200` ok / `503` degraded | `main.py` |
| `GET` | `/portfolios` | no | Read `portfolios` | `routes_portfolio.py` |
| `POST` | `/portfolios` | yes | Insert `portfolios` | `routes_portfolio.py` |
| `GET` | `/portfolios/{portfolio_id}` | no | Read one portfolio | `routes_portfolio.py` |
| `PATCH` | `/portfolios/{portfolio_id}` | yes | Update portfolio fields (cash, FX base, benchmark, …) | `routes_portfolio.py` |
| `DELETE` | `/portfolios/{portfolio_id}` | yes | Delete portfolio if no dependents (restrict, not cascade) | `routes_portfolio.py` |
| `GET` | `/assets` | no | Read `assets` | `routes_portfolio.py` |
| `POST` | `/assets` | yes | Insert `assets` | `routes_portfolio.py` |
| `GET` | `/assets/{asset_id}` | no | Read one asset | `routes_portfolio.py` |
| `PATCH` | `/assets/{asset_id}` | yes | Update asset | `routes_portfolio.py` |
| `DELETE` | `/assets/{asset_id}` | yes | Delete asset | `routes_portfolio.py` |
| `GET` | `/holdings` | yes | Read holdings for `portfolio_id` (query; default portfolio) | `routes_portfolio.py` |
| `POST` | `/holdings` | yes | Insert holding | `routes_portfolio.py` |
| `POST` | `/holdings/upsert` | yes | Upsert asset + holding by ticker (explicit HITL write) | `routes_portfolio.py` |
| `POST` | `/holdings/import` | yes | CSV multipart upload; `dry_run=true` (default) report only; `dry_run=false` upserts holdings (HITL apply); per-row `portfolio_id` ownership-scoped when multi-user | `routes_portfolio.py` |
| `GET` | `/holdings/{holding_id}` | yes | Read one holding | `routes_portfolio.py` |
| `PATCH` | `/holdings/{holding_id}` | yes | Update quantity / avg_cost | `routes_portfolio.py` |
| `DELETE` | `/holdings/{holding_id}` | yes | Delete holding | `routes_portfolio.py` |
| `GET` | `/export/holdings` | yes | Export holdings JSON/CSV for `portfolio_id` (read-only; never mutates). CSV `Content-Disposition` filename is sanitized | `routes_export.py` |
| `GET` | `/export/metrics/history` | yes | Export metrics history JSON/CSV for `portfolio_id` (optional `start`/`end`). CSV filename sanitized | `routes_export.py` |
| `GET` | `/export/journal` | yes | Export journal entries JSON/CSV for `portfolio_id` (no embeddings). CSV filename sanitized | `routes_export.py` |
| `POST` | `/brokers/sync/preview` | yes | Diff broker positions vs holdings; **report only** (no DB mutate; no orders). Unknown `BROKER_PROVIDER` → **HTTP 400** | `routes_brokers.py` |
| `POST` | `/brokers/sync/confirm` | yes | Apply broker sync plan: upsert/delete holdings (HITL); **never** place orders. Unknown `BROKER_PROVIDER` → **HTTP 400** (holdings unchanged) | `routes_brokers.py` |
| `POST` | `/market/fetch` | yes | Upsert asset + OHLCV `market_prices` (no holdings change) | `routes_market.py` |
| `POST` | `/market/news/fetch` | yes | Upsert `news_items` for ticker or portfolio holdings | `routes_market.py` |
| `GET` | `/analytics/metrics/{portfolio_id}` | yes | Read latest `metrics_snapshot` (read-only; not holdings) | `routes_analytics.py` |
| `POST` | `/analytics/metrics/{portfolio_id}/compute` | yes | Compute+persist `metrics_snapshot` (Python; not holdings). Domain failures (`MissingFxRateError`, `EmptySeriesError`, `ZeroMarketValueError`, …) → **HTTP 422** (not 500 / `ZeroDivisionError`) | `routes_analytics.py` |
| `GET` | `/analytics/metrics/{portfolio_id}/history` | yes | Read snapshot history + chart `series`; default `limit=50` (newest window, chronological in the body); `offset` pages older snapshots | `routes_analytics.py` |
| `POST` | `/advisor/advise` | yes | Returns `AdvisorProposal`; may insert journal row (`proposed`); **does not** mutate holdings. Malformed LLM JSON → **422** (schema) / **502** (unparseable), not 500. `metric_references` must match Analytics context or they are dropped. Journal similarity in the prompt is scoped to the advised `portfolio_id` | `routes_advisor.py` |
| `POST` | `/journal/entries` | yes | Insert journal entry (+ embedding); `portfolio_id` ownership-scoped via `require_portfolio` when set; **does not** mutate holdings | `routes_journal.py` |
| `PATCH` | `/journal/entries/{entry_id}/outcome` | yes | Update `outcome_json` / lifecycle; entry→portfolio ownership-scoped; **does not** mutate holdings | `routes_journal.py` |
| `GET` | `/journal/search` | yes | Vector similarity read; optional `portfolio_id`; multi-user scoped to owned (+ unowned) portfolios | `routes_journal.py` |
| `GET` | `/decisions` | no | List journal decisions (filters: portfolio, status, date); default `limit=50` + `offset`; multi-user scoped to owned (+ unowned) portfolios; read-only | `routes_decisions.py` |
| `POST` | `/decisions/confirm` | yes | Insert journal `accepted` (+ outcome); **does not** mutate holdings. Fingerprint is scoped to body `portfolio_id` (default book when omitted) | `routes_decisions.py` |
| `POST` | `/decisions/reject` | yes | Insert journal `rejected` (+ outcome); **does not** mutate holdings. Fingerprint is scoped to body `portfolio_id` (default book when omitted) | `routes_decisions.py` |
| `GET` | `/alerts/rules` | yes | List notify-only alert rules for `portfolio_id` | `routes_alerts.py` |
| `POST` | `/alerts/rules` | yes | Create alert rule (persist only; notify only — does not trade or mutate holdings) | `routes_alerts.py` |
| `GET` | `/alerts/events` | yes | List alert breach events for `portfolio_id` (notify only); default `limit=50` + `offset` | `routes_alerts.py` |
| `GET` | `/dashboard` | no | `302` redirect to SPA mount `/app/` (legacy Jinja path removed) | `routes_dashboard.py` |

## Notes

- OpenAPI/Swagger (§32.2): FastAPI serves `/docs` / `/redoc` / `/openapi.json` in `PIS_ENV=development` (not business routes). In `production` / `prod` those paths return **HTTP 404** unless `PIS_EXPOSE_OPENAPI=true` (not for shared hosts). See [`configuration.md`](configuration.md#openapi-ui-322) and [`deploy.md`](deploy.md).
- SPA (optional): when `SERVE_FRONTEND` is on and `frontend/dist` exists, static assets and client routes are mounted under `/app` ([`spa.py`](../src/pis/api/spa.py)). API JSON paths above keep priority.
- Product e2e narrative (portfolio → analytics depth → advise → accept/reject → outcome → alerts): [`../README.md`](../README.md#human-in-the-loop-api-flow) and [`user-guide.md`](user-guide.md#end-to-end-user-walkthrough). Agent contracts: [`agents.md`](agents.md). Architecture flow: [`architecture.md`](architecture.md) § API flow.
