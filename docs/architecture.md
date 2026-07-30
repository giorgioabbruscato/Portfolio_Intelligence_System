# System Architecture

## Philosophy

Four binding principles:

1. **Python = Math** — returns, risk, allocations, FX conversion, beta, and related numbers are computed only in Python (Pandas/NumPy). Never via LLM.
2. **LLM = Insight** — the language model interprets already-computed metrics and journal context; it synthesizes text recommendations only.
3. **Human-in-the-Loop (HITL)** — the system proposes; the user decides. There is no automatic trade or order execution.
4. **Memory First** — every decision (and later outcome) is stored with a vector embedding for similarity retrieval.

## Stack

| Layer | Choice |
|-------|--------|
| Runtime | Python 3.11 |
| API | FastAPI + Uvicorn |
| Config | pydantic-settings (`.env`) |
| Data / ORM | SQLAlchemy (sync), Alembic migrations |
| Analytics math | Pandas / NumPy |
| LLM / embeddings | LangChain + provider adapters (OpenAI or stub/fake) |
| Database | PostgreSQL + TimescaleDB (hypertables) + PGVector |
| UI | React + TypeScript SPA (`frontend/`, Vite); FastAPI may mount `frontend/dist` at `/app` |

## Package layout (`src/pis/`)

Application code lives under `src/pis/`. Follow paths named in `TODO.md`; do not invent alternate layouts.

| Path | Responsibility |
|------|----------------|
| `config.py` | `Settings` / `get_settings()` — env knobs (`DATABASE_URL`, LLM/embeddings, CORS, SPA serve, API key) |
| `db/` | Engine, session helpers, `check_db_ready()`, Timescale hypertable helpers |
| `models/` | SQLAlchemy ORM: portfolios, assets, holdings, market prices, FX, metrics snapshots, journal, news/fundamentals, alert rules/events (§25 notify-only), enums |
| `agents/market/` | MarketAgent: prices (`PriceFetcher`), FX (`FxFetcher`), news/fundamentals adapters; **no LLM** |
| `agents/analytics/` | Pure metrics (`metrics.py`) + `AnalyticsAgent.compute_and_persist` / snapshot reads + `AlertEvaluator` (`alerts.py`, notify-only); **no LLM** |
| `agents/advisor/` | Context assembly, LLM factory, structured `AdvisorProposal`; proposes only |
| `agents/journal/` | Embeddings protocol/factory, save/search/list, outcome updates |
| `api/` | FastAPI app (`main.py`), deps/auth, Pydantic schemas, `routes_*.py`, SPA mount helper |
| `api/spa.py` | Resolve/mount Vite `frontend/dist` under `/app` (prod same-origin) |

Tests live in `tests/`; Docker/init in `docker/`; operator scripts in `scripts/`. Frontend source is `frontend/` (not under `src/pis/`).

## Agents — Must / Must-not

| Agent | Must | Must not |
|-------|------|----------|
| **Market** | Fetch/upsert assets; persist OHLCV, FX, optional news/fundamentals; support benchmark price fetch for a portfolio | Import or call LLM / LangChain; place orders |
| **Analytics** | Compute returns, vol, Sharpe, drawdown, exposures, HHI, beta, rolling/risk depth; persist `metrics_snapshot`; honor cash / FX base / benchmark from portfolio; evaluate alert rules (`AlertEvaluator`) → `alert_events` only | Import or call LLM / LangChain; mutate holdings; place orders / auto-rebalance |
| **Advisor** | Build prompt from Python metrics + journal retrieval; return structured proposal; optionally persist `proposed` journal row | Recalculate numbers; execute trades; change holding quantities |
| **Journal** | Embed and store decisions; similarity search; list/filter; update outcomes / lifecycle status | Mutate holdings; place orders |

## Data flow

Primary path: **Market → Analytics → Advisor → HITL → Journal**.

```
Market Data → DB → Analytics (Python) → Advisor (LLM + Journal retrieval)
    → User Decision (HITL) → Journal
```

