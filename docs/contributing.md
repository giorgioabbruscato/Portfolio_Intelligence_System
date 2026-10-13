# Contributing

How to change this codebase safely. Proposals only — **no automatic trade execution**.

For coding-agent workflow detail (ICM-on-Cursor stages, TODO loop, isolation, secret hygiene), see [`AGENTS.md`](../AGENTS.md) and [`CONTEXT.md`](../CONTEXT.md). Skills live under [`.cursor/skills/`](../.cursor/skills/). L3 index: [`_config/README.md`](../_config/README.md).

## Philosophy (do not break)

- **Python = Math** — Analytics/Market compute numbers; never delegate Sharpe/drawdown/exposures to an LLM.
- **LLM = Insight** — Advisor synthesizes proposals from Python-computed metrics + journal context.
- **Human-in-the-Loop** — no `execute_trade` / order path; advise and confirm/reject do not mutate holding quantities.
- **Memory First** — journal embeddings store decisions; they do not recalculate portfolio math.

## Order of work: Schema → Code → Test → Integration

Every feature or schema change follows this order (also stated in [`TODO.md`](../TODO.md) and [`AGENTS.md`](../AGENTS.md)):

1. **Schema** — update [`docs/schema.md`](schema.md) and models / Alembic migrations under `src/pis/models/` / `alembic/` when persistence changes.
2. **Code** — implement under `src/pis/` (agents, API, config) using paths and APIs named in the TODO or existing modules. Do not invent alternate layouts.
3. **Test** — unit tests with fakes/mocks for external I/O (`PriceFetcher`, embeddings, LLM). Prefer `tests/` fixtures over live network.
4. **Integration** — `@pytest.mark.integration` against Docker DB when the change needs Postgres / Timescale / PGVector.

Do not mark a [`TODO.md`](../TODO.md) checkbox done until its **Verifica** line passes and the verify gate is green (see below).

## Canonical commands

Copy-paste from the repo root:

```bash
pip install -e ".[dev]"
docker compose up -d db   # or `make up` for full stack
pytest -q
pytest -m integration
bash scripts/verify_gate.sh
VERIFY_INTEGRATION=1 bash scripts/verify_gate.sh
```

| Command | Purpose |
|---------|---------|
| `pip install -e ".[dev]"` | Editable install + dev tools (prefer `-c requirements.lock` for pinned installs; see root README) |
| `docker compose up -d db` | Start TimescaleDB + PGVector only (details: [`README_SETUP.md`](../README_SETUP.md)); `make up` starts db + api/SPA |
| `pytest -q` | Unit tests (integration marker excluded by default) |
| `pytest -m integration` | DB-backed tests; requires healthy Compose DB |
| `bash scripts/verify_gate.sh` | Unit gate used before marking TODO items done |
| `VERIFY_INTEGRATION=1 bash scripts/verify_gate.sh` | Unit + integration gate |

Env template: [`.env.example`](../.env.example). Never commit `.env`, `frontend/.env`, `*.pem`, `*.key`, `credentials.json`, or other real secrets ([`docs/configuration.md`](configuration.md#secret-hygiene-checklist)).

## Product Definition of Done (tests + CI)

The product tranche is **usable** when local and CI suites pass with **safe defaults** — no live OpenAI calls:

| Gate | Command / job | Expected |
|------|---------------|----------|
| Unit | `pytest -q` | Green; `@pytest.mark.integration` deselected by default |
| Integration | `pytest -m integration` (Docker DB healthy) | Green against Compose Timescale/PGVector |
| CI | [`.github/workflows/ci.yml`](../.github/workflows/ci.yml) on every **push** / **pull_request** | Unit job + integration job (compose up → `pytest -m integration`) |

**No `OPENAI_API_KEY` required.** Local and CI use `EMBEDDING_PROVIDER=fake` and `LLM_PROVIDER=stub` (see CI `env:` and [`.env.example`](../.env.example)). Analytics remains Python-only; Advisor stub returns structured proposals without network.

Before marking a TODO item done, also run `bash scripts/verify_gate.sh` (and `VERIFY_INTEGRATION=1 …` when the Verifica needs the DB). End-user confirmation that the product is usable (HITL flow, no auto-trade): [`docs/user-guide.md`](user-guide.md#product-definition-of-done).

## First-change checklist

Before your first substantive edit:

1. Read [`docs/architecture.md`](architecture.md) — philosophy, package map, HITL data flow, agent Must/Must-not.
2. Read [`docs/schema.md`](schema.md) — tables/enums before touching models or migrations.
3. Skim [`docs/api.md`](api.md) if you change HTTP routes; [`docs/agents.md`](agents.md) if you change Market / Analytics / Advisor / Journal; [`docs/configuration.md`](configuration.md) if you add or rename knobs.
4. For UI work, read [`DESIGN.md`](../DESIGN.md) first.
5. Follow **Schema → Code → Test → Integration** above.
6. Run the relevant tests, then `bash scripts/verify_gate.sh` (add `VERIFY_INTEGRATION=1` when the Verifica needs Docker DB).
7. **§24+ documentation obligation:** from section 24 onward in [`TODO.md`](../TODO.md), every checklist item must update the relevant docs (`docs/architecture.md`, `docs/schema.md`, `docs/api.md`, `docs/agents.md`, `docs/configuration.md`, this file when contributor workflow changes, root [`README.md`](../README.md) / [`README_SETUP.md`](../README_SETUP.md), and [`.env.example`](../.env.example) when new knobs appear). Do **not** mark `- [x]` if behavior / API / schema / config changed without matching docs. Hub: [`docs/README.md`](README.md).

## Agent workspace (ICM on Cursor) and skills

| Resource | Role |
|----------|------|
| [`AGENTS.md`](../AGENTS.md) | Cursor Layer 0: identity, commands, ICM layer map |
| [`CONTEXT.md`](../CONTEXT.md) | Layer 1: stage → skill routing |
| [`stages/`](../stages/) | Layer 2 contracts + Layer 4 `output/` per stage 01→04 |
| [`_config/README.md`](../_config/README.md) | Layer 3 index (pointers to rules + docs) |
| [`setup/questionnaire.md`](../setup/questionnaire.md) | Human pre-run checklist |
| [`.cursor/skills/implement-todo-item/`](../.cursor/skills/implement-todo-item/SKILL.md) | Orchestrator: one TODO item through ICM 01→04 |
| [`.cursor/skills/verify-change/`](../.cursor/skills/verify-change/SKILL.md) | Fail-closed gate + `stages/03_verify/output/verification.md` |
| [`.cursor/skills/loop-todo/`](../.cursor/skills/loop-todo/SKILL.md) | Autonomous `/loop` (one ICM cycle per tick) |
| [`.cursor/skills/agent-isolation-check/`](../.cursor/skills/agent-isolation-check/SKILL.md) | Market/Analytics must not import LLM SDKs |
| [`.cursor/skills/secret-hygiene-check/`](../.cursor/skills/secret-hygiene-check/SKILL.md) | Before commit/PR only |

Do not commit unless a human explicitly asks. Prefer fakes for price fetch, embeddings, and LLM in tests.
