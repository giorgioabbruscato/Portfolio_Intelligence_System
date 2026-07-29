# AGENTS.md — Portfolio Intelligence System

Guidance for coding agents working in this repository.

## Philosophy

Python = Math · LLM = Insight · Human-in-the-Loop · Memory First.

Read `docs/architecture.md` and `docs/schema.md` before changing data model or agents.

## Canonical commands

```bash
pip install -e ".[dev]"
docker compose up -d
pytest -q
pytest -m integration
```

DB setup details: `README_SETUP.md`. Env template: `.env.example`.

## How to work TODO items

1. Open `TODO.md` and take the next unchecked item (or the section the user named).
2. Satisfy the item’s **Verifica** criterion with a real test or check.
3. Mark the checkbox only after verification passes.
4. Stop at the end of that item unless the user asked for a whole section or more.
5. Do not commit unless the user explicitly asks.

Project skill: `.cursor/skills/implement-todo-item/` — use when implementing TODO work.

For Market/Analytics LLM isolation checks: `.cursor/skills/agent-isolation-check/`.

## Layout pointers

| Area | Path |
|------|------|
| Package | `src/pis/` |
| Rules | `.cursor/rules/` |
| Skills | `.cursor/skills/` |
| Tests | `tests/` (`integration` marker in `pyproject.toml`) |
| Docker | `docker-compose.yml`, `docker/init/` |

## Pytest notes

Shared fixtures go in `tests/conftest.py`. Tests that need the running Docker DB must use `@pytest.mark.integration`.
