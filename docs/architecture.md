# System Architecture

## Philosophy

- **Python = Math**: returns, risk, allocations — never via LLM.
- **LLM = Insight**: interpret data, synthesize text recommendations.
- **Human-in-the-Loop**: the system proposes; the user decides. No automatic trade execution.
- **Memory First**: every decision is stored with a vector embedding for later retrieval.

## Stack

Python 3.11, FastAPI, Pandas, SQLAlchemy, LangChain, PostgreSQL + TimescaleDB + PGVector.

## Agents (MVP)

| Agent | Responsibility | Must not |
|-------|----------------|----------|
| **Market** | Fetch prices, upsert assets, persist OHLCV in `market_prices` | Call LLM / LangChain |
| **Analytics** | Compute returns, volatility, Sharpe, drawdown, exposures, rolling/risk depth; persist `metrics_snapshot` (+ extended fields) | Call LLM / LangChain |
| **Advisor** | Synthesize text recommendations from Python-computed metrics + journal context | Recalculate numbers; execute trades |
| **Journal** | Embed and store decisions; similarity search over past entries | Mutate holdings / place orders |

## Data flow

```
Market Data → DB → Analytics (Python) → Advisor (LLM + Journal retrieval)
    → User Decision → Journal
```

1. Market loads prices into TimescaleDB.
2. Analytics reads holdings + prices, writes metric snapshots (pure Python/Pandas).
3. Advisor receives metrics and similar journal entries as context; returns a structured proposal only.
4. User confirms or rejects via API/UI (HITL).
5. Journal stores the decision (and later outcome) with embedding for future retrieval.

## API flow (MVP)

The architecture above is realizable via FastAPI without automatic trade execution:

| Step | Endpoint | Effect |
|------|----------|--------|
| 1. Fetch prices | `POST /market/fetch` | Upserts asset + OHLCV only |
| 2. Metrics | `GET /analytics/metrics/{portfolio_id}` | Reads/computes `metrics_snapshot` (Python) |
| 3. Advise | `POST /advisor/advise` | Returns `AdvisorProposal` text; **does not** change holdings |
| 4. Confirm (HITL) | `POST /decisions/confirm` | Writes `journal_entries`; **does not** change holding quantities |
| 4b. Reject (HITL) | `POST /decisions/reject` | Writes `journal_entries` with `status=rejected`; **does not** change holding quantities |
| 5. Recall | `GET /journal/search` | Vector similarity over past decisions |
| UI | `GET /dashboard` → `302` `/app/` | Deprecated Jinja entry; redirects to React SPA |

React SPA (Vite) lives in `frontend/`. Dev: separate Vite origin with CORS (`CORS_ORIGINS`). Prod: optional mount of `frontend/dist` at `/app` (`SERVE_FRONTEND`) so `/health` and API JSON routes stay unchanged. The former Jinja MVP template is removed; `GET /dashboard` only redirects to the SPA.

There is no `/trade`, `/order`, or `execute_trade` endpoint. Advisor, confirm, and reject paths are proposal/memory only.

## Package layout

Application code lives under `src/pis/`. Follow paths in `TODO.md` (e.g. `config.py`, `db/`, `models/`, `agents/`, `api/`). Do not invent alternate layouts.

## Feature workflow

Schema → Code → Test → Integration. Read this doc and `docs/schema.md` before generating schema or agent code.
