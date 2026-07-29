"""Integration tests for JournalAgent.search_similar."""

import pytest
from sqlalchemy import text

from pis.agents.journal.agent import JournalAgent
from pis.db.engine import create_db_engine, create_session_factory
from pis.models.base import Base
from pis.models.journal_entry import EMBEDDING_DIMENSIONS, JournalEntry


def _one_hot(index: int) -> list[float]:
    vector = [0.0] * EMBEDDING_DIMENSIONS
    vector[index] = 1.0
    return vector


class _MappedEmbeddingProvider:
    """Returns predefined vectors so similarity ranking is controllable."""

    def __init__(self, mapping: dict[str, list[float]]) -> None:
        self._mapping = mapping

    @property
    def dimensions(self) -> int:
        return EMBEDDING_DIMENSIONS

    def embed(self, text: str) -> list[float]:
        try:
            return self._mapping[text]
        except KeyError as exc:
            raise KeyError(f"no embedding mapped for text: {text!r}") from exc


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
def test_search_similar_returns_nearest_entry(journal_session) -> None:
    provider = _MappedEmbeddingProvider(
        {
            "hold etf reasoning": _one_hot(0),
            "buy stock reasoning": _one_hot(100),
            "query about holding etf": _one_hot(0),
        }
    )
    agent = JournalAgent(journal_session, embedding_provider=provider)

    hold = agent.save_entry("Hold VWCE", "hold etf reasoning")
    buy = agent.save_entry("Buy AAPL", "buy stock reasoning")

    results = agent.search_similar("query about holding etf", top_k=1)

    assert len(results) == 1
    assert results[0].id == hold.id
    assert results[0].id != buy.id
    assert results[0].decision == "Hold VWCE"
