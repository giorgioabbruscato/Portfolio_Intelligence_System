---
name: implement-todo-item
description: >-
  Implement the next or a named TODO.md item/section for Portfolio Intelligence
  System via ICM stages 01→04 (scope, implement, verify, docs) with Schema→Code→Test→Integration.
  Use when the user asks to implement the next TODO, a TODO section, a checklist item,
  or continue MVP work from TODO.md.
---

# Implement TODO item (ICM orchestrator)

## When to use

User asks to implement the next TODO item, a specific section (e.g. “sezione 2”), or continue MVP work from `TODO.md`.

## ICM flow (required)

For **each** TODO item, walk stages in order. Read each `stages/XX_*/CONTEXT.md`. Write Layer 4 artifacts. Honor human edits already in `output/`.

| Step | Stage | Write |
|------|-------|--------|
| 1 | [`stages/01_scope/CONTEXT.md`](../../../stages/01_scope/CONTEXT.md) | `stages/01_scope/output/scope.md` |
| 2 | [`stages/02_implement/CONTEXT.md`](../../../stages/02_implement/CONTEXT.md) | `stages/02_implement/output/implementation.md` |
| 3 | [`stages/03_verify/CONTEXT.md`](../../../stages/03_verify/CONTEXT.md) + skill `verify-change` | `stages/03_verify/output/verification.md` |
| 4 | [`stages/04_docs/CONTEXT.md`](../../../stages/04_docs/CONTEXT.md) | `stages/04_docs/output/docs-changelog.md` |

Routing index: [`CONTEXT.md`](../../../CONTEXT.md). Entry: [`AGENTS.md`](../../../AGENTS.md).

## Steps

1. Read `TODO.md` and identify the target: next unchecked item, or the section/item the user named.
2. **01_scope:** Write `scope.md` (goal, paths under `src/pis/` or `frontend/`, Verifica line). Load `docs/architecture.md` and, if data, `docs/schema.md`. For §24+ also note docs hub obligations.
3. **02_implement:** Follow **Schema → Code → Test → Integration** for that item only. For §24+: treat documentation updates as part of the item (may land in stage 04, but code/docs must agree before mark). From **§27+**, user-facing changes need `docs/user-guide.md`. Implement using paths named in the TODO. Write `implementation.md`.
4. **03_verify:** Satisfy the item’s **Verifica** line; run `.cursor/skills/verify-change/` (`bash scripts/verify_gate.sh`, `VERIFY_INTEGRATION=1` when DB needed). Write `verification.md` with pass/fail. On fail: do not mark `- [x]`; fix or stop.
5. **04_docs:** Update relevant docs; write `docs-changelog.md`. For pre-§24 / no docs surface, record explicit N/A.
6. Mark the checkbox `- [x]` in `TODO.md` only if stage 03 passed and stage 04 obligations are met. Never mark done without Verifica + gate. For §24+: never mark done if behavior/API/schema/config changed without matching docs.
7. Stop. Do not start the next section unless the user explicitly asked for the whole section or more items (then repeat 01→04 per item).

## Constraints

- Python = Math; LLM = Insight; no automatic trades (HITL).
- Market and Analytics must not import or call LLM/LangChain.
- Advisor proposals only; numbers in prompts come from Analytics/DB.
- UI work: read `DESIGN.md` first (see `.cursor/rules/frontend-design.mdc`).
- **§24+ documentation obligation:** every checklist item must update relevant docs. From §27+, keep `docs/user-guide.md` aligned when UX/UI/user-facing API changes.
- Do not commit unless the user explicitly requests a commit; run `.cursor/skills/secret-hygiene-check/` before any commit.
- Prefer fakes/mocks for external I/O (`PriceFetcher`, embeddings, LLM).
- Layer 4 under `stages/*/output/` is gitignored except `.gitkeep` — still write the artifacts for the human and next stage.

## Examples

- “Implementa il prossimo item del TODO” → first unchecked, full ICM 01→04, mark done, stop.
- “Fai la sezione 2” → each unchecked item in section 2 with full 01→04, then stop.
