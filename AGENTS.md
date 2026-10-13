# AGENTS.md — Portfolio Intelligence System

Cursor Layer 0 entry for coding agents in this repository.

## Philosophy

Python = Math · LLM = Insight · Human-in-the-Loop · Memory First.

Always-on detail: `.cursor/rules/core-philosophy.mdc`, `.cursor/rules/coding-standards.mdc`, `.cursor/rules/security.mdc`.

## ICM-on-Cursor

Interpretable Context Methodology mapped to Cursor primitives (not Claude Code). Routing: [`CONTEXT.md`](CONTEXT.md).

| Layer | Role | Cursor path |
|-------|------|-------------|
| **0** Identity | Always | This file + `.cursor/rules/icm-workspace.mdc` |
| **1** Routing | Which stage / skill | [`CONTEXT.md`](CONTEXT.md) |
| **2** Stage contract | Inputs / Process / Outputs | `stages/XX_*/CONTEXT.md` + stage rules (globs) |
| **3** Stable refs | Policy, product docs, design | `.cursor/rules/*.mdc`, `docs/`, `DESIGN.md`, [`_config/README.md`](_config/README.md) |
| **4** Run artifacts | Human-editable per tick | `stages/XX_*/output/*.md` |

Before data-model or agent changes, read `docs/architecture.md` and `docs/schema.md`.

## Stack

Python 3.11, FastAPI, Pandas, SQLAlchemy, LangChain, PostgreSQL + TimescaleDB + PGVector.

Domain agents (runtime, not ICM stages): Market (fetch), Analytics (calc), Advisor (LLM synthesis), Journal (memory).

## Canonical commands

```bash
pip install -e ".[dev]"
docker compose up -d db   # or `make up` for full stack (db + api/SPA)
pytest -q
pytest -m integration
```

DB setup: `README_SETUP.md`. Env template: `.env.example` (never commit `.env`). Human pre-run checklist: [`setup/questionnaire.md`](setup/questionnaire.md).

## How to work TODO items (ICM stages)

Use skill `.cursor/skills/implement-todo-item/` — one TODO item through stages **01→04** per run (unless the user asked for a whole section).

1. **01_scope** → write `stages/01_scope/output/scope.md`
2. **02_implement** → Schema→Code→Test; write `stages/02_implement/output/implementation.md`
3. **03_verify** → `.cursor/skills/verify-change/` + write `stages/03_verify/output/verification.md`
4. **04_docs** → §24+ / §27+ docs; write `stages/04_docs/output/docs-changelog.md`
5. Mark `- [x]` only after Verifica and the gate pass. Stop at that item unless asked for more.
6. Do not commit unless the user explicitly asks.

**§24+ documentation:** every item from section 24 onward must update relevant docs (`docs/`, including `docs/user-guide.md` for user-facing changes from §27+, README, `.env.example` if knobs change). Do not mark done without docs alignment.

Market/Analytics no-LLM: `.cursor/skills/agent-isolation-check/` (also `scripts/verify_gate.sh`). Secret hygiene before commit/PR: `.cursor/skills/secret-hygiene-check/`.

## Autonomous loops

Local `/loop` only. Protocol: `.cursor/skills/loop-todo/` (one item = full ICM 01→04 per tick).

```text
/loop 10m Follow .cursor/skills/loop-todo/. Next unchecked in TODO.md via implement-todo-item (stages 01→04), then verify-change. Stop when no unchecked left, same Verifica fails twice, or human decision needed. Do not commit.
```

```text
/loop Follow .cursor/skills/loop-todo/. Advance TODO.md one item at a time through ICM stages with verify-change. Self-pace between ticks; stop on empty queue, two consecutive Verifica failures, or human-required decisions. Do not commit.
```

Gate: `bash scripts/verify_gate.sh` · integration: `VERIFY_INTEGRATION=1 bash scripts/verify_gate.sh`.

## Frontend

Before any UI change, read [`DESIGN.md`](DESIGN.md). Rule: `.cursor/rules/frontend-design.mdc`.

## Layout pointers

| Area | Path |
|------|------|
| Package | `src/pis/` |
| ICM routing | `CONTEXT.md`, `stages/` |
| L3 index | `_config/README.md` |
| Design system | `DESIGN.md` |
| Rules | `.cursor/rules/` |
| Skills | `.cursor/skills/` |
| Hooks | `.cursor/hooks.json`, `.cursor/hooks/` |
| Tests | `tests/` (`integration` marker in `pyproject.toml`) |
| Docker | `docker-compose.yml`, `docker/init/` |

## Pytest notes

Shared fixtures go in `tests/conftest.py`. Tests that need the running Docker DB must use `@pytest.mark.integration`.
