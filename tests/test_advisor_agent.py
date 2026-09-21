"""Tests for AdvisorAgent.advise with a mock LangChain LLM."""

import json

import pytest
from langchain_core.runnables import RunnableLambda

from pis.agents.advisor.agent import (
    AdvisorAgent,
    AdvisorJsonParseError,
    AdvisorProposalValidationError,
    parse_advisor_proposal,
    static_json_llm,
    strip_json_fence,
)
from pis.agents.advisor.context import AdvisorContext
from pis.agents.advisor.schema import AdvisorProposal


class _StubContextBuilder:
    def build(self, portfolio_id: str, *, query_text: str, journal_top_k: int = 3):
        return AdvisorContext(
            portfolio_id=portfolio_id,
            holdings=[{"ticker": "VWCE", "quantity": 10.0}],
            metrics={
                "sharpe": 1.1,
                "drawdown": -0.03,
                "exposures_json": {"by_asset": {"VWCE": 1.0}},
            },
            similar_journal_entries=[],
        )


def test_advise_with_mock_llm_returns_schema_conformant_proposal() -> None:
    payload = {
        "proposal": "Maintain VWCE overweight; no new stock buys.",
        "rationale": "Sharpe and drawdown from context remain acceptable.",
        "metric_references": [
            {"name": "sharpe", "value": 1.1},
            {"name": "drawdown", "value": -0.03},
        ],
        "confidence": 0.8,
    }
    agent = AdvisorAgent(
        session=None,  # type: ignore[arg-type]
        llm=static_json_llm(payload),
        context_builder=_StubContextBuilder(),
    )

    proposal = agent.advise("default", "Should I rebalance?")

    assert isinstance(proposal, AdvisorProposal)
    assert proposal.proposal.startswith("Maintain")
    assert proposal.metric_references[0].name == "sharpe"
    assert proposal.metric_references[0].value == 1.1
    assert proposal.confidence == 0.8


_VALID_PAYLOAD = {
    "proposal": "Maintain VWCE overweight; no new stock buys.",
    "rationale": "Sharpe and drawdown from context remain acceptable.",
    "metric_references": [{"name": "sharpe", "value": 1.1}],
    "confidence": 0.8,
}


def test_strip_json_fence_unwraps_markdown() -> None:
    inner = json.dumps(_VALID_PAYLOAD)
    assert strip_json_fence(f"```json\n{inner}\n```") == inner
    assert strip_json_fence(f"```\n{inner}\n```") == inner
    assert strip_json_fence(inner) == inner


def test_parse_advisor_proposal_accepts_fenced_json() -> None:
    fenced = "```json\n" + json.dumps(_VALID_PAYLOAD) + "\n```"
    proposal = parse_advisor_proposal(fenced)
    assert proposal.proposal.startswith("Maintain")
    assert proposal.confidence == 0.8


def test_parse_advisor_proposal_accepts_dict() -> None:
    proposal = parse_advisor_proposal(_VALID_PAYLOAD)
    assert isinstance(proposal, AdvisorProposal)
    assert proposal.rationale.startswith("Sharpe")


def test_parse_malformed_text_raises_json_parse_error() -> None:
    with pytest.raises(AdvisorJsonParseError, match="not valid JSON"):
        parse_advisor_proposal("this is not json")


def test_parse_schema_invalid_json_raises_validation_error() -> None:
    with pytest.raises(AdvisorProposalValidationError, match="validation failed"):
        parse_advisor_proposal(json.dumps({"proposal": "", "rationale": "x"}))


def test_advise_fenced_llm_output_returns_proposal() -> None:
    fenced = "```JSON\n" + json.dumps(_VALID_PAYLOAD) + "\n```"
    agent = AdvisorAgent(
        session=None,  # type: ignore[arg-type]
        llm=RunnableLambda(lambda _prompt: fenced),
        context_builder=_StubContextBuilder(),
    )
    proposal = agent.advise("default", "Should I rebalance?")
    assert isinstance(proposal, AdvisorProposal)
    assert proposal.proposal.startswith("Maintain")


def test_advise_malformed_llm_text_raises_parse_error_not_validation() -> None:
    agent = AdvisorAgent(
        session=None,  # type: ignore[arg-type]
        llm=RunnableLambda(lambda _prompt: "Sure, here is advice without JSON."),
        context_builder=_StubContextBuilder(),
    )
    with pytest.raises(AdvisorJsonParseError):
        agent.advise("default", "Should I rebalance?")


def test_advise_invalid_schema_json_raises_typed_error() -> None:
    agent = AdvisorAgent(
        session=None,  # type: ignore[arg-type]
        llm=RunnableLambda(lambda _prompt: json.dumps({"hello": "world"})),
        context_builder=_StubContextBuilder(),
    )
    with pytest.raises(AdvisorProposalValidationError):
        agent.advise("default", "Should I rebalance?")
