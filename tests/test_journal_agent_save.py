"""Integration tests for JournalAgent.save_entry."""

import pytest
from sqlalchemy import text

from pis.agents.journal.agent import JournalAgent
from pis.db.engine import create_db_engine, create_session_factory
from pis.models.base import Base
from pis.models.journal_entry import EMBEDDING_DIMENSIONS, JournalEntry


class _MockEmbeddingProvider:
    def __init__(self) -> None:
        self.calls: list[str] = []

    @property
    def dimensions(self) -> int:
        return EMBEDDING_DIMENSIONS

    def embed(self, text: str) -> list[float]:
        self.calls.append(text)
        vector = [0.0] * EMBEDDING_DIMENSIONS
        vector[0] = 0.5
        vector[1] = -0.25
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
def test_save_entry_persists_non_null_embedding(journal_session) -> None:
    provider = _MockEmbeddingProvider()
    agent = JournalAgent(journal_session, embedding_provider=provider)

    entry = agent.save_entry(
        decision="Hold VWCE",
        reasoning_text="Volatility within band; no rebalance.",
        outcome_json={"status": "pending"},
    )

    assert entry.id is not None
    assert provider.calls == ["Volatility within band; no rebalance."]
    loaded = journal_session.get(JournalEntry, entry.id)
    assert loaded is not None
    assert loaded.embedding is not None
    assert len(loaded.embedding) == EMBEDDING_DIMENSIONS
    assert loaded.embedding[0] == pytest.approx(0.5)
    assert loaded.outcome_json == {"status": "pending"}
