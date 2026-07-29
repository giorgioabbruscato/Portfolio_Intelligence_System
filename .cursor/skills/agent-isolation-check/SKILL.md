---
name: agent-isolation-check
description: >-
  Verify MarketAgent and AnalyticsAgent do not import or call LLM/LangChain.
  Use when touching src/pis/agents/market or analytics, adding isolation tests,
  or when TODO asks for no-LLM regression checks.
---

# Agent isolation check

## Goal

Ensure Market and Analytics stay pure data/calc paths with zero LLM coupling.

## How to verify

1. Inspect imports under `src/pis/agents/market/` and `src/pis/agents/analytics/`.
2. Reject any import of LangChain, OpenAI clients, or other LLM SDKs in those packages.
3. Prefer a regression test that fails if forbidden modules are imported (import-graph assertion or a mock that raises if LLM code is touched).
4. Advisor and Journal may use LLM/embeddings; do not apply this isolation rule to them.
5. Align with TODO verification lines under MarketAgent and AnalyticsAgent (no LLM imports/calls).

## Allowed in Market/Analytics

- SQLAlchemy, Pandas, NumPy, httpx/yfinance (or similar price APIs), stdlib, project `models`/`db`/`config`.

## Forbidden in Market/Analytics

- `langchain*`, OpenAI/Anthropic SDKs, any module whose job is prompt completion or chat.
