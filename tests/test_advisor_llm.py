"""Tests for Advisor LLM factory (stub without key; mock → AdvisorProposal)."""

from __future__ import annotations

import pytest
from langchain_core.runnables import RunnableLambda
from langchain_openai import ChatOpenAI

from pis.agents.advisor.agent import AdvisorAgent
from pis.agents.advisor.context import AdvisorContext
from pis.agents.advisor.llm import DEFAULT_STUB_PAYLOAD, get_llm
from pis.agents.advisor.schema import AdvisorProposal


class _StubContextBuilder:
    def build(self, portfolio_id: str, *, query_text: str, journal_top_k: int = 3):
        return AdvisorContext(
            portfolio_id=portfolio_id,
            holdings=[{"ticker": "VWCE", "quantity": 10.0}],
            metrics={"sharpe": 1.1, "drawdown": -0.03, "exposures_json": {}},
            similar_journal_entries=[],
        )


def _advise_with_llm(llm) -> AdvisorProposal:
    agent = AdvisorAgent(
        session=None,  # type: ignore[arg-type]
        llm=llm,
        context_builder=_StubContextBuilder(),
    )
    return agent.advise("default", "Should I rebalance?")


def test_get_llm_without_key_returns_stub(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DATABASE_URL", "postgresql+psycopg2://u:p@localhost/db")
    monkeypatch.setenv("LLM_PROVIDER", "stub")
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)

    llm = get_llm()
    proposal = _advise_with_llm(llm)

    assert isinstance(proposal, AdvisorProposal)
    assert proposal.proposal == DEFAULT_STUB_PAYLOAD["proposal"]
    assert proposal.rationale == DEFAULT_STUB_PAYLOAD["rationale"]


def test_get_llm_openai_without_key_falls_back_to_stub(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("DATABASE_URL", "postgresql+psycopg2://u:p@localhost/db")
    monkeypatch.setenv("LLM_PROVIDER", "openai")
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)

    llm = get_llm()
    proposal = _advise_with_llm(llm)

    assert isinstance(proposal, AdvisorProposal)
    assert proposal.proposal == DEFAULT_STUB_PAYLOAD["proposal"]


def test_get_llm_openai_with_key_returns_chat_openai(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("DATABASE_URL", "postgresql+psycopg2://u:p@localhost/db")
    monkeypatch.setenv("LLM_PROVIDER", "openai")
    monkeypatch.setenv("OPENAI_API_KEY", "sk-test")
    monkeypatch.setenv("LLM_MODEL", "gpt-4o-mini")

    llm = get_llm()
    assert isinstance(llm, ChatOpenAI)


def test_mock_llm_yields_valid_advisor_proposal() -> None:
    payload = {
        "proposal": "Hold VWCE; skip new stock buys.",
        "rationale": "Sharpe from context is acceptable.",
        "metric_references": [{"name": "sharpe", "value": 1.1}],
        "confidence": 0.75,
    }
    mock_llm = RunnableLambda(lambda _prompt: __import__("json").dumps(payload))

    proposal = _advise_with_llm(mock_llm)

    assert isinstance(proposal, AdvisorProposal)
    assert proposal.proposal.startswith("Hold VWCE")
    assert proposal.metric_references[0].name == "sharpe"
    assert proposal.confidence == 0.75


def test_get_llm_unsupported_provider_raises(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DATABASE_URL", "postgresql+psycopg2://u:p@localhost/db")
    monkeypatch.setenv("OPENAI_API_KEY", "sk-test")
    with pytest.raises(ValueError, match="unsupported llm provider"):
        get_llm("anthropic")
