# Stage 02: Implement

## Inputs

### Layer 4 (working - execution-specific)

- [`../01_scope/output/scope.md`](../01_scope/output/scope.md) — required; respect human edits

### Layer 3 (reference - stable)

- Scope-named docs from [`_config/README.md`](../../_config/README.md) (`docs/agents.md`, `docs/api.md`, `docs/configuration.md` as relevant)
- [`.cursor/rules/coding-standards.mdc`](../../.cursor/rules/coding-standards.mdc)
- [`.cursor/rules/security.mdc`](../../.cursor/rules/security.mdc)
- UI only: [`DESIGN.md`](../../DESIGN.md) + [`.cursor/rules/frontend-design.mdc`](../../.cursor/rules/frontend-design.mdc)

## Process

1. Follow **Schema → Code → Test → Integration** for the scoped item only under `src/pis/` (or `frontend/` for UI).
2. Prefer protocols/fakes for external I/O; Market/Analytics must not import LLM/LangChain.
3. Record what changed and which tests were added or run in the implementation note.

## Outputs

- `implementation.md` → `output/`

Must include: files touched, tests added/updated, notes for Verifica, any open risk for stage 03.

## Quality Criteria

- Stays within `scope.md`; no drive-by refactors.
- No trade execution paths; Advisor remains proposal-only.
- Numbers computed in Python, not by an LLM.
