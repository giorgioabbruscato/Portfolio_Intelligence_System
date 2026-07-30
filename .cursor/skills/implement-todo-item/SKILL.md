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
2. Read `docs/architecture.md` and, if the work touches data, `docs/schema.md`. For §24+ also read `docs/README.md` hub and any of `docs/api.md`, `docs/agents.md`, `docs/configuration.md`, `docs/contributing.md`, `docs/user-guide.md` that exist and are relevant.
3. Follow **Schema → Code → Test → Integration** for that item only. For sections **§24+**: treat documentation as part of the same item — update the relevant docs (and `.env.example` if new knobs) before Verifica. From **§27+**, also update `docs/user-guide.md` when UX/UI/user-facing API changes (create/extend the file if missing).
4. Implement using paths and APIs named in the TODO (under `src/pis/`). Do not invent alternate layouts.
5. Satisfy the item’s **Verifica** line with an automated test or the documented check — including any docs-alignment checks required by the item or by the §24+ intro rule.
6. Run `.cursor/skills/verify-change/` before marking done: `bash scripts/verify_gate.sh`, and `VERIFY_INTEGRATION=1 bash scripts/verify_gate.sh` when the item needs Docker DB / integration tests.
7. Mark the checkbox `- [x]` in `TODO.md` only if Verifica and verify-change passed. For §24+: never mark done if behavior/API/schema/config changed without matching docs. Never mark done without them.
8. Stop. Do not start the next section unless the user explicitly asked for the whole section or more items.

## Constraints

- Python = Math; LLM = Insight; no automatic trades (HITL).
- Market and Analytics must not import or call LLM/LangChain.
- Advisor proposals only; numbers in prompts come from Analytics/DB.
- UI work: read `DESIGN.md` first (see `.cursor/rules/frontend-design.mdc`).
- **§24+ documentation obligation:** every checklist item must update relevant docs (`docs/architecture.md`, `docs/schema.md`, `docs/api.md`, `docs/agents.md`, `docs/configuration.md`, `docs/user-guide.md`, `README.md` / `README_SETUP.md`, `.env.example` when knobs change). From §27+, user-facing changes must keep `docs/user-guide.md` aligned (create/extend if missing). Verifica must cover docs alignment.
- Do not commit unless the user explicitly requests a commit; run `.cursor/skills/secret-hygiene-check/` before any commit.
- Prefer fakes/mocks for external I/O (`PriceFetcher`, embeddings, LLM).

## Examples

- “Implementa il prossimo item del TODO” → first unchecked under section 2 (`config.py`), verify, mark done, stop.
- “Fai la sezione 2” → all unchecked items in section 2, each with Verifica, then stop.
