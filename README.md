# Portfolio Intelligence System

Local MVP for portfolio analytics and human-in-the-loop advice: fetch market data, compute risk metrics in Python, synthesize recommendations with an LLM, and store decisions in vector memory.

**Docs hub:** start at [`docs/README.md`](docs/README.md) for the full catalog and reading order (end user → contributor → operator → extending code).  
**End-user guide (SPA / HITL):** [`docs/user-guide.md`](docs/user-guide.md) — proposals only, no automatic trades.

## Philosophy

1. **Python = Math** — returns, risk, and allocations are computed in Python (Pandas/NumPy). Never via an LLM.
2. **LLM = Insight** — the model interprets metrics and journal context; it produces textual recommendations only.
3. **Human-in-the-Loop** — the system proposes; you decide. There is no automatic trade execution.
4. **Memory First** — decisions are persisted with embeddings for later similarity search.

## Product limits (asset universe)

Supported `AssetType` values: **`ETF`**, **`STOCK`**, **`BOND`**, **`CRYPTO`**, **`CASH`**.

**Out of scope for this tranche:** options, futures, and other derivatives — not in the enum, not fetched as first-class instruments, and not included in Analytics exposures. Details: [`docs/schema.md`](docs/schema.md), [`docs/user-guide.md`](docs/user-guide.md), adapter notes in [`docs/agents.md`](docs/agents.md).

## Prerequisites

- Python 3.11+
- Docker and Docker Compose

## Quick start

### Docker (db + API + SPA) — one liner

```bash
cp .env.example .env   # edit secrets locally; never commit .env
make up                # or: docker compose up -d --build
```

