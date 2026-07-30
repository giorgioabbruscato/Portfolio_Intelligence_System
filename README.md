# Portfolio Intelligence System

Local MVP for portfolio analytics and human-in-the-loop advice: fetch market data, compute risk metrics in Python, synthesize recommendations with an LLM, and store decisions in vector memory.

**Docs hub:** start at [`docs/README.md`](docs/README.md) for the full catalog and reading order (contributor → operator → extending code).

## Philosophy

1. **Python = Math** — returns, risk, and allocations are computed in Python (Pandas/NumPy). Never via an LLM.
2. **LLM = Insight** — the model interprets metrics and journal context; it produces textual recommendations only.
3. **Human-in-the-Loop** — the system proposes; you decide. There is no automatic trade execution.
4. **Memory First** — decisions are persisted with embeddings for later similarity search.

## Prerequisites

- Python 3.11+
- Docker and Docker Compose

## Quick start

### 1. Clone and install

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

### 2. Start the database

```bash
docker compose up -d
docker compose ps   # wait until healthy
```

Docker details (stop, reset volume, extensions): see [`README_SETUP.md`](README_SETUP.md).

### 3. Run migrations

```bash
alembic upgrade head
```

### 4. Start the API

```bash
uvicorn pis.api.main:app --reload --host 0.0.0.0 --port 8000
```

