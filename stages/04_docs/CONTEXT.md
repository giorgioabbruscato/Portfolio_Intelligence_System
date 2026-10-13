# Stage 04: Docs

## Inputs

### Layer 4 (working - execution-specific)

- [`../01_scope/output/scope.md`](../01_scope/output/scope.md)
- [`../02_implement/output/implementation.md`](../02_implement/output/implementation.md)
- [`../03_verify/output/verification.md`](../03_verify/output/verification.md) — must be pass before marking TODO

### Layer 3 (reference - stable)

- [`docs/README.md`](../../docs/README.md) hub
- Relevant `docs/*.md`, root README / `README_SETUP.md`, `.env.example` if knobs changed
- [`TODO.md`](../../TODO.md) intro §24+ / §27+ rules

## Process

1. If §24+ (or any behavior/API/schema/config change that requires docs): update matching product docs.
2. From §27+: also align `docs/user-guide.md` for UX/UI/user-facing API changes.
3. List every doc file touched in `docs-changelog.md`.
4. Only then may the orchestrator mark the TODO item `- [x]` (after stage 03 pass).

## Outputs

- `docs-changelog.md` → `output/`

Must include: docs files updated (or explicit “N/A — pre-§24 / no docs surface”), confirmation that code and docs agree.

## Quality Criteria

- §24+ without docs when surface changed → do not mark done.
- §27+ user-facing without `user-guide.md` → do not mark done.
- No inventing trade/execution features in docs.
