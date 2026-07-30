"""Tests for AdvisorProposal Pydantic schema validation."""

import pytest
from pydantic import ValidationError

from pis.agents.advisor.schema import AdvisorProposal, MetricReference


def test_advisor_proposal_validates_example_payload() -> None:
    payload = {
        "proposal": "Hold current ETF allocation; defer stock adds until drawdown eases.",
        "rationale": "Sharpe remains acceptable and sector exposure is balanced.",
        "metric_references": [
            {"name": "sharpe", "value": 1.1},
            {"name": "drawdown", "value": -0.03},
            {
                "name": "exposures",
                "value": {"by_asset": {"VWCE": 0.6, "AAPL": 0.4}},
            },
        ],
        "confidence": 0.72,
    }
    proposal = AdvisorProposal.model_validate(payload)
    assert proposal.proposal.startswith("Hold")
    assert proposal.metric_references[0] == MetricReference(name="sharpe", value=1.1)
    assert proposal.confidence == pytest.approx(0.72)


def test_advisor_proposal_rejects_empty_proposal() -> None:
    with pytest.raises(ValidationError):
        AdvisorProposal(proposal="", rationale="x", metric_references=[])


def test_advisor_proposal_rejects_confidence_out_of_range() -> None:
    with pytest.raises(ValidationError):
        AdvisorProposal(
            proposal="Rebalance",
            rationale="Concentrated tech",
            confidence=1.5,
        )
