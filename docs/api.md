# HTTP API

Catalog of public FastAPI routes in Portfolio Intelligence System. Source of truth: `src/pis/api/main.py` and `src/pis/api/routes_*.py`. Proposals and memory only — **no** trade or order execution endpoints.

## Auth

| Rule | Detail |
|------|--------|
| Header | `X-API-Key` |
| When enforced | Only if `PIS_API_KEY` is set (non-empty) in env / `Settings.pis_api_key` |
| Dependency | `require_api_key` / `get_current_user` in [`src/pis/api/deps.py`](../src/pis/api/deps.py) |
| When unset | Auth disabled (local/dev/tests); all routes below remain reachable |
| Always public | `GET /health` (and other routes **without** `Depends(require_api_key)`) never require the key |
| Multi-user | With `PIS_MULTI_USER=true`, a per-user key matching `users.api_key_hash` resolves the owner via `get_current_user`; portfolio routes apply ownership scoping (`require_portfolio`) |

See [`configuration.md`](configuration.md) for the `PIS_API_KEY` / `PIS_MULTI_USER` knobs. End-user SPA setup (`VITE_PIS_API_KEY` / local UI key, public `/health`): [`user-guide.md`](user-guide.md#auth-x-api-key).

## Rate limiting (§30)

| Rule | Detail |
|------|--------|
| Scope | Write/advise-style methods: `POST`, `PUT`, `PATCH`, `DELETE` (same surface as Auth=yes routes) |
| Excluded | `GET /health` is **never** rate-limited (and other read methods are not limited) |
| When on | `RATE_LIMIT_REQUESTS` > 0 (sliding window of `RATE_LIMIT_WINDOW_SECONDS`) |
| When off | `RATE_LIMIT_REQUESTS=0` (default) — no limit (local/dev/tests) |
| Response | Exceeding the window → **HTTP 429** with body `{"detail":"Rate limit exceeded"}` and `Retry-After` |
| Implementation | [`RateLimitMiddleware`](../src/pis/api/rate_limit.py) mounted from [`main.py`](../src/pis/api/main.py) |

See [`configuration.md`](configuration.md) for knobs and [`user-guide.md`](user-guide.md) for operator notes.

## HITL / holdings

- `POST /advisor/advise`, `POST /decisions/confirm`, `POST /decisions/reject`, and journal outcome updates **must not** mutate holdings (quantity / avg_cost / create / delete).
- Holdings change only via explicit portfolio CRUD under `/holdings`, HITL CSV import apply (`POST /holdings/import?dry_run=false`), or HITL broker sync confirm (`POST /brokers/sync/confirm`).
- `POST /holdings/import` with `dry_run=true` (default) **never** writes the DB — it returns a plan report only. Apply upserts run only when `dry_run=false` (explicit user confirm).
- `POST /brokers/sync/preview` **never** writes the DB — it returns a proposed create/update/delete report only. `POST /brokers/sync/confirm` applies that plan to holdings (upsert/delete). Neither endpoint places broker orders.
- Alerts (`/alerts/rules`, `/alerts/events`) are **notify only** — they never place orders, auto-rebalance, or mutate holdings.
- No automatic trade or broker-order execution endpoints exist (Advisor/confirm/reject are proposal/memory only; broker sync never exposes order-placement or trade-execution routes).

## Export (§26)

Read-only, portfolio-scoped downloads. Query `portfolio_id` (default `default`) and `format=json|csv` (default `json`). CSV holdings use the same columns as import (`ticker,quantity,avg_cost,portfolio_id`) for round-trip. Export never mutates holdings.

| Method | Path | Auth | Notes |
|--------|------|------|-------|
| `GET` | `/export/holdings` | no | Holdings for one portfolio |
| `GET` | `/export/metrics/history` | no | Metrics snapshots (+ optional `start`/`end`) |
| `GET` | `/export/journal` | no | Journal entries (no embeddings) |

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
| `GET` | `/holdings` | no | Read holdings for `portfolio_id` (query; default portfolio) | `routes_portfolio.py` |
| `POST` | `/holdings` | yes | Insert holding | `routes_portfolio.py` |
| `POST` | `/holdings/upsert` | yes | Upsert asset + holding by ticker (explicit HITL write) | `routes_portfolio.py` |
| `POST` | `/holdings/import` | yes | CSV multipart upload; `dry_run=true` (default) report only; `dry_run=false` upserts holdings (HITL apply) | `routes_portfolio.py` |
| `GET` | `/holdings/{holding_id}` | no | Read one holding | `routes_portfolio.py` |
| `PATCH` | `/holdings/{holding_id}` | yes | Update quantity / avg_cost | `routes_portfolio.py` |
| `DELETE` | `/holdings/{holding_id}` | yes | Delete holding | `routes_portfolio.py` |
| `GET` | `/export/holdings` | no | Export holdings JSON/CSV for `portfolio_id` (read-only; never mutates) | `routes_export.py` |
| `GET` | `/export/metrics/history` | no | Export metrics history JSON/CSV for `portfolio_id` (optional `start`/`end`) | `routes_export.py` |
| `GET` | `/export/journal` | no | Export journal entries JSON/CSV for `portfolio_id` (no embeddings) | `routes_export.py` |
| `POST` | `/brokers/sync/preview` | yes | Diff broker positions vs holdings; **report only** (no DB mutate; no orders) | `routes_brokers.py` |
| `POST` | `/brokers/sync/confirm` | yes | Apply broker sync plan: upsert/delete holdings (HITL); **never** place orders | `routes_brokers.py` |
| `POST` | `/market/fetch` | yes | Upsert asset + OHLCV `market_prices` (no holdings change) | `routes_market.py` |
| `POST` | `/market/news/fetch` | yes | Upsert `news_items` for ticker or portfolio holdings | `routes_market.py` |
| `GET` | `/analytics/metrics/{portfolio_id}` | no | Read latest `metrics_snapshot`; with `?compute=true` compute+persist snapshot (not holdings) | `routes_analytics.py` |
| `GET` | `/analytics/metrics/{portfolio_id}/history` | no | Read snapshot history + chart `series` | `routes_analytics.py` |
| `POST` | `/advisor/advise` | yes | Returns `AdvisorProposal`; may insert journal row (`proposed`); **does not** mutate holdings | `routes_advisor.py` |
| `POST` | `/journal/entries` | yes | Insert journal entry (+ embedding); **does not** mutate holdings | `routes_journal.py` |
| `PATCH` | `/journal/entries/{entry_id}/outcome` | yes | Update `outcome_json` / lifecycle; **does not** mutate holdings | `routes_journal.py` |
| `GET` | `/journal/search` | no | Vector similarity read over journal | `routes_journal.py` |
| `GET` | `/decisions` | no | List journal decisions (filters: portfolio, status, date); read-only | `routes_decisions.py` |
| `POST` | `/decisions/confirm` | yes | Insert journal `accepted` (+ outcome); **does not** mutate holdings | `routes_decisions.py` |
| `POST` | `/decisions/reject` | yes | Insert journal `rejected` (+ outcome); **does not** mutate holdings | `routes_decisions.py` |
| `GET` | `/alerts/rules` | no | List notify-only alert rules for `portfolio_id` | `routes_alerts.py` |
| `POST` | `/alerts/rules` | yes | Create alert rule (persist only; notify only — does not trade or mutate holdings) | `routes_alerts.py` |
| `GET` | `/alerts/events` | no | List alert breach events for `portfolio_id` (notify only) | `routes_alerts.py` |
| `GET` | `/dashboard` | no | `302` redirect to SPA mount `/app/` (legacy Jinja path removed) | `routes_dashboard.py` |

## Notes

- OpenAPI/Swagger: served by FastAPI at `/docs` / `/redoc` / `/openapi.json` when the app is running (framework defaults; not business routes).
- SPA (optional): when `SERVE_FRONTEND` is on and `frontend/dist` exists, static assets and client routes are mounted under `/app` ([`spa.py`](../src/pis/api/spa.py)). API JSON paths above keep priority.
- Product e2e narrative (portfolio → analytics depth → advise → accept/reject → outcome → alerts): [`../README.md`](../README.md#human-in-the-loop-api-flow) and [`user-guide.md`](user-guide.md#end-to-end-user-walkthrough). Agent contracts: [`agents.md`](agents.md). Architecture flow: [`architecture.md`](architecture.md) § API flow.
