---
name: verify-change
description: >-
  End-to-end verification gate before marking a TODO item done. Runs the item
  Verifica line, scripts/verify_gate.sh, agent isolation when market/analytics
  changed, and secret hygiene before commit/PR. Writes ICM Layer 4
  stages/03_verify/output/verification.md. Use after implementing a TODO
  item, before marking - [x], or when a loop tick needs a fail-closed check.
---

# Verify change

## Goal

Never declare a TODO item complete on edit alone. Fail closed: if any step fails, do not mark `- [x]`; fix or stop for a human.

Also satisfies **ICM stage 03**: read [`stages/03_verify/CONTEXT.md`](../../../stages/03_verify/CONTEXT.md) and write evidence to `stages/03_verify/output/verification.md`.

## When to use

- After implementing a TODO item (required by `implement-todo-item` stage 03).
- On each `/loop` tick after work, via `loop-todo`.
- When the user asks to verify that a change is done.

## Steps

1. Read the item’s **Verifica** line in `TODO.md`. Run the documented test or check and confirm it passes.
2. If the item is in **§24+** (see `TODO.md` intro): confirm relevant documentation was updated for the change (architecture / schema / api / agents / configuration / `docs/user-guide.md` / README / `.env.example` as applicable). From **§27+**, if UX/UI/user-facing API changed, fail closed unless `docs/user-guide.md` is aligned (or created). If docs are missing or contradict the code, fail closed — do not mark `- [x]`.
3. From the repo root, run the unit gate:
   ```bash
   bash scripts/verify_gate.sh
   ```
4. If the item’s Verifica or work needs the Docker DB / `@pytest.mark.integration`, also run:
   ```bash
   VERIFY_INTEGRATION=1 bash scripts/verify_gate.sh
   ```
   Ensure `docker compose up -d` is healthy first; if DB is down, stop and report — do not mark done.
5. If the working tree or staged diff touches `src/pis/agents/market/` or `src/pis/agents/analytics/`, follow `.cursor/skills/agent-isolation-check/` (or rely on `verify_gate.sh`, which fails on forbidden imports under those trees when they appear in the diff or when `FORCE_ISOLATION=1`).
6. Only if the user asked to commit or open a PR: follow `.cursor/skills/secret-hygiene-check/`.
7. Write `stages/03_verify/output/verification.md` with Verifica result, gate command(s) and exit status, isolation/docs notes, and **pass** or **fail**.
8. If every applicable step passed, the change may proceed to stage 04 / mark done. If any step failed: do **not** mark `- [x]`; fix and re-run from step 1, or stop and report the failure.

## Fail closed

- Verifica unmet → incomplete.
- §24+ without matching docs update when behavior/API/schema/config changed → incomplete.
- §27+ without matching `docs/user-guide.md` update when UX/UI/user-facing API changed → incomplete.
- `verify_gate.sh` non-zero → incomplete.
- Isolation or secret check fail → incomplete / do not commit.
- Ambiguous human decision (HITL, trade, secrets, `.env`) → stop; do not guess.
