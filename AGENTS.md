# AGENTS.md — Portfolio Intelligence System

Guidance for coding agents working in this repository.

## Philosophy

Python = Math · LLM = Insight · Human-in-the-Loop · Memory First.

Detailed always-on rules: `.cursor/rules/core-philosophy.mdc`, `.cursor/rules/coding-standards.mdc`, `.cursor/rules/security.mdc`.

Read `docs/architecture.md` and `docs/schema.md` before changing data model or agents.

## Stack

Python 3.11, FastAPI, Pandas, SQLAlchemy, LangChain, PostgreSQL + TimescaleDB + PGVector.

Domain agents: Market (fetch), Analytics (calc), Advisor (LLM synthesis), Journal (memory).

## Canonical commands

```bash
pip install -e ".[dev]"
docker compose up -d
pytest -q
pytest -m integration
```

DB setup: `README_SETUP.md`. Env template: `.env.example` (never commit `.env`).

## How to work TODO items

Use skill `.cursor/skills/implement-todo-item/`. Summary:

1. Take the next unchecked item (or the section the user named) in `TODO.md`.
2. Satisfy **Verifica** with a real test or check; mark `- [x]` only after it passes.
3. Stop at that item unless the user asked for a whole section or more.
4. Do not commit unless the user explicitly asks.

Market/Analytics no-LLM checks: `.cursor/skills/agent-isolation-check/`.

Secret hygiene before commit/PR: `.cursor/skills/secret-hygiene-check/`.

## Frontend

Before any UI change, read and follow [`DESIGN.md`](DESIGN.md). Rule: `.cursor/rules/frontend-design.mdc`.

## Layout pointers

| Area | Path |
|------|------|
| Package | `src/pis/` |
| Design system | `DESIGN.md` |
| Rules | `.cursor/rules/` |
| Skills | `.cursor/skills/` |
| Hooks | `.cursor/hooks.json`, `.cursor/hooks/` |
| Tests | `tests/` (`integration` marker in `pyproject.toml`) |
| Docker | `docker-compose.yml`, `docker/init/` |

## Pytest notes

Shared fixtures go in `tests/conftest.py`. Tests that need the running Docker DB must use `@pytest.mark.integration`.
