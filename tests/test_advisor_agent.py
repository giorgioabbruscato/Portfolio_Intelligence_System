"""Tests for AdvisorAgent.advise with a mock LangChain LLM."""

from pis.agents.advisor.agent import AdvisorAgent, static_json_llm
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