- Health: [http://127.0.0.1:8000/health](http://127.0.0.1:8000/health)
- Product UI (React SPA §17): [http://127.0.0.1:8000/app/](http://127.0.0.1:8000/app/) after `npm run build` with `SERVE_FRONTEND=true` (default), or Vite on port 5173 in step 5. `GET /dashboard` redirects (`302`) to `/app/` — Jinja MVP removed (see [`docs/architecture.md`](docs/architecture.md) UI note).

### 5. Start the React frontend (SPA)

Node.js 20+ recommended. The product UI is the React + TypeScript SPA in `frontend/` (Vite). In dev it talks to the API over HTTP as a separate process; in prod uvicorn can serve `frontend/dist` at `/app`.

```bash
cd frontend
cp .env.example .env   # optional; defaults match local uvicorn
npm install
npm run dev            # Vite; typically http://127.0.0.1:5173
```

| Variable | Where | Purpose |
|----------|--------|---------|
| `VITE_API_BASE_URL` | `frontend/.env` | API origin for the SPA (placeholder: `http://127.0.0.1:8000`) |
| `PIS_API_KEY` | repo root `.env` | When set, write/advise routes require header `X-API-Key` (same value). Leave empty for open local/dev. |
| `VITE_PIS_API_KEY` | `frontend/.env` | Optional client copy of the API key for the SPA to send as `X-API-Key`. The SPA can also store a key in local UI settings (`localStorage`). **Never commit real keys.** |

Template files: [`.env.example`](.env.example) (API) and [`frontend/.env.example`](frontend/.env.example) (Vite). Do not put secrets in the repo; keep real values only in local `.env` files (gitignored).

**Prod (same origin):** after `npm run build`, set `SERVE_FRONTEND=true` (default) so uvicorn mounts `frontend/dist` at [`/app`](http://127.0.0.1:8000/app/) (`StaticFiles` + SPA fallback). `/health` and JSON API routes are unchanged. Dev still uses Vite on port 5173 with CORS (`CORS_ORIGINS`).

## Human-in-the-loop API flow

With the API running, the intended path is **fetch → metrics → advise → confirm → journal search**. Advise and confirm only produce text / journal memory; they never change holding quantities. There is no trade or order execution endpoint.

| Step | Method | Path | Notes |
|------|--------|------|-------|
| Health | `GET` | `/health` | DB readiness; public |
| Portfolios / holdings | CRUD | `/portfolios`, `/assets`, `/holdings` | Explicit user writes only |
| Fetch prices | `POST` | `/market/fetch` | Upserts asset + OHLCV |
| Metrics | `GET` | `/analytics/metrics/{portfolio_id}` | Python-computed snapshot (`?compute=true` to recompute) |
| Advise | `POST` | `/advisor/advise` | Proposal text only; **no** holdings mutation |
| Confirm / reject (HITL) | `POST` | `/decisions/confirm`, `/decisions/reject` | Journal memory only; **no** holdings mutation |
| Journal search | `GET` | `/journal/search` | Vector similarity over past decisions |
| UI (SPA) | `GET` | `/app/` | React product UI; `GET /dashboard` → `302` `/app/` |

Docker Compose details: [`README_SETUP.md`](README_SETUP.md). Full flow and agent boundaries: [`docs/architecture.md`](docs/architecture.md). Endpoint matrix: [`docs/api.md`](docs/api.md).

## Quick start end-to-end

Manual HITL walkthrough after [Quick start](#quick-start) (DB up, migrations applied, API on port 8000). Defaults from `.env.example` need **no** `OPENAI_API_KEY`: `EMBEDDING_PROVIDER=fake` and `LLM_PROVIDER=stub`. For a real model, set `OPENAI_API_KEY` and switch `LLM_PROVIDER` / `EMBEDDING_PROVIDER` to `openai`, then restart uvicorn.

```bash
# 1. Create a holding (upsert by ticker; creates the asset if missing)
curl -s -X POST http://127.0.0.1:8000/holdings/upsert \
  -H 'Content-Type: application/json' \
  -d '{"ticker":"VWCE","quantity":10,"avg_cost":100,"type":"ETF","currency":"EUR"}'

# 2. Fetch prices
curl -s -X POST http://127.0.0.1:8000/market/fetch \
  -H 'Content-Type: application/json' \
  -d '{"ticker":"VWCE","period":"1mo","asset_type":"ETF"}'

# 3. Compute / read metrics
curl -s http://127.0.0.1:8000/analytics/metrics/default

# 4. Advise (stub JSON or OpenAI — proposal text only; holdings unchanged)
curl -s -X POST http://127.0.0.1:8000/advisor/advise \
  -H 'Content-Type: application/json' \
  -d '{"portfolio_id":"default","query_text":"Should I hold VWCE?"}'

# 5. Confirm decision (journal write only; no trade / holdings mutation)
curl -s -X POST http://127.0.0.1:8000/decisions/confirm \
  -H 'Content-Type: application/json' \
  -d '{"decision":"Confirmed: Hold VWCE","reasoning_text":"Accepted advisor proposal","outcome_json":{"status":"confirmed"}}'

# 6. Search journal memory
curl -s 'http://127.0.0.1:8000/journal/search?q=hold%20vwce&top_k=3'
```

Same path is available in the SPA at [http://127.0.0.1:8000/app/](http://127.0.0.1:8000/app/) (or Vite `npm run dev`). `GET /dashboard` redirects to `/app/`. There is no automatic trade execution.

## Scheduled price fetch

Keep OHLCV fresh without the API by running `scripts/fetch_prices.py` on a schedule. This only upserts market data (no trades).

### Cron (host)

Copy and edit [`scripts/crontab.example`](scripts/crontab.example) (replace `REPO_ROOT`, adjust tickers/timezone), then install with `crontab -e`.

Manual check (no DB writes):

```bash
python scripts/fetch_prices.py SPY --period 5d --dry-run
```

### Compose one-shot (profile `fetch`)

With the DB already healthy:

```bash
# Persist bars for SPY (override via env)
FETCH_TICKER=SPY FETCH_PERIOD=5d docker compose --profile fetch run --rm fetch-prices

# Dry-run inside the job container
FETCH_DRY_RUN=1 docker compose --profile fetch run --rm fetch-prices
```

The `fetch-prices` service is **not** started by plain `docker compose up -d` (profile-gated).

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
- **Integration** (optional DB job): `docker compose up -d` + `pytest -m integration`

No `OPENAI_API_KEY` is required in CI (`EMBEDDING_PROVIDER=fake`, `LLM_PROVIDER=stub`).

## Documentazione

Hub (catalog + reading order): [`docs/README.md`](docs/README.md).

| Doc | Contents |
|-----|----------|
| [`docs/README.md`](docs/README.md) | Documentation hub — start here |
| [`docs/architecture.md`](docs/architecture.md) | Philosophy, stack, agents, HITL data/API flow, SPA vs legacy UI |
| [`docs/schema.md`](docs/schema.md) | Database enums, tables, FK rules |
| [`docs/configuration.md`](docs/configuration.md) | **Where to change parameters** — env ↔ `Settings`, fetch CLI, analytics code defaults, LLM/embeddings without touching math |
| [`docs/api.md`](docs/api.md) | HTTP method/path matrix, auth, DB/HITL effects (no trade routes) |
| [`docs/agents.md`](docs/agents.md) | Per-agent I/O, protocols, fakes, isolation |
| [`docs/contributing.md`](docs/contributing.md) | Schema→Code→Test→Integration, canonical commands, first-change checklist |
| [`README_SETUP.md`](README_SETUP.md) | Docker Compose DB bootstrap |
| [`AGENTS.md`](AGENTS.md) | Coding-agent guidance and TODO workflow |
| [`DESIGN.md`](DESIGN.md) | UI design system for the React SPA |
| [`TODO.md`](TODO.md) | MVP / post-MVP checklist |
| [`requirements.lock`](requirements.lock) | Pinned transitive deps (`pip install -e ".[dev]" -c requirements.lock`) |
| [`.env.example`](.env.example) | Env template (no real secrets) |
| [`frontend/.env.example`](frontend/.env.example) | Vite SPA placeholders (`VITE_API_BASE_URL`, `VITE_PIS_API_KEY`) |

For knobs (DB URL, API key, CORS, SPA serve, LLM/embeddings, `FETCH_*`), use [`docs/configuration.md`](docs/configuration.md) — do not hardcode secrets.
