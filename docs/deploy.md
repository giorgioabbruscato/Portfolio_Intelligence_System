# Deploy checklist

Operator guide for running Portfolio Intelligence System beyond a laptop.  
**Proposals only — no automatic trade execution.** There is no `/trade`, `/order`, or `execute_trade` path; advise / confirm / reject never mutate holdings.

This page complements [README_SETUP.md](../README_SETUP.md) (DB bootstrap, backup/restore) and [configuration.md](configuration.md) (env knobs). End-user HITL notes: [user-guide.md](user-guide.md).

---

## Pre-flight checklist

Use this before exposing the API (or SPA) on a shared host. Secrets stay in local `.env` only — copy from [`.env.example`](../.env.example); never commit real keys.

| # | Area | Check | Notes |
|---|------|--------|--------|
| 1 | **DB** | Postgres (TimescaleDB + PGVector) is up and healthy | `make up` / `docker compose up -d` (full stack) or `docker compose up -d db` then `docker compose ps` → `db` healthy. See [README_SETUP.md](../README_SETUP.md). |
| 2 | **Migrations** | Schema at Alembic head | Full-stack API entrypoint runs `alembic upgrade head`. Host process: from repo root (venv active) `alembic upgrade head`. After wipe/restore, re-run when the dump does not already match this checkout. |
| 3 | **Env / secrets** | `.env` present; placeholders replaced only locally | `DATABASE_URL`, `POSTGRES_*` / `DB_*` match Compose. Prefer strong `POSTGRES_PASSWORD` outside laptop defaults. Do not commit `.env`, `frontend/.env`, `*.pem`, `*.key`, or `credentials.json` — they are gitignored ([configuration.md](configuration.md#secret-hygiene-checklist)). |
| 4 | **`PIS_API_KEY`** | Set a strong shared key for any non-local exposure | Empty = open local mode. When set, write/advise routes require `X-API-Key`. `/health` stays public. SPA: `VITE_PIS_API_KEY` mirrors the same value (never commit). |
| 5 | **LLM / embeddings providers** | Choose safe defaults or real providers deliberately | Local/CI: `EMBEDDING_PROVIDER=fake`, `LLM_PROVIDER=stub` (no `OPENAI_API_KEY`). Production insight: `openai` + key only in `.env`. Mismatch of embedding dimensions ↔ PGVector is an operator responsibility ([schema.md](schema.md)). |
| 6 | **No trade** | Confirm product boundaries | No order placement, no auto-rebalance, no broker `place_order`. Holdings change only via explicit CRUD / CSV import confirm / broker sync **confirm**. |
| 7 | **Rate limit** | Enable write/advise limits when exposed | Example: `RATE_LIMIT_REQUESTS=60`, `RATE_LIMIT_WINDOW_SECONDS=60`. `GET /health` is never limited. In-memory buckets hash `X-API-Key` (SHA-256); they never keep the plaintext key. |
| 8 | **CORS / SPA** | Origins and static serve match how you host | `CORS_ORIGINS` lists the browser origin(s). Methods/headers are a hardcoded allowlist in `main.py` (not `*`). Optional: `SERVE_FRONTEND=true` after `npm run build` in `frontend/`. |
| 9 | **Reverse proxy** | TLS + proxy in front of uvicorn | Terminate TLS at nginx/Caddy/Traefik; proxy to `127.0.0.1:8000` (or container). Forward `/health` for probes. Prefer `Strict-Transport-Security` at the proxy (app does not set HSTS). |
| 10 | **Security headers** | App sets CSP / nosniff / referrer / frame deny | Every response (including `GET /health` and `/app`) gets `Content-Security-Policy` (`frame-ancestors 'none'`), `X-Content-Type-Options: nosniff`, `Referrer-Policy: strict-origin-when-cross-origin`, `X-Frame-Options: DENY`. Do not strip these at the proxy. |
| 11 | **OpenAPI UI** | `/docs`, `/redoc`, `/openapi.json` **404** in production | With `PIS_ENV=production` (or `prod`) those framework routes are unmounted unless `PIS_EXPOSE_OPENAPI=true` (not for shared hosts). `/health` stays public. |
| 12 | **Backup** | Schedule logical dumps | [README_SETUP.md § Backup and restore](../README_SETUP.md#backup-and-restore); treat dumps like secrets. |

---

## Compose (db + api + optional jobs)

The default [docker-compose.yml](../docker-compose.yml) starts **`db` + `api`** (FastAPI serves the Vite SPA at `/app`). One-liner: `make up` (see root [Makefile](../Makefile)).

```bash
cp .env.example .env   # edit secrets locally
make up                # or: docker compose up -d --build
docker compose ps      # wait until db healthy and api running
# http://127.0.0.1:8000/health  ·  http://127.0.0.1:8000/app/
```

DB-only (CI / host uvicorn): `docker compose up -d db`.

The Compose `api` service overrides `DATABASE_URL` to reach Postgres at `@db:5432` (host `.env` still uses `localhost:5433` for local tools).

Optional one-shot profiles (still HITL / notify-only — no trades):

| Profile | Purpose |
|---------|---------|
| `fetch` | `scripts/fetch_prices.py` (MarketAgent OHLCV upsert) |
| `alerts` | `scripts/run_alerts.py` (evaluate/notify; never mutates holdings) |

Example: `FETCH_TICKER=SPY docker compose --profile fetch run --rm fetch-prices`.

### Production-oriented notes

- Do **not** publish Postgres to the public internet. Bind the host port only on localhost, or omit host ports and attach the API container to the Compose network.
- Override `POSTGRES_PASSWORD` (and matching `DATABASE_URL`) away from the laptop default `pis_dev_password`.
- Keep a named volume (`pis_pgdata`) and a tested restore path before go-live.
- Prefer `make up` / Compose `api` for laptop and small deploy; put a reverse proxy in front of port `8000` for TLS.

---

## App process (uvicorn)

From the repo root with the venv active and `.env` loaded:

```bash
pip install -e ".[dev]" -c requirements.lock
alembic upgrade head
uvicorn pis.api.main:app --host 127.0.0.1 --port 8000
```

- Bind to `127.0.0.1` when a reverse proxy terminates TLS on `:443`.
- Probe: `GET /health` (public; no API key; not rate-limited). Responses include the §32.2 security headers (CSP, `X-Content-Type-Options`, `Referrer-Policy`, `X-Frame-Options`).
- OpenAPI UI: with `PIS_ENV=production`, `GET /docs`, `/redoc`, and `/openapi.json` return **404** unless `PIS_EXPOSE_OPENAPI=true`.
- CSV export (`GET /export/*?format=csv`) sets `Content-Disposition` with a sanitized ASCII filename (not the raw `portfolio_id`) so quotes, path separators, and CR/LF cannot inject extra header parameters.
- Write/advise clients send `X-API-Key: <PIS_API_KEY>` when the gate is on.

SPA options:

1. Dev: Vite (`frontend/`) with `VITE_API_BASE_URL` pointing at the API.
2. Same origin: build `frontend/dist`, set `SERVE_FRONTEND=true`, open the mounted `/app` path.

---

## Reverse proxy (sketch)

Minimal nginx sketch (TLS certs and hardening are site-specific):

```nginx
# TLS termination omitted — use certbot / your usual pattern
server {
    listen 443 ssl http2;
    server_name pis.example.com;

    location / {
        proxy_pass http://127.0.0.1:8000;
        proxy_set_header Host $host;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
    }
}
```

Caddy equivalent idea: `reverse_proxy 127.0.0.1:8000` with automatic HTTPS. Ensure WebSocket upgrades only if you add them later (MVP HTTP is enough).

---

## Env knobs that matter for deploy

| Knob | Deploy expectation |
|------|-------------------|
| `DATABASE_URL` | Reachable Postgres with Timescale + `vector` |
| `PIS_ENV` | `production` (or `prod`) outside trusted laptop — fail-closed without a key |
| `PIS_API_KEY` | Non-empty outside trusted laptop |
| `PIS_ALLOW_OPEN_API` | Leave `false` on shared hosts; only `true` for an explicit open API |
| `PIS_EXPOSE_OPENAPI` | Leave unset so production `/docs` `/redoc` `/openapi.json` are **404**; `true` only as an explicit lab override (not for shared hosts) |
| `PIS_MULTI_USER` | `false` unless you need per-user ownership |
| `EMBEDDING_PROVIDER` / `LLM_PROVIDER` | `fake`/`stub` without keys; `openai` only with `OPENAI_API_KEY` in `.env` |
| `RATE_LIMIT_REQUESTS` | `> 0` when the API is reachable beyond localhost |
| `CORS_ORIGINS` | Exact browser origins (no `*` with credentials workflows). Methods/headers stay a code allowlist — not env wildcards ([configuration.md](configuration.md#cors-allowlists-322)) |
| `BROKER_*` | Placeholders only in repo; live credentials never in git — sync is preview→confirm, never place order |
| `ALERT_SMTP_ALLOW_INSECURE` | Leave `false` so email notifier STARTTLS failure never sends cleartext; `true` only as an explicit lab override |
| `ALERT_WEBHOOK_URL` | `https` public URL only when `ALERT_NOTIFIER=webhook`; `http` and private/link-local hosts are refused |

Full table: [configuration.md](configuration.md).

---

## HITL / no-trade confirmation

Before calling a deployment “done”:

- [ ] No route documents or enables automatic trade / order execution.
- [ ] Advise → accept/reject → outcome does not change holding quantities.
- [ ] Broker sync: preview read-only; confirm updates PIS holdings only (no broker orders).
- [ ] Alerts notify only — no auto-rebalance.

Architecture boundaries: [architecture.md](architecture.md). User-facing reminder: [user-guide.md](user-guide.md#hitl-reminder).
