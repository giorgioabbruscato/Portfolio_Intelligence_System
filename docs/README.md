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
| [README_SETUP.md](../README_SETUP.md) | Docker Compose DB bootstrap (TimescaleDB + PGVector) and health checks. |
| [AGENTS.md](../AGENTS.md) | Coding-agent guidance: philosophy, canonical commands, and TODO workflow. |
| [DESIGN.md](../DESIGN.md) | UI design system (tokens, typography, components) for the React SPA. |
| [architecture.md](architecture.md) | System philosophy, stack, agents, data/API flow, and HITL boundaries. |
| [schema.md](schema.md) | Database enums, tables, FK rules, and embedding-dimension notes. |
| [configuration.md](configuration.md) | Env / Settings knobs, fetch CLI, analytics code defaults, secret hygiene. |
| [agents.md](agents.md) | Per-agent I/O, protocols, test fakes, isolation, HITL. |
| [api.md](api.md) | HTTP method/path matrix, auth, DB/HITL effects (no trade routes). |
| [contributing.md](contributing.md) | Schema→Code→Test→Integration, canonical commands, first-change checklist. |

## Reading order

### New contributor

1. [README.md](../README.md) — what the system is and how to run it
2. [architecture.md](architecture.md) — philosophy, agents, and HITL data flow
3. [schema.md](schema.md) — persistence model before touching code
4. [configuration.md](configuration.md) — env / Settings and where to change knobs
5. [agents.md](agents.md) — agent contracts, protocols, and where to inject fakes
6. [api.md](api.md) — HTTP routes, auth, and what mutates the DB
7. [contributing.md](contributing.md) — Schema→Code→Test→Integration and first-change checklist
8. [AGENTS.md](../AGENTS.md) — how to work in this repo (commands, TODO loop)
9. [DESIGN.md](../DESIGN.md) — only if you change the React SPA (`frontend/`)

### Operator (run / operate locally)

1. [README.md](../README.md) — install, env, API/SPA quick start
2. [README_SETUP.md](../README_SETUP.md) — start and verify Postgres
3. [configuration.md](configuration.md) — env knobs, fetch profile, where secrets live
4. [api.md](api.md) — endpoint matrix, `X-API-Key`, HITL effects (no trade)
5. [architecture.md](architecture.md) — which agents own each step
6. [schema.md](schema.md) — optional: understand stored metrics and journal data
7. [agents.md](agents.md) — optional: which agent owns fetch vs math vs propose vs memory

### Extending the code

1. [architecture.md](architecture.md) — package boundaries and agent Must/Must-not
2. [schema.md](schema.md) — tables/enums before model or migration changes
3. [api.md](api.md) — keep the route matrix aligned when adding/changing endpoints
4. [configuration.md](configuration.md) — Settings vs code defaults before adding knobs
5. [agents.md](agents.md) — protocols, fakes, isolation, HITL before changing agents
6. [contributing.md](contributing.md) — first-change checklist, verify gate, §24+ docs obligation
7. [AGENTS.md](../AGENTS.md) — agent-facing TODO loop and skills pointers
8. [DESIGN.md](../DESIGN.md) — SPA surfaces only
9. [README.md](../README.md) / [README_SETUP.md](../README_SETUP.md) — keep quick start and DB setup accurate when behavior changes
