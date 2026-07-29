# Portfolio Intelligence System

Local MVP for portfolio analytics and human-in-the-loop advice: fetch market data, compute risk metrics in Python, synthesize recommendations with an LLM, and store decisions in vector memory.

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

```bash
cd Portfolio_Intelligence_System
python3.11 -m venv .venv
source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -e ".[dev]"
cp .env.example .env
```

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

### 5. Open the dashboard

- Dashboard: [http://127.0.0.1:8000/dashboard](http://127.0.0.1:8000/dashboard)
- Health: [http://127.0.0.1:8000/health](http://127.0.0.1:8000/health)

## Human-in-the-loop API flow

With the API running, the intended path is **fetch → metrics → advise → confirm → journal search**. Advise and confirm only produce text / journal memory; they never change holding quantities. There is no trade or order execution endpoint.

| Step | Method | Path | Notes |
|------|--------|------|-------|
| Health | `GET` | `/health` | DB readiness |
| List assets / holdings | `GET` | `/assets`, `/holdings` | Read-only today; write CRUD is post-MVP |
| Fetch prices | `POST` | `/market/fetch` | Upserts asset + OHLCV |
| Metrics | `GET` | `/analytics/metrics/{portfolio_id}` | Python-computed snapshot |
| Advise | `POST` | `/advisor/advise` | Proposal text only; **no** holdings mutation |
| Confirm (HITL) | `POST` | `/decisions/confirm` | Writes `journal_entries`; **no** holdings mutation |
| Journal search | `GET` | `/journal/search` | Vector similarity over past decisions |
| Dashboard | `GET` | `/dashboard` | Holdings + metrics + confirm form |

Docker Compose details (stop, reset volume, extensions): [`README_SETUP.md`](README_SETUP.md). Full agent design: [`docs/architecture.md`](docs/architecture.md).

## Tests

```bash
pytest -q
pytest -m integration   # requires Docker DB up
```

## Docs

| Doc | Contents |
|-----|----------|
| [`docs/architecture.md`](docs/architecture.md) | Agents, data flow, API HITL path |
| [`docs/schema.md`](docs/schema.md) | Database tables |
| [`README_SETUP.md`](README_SETUP.md) | Docker Compose setup |
| [`TODO.md`](TODO.md) | MVP / post-MVP checklist |
| [`.env.example`](.env.example) | Env template (no real secrets) |
