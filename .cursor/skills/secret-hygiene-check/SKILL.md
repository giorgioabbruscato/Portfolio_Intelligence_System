---
name: secret-hygiene-check
description: >-
  Before commit or PR, verify staging and diffs do not include .env, credentials,
  private keys, or hardcoded API secrets. Use when the user asks to commit,
  open a PR, or review secret hygiene.
---

# Secret hygiene check

## When to use

Before creating a commit or pull request, or when the user asks to audit secrets.

## Steps

1. Run `git status` and `git diff --cached` (and unstaged `git diff` if relevant).
2. **Fail** if any of these appear in staged paths or diff hunks:
   - `.env` (except `.env.example` with placeholders only)
   - `*credentials*`, `*.pem`, private key material (`BEGIN … PRIVATE KEY`)
   - Hardcoded `OPENAI_API_KEY=…`, `sk-…` live keys, DB URLs with real passwords
3. Confirm application code still loads secrets via pydantic-settings / env — no literals.
4. If clean, proceed with the user’s commit/PR instructions. If not, stop and report the offending paths; do not commit secrets.

## Notes

- Prefer `.env.example` for documenting required variables.
- Hooks under `.cursor/hooks/` reinforce this; this skill is the explicit pre-commit review.