1. **Market** loads prices (and optionally FX / news / fundamentals / benchmark bars) into Postgres/Timescale.
2. **Analytics** reads portfolio holdings + prices (+ cash, FX rates, benchmark series), writes `metrics_snapshot` rows (pure Python/Pandas). Optional: `AlertEvaluator` compares active rules to a snapshot and persists `alert_events` (**notify, don’t trade** — never mutates holdings).
3. **Advisor** receives metrics and similar journal entries as context; returns a structured proposal only (may persist status `proposed`).
4. **User** accepts or rejects via API/UI (HITL). Confirm/reject write journal memory only.
5. **Journal** stores the decision (and later outcome via PATCH) with embedding for future retrieval.

Holdings change only through explicit portfolio CRUD (or future import/broker confirm paths) — never through advise/confirm/reject.

## API flow (product path)

The architecture is realizable via FastAPI without automatic trade execution. Representative flow covering §12–§15:

| Step | Endpoint | Effect |
|------|----------|--------|
| Portfolios (§12) | `GET/POST /portfolios`, `GET/PATCH/DELETE /portfolios/{id}` | Named portfolio entity: `base_currency`, `cash_balance`, `benchmark_ticker`; scopes holdings/metrics |
| Holdings / assets | CRUD under `/assets`, `/holdings` (incl. upsert) | Explicit user writes only; FK to portfolio where applicable |
| Fetch prices | `POST /market/fetch` | Upserts asset + OHLCV only |
| FX / benchmark (§14) | MarketAgent FX + `fetch_benchmark_for_portfolio` (used by analytics path; portfolio fields via PATCH) | FX rates and benchmark bars support conversion / beta; **no** trade |
| Metrics (latest) | `GET /analytics/metrics/{portfolio_id}` | Reads or recomputes (`?compute=true`) `metrics_snapshot` (Python); response includes cash / base_currency / benchmark |
| Metrics history (§13) | `GET /analytics/metrics/{portfolio_id}/history` | Time-ordered snapshots + chart `series` (sharpe, drawdown, hhi, beta); extended fields when persisted |
| Advise | `POST /advisor/advise` | Returns `AdvisorProposal`; may persist journal `proposed`; **does not** change holdings |
| Accept (HITL, §15) | `POST /decisions/confirm` | Journal `accepted`; **does not** change holding quantities |
| Reject (HITL, §15) | `POST /decisions/reject` | Journal `rejected`; **does not** change holding quantities |
| Outcome (§15) | `PATCH /journal/entries/{id}/outcome` | Updates `outcome_json` / lifecycle toward `outcome_recorded`; **does not** change holdings |
| Timeline (§15) | `GET /decisions` | List journal decisions (filters: portfolio, status, date); read-only |
| Alerts (§25) | `GET/POST /alerts/rules`, `GET /alerts/events` | Portfolio-scoped notify thresholds + breach events; **no** trade / holdings mutation |
| Recall | `GET /journal/search` | Vector similarity over past decisions |
| Health | `GET /health` | DB readiness; no auth required for liveness |
| UI entry | `GET /dashboard` → `302` `/app/` | Legacy path; React SPA is the product UI |

There is no `/trade`, `/order`, or `execute_trade` endpoint. Advisor, confirm, reject, and outcome paths are proposal/memory only. Alert routes persist rules/events only (**notify, don’t trade**).

Optional: when `PIS_API_KEY` is set, write/advise/confirm routes require `X-API-Key` (see [`docs/configuration.md`](configuration.md); full method/path matrix in [`docs/api.md`](api.md)).

## UI note (Jinja legacy vs React §17)

- **Product UI** is the React + TypeScript SPA in `frontend/` (Vite). Design tokens and layout rules live in `DESIGN.md`.
- **Dev**: run Vite on its own origin; enable CORS via `CORS_ORIGINS`.
- **Prod**: optional same-origin mount of `frontend/dist` at `/app` when `SERVE_FRONTEND` is enabled (`pis.api.spa`). API JSON routes and `/health` stay outside that mount.
- **Legacy**: the Jinja MVP dashboard template is removed. `GET /dashboard` only redirects (`302`) to `/app/`. Do not add new Jinja surfaces.

## Feature workflow

Schema → Code → Test → Integration. Read this doc and `docs/schema.md` before generating schema or agent code. From §24 onward, every behavioral/API/schema/config change must update the relevant docs before the TODO item is marked done.
