---
name: implement-todo-item
description: >-
  Implement the next or a named TODO.md item/section for Portfolio Intelligence
  System with Schema→Code→Test→Integration and verification criteria. Use when
  the user asks to implement the next TODO, a TODO section, a checklist item,
  or continue MVP work from TODO.md.
---

# Implement TODO item

## When to use

User asks to implement the next TODO item, a specific section (e.g. “sezione 2”), or continue MVP work from `TODO.md`.

## Steps

1. Read `TODO.md` and identify the target: next unchecked item, or the section/item the user named.
2. Read `docs/architecture.md` and, if the work touches data, `docs/schema.md`.
3. Follow **Schema → Code → Test → Integration** for that item only.
4. Implement using paths and APIs named in the TODO (under `src/pis/`). Do not invent alternate layouts.
5. Satisfy the item’s **Verifica** line with an automated test or the documented check.
6. Run `.cursor/skills/verify-change/` before marking done: `bash scripts/verify_gate.sh`, and `VERIFY_INTEGRATION=1 bash scripts/verify_gate.sh` when the item needs Docker DB / integration tests.
7. Mark the checkbox `- [x]` in `TODO.md` only if Verifica and verify-change passed. Never mark done without them.
8. Stop. Do not start the next section unless the user explicitly asked for the whole section or more items.

## Constraints

- Python = Math; LLM = Insight; no automatic trades (HITL).
- Market and Analytics must not import or call LLM/LangChain.
- Advisor proposals only; numbers in prompts come from Analytics/DB.
- UI work: read `DESIGN.md` first (see `.cursor/rules/frontend-design.mdc`).
- Do not commit unless the user explicitly requests a commit; run `.cursor/skills/secret-hygiene-check/` before any commit.
- Prefer fakes/mocks for external I/O (`PriceFetcher`, embeddings, LLM).

## Examples

- “Implementa il prossimo item del TODO” → first unchecked under section 2 (`config.py`), verify, mark done, stop.
- “Fai la sezione 2” → all unchecked items in section 2, each with Verifica, then stop.
