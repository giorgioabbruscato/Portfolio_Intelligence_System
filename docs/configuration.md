# Configuration

Single source of truth for runtime knobs: environment / [`.env.example`](../.env.example) ↔ `Settings` in [`src/pis/config.py`](../src/pis/config.py), plus analytics defaults that live in code (not env), and fetch CLI/Compose variables.

**Never hardcode secrets** in source, docs, commits, or example files. Use placeholders only (empty values or obvious fakes like `pis_dev_password`). Real keys and passwords belong only in a local gitignored `.env` (or your secret store).

## How settings load

| Mechanism | Path / role |
|-----------|-------------|
| `Settings` | [`src/pis/config.py`](../src/pis/config.py) — pydantic-settings; reads process env and optional `.env` |
| `get_settings()` | Same file — builds a fresh `Settings()` from the current environment |
| App lifespan | [`src/pis/api/main.py`](../src/pis/api/main.py) — `create_app()` resolves settings once and stores them on `app.state.settings` |
| API deps | [`src/pis/api/deps.py`](../src/pis/api/deps.py) — `_app_settings(request)` prefers lifespan settings, else `get_settings()`; `require_api_key` / `get_current_user` honor `pis_api_key` + `pis_multi_user` |
| Rate limit | [`src/pis/api/rate_limit.py`](../src/pis/api/rate_limit.py) — `RateLimitMiddleware` when `rate_limit_requests` > 0; write methods only; `/health` excluded. Bucket id is SHA-256 of `X-API-Key` (never plaintext) or client IP |
| DB engine | [`src/pis/db/engine.py`](../src/pis/db/engine.py) — `create_db_engine` / `configure_engine` use `Settings.database_url` when no URL is injected |
| Advisor LLM | [`src/pis/agents/advisor/llm.py`](../src/pis/agents/advisor/llm.py) — `get_llm()` reads `llm_provider`, `llm_model`, `openai_api_key` |
| Journal embeddings | [`src/pis/agents/journal/embeddings.py`](../src/pis/agents/journal/embeddings.py) — `get_embedding_provider()` reads `embedding_provider`, `openai_api_key` |
| Alert notifier | [`src/pis/agents/analytics/notifier.py`](../src/pis/agents/analytics/notifier.py) — `get_alert_notifier()` reads `alert_notifier` + webhook/email knobs |
| Broker sync reader | [`src/pis/api/routes_brokers.py`](../src/pis/api/routes_brokers.py) — `get_broker_position_reader()` reads `broker_provider` + credential knobs (`fake` default; unknown names → HTTP 400, not an empty fake) |

Field names on `Settings` map to **uppercase** env vars (e.g. `database_url` → `DATABASE_URL`). Copy [`.env.example`](../.env.example) to `.env` at the repo root for local runs.

## Env ↔ Settings (API / app)

Complete mapping of knobs consumed by `Settings` / the FastAPI app. Defaults match [`.env.example`](../.env.example) unless noted.

