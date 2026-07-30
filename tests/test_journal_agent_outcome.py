"""Integration tests for JournalAgent.update_outcome."""

import pytest
from sqlalchemy import text

from pis.agents.journal.agent import JournalAgent
from pis.agents.journal.embeddings import FakeEmbeddingProvider
from pis.db.engine import create_db_engine, create_session_factory
from pis.models.base import Base
from pis.models.enums import DecisionStatus
from pis.models.journal_entry import JournalEntry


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
def test_update_outcome_persists_new_json(journal_session) -> None:
    agent = JournalAgent(journal_session, embedding_provider=FakeEmbeddingProvider())
    entry = agent.save_entry(
        decision="Hold VWCE",
        reasoning_text="Stay the course",
        outcome_json=None,
        status=DecisionStatus.ACCEPTED,
    )

    updated = agent.update_outcome(
        entry.id,
        {"status": "confirmed", "result": "no_trade"},
    )
    reloaded = journal_session.get(JournalEntry, entry.id)

    assert updated.outcome_json == {"status": "confirmed", "result": "no_trade"}
    assert updated.status is DecisionStatus.OUTCOME_RECORDED
    assert reloaded is not None
    assert reloaded.outcome_json == {"status": "confirmed", "result": "no_trade"}
    assert reloaded.status is DecisionStatus.OUTCOME_RECORDED