- Health: [http://127.0.0.1:8000/health](http://127.0.0.1:8000/health)
- Product UI: [http://127.0.0.1:8000/app/](http://127.0.0.1:8000/app/)
- Stop: `make down` (or `docker compose down`)

Migrations run automatically on API container start. Makefile targets: `make help`.

DB-only (CI / local pytest against host venv): `docker compose up -d db`.

Docker details (stop, reset volume, extensions, **backup/restore**): [`README_SETUP.md`](README_SETUP.md). Deploy notes: [`docs/deploy.md`](docs/deploy.md).

### Dev on host (venv + Vite hot reload)

#### 1. Clone and install

Direct dependencies are **pinned** in `pyproject.toml`. For a fully reproducible tree (transitive pins), use the constraints lockfile:

```bash
cd Portfolio_Intelligence_System
python3.11 -m venv .venv
source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -U pip
pip install -e ".[dev]" -c requirements.lock
cp .env.example .env
```

`requirements.lock` constrains the whole dependency graph. After intentional upgrades, refresh pins in `pyproject.toml` and regenerate the lock (`pip install -e ".[dev]"` then `pip freeze` excluding the editable `pis` line).

#### 2. Start the database

```bash
docker compose up -d db
docker compose ps   # wait until healthy
```

#### 3. Run migrations

```bash
alembic upgrade head
```

#### 4. Start the API

```bash
uvicorn pis.api.main:app --reload --host 0.0.0.0 --port 8000
```

- Health: [http://127.0.0.1:8000/health](http://127.0.0.1:8000/health)
- Product UI (React SPA §17): [http://127.0.0.1:8000/app/](http://127.0.0.1:8000/app/) after `npm run build` with `SERVE_FRONTEND=true` (default), or Vite on port 5173 in step 5. `GET /dashboard` redirects (`302`) to `/app/` — Jinja MVP removed (see [`docs/architecture.md`](docs/architecture.md) UI note).

#### 5. Start the React frontend (SPA)

Node.js 20+ recommended. The product UI is the React + TypeScript SPA in `frontend/` (Vite). In dev it talks to the API over HTTP as a separate process; in prod uvicorn can serve `frontend/dist` at `/app`.

```bash
cd frontend
cp .env.example .env   # optional; defaults match local uvicorn
npm install
npm run dev            # Vite; typically http://127.0.0.1:5173
```

| Variable | Where | Purpose |
|----------|--------|---------|
| `VITE_API_BASE_URL` | `frontend/.env` | API origin for Vite-dev (`http://127.0.0.1:8000`). Empty = same-origin (Docker / prod SPA). |
| `PIS_API_KEY` | repo root `.env` | When set, write/advise routes require header `X-API-Key` (same value). Leave empty for open local/dev. |
| `VITE_PIS_API_KEY` | `frontend/.env` | Optional client copy of the API key for the SPA to send as `X-API-Key`. The SPA can also store a key in local UI settings (`localStorage`). **Never commit real keys.** |

Template files: [`.env.example`](.env.example) (API) and [`frontend/.env.example`](frontend/.env.example) (Vite). Do not put secrets in the repo; keep real values only in local `.env` files (gitignored, along with `*.pem`, `*.key`, and `credentials.json`).

**Prod (same origin):** after `npm run build`, set `SERVE_FRONTEND=true` (default) so uvicorn mounts `frontend/dist` at [`/app`](http://127.0.0.1:8000/app/) (`StaticFiles` + SPA fallback). `/health` and JSON API routes are unchanged. With `PIS_ENV=production`, FastAPI `/docs` `/redoc` `/openapi.json` return 404 unless `PIS_EXPOSE_OPENAPI=true`. Dev still uses Vite on port 5173 with CORS (`CORS_ORIGINS`; methods/headers are a hardcoded allowlist, not `*`).

## Human-in-the-loop API flow

Product path (post-MVP): **portfolio entity → fetch → analytics depth → advise → accept/reject → outcome → alerts** (optional broker sync / CSV import remain HITL-only). Advise, confirm, reject, and outcome only produce text / journal memory; they never change holding quantities. Alerts **notify only** — they never place orders or auto-rebalance. There is no trade or order execution endpoint.

| Step | Method | Path | Notes |
|------|--------|------|-------|
| Health | `GET` | `/health` | DB readiness; public |
| Portfolio entity | CRUD | `/portfolios` | Named book: cash, base currency, benchmark; scopes holdings/metrics |
| Holdings / assets | CRUD | `/assets`, `/holdings` | Explicit user writes only |
| Fetch prices | `POST` | `/market/fetch` | Upserts asset + OHLCV |
| Metrics (latest) | `GET` | `/analytics/metrics/{portfolio_id}` | Python snapshot (read-only) |
| Metrics (recompute) | `POST` | `/analytics/metrics/{portfolio_id}/compute` | Compute+persist snapshot (not holdings) |
| Analytics depth | `GET` | `/analytics/metrics/{portfolio_id}/history` | Snapshot history + chart series (default `limit=50`; `offset` pages older) |
| Advise | `POST` | `/advisor/advise` | Proposal text only; **no** holdings mutation |
| Accept / reject (HITL) | `POST` | `/decisions/confirm`, `/decisions/reject` | Journal `accepted` / `rejected`; **no** holdings mutation |
| Outcome | `PATCH` | `/journal/entries/{id}/outcome` | Record later result; **no** holdings mutation |
| Alerts (notify only) | `GET`/`POST` | `/alerts/rules`, `/alerts/events` | Thresholds + breach events; **never** trade or mutate holdings |
| Broker sync preview (HITL) | `POST` | `/brokers/sync/preview` | Diff broker positions vs holdings; **report only** (no DB write, no orders) |
| Broker sync confirm (HITL) | `POST` | `/brokers/sync/confirm` | Apply upsert/delete holdings after user confirm; **never** place orders |
| Journal search | `GET` | `/journal/search` | Vector similarity over past decisions |
| UI (SPA) | `GET` | `/app/` | React product UI; `GET /dashboard` → `302` `/app/` |

### Broker sync (HITL preview → confirm)

Read positions from a **read-only** broker reader, preview a diff against PIS holdings, then apply only after an explicit confirm. Default `BROKER_PROVIDER=fake` (empty reader). An unknown provider name fails closed with **HTTP 400** (not a silent empty account). Put any future live credentials in local `.env` only (`BROKER_API_KEY` / `BROKER_API_SECRET` / … — see [`.env.example`](.env.example) and [`docs/configuration.md`](docs/configuration.md)). **No order placement.**

```bash
# Preview (no holdings mutation)
curl -s -X POST http://127.0.0.1:8000/brokers/sync/preview \
  -H 'Content-Type: application/json' \
  -d '{"portfolio_id":"default"}'

# Confirm (applies the plan to PIS holdings only — never places broker orders)
curl -s -X POST http://127.0.0.1:8000/brokers/sync/confirm \
  -H 'Content-Type: application/json' \
  -d '{"portfolio_id":"default"}'
```

End-user walkthrough: [`docs/user-guide.md`](docs/user-guide.md). API matrix: [`docs/api.md`](docs/api.md).

Docker Compose details: [`README_SETUP.md`](README_SETUP.md). Full flow and agent boundaries: [`docs/architecture.md`](docs/architecture.md). Endpoint matrix: [`docs/api.md`](docs/api.md).

## Quick start end-to-end

Manual product walkthrough after [Quick start](#quick-start) (DB up, migrations applied, API on port 8000). Flow: **portfolio entity → analytics depth → advise → accept/reject → outcome → alerts**. Defaults from `.env.example` need **no** `OPENAI_API_KEY`: `EMBEDDING_PROVIDER=fake` and `LLM_PROVIDER=stub`. For a real model, set `OPENAI_API_KEY` and switch `LLM_PROVIDER` / `EMBEDDING_PROVIDER` to `openai`, then restart uvicorn. If `PIS_API_KEY` is set, add `-H "X-API-Key: …"` on write/advise calls.

```bash
# 1. Portfolio entity (seed "default" exists after migrations; optional create / patch)
curl -s http://127.0.0.1:8000/portfolios/default
curl -s -X PATCH http://127.0.0.1:8000/portfolios/default \
  -H 'Content-Type: application/json' \
  -d '{"cash_balance":1000,"base_currency":"EUR","benchmark_ticker":"SPY"}'

# 2. Holding (upsert by ticker; creates the asset if missing)
curl -s -X POST http://127.0.0.1:8000/holdings/upsert \
  -H 'Content-Type: application/json' \
  -d '{"ticker":"VWCE","quantity":10,"avg_cost":100,"type":"ETF","currency":"EUR","portfolio_id":"default"}'

# 3. Fetch prices
curl -s -X POST http://127.0.0.1:8000/market/fetch \
  -H 'Content-Type: application/json' \
  -d '{"ticker":"VWCE","period":"1mo","asset_type":"ETF"}'

# 4. Analytics — recompute snapshot then read history (Python only; no LLM math)
curl -s -X POST http://127.0.0.1:8000/analytics/metrics/default/compute
curl -s 'http://127.0.0.1:8000/analytics/metrics/default/history'

# 5. Advise (stub JSON or OpenAI — proposal text only; holdings unchanged)
curl -s -X POST http://127.0.0.1:8000/advisor/advise \
  -H 'Content-Type: application/json' \
  -d '{"portfolio_id":"default","query_text":"Should I hold VWCE?"}'

# 6a. Accept (journal `accepted` only; no trade / holdings mutation)
curl -s -X POST http://127.0.0.1:8000/decisions/confirm \
  -H 'Content-Type: application/json' \
  -d '{"decision":"Accepted: Hold VWCE","reasoning_text":"Accepted advisor proposal","portfolio_id":"default"}'

# 6b. Or reject instead (journal `rejected` only; holdings unchanged)
# curl -s -X POST http://127.0.0.1:8000/decisions/reject \
#   -H 'Content-Type: application/json' \
#   -d '{"decision":"Rejected proposal","reasoning_text":"Not now","portfolio_id":"default"}'

# 7. Outcome later (replace ENTRY_ID from confirm/advise response)
curl -s -X PATCH http://127.0.0.1:8000/journal/entries/ENTRY_ID/outcome \
  -H 'Content-Type: application/json' \
  -d '{"outcome_json":{"result":"held","note":"Still holding after review"}}'

# 8. Alerts — notify only (never trade / never mutate holdings)
curl -s -X POST http://127.0.0.1:8000/alerts/rules \
  -H 'Content-Type: application/json' \
  -d '{"portfolio_id":"default","metric":"drawdown","operator":"gt","threshold":0.1}'
curl -s 'http://127.0.0.1:8000/alerts/events?portfolio_id=default'

# 9. Journal search (memory)
curl -s 'http://127.0.0.1:8000/journal/search?q=hold%20vwce&top_k=3'
```

Same path is available in the SPA at [http://127.0.0.1:8000/app/](http://127.0.0.1:8000/app/) (or Vite `npm run dev`). `GET /dashboard` redirects to `/app/`. End-user walkthrough (cash / benchmark / base currency on Overview & Metrics): [`docs/user-guide.md`](docs/user-guide.md#end-to-end-user-walkthrough). Endpoint matrix: [`docs/api.md`](docs/api.md). There is no automatic trade execution.

## Scheduled jobs (prices + alerts)

### Price fetch

Keep OHLCV fresh without the API by running `scripts/fetch_prices.py` on a schedule. This only upserts market data (no trades).

### Metrics + alerts (notify, don’t trade)

**Alert ≠ trade:** alerts notify only — **nessun auto-rebalance**. A breach creates an `alert_events` row (optional webhook/email after persist); it does **not** place orders or change holdings. Optional webhooks require an `https` public `ALERT_WEBHOOK_URL` (private/link-local refused).

After prices are fresh, run `scripts/run_alerts.py` to call `AnalyticsAgent.compute_and_persist` then `AlertEvaluator.evaluate` per portfolio. It may write `metrics_snapshot` / `alert_events` only (optional `ALERT_NOTIFIER` webhook/email after persist; default `stub` = DB only) — **never** mutates holdings and never places orders or auto-rebalances.

### Cron (host)

Copy and edit [`scripts/crontab.example`](scripts/crontab.example) (replace `REPO_ROOT`, adjust tickers/timezone), then install with `crontab -e`. The example includes price refresh and a follow-on alerts job.

Manual check (no DB writes):

```bash
python scripts/fetch_prices.py SPY --period 5d --dry-run
python scripts/run_alerts.py --dry-run
```

### Compose one-shot (profiles `fetch` / `alerts`)

With the DB already healthy:

```bash
# Persist bars for SPY (override via env)
FETCH_TICKER=SPY FETCH_PERIOD=5d docker compose --profile fetch run --rm fetch-prices

# Dry-run inside the job container
FETCH_DRY_RUN=1 docker compose --profile fetch run --rm fetch-prices

# Recompute snapshots + evaluate alert rules (all portfolios)
docker compose --profile alerts run --rm run-alerts

# Single portfolio / dry-run
ALERTS_PORTFOLIO_ID=default docker compose --profile alerts run --rm run-alerts
ALERTS_DRY_RUN=1 docker compose --profile alerts run --rm run-alerts
```

The `fetch-prices` and `run-alerts` services are **not** started by plain `docker compose up -d` (profile-gated). Env knobs: [`docs/configuration.md`](docs/configuration.md).

## Tests

```bash
pytest -q
pytest -m integration   # requires Docker DB up
```

### Lint

Ruff is in the `[dev]` extras. After install:

```bash
ruff check src tests
```

### CI

GitHub Actions (`.github/workflows/ci.yml`) runs on every **push** and **pull_request**:

- **Unit**: `pytest -q` (excludes `@pytest.mark.integration`)
- **Integration** (optional DB job): `docker compose up -d db` + `pytest -m integration`

No `OPENAI_API_KEY` is required in CI (`EMBEDDING_PROVIDER=fake`, `LLM_PROVIDER=stub`).

## Documentazione

Hub (catalog + reading order): [`docs/README.md`](docs/README.md).  
End-user SPA / HITL guide: [`docs/user-guide.md`](docs/user-guide.md).

| Doc | Contents |
|-----|----------|
| [`docs/README.md`](docs/README.md) | Documentation hub — start here |
| [`docs/user-guide.md`](docs/user-guide.md) | End-user guide — SPA pages, HITL walkthrough, auth; proposals only |
| [`docs/architecture.md`](docs/architecture.md) | Philosophy, stack, agents, HITL data/API flow, SPA vs legacy UI |
| [`docs/schema.md`](docs/schema.md) | Database enums, tables, FK rules |
| [`docs/configuration.md`](docs/configuration.md) | **Where to change parameters** — env ↔ `Settings`, fetch CLI, analytics code defaults, LLM/embeddings without touching math |
| [`docs/api.md`](docs/api.md) | HTTP method/path matrix, auth, DB/HITL effects (no trade routes) |
| [`docs/agents.md`](docs/agents.md) | Per-agent I/O, protocols, fakes, isolation |
| [`docs/contributing.md`](docs/contributing.md) | Schema→Code→Test→Integration, canonical commands, product DoD (pytest + CI, no OpenAI key) |
| [`README_SETUP.md`](README_SETUP.md) | Docker Compose DB bootstrap, backup/restore, Alembic after wipe/restore |
| [`docs/deploy.md`](docs/deploy.md) | Deploy checklist: Compose, migrations, `PIS_API_KEY`, LLM/embeddings, reverse proxy, no trade |
| [`AGENTS.md`](AGENTS.md) | Cursor Layer 0 / ICM-on-Cursor agent entry ([`CONTEXT.md`](CONTEXT.md) routes stages) |
| [`DESIGN.md`](DESIGN.md) | UI design system for the React SPA |
| [`TODO.md`](TODO.md) | MVP / post-MVP checklist |
| [`requirements.lock`](requirements.lock) | Pinned transitive deps (`pip install -e ".[dev]" -c requirements.lock`) |
| [`.env.example`](.env.example) | Env template (no real secrets) |
| [`frontend/.env.example`](frontend/.env.example) | Vite SPA placeholders (`VITE_API_BASE_URL`, `VITE_PIS_API_KEY`) |

For knobs (DB URL, API key, CORS, SPA serve, LLM/embeddings, `FETCH_*`), use [`docs/configuration.md`](docs/configuration.md) — do not hardcode secrets.
