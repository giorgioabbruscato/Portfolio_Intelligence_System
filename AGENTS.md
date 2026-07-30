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
2. Satisfy **Verifica** with a real test or check; then run `.cursor/skills/verify-change/` (`bash scripts/verify_gate.sh`, plus `VERIFY_INTEGRATION=1` when DB is required).
3. Mark `- [x]` only after Verifica and the gate pass. Stop at that item unless the user asked for the whole section or more.
4. Do not commit unless the user explicitly asks.

**§24+ documentation:** every item from section 24 onward must update relevant docs (`docs/`, including `docs/user-guide.md` for user-facing changes from §27+, README, `.env.example` if knobs change). Do not mark done without docs alignment (see `TODO.md` intro and `verify-change`).

Market/Analytics no-LLM checks: `.cursor/skills/agent-isolation-check/` (also enforced by `scripts/verify_gate.sh` when those paths change).

Secret hygiene before commit/PR: `.cursor/skills/secret-hygiene-check/`.

## Autonomous loops

Local `/loop` only (not cloud). Protocol: `.cursor/skills/loop-todo/` (compose with `implement-todo-item` + `verify-change`).

```text
/loop 10m Follow .cursor/skills/loop-todo/. Next unchecked in TODO.md via implement-todo-item, then verify-change. Stop when no unchecked left, same Verifica fails twice, or human decision needed. Do not commit.
```

```text
/loop Follow .cursor/skills/loop-todo/. Advance TODO.md one item at a time with verify-change. Self-pace between ticks; stop on empty queue, two consecutive Verifica failures, or human-required decisions. Do not commit.
```

Gate script: `bash scripts/verify_gate.sh` · integration: `VERIFY_INTEGRATION=1 bash scripts/verify_gate.sh`.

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
