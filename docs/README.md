# Documentation hub

Entry point for Portfolio Intelligence System docs. Proposals only — no automatic trade execution.

## System at a glance

A new developer can answer these without reading application code:

| Question | Answer | Read next |
|----------|--------|-----------|
| **What it does** | Local portfolio intelligence: ingest market data, compute risk metrics in Python, propose text advice via LLM, store decisions in vector memory. Humans confirm or reject — **no automatic trade execution**. | [README.md](../README.md), [architecture.md](architecture.md) |
| **How it is structured** | Python package `src/pis/` (config, db, models, agents, api) + React SPA `frontend/` + Docker DB + `docs/`. Four agents: Market → Analytics → Advisor → Journal (HITL in between). | [architecture.md](architecture.md) package map |
| **Approach** | Python = Math; LLM = Insight; Human-in-the-Loop; Memory First. Numbers never come from the LLM; advise/confirm/reject never mutate holdings. | [architecture.md](architecture.md) philosophy |
| **Where to change parameters** | Env / `.env` ↔ `Settings` in `src/pis/config.py` (see table in configuration). Analytics window / risk-free rate live in code paths documented there — not in env. LLM/embeddings swap via `LLM_*` / `EMBEDDING_*` without touching math. | [configuration.md](configuration.md) |

Then follow the reading order below for your role.

## Catalog

| Document | One-line purpose |
|----------|------------------|
| [README.md](../README.md) | Project overview, philosophy, and quick start for the MVP. |
| [README_SETUP.md](../README_SETUP.md) | Docker Compose DB bootstrap (TimescaleDB + PGVector), health checks, backup/restore + Alembic. |
| [AGENTS.md](../AGENTS.md) | Cursor Layer 0: ICM-on-Cursor identity, commands, TODO via stages 01→04. |
| [CONTEXT.md](../CONTEXT.md) | Cursor Layer 1: stage routing and skill map. |
| [DESIGN.md](../DESIGN.md) | UI design system (tokens, typography, components) for the React SPA. |
| [architecture.md](architecture.md) | System philosophy (+ §30 checklist), stack, agents, data/API flow §12–§29, and HITL boundaries. |
| [schema.md](schema.md) | Database enums, tables, FK rules, and embedding-dimension notes. |
| [configuration.md](configuration.md) | Env / Settings knobs, fetch CLI, analytics code defaults, secret hygiene. |
| [agents.md](agents.md) | Per-agent I/O, protocols, test fakes, isolation, HITL. |
| [api.md](api.md) | HTTP method/path matrix, auth, DB/HITL effects (no trade routes). |
| [user-guide.md](user-guide.md) | End-user HITL guide (SPA pages, walkthrough, practical `X-API-Key` / public `/health`, proposals only; expanded in §31). |
| [deploy.md](deploy.md) | Production readiness checklist: Compose DB, migrations, `PIS_API_KEY`, LLM/embeddings, reverse proxy, no trade. |
| [contributing.md](contributing.md) | Schema→Code→Test→Integration, canonical commands, product DoD (pytest + CI without OpenAI key). |

## Agent workspace (ICM on Cursor)

Coding agents use Interpretable Context Methodology mapped to Cursor primitives — not a separate Claude Code layout.

| Layer | Path |
|-------|------|
| 0 Identity | [`AGENTS.md`](../AGENTS.md), [`.cursor/rules/icm-workspace.mdc`](../.cursor/rules/icm-workspace.mdc) |
| 1 Routing | [`CONTEXT.md`](../CONTEXT.md) |
| 2 Stage contracts | [`stages/01_scope/`](../stages/01_scope/) … [`04_docs/`](../stages/04_docs/) |
| 3 Stable refs | This hub, [`.cursor/rules/`](../.cursor/rules/), [`_config/README.md`](../_config/README.md), [`DESIGN.md`](../DESIGN.md) |
| 4 Run artifacts | `stages/*/output/` (gitignored except `.gitkeep`) |

TODO work: skill [`implement-todo-item`](../.cursor/skills/implement-todo-item/SKILL.md) walks stages 01→04 per item. Pre-run human checklist: [`setup/questionnaire.md`](../setup/questionnaire.md).