| Env var | `Settings` field | Default | Purpose |
|---------|------------------|---------|---------|
| `DATABASE_URL` | `database_url` | *(required)* | SQLAlchemy URL (Postgres + psycopg2) |
| `OPENAI_API_KEY` | `openai_api_key` | unset / empty | Shared key for OpenAI LLM and embeddings; leave empty for stub/fake |
| `EMBEDDING_PROVIDER` | `embedding_provider` | `fake` | `fake` = local deterministic vectors; `openai` = remote (needs key) |
| `LLM_PROVIDER` | `llm_provider` | `stub` | `stub` = static JSON Advisor; `openai` = chat model (needs key) |
| `LLM_MODEL` | `llm_model` | `gpt-4o-mini` | Chat model id when `LLM_PROVIDER=openai` |
| `PIS_API_KEY` | `pis_api_key` | unset / empty | When set, Auth=yes routes (writes/advise/confirm/import **and** sensitive GETs: holdings, export, metrics, journal search, alerts) require `X-API-Key`. With `PIS_MULTI_USER=false` (default), only the global key is accepted. With multi-user on, a per-user key matching `users.api_key_hash` also works. Empty = gate off in development. `/health` and SPA static stay public |
| `PIS_ENV` | `pis_env` | `development` | Runtime profile. `development` (default) allows empty `PIS_API_KEY` (laptop/tests). `production` / `prod` = fail-closed: refuse start + gated routes reject when the key is empty unless `PIS_ALLOW_OPEN_API=true` |
| `PIS_ALLOW_OPEN_API` | `pis_allow_open_api` | `false` | Explicit open-API escape hatch for production with an empty key. Default `false`. Never leave `true` on a shared host. Local/dev does not need this flag |
| `PIS_EXPOSE_OPENAPI` | `pis_expose_openapi` | unset / auto | OpenAPI UI (§32.2). Unset = serve `/docs`, `/redoc`, `/openapi.json` in `development`; **404** in `production` / `prod`. `true` = force-enable even in production (not for shared hosts). `false` = disable in any profile. See [OpenAPI UI](#openapi-ui-322) |
| `PIS_MULTI_USER` | `pis_multi_user` | `false` | **Toggle:** `false` = single-tenant retrocompat (global `PIS_API_KEY` only; no ownership scoping). `true` = enable per-user keys + portfolio ownership isolation |
| `CORS_ORIGINS` | `cors_origins` | `http://127.0.0.1:5173,http://localhost:5173` | Comma-separated browser origins for the Vite SPA. Methods/headers are **not** knobs — see [CORS allowlists](#cors-allowlists-322) |
| `SERVE_FRONTEND` | `serve_frontend` | `true` | When true and dist has `index.html`, mount SPA at `/app` |
| `FRONTEND_DIST_DIR` | `frontend_dist_dir` | `frontend/dist` | Path to Vite build output (relative to cwd or absolute) |
| `ALERT_NOTIFIER` | `alert_notifier` | `stub` | Optional breach delivery: `stub` (persist only), `log`, `webhook`, `email` — **notify, don’t trade** |
| `ALERT_WEBHOOK_URL` | `alert_webhook_url` | unset / empty | POST target when `ALERT_NOTIFIER=webhook`; **https only**, private/link-local/loopback refused. Empty or disallowed URL → fall back to stub. See [Webhook URL allowlist](#webhook-url-allowlist-322) |
| `ALERT_EMAIL_TO` | `alert_email_to` | unset / empty | Recipient when `ALERT_NOTIFIER=email` |
| `ALERT_EMAIL_FROM` | `alert_email_from` | unset / empty | From address for email notifier |
| `ALERT_SMTP_HOST` | `alert_smtp_host` | unset / empty | SMTP host for email notifier; incomplete knobs → stub |
| `ALERT_SMTP_PORT` | `alert_smtp_port` | `587` | SMTP port |
| `ALERT_SMTP_USER` | `alert_smtp_user` | unset / empty | Optional SMTP auth user |
| `ALERT_SMTP_PASSWORD` | `alert_smtp_password` | unset / empty | Optional SMTP password (**never commit a real value**) |
| `ALERT_SMTP_ALLOW_INSECURE` | `alert_smtp_allow_insecure` | `false` | Email notifier STARTTLS: default `false` = **fail closed** (no login / no send in cleartext) if STARTTLS fails. `true` = explicit insecure override — never on shared / production SMTP. See [SMTP STARTTLS](#smtp-starttls-322) |
| `BROKER_PROVIDER` | `broker_provider` | `fake` | Broker position reader: `fake` = empty in-memory reader (default). Any other name is unsupported until a live adapter ships: `POST /brokers/sync/preview` and `/confirm` return **HTTP 400** (`unsupported broker_provider`) instead of a silent empty fake — **never place orders** |
| `BROKER_API_KEY` | `broker_api_key` | unset / empty | Optional API key for a future live `BrokerPositionReader` (**placeholder only in `.env.example`**) |
| `BROKER_API_SECRET` | `broker_api_secret` | unset / empty | Optional API secret for a future live reader (**never commit a real value**) |
| `BROKER_BASE_URL` | `broker_base_url` | unset / empty | Optional broker API base URL for a future live reader |
| `BROKER_ACCOUNT_ID` | `broker_account_id` | unset / empty | Optional default broker account scope (request body `account_id` can still override) |
| `RATE_LIMIT_REQUESTS` | `rate_limit_requests` | `0` | Max write/advise requests per client per window. `0` = disabled (local/test default). When > 0, `POST`/`PUT`/`PATCH`/`DELETE` return **429** after the limit. Per-client buckets use a SHA-256 digest of `X-API-Key` (plaintext never stored in the counter); missing header falls back to client IP. `GET /health` is never limited |
| `RATE_LIMIT_WINDOW_SECONDS` | `rate_limit_window_seconds` | `60` | Sliding window length in seconds for the rate limiter |

## CORS allowlists (§32.2)

Origins still come from `CORS_ORIGINS` (comma-separated, exact match; no `*` with credentials). HTTP **methods** and **headers** are hardcoded in [`src/pis/api/main.py`](../src/pis/api/main.py) (`CORS_ALLOW_METHODS`, `CORS_ALLOW_HEADERS`) — there is no env wildcard.

| Allowlist | Values | Why |
|-----------|--------|-----|
| Origins | `CORS_ORIGINS` (settings) | Vite dev (`http://127.0.0.1:5173`, `http://localhost:5173`) or your hosted SPA origin |
| Methods | `GET`, `HEAD`, `POST`, `PUT`, `PATCH`, `DELETE`, `OPTIONS` | API + SPA verbs; not `allow_methods=["*"]` |
| Headers | `Accept`, `Content-Type`, `X-API-Key` | What the SPA sends; not `allow_headers=["*"]` |

Preflight `OPTIONS` from Vite still succeeds for those methods/headers. Same-origin prod (`SERVE_FRONTEND=true`) does not need extra origins. Do not add `*` to methods or headers.

## OpenAPI UI (§32.2)

FastAPI Swagger (`/docs`), ReDoc (`/redoc`), and the schema at `/openapi.json` are **framework UI**, not business routes. They are **not** mounted in the production profile unless an operator explicitly opts in.

| `PIS_ENV` | `PIS_EXPOSE_OPENAPI` | Result |
|-----------|----------------------|--------|
| `development` (default) | unset | `/docs`, `/redoc`, `/openapi.json` served (laptop/tests) |
| `production` / `prod` | unset | those paths return **HTTP 404** |
| any | `true` | force-enable (do **not** use on a shared host) |
| any | `false` | disable even in development |

Implementation: [`src/pis/api/main.py`](../src/pis/api/main.py) (`docs_url` / `redoc_url` / `openapi_url` set to `None` when [`openapi_docs_enabled`](../src/pis/config.py) is false). `/health` and JSON API routes are unchanged. See [deploy.md](deploy.md) and [api.md](api.md).

## SMTP STARTTLS (§32.2)

The email `AlertNotifier` (`ALERT_NOTIFIER=email`) always attempts STARTTLS before `login` / `send_message`. If STARTTLS fails (`SMTPException` or TLS `OSError`), delivery **fails closed**: no credentials and no message go out in cleartext. Breach events remain persisted in `alert_events` (notify-only; no trade).

Set `ALERT_SMTP_ALLOW_INSECURE=true` only for an explicit lab/legacy override. Leave `false` in production and on any shared SMTP. Implementation: [`src/pis/agents/analytics/notifier.py`](../src/pis/agents/analytics/notifier.py).

## Webhook URL allowlist (§32.2)

When `ALERT_NOTIFIER=webhook`, `ALERT_WEBHOOK_URL` must be **https** to a **public** host. The notifier **refuses**:

- `http` (and any non-`https` scheme)
- Loopback (`127.0.0.0/8`, `::1`, `localhost`)
- Private / RFC1918 (`10/8`, `172.16/12`, `192.168/16`) and IPv6 unique-local
- Link-local (`169.254.0.0/16`, `fe80::/10`, `.local` names)
- Hostnames that resolve to any of the above

A missing or disallowed URL falls back to `stub` (persist `alert_events` only; no POST). Redirects are not followed. Notify-only — no trade. Implementation: [`src/pis/agents/analytics/notifier.py`](../src/pis/agents/analytics/notifier.py).

## Multi-user API keys (§28)

**Toggle:** set `PIS_MULTI_USER=true` to enable per-user keys and portfolio ownership. Default `false` keeps **single-tenant** mode (global `PIS_API_KEY` only) for retrocompat with pre-§28 deployments.

When multi-user is **on**, per-user credentials are **not** env knobs. Each `users` row stores only `api_key_hash` (SHA-256 of the raw key). Clients send the raw key in `X-API-Key`; `get_current_user` resolves the owner and `require_portfolio` scopes portfolio/holdings queries. The same per-user key also satisfies `require_api_key` when the global `PIS_API_KEY` gate is on (so multi-user clients do not need the shared global secret).

- `PIS_MULTI_USER=false` (default): single-tenant — only the shared global key gates writes; no user lookup / ownership filter.
- `PIS_MULTI_USER=true`: per-user keys + ownership isolation; global `PIS_API_KEY` still accepted as a shared gate.
- Never put real API keys in `.env.example` or commits.

## Compose / bootstrap env (not on `Settings`)

These appear in [`.env.example`](../.env.example) for Docker Compose and operator aliases. They are **not** fields on `Settings`; Compose interpolates them into the `db` / `api` / `fetch-prices` services. Host `DATABASE_URL` uses `localhost:${POSTGRES_PORT}`; the Compose `api` service overrides to `@db:5432`. Keep them aligned with `DATABASE_URL` for host-side tools.

| Env var | Default (example) | Purpose |
|---------|-------------------|---------|
| `POSTGRES_USER` | `pis` | Compose Postgres user |
| `POSTGRES_PASSWORD` | `pis_dev_password` | Compose Postgres password (**placeholder only in repo**) |
| `POSTGRES_DB` | `pis` | Compose database name |
| `POSTGRES_PORT` | `5433` | Host port mapped to container `5432` |
| `API_PORT` | `8000` | Host port mapped to Compose `api` (uvicorn + SPA) |
| `DB_HOST` | `localhost` | Operator alias (docs/scripts); not read by `Settings` |
| `DB_USER` | `pis` | Operator alias |
| `DB_PASSWORD` | `pis_dev_password` | Operator alias (**placeholder**) |
| `DB_NAME` | `pis` | Operator alias |
| `DB_PORT` | `5433` | Operator alias |

Full stack: `make up` or `docker compose up -d`. DB only: `docker compose up -d db`.

## Fetch CLI / Compose profile (`FETCH_*`)

Used by the one-shot `fetch-prices` Compose profile ([`docker-compose.yml`](../docker-compose.yml)) and documented in the root README. Not part of `Settings`.

| Env var | Default | Purpose |
|---------|---------|---------|
| `FETCH_TICKER` | `SPY` | Ticker passed to `scripts/fetch_prices.py` |
| `FETCH_PERIOD` | `5d` | History period (`--period`) |
| `FETCH_ASSET_TYPE` | `STOCK` | Asset type (`--type`) |
| `FETCH_DRY_RUN` | `0` | `1` = fetch only, no DB writes (`--dry-run`) |

Example:

```bash
FETCH_TICKER=SPY FETCH_PERIOD=5d docker compose --profile fetch run --rm fetch-prices
FETCH_DRY_RUN=1 docker compose --profile fetch run --rm fetch-prices
```

## Alerts job / Compose profile (`ALERTS_*`)

Used by the one-shot `run-alerts` Compose profile ([`docker-compose.yml`](../docker-compose.yml)) and [`scripts/run_alerts.py`](../scripts/run_alerts.py). Cron example: [`scripts/crontab.example`](../scripts/crontab.example). Not part of `Settings`.

The job runs `AnalyticsAgent.compute_and_persist` then `AlertEvaluator.evaluate` (writes `metrics_snapshot` / `alert_events` only). Optional delivery uses `ALERT_NOTIFIER` (`stub` default = persist only; see Settings table). **Notify, don’t trade** — no holdings mutation, no orders, no auto-rebalance.

| Env var | Default | Purpose |
|---------|---------|---------|
| `ALERTS_PORTFOLIO_ID` | empty | When set, passed as `--portfolio-id`; empty = all portfolios |
| `ALERTS_DRY_RUN` | `0` | `1` = plan only, no DB writes (`--dry-run`) |

Example:

```bash
docker compose --profile alerts run --rm run-alerts
ALERTS_PORTFOLIO_ID=default docker compose --profile alerts run --rm run-alerts
ALERTS_DRY_RUN=1 docker compose --profile alerts run --rm run-alerts
python scripts/run_alerts.py --dry-run
```

## Frontend (Vite) — separate file

Vite knobs live in [`frontend/.env.example`](../frontend/.env.example) (copy to `frontend/.env`). They are **not** loaded by the API `Settings` class.

| Env var | Default | Purpose |
|---------|---------|---------|
| `VITE_API_BASE_URL` | `http://127.0.0.1:8000` | API origin for the SPA (no trailing slash) |
| `VITE_PIS_API_KEY` | empty | Optional client copy of `PIS_API_KEY` for `X-API-Key`; leave empty when API auth is off. Never commit a real key |

The SPA can also store an API key in browser local settings (`localStorage`) — still never commit real keys. End-user steps (when the key is needed, FE setup, public `/health`): [`user-guide.md`](user-guide.md#auth-x-api-key).

## LLM and embeddings without touching math

Market and Analytics **must not** import or call LLM/LangChain. Switching providers only changes Advisor insight and Journal embeddings.

| Goal | Env / action | Math impact |
|------|--------------|-------------|
| Safe local default | `LLM_PROVIDER=stub`, `EMBEDDING_PROVIDER=fake`, leave `OPENAI_API_KEY` empty | None — Analytics stays pure Python |
| Live Advisor chat | Set `OPENAI_API_KEY`, `LLM_PROVIDER=openai`, optional `LLM_MODEL=…`, restart uvicorn | None — numbers still from Analytics/DB. OpenAI is requested in JSON mode; malformed replies map to HTTP 422/502 on advise |
| Live embeddings | Set `OPENAI_API_KEY`, `EMBEDDING_PROVIDER=openai` | None — vectors only for journal memory |
| Tests / fakes | Inject providers in tests, or keep stub/fake defaults | Prefer fakes; do not call real APIs in unit tests |

Factories: `get_llm()` in [`src/pis/agents/advisor/llm.py`](../src/pis/agents/advisor/llm.py); `get_embedding_provider()` in [`src/pis/agents/journal/embeddings.py`](../src/pis/agents/journal/embeddings.py). Missing/empty OpenAI key with `llm_provider=openai` falls back to the static stub; embeddings with `openai` and no key raise a config error.

## Parametri codice (not in env)

Analytics and API list defaults are function/constructor arguments or module constants — change the call site or constant; do **not** add them to `.env` unless a future TODO introduces Settings knobs.

| Parameter | Default | Where |
|-----------|---------|--------|
| `DEFAULT_LIST_LIMIT` | `50` | [`src/pis/api/pagination.py`](../src/pis/api/pagination.py) — default `limit` on `GET /decisions`, metrics history, and `GET /alerts/events` |
| `MAX_LIST_LIMIT` | `200` | Same file — max `limit`; overflow past a page uses query `offset`. Export stays unpaged |
| `DEFAULT_ROLLING_WINDOW` | `21` | [`src/pis/agents/analytics/agent.py`](../src/pis/agents/analytics/agent.py) — module constant; `AnalyticsAgent.compute_and_persist(..., rolling_window=…)` |
| `periods_per_year` | `252` | [`src/pis/agents/analytics/metrics.py`](../src/pis/agents/analytics/metrics.py) — kwargs on vol/Sharpe/TE/cov helpers (trading-day annualization) |
| `risk_free_rate` | `0.0` | Same file — kwargs on Sharpe helpers (`compute_sharpe`, `compute_rolling_sharpe`, …); annualized, converted to per-period inside |

`AnalyticsAgent.compute_and_persist` currently calls `compute_sharpe(returns)` with library defaults (`risk_free_rate=0.0`, `periods_per_year=252`). Override by passing kwargs at the call site or adjusting the agent before introducing new env knobs.

## Secret hygiene checklist

- Never paste real API keys, passwords, or connection strings into docs, PRs, or chat.
- Keep [`.env.example`](../.env.example) and [`frontend/.env.example`](../frontend/.env.example) as **placeholders only**.
- Prefer empty `OPENAI_API_KEY` / `PIS_API_KEY` / `VITE_PIS_API_KEY` / `BROKER_API_KEY` / `BROKER_API_SECRET` in templates.
- Do not commit `.env` or `frontend/.env` (gitignored).
- Root [`.gitignore`](../.gitignore) also excludes TLS/private key material (`*.pem`, `*.key`) and `credentials.json` anywhere in the tree. Example templates (`.env.example`, `frontend/.env.example`) stay tracked.
- Auth: empty `PIS_API_KEY` + `PIS_ENV=development` (default) = open local mode; set a strong key when enabling `X-API-Key`. For shared hosts set `PIS_ENV=production` and a non-empty `PIS_API_KEY` (or explicit `PIS_ALLOW_OPEN_API=true` — not recommended). Leave `PIS_MULTI_USER=false` unless you need per-user ownership.
- OpenAPI UI: leave `PIS_EXPOSE_OPENAPI` unset so production hides `/docs` / `/redoc` / `/openapi.json` (404). Never set `true` on a shared host.
- Rate limit: leave `RATE_LIMIT_REQUESTS=0` for local/tests; set a positive limit in production so write/advise bursts return **429** (health stays unlimited).
- Broker sync: leave `BROKER_PROVIDER=fake` and credential knobs empty locally unless wiring a future live reader. Unknown provider names fail closed on preview/confirm (**HTTP 400**). Credentials only via `.env` / `Settings` — never hardcoded. Sync is HITL preview → confirm only (no order placement).
- Email notifier: leave `ALERT_SMTP_ALLOW_INSECURE=false` so STARTTLS failure never sends cleartext. Never set `true` on shared / production SMTP.
- Webhook notifier: set `ALERT_WEBHOOK_URL` to an `https` public URL only. `http` and private/link-local targets are refused (stub fallback).

## Rate limiting (§30)

Sliding-window limit on **write/advise** HTTP methods (`POST` / `PUT` / `PATCH` / `DELETE`). Bucketed by `X-API-Key` when present, else client IP. **`GET /health` is never limited.**

| Knob | Typical prod | Local default |
|------|--------------|---------------|
| `RATE_LIMIT_REQUESTS` | e.g. `60` | `0` (off) |
| `RATE_LIMIT_WINDOW_SECONDS` | `60` | `60` |

When the limit is exceeded the API returns **HTTP 429** (`Rate limit exceeded`) with `Retry-After`. See [api.md](api.md) and [user-guide.md](user-guide.md).

## Broker sync credentials (§29)

Broker position sync is **HITL only**: `POST /brokers/sync/preview` (report, no DB write) → `POST /brokers/sync/confirm` (apply holdings upsert/delete). Neither path places broker orders.

Credentials for a future live `BrokerPositionReader` live **only** in env / `Settings` (`BROKER_API_KEY`, `BROKER_API_SECRET`, `BROKER_BASE_URL`, `BROKER_ACCOUNT_ID`). Default `BROKER_PROVIDER=fake` uses an empty `FakeBrokerPositionReader` (safe for local/tests; inject fixtures via dependency override). A name other than `fake` is **not** treated as an empty account: sync endpoints return **HTTP 400** with an explicit message until that adapter is wired. See [user-guide.md](user-guide.md) (preview → confirm) and [agents.md](agents.md) (read-only protocol).
