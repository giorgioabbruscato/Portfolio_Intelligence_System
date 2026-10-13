# Stage 03: Verify

## Inputs

### Layer 4 (working - execution-specific)

- [`../01_scope/output/scope.md`](../01_scope/output/scope.md)
- [`../02_implement/output/implementation.md`](../02_implement/output/implementation.md)

### Layer 3 (reference - stable)

- Item **Verifica** line in [`TODO.md`](../../TODO.md)
- Skill [`.cursor/skills/verify-change/SKILL.md`](../../.cursor/skills/verify-change/SKILL.md)
- Gate: `scripts/verify_gate.sh`

## Process

1. Run the item’s Verifica (test or documented check).
2. Follow `verify-change`: `bash scripts/verify_gate.sh`, and `VERIFY_INTEGRATION=1` when DB is required.
3. If market/analytics trees changed, ensure isolation check passes.
4. Write pass/fail evidence into `verification.md`. Fail closed — do not mark TODO done here.

## Outputs

- `verification.md` → `output/`

Must include: Verifica result, gate command(s) and exit status, isolation/docs notes, pass or fail.

## Quality Criteria

- Non-zero gate or unmet Verifica → fail; do not proceed to mark `- [x]`.
- Ambiguous HITL / secrets / trade → stop for human.
