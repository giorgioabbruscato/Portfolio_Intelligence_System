"""Verifica §15: Advisor advise+persist → journal_entries.status = proposed."""

from datetime import date
from unittest.mock import MagicMock

import pytest
from langchain_core.runnables import RunnableLambda
from sqlalchemy.orm import Session

from pis.agents.advisor.agent import (
    AdvisorAgent,
    AdvisorJsonParseError,
    static_json_llm,
)
from pis.agents.advisor.context import AdvisorContext
from pis.agents.advisor.schema import AdvisorProposal
from pis.models.enums import DecisionStatus
from pis.models.journal_entry import JournalEntry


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


def test_advise_persist_writes_proposed_journal_entry() -> None:
    """After advise+persist, journal entry has status ``proposed`` + proposal_json."""
    payload = {
        "proposal": "Hold VWCE",
        "rationale": "Sharpe from Analytics remains acceptable.",
        "metric_references": [
            {"name": "sharpe", "value": 1.1},
            {"name": "drawdown", "value": -0.03},
        ],
        "confidence": 0.8,
    }
    saved = JournalEntry(
        id=7,
        date=date(2026, 7, 30),
        decision="Hold VWCE",
        reasoning_text=payload["rationale"],
        embedding=[0.0] * 8,  # placeholder; not read by assertions
        outcome_json=None,
        status=DecisionStatus.PROPOSED,
        proposal_json=payload,
    )
    journal = MagicMock()
    journal.save_entry.return_value = saved

    agent = AdvisorAgent(
        session=MagicMock(spec=Session),
        llm=static_json_llm(payload),
        context_builder=_StubContextBuilder(),
        journal_agent=journal,
    )

    proposal = agent.advise("default", "Rebalance?", persist=True)

    assert isinstance(proposal, AdvisorProposal)
    journal.save_entry.assert_called_once()
    kwargs = journal.save_entry.call_args.kwargs
    assert kwargs["status"] is DecisionStatus.PROPOSED
    assert kwargs["decision"] == "Hold VWCE"
    assert kwargs["reasoning_text"] == payload["rationale"]
    assert kwargs["proposal_json"]["proposal"] == "Hold VWCE"
    assert kwargs["proposal_json"]["metric_references"][0]["name"] == "sharpe"
    assert kwargs["proposal_json"]["metric_references"][0]["value"] == 1.1
    assert kwargs["portfolio_id"] == "default"
    assert agent.last_journal_entry is saved
    assert agent.last_journal_entry.status is DecisionStatus.PROPOSED
    assert agent.last_journal_entry.status.value == "proposed"


def test_advise_without_persist_does_not_write_journal() -> None:
    journal = MagicMock()
    agent = AdvisorAgent(
        session=MagicMock(spec=Session),
        llm=static_json_llm(
            {
                "proposal": "Hold",
                "rationale": "ok",
                "metric_references": [],
                "confidence": 0.5,
            }
        ),
        context_builder=_StubContextBuilder(),
        journal_agent=journal,
    )

    agent.advise("default", "q")

    journal.save_entry.assert_not_called()
    assert agent.last_journal_entry is None


def test_advise_malformed_llm_does_not_persist_journal() -> None:
    journal = MagicMock()
    agent = AdvisorAgent(
        session=MagicMock(spec=Session),
        llm=RunnableLambda(lambda _prompt: "not json"),
        context_builder=_StubContextBuilder(),
        journal_agent=journal,
    )
    with pytest.raises(AdvisorJsonParseError):
        agent.advise("default", "q", persist=True)
    journal.save_entry.assert_not_called()
    assert agent.last_journal_entry is None
