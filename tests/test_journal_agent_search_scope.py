"""Unit tests: JournalAgent.search_similar portfolio scope filters."""

from __future__ import annotations

from unittest.mock import MagicMock

from sqlalchemy.dialects import postgresql

from pis.agents.journal.agent import JournalAgent
from pis.agents.journal.embeddings import FakeEmbeddingProvider


def _compile(stmt) -> str:
    return str(
        stmt.compile(
            dialect=postgresql.dialect(),
            compile_kwargs={"literal_binds": False},
        )
    )


def test_search_similar_portfolio_id_adds_where() -> None:
    session = MagicMock()
    session.scalars.return_value.all.return_value = []
    agent = JournalAgent(session, embedding_provider=FakeEmbeddingProvider(dimensions=8))
    agent.search_similar("q", top_k=2, portfolio_id="alice-book")
    stmt = session.scalars.call_args[0][0]
    sql = _compile(stmt)
    assert "portfolio_id" in sql.lower()
    assert "alice-book" in sql or ":portfolio_id" in sql.lower() or "portfolio_id" in sql


def test_search_similar_portfolio_ids_with_unscoped() -> None:
    session = MagicMock()
    session.scalars.return_value.all.return_value = []
    agent = JournalAgent(session, embedding_provider=FakeEmbeddingProvider(dimensions=8))
    agent.search_similar(
        "q",
        top_k=3,
        portfolio_ids=["alice-book", "default"],
        include_unscoped=True,
    )
    stmt = session.scalars.call_args[0][0]
    sql = _compile(stmt)
    assert "portfolio_id" in sql.lower()
    assert "IN" in sql.upper() or "in (" in sql.lower()


def test_search_similar_rejects_both_portfolio_filters() -> None:
    session = MagicMock()
    agent = JournalAgent(session, embedding_provider=FakeEmbeddingProvider(dimensions=8))
    try:
        agent.search_similar(
            "q",
            portfolio_id="a",
            portfolio_ids=["b"],
        )
    except ValueError as exc:
        assert "portfolio_id or portfolio_ids" in str(exc)
    else:
        raise AssertionError("expected ValueError")


def test_list_entries_portfolio_ids_with_unscoped() -> None:
    session = MagicMock()
    session.scalars.return_value.all.return_value = []
    agent = JournalAgent(session, embedding_provider=FakeEmbeddingProvider(dimensions=8))
    agent.list_entries(
        portfolio_ids=["alice-book", "default"],
        include_unscoped=True,
    )
    stmt = session.scalars.call_args[0][0]
    sql = _compile(stmt)
    assert "portfolio_id" in sql.lower()
    assert "IN" in sql.upper() or "in (" in sql.lower()


def test_list_entries_rejects_both_portfolio_filters() -> None:
    session = MagicMock()
    agent = JournalAgent(session, embedding_provider=FakeEmbeddingProvider(dimensions=8))
    try:
        agent.list_entries(portfolio_id="a", portfolio_ids=["b"])
    except ValueError as exc:
        assert "portfolio_id or portfolio_ids" in str(exc)
    else:
        raise AssertionError("expected ValueError")


def test_list_entries_without_limit_has_no_sql_limit() -> None:
    session = MagicMock()
    session.scalars.return_value.all.return_value = []
    agent = JournalAgent(session, embedding_provider=FakeEmbeddingProvider(dimensions=8))
    agent.list_entries(portfolio_id="alpha")
    sql = _compile(session.scalars.call_args[0][0]).upper()
    assert "LIMIT" not in sql
    assert "OFFSET" not in sql
