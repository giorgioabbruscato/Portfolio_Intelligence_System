# Layer 3 index (stable references)

Do **not** duplicate always-on Cursor rules here. This file only points to canonical sources.

## Policy (injected via `.cursor/rules/`)

| Topic | Path |
|-------|------|
| Philosophy | [`.cursor/rules/core-philosophy.mdc`](../.cursor/rules/core-philosophy.mdc) |
| Coding standards | [`.cursor/rules/coding-standards.mdc`](../.cursor/rules/coding-standards.mdc) |
| Security | [`.cursor/rules/security.mdc`](../.cursor/rules/security.mdc) |
| ICM workspace | [`.cursor/rules/icm-workspace.mdc`](../.cursor/rules/icm-workspace.mdc) |
| Agents / API / DB models | [`.cursor/rules/agents.mdc`](../.cursor/rules/agents.mdc), [`api.mdc`](../.cursor/rules/api.mdc), [`db-models.mdc`](../.cursor/rules/db-models.mdc) |
| Frontend design | [`.cursor/rules/frontend-design.mdc`](../.cursor/rules/frontend-design.mdc) |

## Product documentation (`docs/`)

Hub: [`docs/README.md`](../docs/README.md).

| Doc | When to load |
|-----|----------------|
| [`architecture.md`](../docs/architecture.md) | Before package / agent / HITL changes |
| [`schema.md`](../docs/schema.md) | Before models / migrations |
| [`api.md`](../docs/api.md) | Before HTTP routes |
| [`agents.md`](../docs/agents.md) | Before Market / Analytics / Advisor / Journal |
| [`configuration.md`](../docs/configuration.md) | Before Settings / env knobs |
| [`user-guide.md`](../docs/user-guide.md) | §27+ user-facing changes |
| [`contributing.md`](../docs/contributing.md) | Contributor / agent workflow |
| [`deploy.md`](../docs/deploy.md) | Ops / production readiness |

## Design system

Canonical UI tokens: root [`DESIGN.md`](../DESIGN.md) (do not fork under `_config/`).

## Stack snapshot

Python 3.11 · FastAPI · Pandas · SQLAlchemy · LangChain · PostgreSQL + TimescaleDB + PGVector · React SPA in `frontend/`. See [`AGENTS.md`](../AGENTS.md).
