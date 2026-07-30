# HTTP API

Catalog of public FastAPI routes in Portfolio Intelligence System. Source of truth: `src/pis/api/main.py` and `src/pis/api/routes_*.py`. Proposals and memory only — **no** trade or order execution endpoints.

## Auth

| Rule | Detail |
|------|--------|
| Header | `X-API-Key` |
| When enforced | Only if `PIS_API_KEY` is set (non-empty) in env / `Settings.pis_api_key` |
| Dependency | `require_api_key` in [`src/pis/api/deps.py`](../src/pis/api/deps.py) |
| When unset | Auth disabled (local/dev/tests); all routes below remain reachable |
| Always public | `GET /health` (and other routes **without** `Depends(require_api_key)`) never require the key |

See [`configuration.md`](configuration.md) for the `PIS_API_KEY` knob.

## HITL / holdings

- `POST /advisor/advise`, `POST /decisions/confirm`, `POST /decisions/reject`, and journal outcome updates **must not** mutate holdings (quantity / avg_cost / create / delete).
- Holdings change only via explicit portfolio CRUD under `/holdings` (and future import/broker-confirm paths documented when added).
- Alerts (`/alerts/rules`, `/alerts/events`) are **notify only** — they never place orders, auto-rebalance, or mutate holdings.
- No automatic trade or broker-order execution endpoints exist (Advisor/confirm/reject are proposal/memory only).

## Route matrix

Aligned to routers included from `create_app` in [`main.py`](../src/pis/api/main.py): app-level routes, `routes_portfolio`, `routes_market`, `routes_analytics`, `routes_advisor`, `routes_journal`, `routes_decisions`, `routes_alerts`, `routes_dashboard`. Optional SPA files under `/app` (when `SERVE_FRONTEND`) are static UI, not JSON API.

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
| `GET` | `/holdings/{holding_id}` | no | Read one holding | `routes_portfolio.py` |
| `PATCH` | `/holdings/{holding_id}` | yes | Update quantity / avg_cost | `routes_portfolio.py` |
| `DELETE` | `/holdings/{holding_id}` | yes | Delete holding | `routes_portfolio.py` |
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
| `GET` | `/alerts/rules` | no | Read `alert_rules` for `portfolio_id` (query; default portfolio); **notify only** | `routes_alerts.py` |
| `POST` | `/alerts/rules` | yes | Insert `alert_rules` (threshold); **does not** evaluate, trade, or mutate holdings | `routes_alerts.py` |
| `GET` | `/alerts/events` | no | Read `alert_events` for `portfolio_id` (query; default portfolio); breach records only | `routes_alerts.py` |
| `GET` | `/dashboard` | no | `302` redirect to SPA mount `/app/` (legacy Jinja path removed) | `routes_dashboard.py` |

## Notes

- OpenAPI/Swagger: served by FastAPI at `/docs` / `/redoc` / `/openapi.json` when the app is running (framework defaults; not business routes).
- SPA (optional): when `SERVE_FRONTEND` is on and `frontend/dist` exists, static assets and client routes are mounted under `/app` ([`spa.py`](../src/pis/api/spa.py)). API JSON paths above keep priority.
- Product flow narrative: [`architecture.md`](architecture.md) § API flow. Agent contracts: [`agents.md`](agents.md).
