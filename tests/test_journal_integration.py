"""End-to-end JournalAgent integration: save + search with PGVector active."""

import pytest
from sqlalchemy import text

from pis.agents.journal.agent import JournalAgent
from pis.db.engine import create_db_engine, create_session_factory
from pis.models.base import Base
from pis.models.journal_entry import EMBEDDING_DIMENSIONS, JournalEntry


def _basis(index: int) -> list[float]:
    vector = [0.0] * EMBEDDING_DIMENSIONS
    vector[index] = 1.0
    return vector


class _FixedEmbeddings:
    def __init__(self, mapping: dict[str, list[float]]) -> None:
        self._mapping = mapping

    @property
    def dimensions(self) -> int:
        return EMBEDDING_DIMENSIONS

    def embed(self, text: str) -> list[float]:
        return self._mapping[text]


@pytest.mark.integration
def test_journal_save_and_search_with_vector_extension() -> None:
    engine = create_db_engine()
    with engine.begin() as conn:
        # Confirm PGVector extension is available (Docker init).
        ext = conn.execute(
            text("SELECT 1 FROM pg_extension WHERE extname = 'vector'")
        ).scalar()
        assert ext is not None
        conn.execute(text("DROP TABLE IF EXISTS journal_entries CASCADE"))

    Base.metadata.create_all(engine, tables=[JournalEntry.__table__])
    factory = create_session_factory(engine)
    session = factory()
    try:
        provider = _FixedEmbeddings(
            {
                "alpha reasoning": _basis(0),
                "beta reasoning": _basis(50),
                "query near alpha": _basis(0),
            }
        )
        agent = JournalAgent(session, embedding_provider=provider)

        alpha = agent.save_entry("Alpha decision", "alpha reasoning")
        agent.save_entry("Beta decision", "beta reasoning")

        hits = agent.search_similar("query near alpha", top_k=2)
        assert len(hits) == 2
        assert hits[0].id == alpha.id
        assert hits[0].decision == "Alpha decision"
    finally:
        session.close()
        with engine.begin() as conn:
            conn.execute(text("DROP TABLE IF EXISTS journal_entries CASCADE"))
        engine.dispose()
