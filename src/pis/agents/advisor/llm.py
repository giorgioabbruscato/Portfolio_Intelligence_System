"""LLM factory for AdvisorAgent: OpenAI chat or static JSON stub."""

from __future__ import annotations

from typing import Any

from langchain_core.runnables import Runnable

from pis.agents.advisor.agent import static_json_llm

DEFAULT_STUB_PAYLOAD: dict[str, Any] = {
    "proposal": "No live LLM configured; review metrics manually.",
    "rationale": "Placeholder Advisor response.",
    "metric_references": [],
    "confidence": 0.0,
}


def get_llm(
    provider: str | None = None,
    *,
    stub_payload: dict[str, Any] | None = None,
) -> Runnable:
    """Build a LangChain chat Runnable from settings or an explicit provider name.

    Supported: ``stub`` (default, no API key) | ``openai`` (needs ``OPENAI_API_KEY``).
    Missing/empty key always yields ``static_json_llm`` (safe local default).
    """
    from pis.config import get_settings

    settings = get_settings()
    name = (provider or settings.llm_provider or "stub").lower().strip()
    api_key = (settings.openai_api_key or "").strip()
    payload = DEFAULT_STUB_PAYLOAD if stub_payload is None else stub_payload

    if name in ("stub", ""):
        return static_json_llm(payload)

    if name == "openai":
        if not api_key:
            return static_json_llm(payload)
        from langchain_openai import ChatOpenAI

        # JSON mode: constrain the chat model to a JSON object so parse is
        # fail-closed on schema, not on markdown/prose (fence stripping remains).
        return ChatOpenAI(
            model=settings.llm_model,
            api_key=api_key,
            model_kwargs={"response_format": {"type": "json_object"}},
        )

    raise ValueError(f"unsupported llm provider: {name!r}")
