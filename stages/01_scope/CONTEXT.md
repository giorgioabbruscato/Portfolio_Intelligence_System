# Stage 01: Scope

## Inputs

### Layer 4 (working - execution-specific)

- (none at start of an item; human edits to prior runs may remain in `output/`)

### Layer 3 (reference - stable)

- [`TODO.md`](../../TODO.md) — next unchecked item or user-named section/item
- [`docs/architecture.md`](../../docs/architecture.md) — philosophy, package map, HITL
- [`docs/schema.md`](../../docs/schema.md) — when the item touches persistence
- [`_config/README.md`](../../_config/README.md) — L3 index
- [`.cursor/rules/core-philosophy.mdc`](../../.cursor/rules/core-philosophy.mdc)

## Process

1. Identify the single TODO target (next `- [ ]` or the item/section the user named).
2. Load architecture (and schema if data-related); note §24+ / §27+ docs obligations if applicable.
3. Write a short scope file: goal, paths to touch under `src/pis/` (or `frontend/`), Verifica line, out-of-scope.

## Outputs

- `scope.md` → `output/`

Must include: TODO quote or section+item id, intended files, Verifica criteria, HITL/no-trade reminder.

## Quality Criteria

- Exactly one TODO item scoped (unless user asked for a whole section — then scope the first unchecked only for this stage run through the orchestrator’s per-item loop).
- No implementation in this stage.
- Paths match repo layout (`src/pis/`, not invented packages).
