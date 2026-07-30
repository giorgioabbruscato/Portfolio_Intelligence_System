"""Integration tests for JournalEntry ORM model."""

from datetime import date

import pytest

from pis.db.engine import create_db_engine, create_session_factory
from pis.models.base import Base
from pis.models.journal_entry import EMBEDDING_DIMENSIONS, JournalEntry


@pytest.fixture
def journal_session():
    engine = create_db_engine()
    Base.metadata.create_all(engine, tables=[JournalEntry.__table__])
    factory = create_session_factory(engine)
    session = factory()
    try:
        yield session
        session.rollback()
    finally:
        session.close()
        JournalEntry.__table__.drop(engine, checkfirst=True)
        engine.dispose()


@pytest.mark.integration
def test_journal_entry_insert_fake_vector_and_select_by_id(journal_session) -> None:
    fake_embedding = [0.0] * EMBEDDING_DIMENSIONS
    fake_embedding[0] = 1.0

    entry = JournalEntry(
        date=date(2024, 6, 1),
        decision="Hold VWCE",
        reasoning_text="Volatility within band; no rebalance needed.",
        embedding=fake_embedding,
        outcome_json=None,
    )
    journal_session.add(entry)
    journal_session.commit()

    found = journal_session.get(JournalEntry, entry.id)
    assert found is not None
    assert found.id == entry.id
    assert found.decision == "Hold VWCE"
    assert found.reasoning_text.startswith("Volatility")
    assert found.date == date(2024, 6, 1)
    assert found.outcome_json is None
    assert len(found.embedding) == EMBEDDING_DIMENSIONS
    assert found.embedding[0] == pytest.approx(1.0)
