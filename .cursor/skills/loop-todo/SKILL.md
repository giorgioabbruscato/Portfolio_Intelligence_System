---
name: loop-todo
description: >-
  Protocol for autonomous /loop ticks over TODO.md: one item per tick via
  implement-todo-item (full ICM stages 01→04), verify-change after each,
  explicit stop conditions. Use when the user invokes /loop on the backlog,
  asks for an autonomous TODO loop, or wants recurring MVP progress until
  the queue is empty.
---

# Loop TODO

## Goal

Drive repeated, safe progress on `TODO.md` with Cursor `/loop`, using machine-checkable stop conditions, ICM stage artifacts, and PIS guardrails.

## When to use

- User runs `/loop …` against the TODO backlog.
- User asks for an autonomous or recurring loop on unchecked items / a named section.

## Per-tick protocol

1. Read `.cursor/skills/implement-todo-item/` and apply it to the **next** unchecked item in the target (whole file, or the section the user named). **One item = full ICM 01→04** (scope → implement → verify → docs), writing `stages/*/output/` artifacts. One item per tick unless the user asked for a whole section in a single run.
2. Stage 03 uses `.cursor/skills/verify-change/` (including `verification.md`) before any `- [x]`.
3. Briefly report: item done or failed, gate result, ICM outputs written, whether the next tick should continue.
4. Do not start the next unchecked item in the same tick unless the user asked for a full section (then finish that section’s items, each with full 01→04).

## Stop conditions

Stop the loop (kill sleeper/watcher; do not arm another wake) when any of these hold:

- **Queue empty**: no `- [ ]` left in the target (file or named section).
- **Repeated Verifica failure**: the same item’s Verifica / `verify_gate.sh` failed on **two consecutive ticks**.
- **Human required**: HITL decision, trade/execution request, secrets / `.env`, or schema/product ambiguity that needs a human choice.
- **User stop**: user asks to stop or cancel the loop.

On stop, say why and what was left unfinished.

## Guardrails

- No automatic trade execution; Advisor remains proposal-only.
- Do not commit unless the user explicitly asked; then use `secret-hygiene-check`.
- Integration ticks need Docker DB already up (`docker compose up -d`).
- Market/Analytics: no LLM/LangChain (enforced via verify-change / isolation).
- **§24+:** do not mark `- [x]` without updating relevant documentation (see `TODO.md` intro / `verify-change`).
- `/loop` is local-only; if the machine or Cursor session stops, the loop stops.
- Routing: [`CONTEXT.md`](../../../CONTEXT.md).

## Ready-to-paste `/loop` prompts

Fixed interval (recommended ~10m for medium items):

```text
/loop 10m Follow .cursor/skills/loop-todo/. Next unchecked in TODO.md via implement-todo-item (ICM stages 01→04), then verify-change. Stop when no unchecked left, same Verifica fails twice, or human decision needed. Do not commit.
```

Named section:

```text
/loop 10m Follow .cursor/skills/loop-todo/ on TODO.md section 12 only. One item per tick (ICM 01→04); verify-change before mark. Stop when section has no unchecked, two consecutive gate failures, or HITL/secrets ambiguity.
```

Dynamic (agent self-paces):

```text
/loop Follow .cursor/skills/loop-todo/. Advance TODO.md one item at a time through ICM stages with verify-change. Self-pace between ticks; stop on empty queue, two consecutive Verifica failures, or human-required decisions. Do not commit.
```
