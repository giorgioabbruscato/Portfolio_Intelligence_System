"""Integration tests for JournalAgent.list_entries timeline filters."""

from datetime import date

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
def test_list_entries_ordered_and_status_filter(journal_session) -> None:
    agent = JournalAgent(journal_session, embedding_provider=FakeEmbeddingProvider())
    agent.save_entry(
        "Older accepted",
        "old",
        entry_date=date(2024, 7, 1),
        status=DecisionStatus.ACCEPTED,
        portfolio_id="default",
    )
    agent.save_entry(
        "Rejected mid",
        "mid",
        entry_date=date(2024, 7, 2),
        status=DecisionStatus.REJECTED,
        portfolio_id="default",
    )
    agent.save_entry(
        "Newest accepted",
        "new",
        entry_date=date(2024, 7, 3),
        status=DecisionStatus.ACCEPTED,
        portfolio_id="alpha",
    )

    all_rows = agent.list_entries()
    assert [r.decision for r in all_rows] == [
        "Newest accepted",
        "Rejected mid",
        "Older accepted",
    ]

    accepted = agent.list_entries(status=DecisionStatus.ACCEPTED)
    assert [r.decision for r in accepted] == ["Newest accepted", "Older accepted"]
    assert all(r.status is DecisionStatus.ACCEPTED for r in accepted)

    alpha = agent.list_entries(portfolio_id="alpha")
    assert [r.decision for r in alpha] == ["Newest accepted"]

    ranged = agent.list_entries(start=date(2024, 7, 2), end=date(2024, 7, 3))
    assert [r.decision for r in ranged] == ["Newest accepted", "Rejected mid"]
