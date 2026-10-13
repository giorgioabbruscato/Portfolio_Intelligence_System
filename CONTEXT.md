# Workspace routing (ICM Layer 1)

Portfolio Intelligence System — Cursor agent routing. Layer 0: [`AGENTS.md`](AGENTS.md).

## Available stages

1. **[01_scope](stages/01_scope/CONTEXT.md)** — Select TODO item; load architecture/schema; write `output/scope.md`
2. **[02_implement](stages/02_implement/CONTEXT.md)** — Schema→Code→Test for scoped item; write `output/implementation.md`
3. **[03_verify](stages/03_verify/CONTEXT.md)** — Item Verifica + `verify_gate.sh`; write `output/verification.md`
4. **[04_docs](stages/04_docs/CONTEXT.md)** — §24+ / §27+ docs alignment; write `output/docs-changelog.md`

Runtime domain agents (Market / Analytics / Advisor / Journal) are **not** ICM stages — see [`docs/agents.md`](docs/agents.md).

## Shared resources (Layer 3)

- [`_config/README.md`](_config/README.md) — index of stable refs
- [`.cursor/rules/`](.cursor/rules/) — alwaysApply + glob-injected policy
- [`docs/`](docs/) — product documentation hub ([`docs/README.md`](docs/README.md))
- [`DESIGN.md`](DESIGN.md) — UI tokens (frontend only)
- [`TODO.md`](TODO.md) — backlog with Verifica lines
- [`setup/questionnaire.md`](setup/questionnaire.md) — human pre-run checklist

## Skills (executable process)

| Skill | Role |
|-------|------|
| [`.cursor/skills/implement-todo-item/`](.cursor/skills/implement-todo-item/SKILL.md) | Orchestrator: one TODO item through stages 01→04 |
| [`.cursor/skills/verify-change/`](.cursor/skills/verify-change/SKILL.md) | Stage 03 gate; writes `verification.md` |
| [`.cursor/skills/loop-todo/`](.cursor/skills/loop-todo/SKILL.md) | `/loop`: one full ICM cycle per tick |

## Flow

```text
01_scope → 02_implement → 03_verify → 04_docs → (optional human review of output/) → mark TODO
```

Human may edit any `stages/*/output/*.md` before the next stage runs; the agent reads whatever is left there.

## Quality gate

Do not mark `- [x]` unless stage 03 passed and stage 04 docs obligations for §24+ are satisfied. No automatic trades. Do not commit unless the user asks.
