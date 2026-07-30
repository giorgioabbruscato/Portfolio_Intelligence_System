---
name: verify-change
description: >-
  End-to-end verification gate before marking a TODO item done. Runs the item
  Verifica line, scripts/verify_gate.sh, agent isolation when market/analytics
  changed, and secret hygiene before commit/PR. Use after implementing a TODO
  item, before marking - [x], or when a loop tick needs a fail-closed check.
---

# Verify change

## Goal

Never declare a TODO item complete on edit alone. Fail closed: if any step fails, do not mark `- [x]`; fix or stop for a human.

## When to use

- After implementing a TODO item (required by `implement-todo-item`).
- On each `/loop` tick after work, via `loop-todo`.
- When the user asks to verify that a change is done.

## Steps

1. Read the item’s **Verifica** line in `TODO.md`. Run the documented test or check and confirm it passes.
2. From the repo root, run the unit gate:
   ```bash
   bash scripts/verify_gate.sh
   ```
3. If the item’s Verifica or work needs the Docker DB / `@pytest.mark.integration`, also run:
   ```bash
   VERIFY_INTEGRATION=1 bash scripts/verify_gate.sh
   ```
   Ensure `docker compose up -d` is healthy first; if DB is down, stop and report — do not mark done.
4. If the working tree or staged diff touches `src/pis/agents/market/` or `src/pis/agents/analytics/`, follow `.cursor/skills/agent-isolation-check/` (or rely on `verify_gate.sh`, which fails on forbidden imports under those trees when they appear in the diff or when `FORCE_ISOLATION=1`).
5. Only if the user asked to commit or open a PR: follow `.cursor/skills/secret-hygiene-check/`.
6. If every applicable step passed, the change may be marked done. If any step failed: do **not** mark `- [x]`; fix and re-run from step 1, or stop and report the failure.

## Fail closed

- Verifica unmet → incomplete.
- `verify_gate.sh` non-zero → incomplete.
- Isolation or secret check fail → incomplete / do not commit.
- Ambiguous human decision (HITL, trade, secrets, `.env`) → stop; do not guess.
