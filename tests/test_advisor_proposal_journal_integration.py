"""Integration: advise+persist stores proposed status on journal_entries."""

from datetime import date

import pytest
from sqlalchemy import text

from pis.agents.advisor.agent import AdvisorAgent, static_json_llm
from pis.agents.advisor.context import AdvisorContext
from pis.agents.journal.agent import JournalAgent
from pis.db.engine import create_db_engine, create_session_factory
from pis.models.base import Base
from pis.models.enums import DecisionStatus
from pis.models.journal_entry import EMBEDDING_DIMENSIONS, JournalEntry


class _StubContextBuilder:
    def build(self, portfolio_id: str, *, query_text: str, journal_top_k: int = 3):
        return AdvisorContext(
            portfolio_id=portfolio_id,
            holdings=[{"ticker": "VWCE", "quantity": 10.0}],
            metrics={"sharpe": 1.25, "drawdown": -0.04, "exposures_json": {}},
            similar_journal_entries=[],
        )


class _MockEmbeddingProvider:
    @property
    def dimensions(self) -> int:
        return EMBEDDING_DIMENSIONS

    def embed(self, text: str) -> list[float]:
        vector = [0.0] * EMBEDDING_DIMENSIONS
        vector[0] = 0.42
        return vector


@pytest.fixture
def journal_session():
    engine = create_db_engine()
    with engine.begin() as conn:
        conn.execute(text("DROP TABLE IF EXISTS journal_entries CASCADE"))
    Base.metadata.create_all(engine, tables=[JournalEntry.__table__])
    factory = create_session_factory(engine)
    session = factory()
    try:
        yield session
        session.rollback()
    finally:
        session.close()
        with engine.begin() as conn:
            conn.execute(text("DROP TABLE IF EXISTS journal_entries CASCADE"))
        engine.dispose()


@pytest.mark.integration
def test_advise_persist_entry_has_status_proposed(journal_session) -> None:
    payload = {
        "proposal": "Maintain allocation",
        "rationale": "Drawdown within band per Analytics.",
        "metric_references": [{"name": "drawdown", "value": -0.04}],
        "confidence": 0.7,
    }
    journal = JournalAgent(journal_session, embedding_provider=_MockEmbeddingProvider())
    agent = AdvisorAgent(
        journal_session,
        llm=static_json_llm(payload),
        context_builder=_StubContextBuilder(),
        journal_agent=journal,
    )

    proposal = agent.advise("default", "Should I sell?", persist=True)

    assert proposal.proposal == "Maintain allocation"
    entry = agent.last_journal_entry
    assert entry is not None
    loaded = journal_session.get(JournalEntry, entry.id)
    assert loaded is not None
    assert loaded.status is DecisionStatus.PROPOSED
    assert loaded.status.value == "proposed"
    assert loaded.proposal_json is not None
    assert loaded.proposal_json["proposal"] == "Maintain allocation"
    assert loaded.proposal_json["metric_references"][0]["name"] == "drawdown"
    assert loaded.date == date.today()