## Holdings CSV format (§26)

Pure parser (no DB writes): `pis.services.holdings_csv.parse_holdings_csv` (`src/pis/services/holdings_csv.py`). Apply / dry-run import is a separate HITL API step (see upcoming `POST /holdings/import` in [api.md](api.md)).

| Column | Required | Notes |
|--------|----------|--------|
| `ticker` | yes | Non-empty; normalized to uppercase; max 32 chars |
| `quantity` | yes | Number ≥ 0 |
| `avg_cost` | yes | Number ≥ 0 |
| `portfolio_id` | no | Alias `portfolio` accepted; omit to leave unset (caller may supply a default) |

Header names are case-insensitive. Invalid data rows produce **per-row** errors; valid rows in the same file are still returned. Blank data lines are skipped. Example:

```csv
ticker,quantity,avg_cost,portfolio_id
VWCE,10.5,80.25,default
AAPL,2,190.0,alpha
```

## Reading order

### End user

1. [user-guide.md](user-guide.md) — SPA pages, HITL walkthrough, practical `X-API-Key`, product limits (**proposals only — no automatic trades**)
2. [README.md](../README.md#5-start-the-react-frontend-spa) — optional: where the SPA runs (`/app/` or Vite) after someone else started the stack
3. [api.md](api.md) — optional: HTTP method/path names if you call the API instead of the SPA (still no trade routes)

### New contributor

1. [README.md](../README.md) — what the system is and how to run it
2. [architecture.md](architecture.md) — philosophy, agents, and HITL data flow
3. [schema.md](schema.md) — persistence model before touching code
4. [configuration.md](configuration.md) — env / Settings and where to change knobs
5. [agents.md](agents.md) — agent contracts, protocols, and where to inject fakes
6. [api.md](api.md) — HTTP routes, auth, and what mutates the DB
7. [contributing.md](contributing.md) — Schema→Code→Test→Integration and first-change checklist
8. [AGENTS.md](../AGENTS.md) / [CONTEXT.md](../CONTEXT.md) — Cursor ICM layers and TODO stages
9. [DESIGN.md](../DESIGN.md) — only if you change the React SPA (`frontend/`)

### Operator (run / operate locally)

1. [README.md](../README.md) — install, env, API/SPA quick start
2. [README_SETUP.md](../README_SETUP.md) — start/verify Postgres; [backup/restore + Alembic](../README_SETUP.md#backup-and-restore)
3. [deploy.md](deploy.md) — beyond laptop: Compose, migrations, `PIS_API_KEY`, LLM/embeddings, reverse proxy, no trade
4. [configuration.md](configuration.md) — env knobs, fetch profile, where secrets live
5. [user-guide.md](user-guide.md#backup--restore-operators) — short operator summary of backup/HITL boundaries; [deploy note](user-guide.md#deploy--beyond-laptop-operators)
6. [api.md](api.md) — endpoint matrix, `X-API-Key`, HITL effects (no trade)
7. [architecture.md](architecture.md) — which agents own each step
8. [schema.md](schema.md) — optional: understand stored metrics and journal data
9. [agents.md](agents.md) — optional: which agent owns fetch vs math vs propose vs memory

### Extending the code

1. [architecture.md](architecture.md) — package boundaries and agent Must/Must-not
2. [schema.md](schema.md) — tables/enums before model or migration changes
3. [api.md](api.md) — keep the route matrix aligned when adding/changing endpoints
4. [configuration.md](configuration.md) — Settings vs code defaults before adding knobs
5. [agents.md](agents.md) — protocols, fakes, isolation, HITL before changing agents
6. [contributing.md](contributing.md) — first-change checklist, verify gate, §24+ docs obligation
7. [AGENTS.md](../AGENTS.md) / [CONTEXT.md](../CONTEXT.md) — ICM-on-Cursor TODO stages and skills
8. [DESIGN.md](../DESIGN.md) — SPA surfaces only
9. [README.md](../README.md) / [README_SETUP.md](../README_SETUP.md) — keep quick start and DB setup accurate when behavior changes
