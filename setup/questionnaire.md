# Setup questionnaire (human)

Complete before asking an agent to run the TODO / ICM loop. Answers live with the human — do not paste secrets into chat.

## Environment

- [ ] `.env` created from `.env.example` (never commit `.env`)
- [ ] `pip install -e ".[dev]"` succeeded
- [ ] `docker compose up -d db` healthy (or `make up` full stack) if integration / DB work
- [ ] `PIS_API_KEY` / LLM keys only if needed (unit tests use stub/fake)

## Scope for this session

- [ ] Target: next unchecked in `TODO.md`, or section name: _______________
- [ ] Human review wanted between ICM stages? (yes / no)
- [ ] Commit expected? (only if you will explicitly ask)

## Guardrails reminder

- No automatic trade execution
- Numbers from Python (Analytics), not from the LLM
- Agent entry: [`AGENTS.md`](../AGENTS.md) → [`CONTEXT.md`](../CONTEXT.md)
