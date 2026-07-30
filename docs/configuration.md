# Configuration

Single source of truth for runtime knobs: environment / [`.env.example`](../.env.example) ↔ `Settings` in [`src/pis/config.py`](../src/pis/config.py), plus analytics defaults that live in code (not env), and fetch CLI/Compose variables.

**Never hardcode secrets** in source, docs, commits, or example files. Use placeholders only (empty values or obvious fakes like `pis_dev_password`). Real keys and passwords belong only in a local gitignored `.env` (or your secret store).

## How settings load

| Mechanism | Path / role |
|-----------|-------------|
| `Settings` | [`src/pis/config.py`](../src/pis/config.py) — pydantic-settings; reads process env and optional `.env` |
| `get_settings()` | Same file — builds a fresh `Settings()` from the current environment |
| App lifespan | [`src/pis/api/main.py`](../src/pis/api/main.py) — `create_app()` resolves settings once and stores them on `app.state.settings` |
| API deps | [`src/pis/api/deps.py`](../src/pis/api/deps.py) — `_app_settings(request)` prefers lifespan settings, else `get_settings()`; `require_api_key` reads `pis_api_key` |
| DB engine | [`src/pis/db/engine.py`](../src/pis/db/engine.py) — `create_db_engine` / `configure_engine` use `Settings.database_url` when no URL is injected |
| Advisor LLM | [`src/pis/agents/advisor/llm.py`](../src/pis/agents/advisor/llm.py) — `get_llm()` reads `llm_provider`, `llm_model`, `openai_api_key` |
| Journal embeddings | [`src/pis/agents/journal/embeddings.py`](../src/pis/agents/journal/embeddings.py) — `get_embedding_provider()` reads `embedding_provider`, `openai_api_key` |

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
| `PIS_API_KEY` | `pis_api_key` | unset / empty | When set, write/advise routes require header `X-API-Key`; empty = auth off (local/dev). `/health` stays public |
| `CORS_ORIGINS` | `cors_origins` | `http://127.0.0.1:5173,http://localhost:5173` | Comma-separated browser origins for the Vite SPA |
| `SERVE_FRONTEND` | `serve_frontend` | `true` | When true and dist has `index.html`, mount SPA at `/app` |
| `FRONTEND_DIST_DIR` | `frontend_dist_dir` | `frontend/dist` | Path to Vite build output (relative to cwd or absolute) |

## Compose / bootstrap env (not on `Settings`)

These appear in [`.env.example`](../.env.example) for Docker Compose and operator aliases. They are **not** fields on `Settings`; Compose interpolates them into the `db` / `fetch-prices` services. Keep them aligned with `DATABASE_URL` for host-side tools.

| Env var | Default (example) | Purpose |
|---------|-------------------|---------|
| `POSTGRES_USER` | `pis` | Compose Postgres user |
| `POSTGRES_PASSWORD` | `pis_dev_password` | Compose Postgres password (**placeholder only in repo**) |
| `POSTGRES_DB` | `pis` | Compose database name |
| `POSTGRES_PORT` | `5433` | Host port mapped to container `5432` |
| `DB_HOST` | `localhost` | Operator alias (docs/scripts); not read by `Settings` |
| `DB_USER` | `pis` | Operator alias |
| `DB_PASSWORD` | `pis_dev_password` | Operator alias (**placeholder**) |
| `DB_NAME` | `pis` | Operator alias |
| `DB_PORT` | `5433` | Operator alias |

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

## Frontend (Vite) — separate file

Vite knobs live in [`frontend/.env.example`](../frontend/.env.example) (copy to `frontend/.env`). They are **not** loaded by the API `Settings` class.

| Env var | Default | Purpose |
|---------|---------|---------|
| `VITE_API_BASE_URL` | `http://127.0.0.1:8000` | API origin for the SPA (no trailing slash) |
| `VITE_PIS_API_KEY` | empty | Optional client copy of `PIS_API_KEY` for `X-API-Key`; leave empty when API auth is off. Never commit a real key |

The SPA can also store an API key in browser local settings (`localStorage`) — still never commit real keys.

## LLM and embeddings without touching math

Market and Analytics **must not** import or call LLM/LangChain. Switching providers only changes Advisor insight and Journal embeddings.

| Goal | Env / action | Math impact |
|------|--------------|-------------|
| Safe local default | `LLM_PROVIDER=stub`, `EMBEDDING_PROVIDER=fake`, leave `OPENAI_API_KEY` empty | None — Analytics stays pure Python |
| Live Advisor chat | Set `OPENAI_API_KEY`, `LLM_PROVIDER=openai`, optional `LLM_MODEL=…`, restart uvicorn | None — numbers still from Analytics/DB |
| Live embeddings | Set `OPENAI_API_KEY`, `EMBEDDING_PROVIDER=openai` | None — vectors only for journal memory |
| Tests / fakes | Inject providers in tests, or keep stub/fake defaults | Prefer fakes; do not call real APIs in unit tests |

Factories: `get_llm()` in [`src/pis/agents/advisor/llm.py`](../src/pis/agents/advisor/llm.py); `get_embedding_provider()` in [`src/pis/agents/journal/embeddings.py`](../src/pis/agents/journal/embeddings.py). Missing/empty OpenAI key with `llm_provider=openai` falls back to the static stub; embeddings with `openai` and no key raise a config error.

## Parametri codice (not in env)

Analytics defaults are function/constructor arguments — change the call site or constant; do **not** add them to `.env` unless a future TODO introduces Settings knobs.

| Parameter | Default | Where |
|-----------|---------|--------|
| `DEFAULT_ROLLING_WINDOW` | `21` | [`src/pis/agents/analytics/agent.py`](../src/pis/agents/analytics/agent.py) — module constant; `AnalyticsAgent.compute_and_persist(..., rolling_window=…)` |
| `periods_per_year` | `252` | [`src/pis/agents/analytics/metrics.py`](../src/pis/agents/analytics/metrics.py) — kwargs on vol/Sharpe/TE/cov helpers (trading-day annualization) |
| `risk_free_rate` | `0.0` | Same file — kwargs on Sharpe helpers (`compute_sharpe`, `compute_rolling_sharpe`, …); annualized, converted to per-period inside |

`AnalyticsAgent.compute_and_persist` currently calls `compute_sharpe(returns)` with library defaults (`risk_free_rate=0.0`, `periods_per_year=252`). Override by passing kwargs at the call site or adjusting the agent before introducing new env knobs.

## Secret hygiene checklist

- Never paste real API keys, passwords, or connection strings into docs, PRs, or chat.
- Keep [`.env.example`](../.env.example) and [`frontend/.env.example`](../frontend/.env.example) as **placeholders only**.
- Prefer empty `OPENAI_API_KEY` / `PIS_API_KEY` / `VITE_PIS_API_KEY` in templates.
- Do not commit `.env` or `frontend/.env` (gitignored).
- Auth: empty `PIS_API_KEY` = open local mode; set a strong key only in the local env when enabling `X-API-Key`.
