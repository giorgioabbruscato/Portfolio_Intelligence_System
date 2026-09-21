"""Tests for Advisor context retrieval (holdings + metrics + news + journal)."""

from datetime import UTC, date, datetime

import pytest
from sqlalchemy import text

from pis.agents.advisor.context import AdvisorContextBuilder
from pis.agents.journal.agent import JournalAgent
from pis.db.engine import create_db_engine, create_session_factory
from pis.models.asset import Asset
from pis.models.base import Base
from pis.models.enums import AssetType
from pis.models.holding import Holding
from pis.models.journal_entry import EMBEDDING_DIMENSIONS, JournalEntry
from pis.models.metrics_snapshot import MetricsSnapshot
from pis.models.news_item import NewsItem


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


@pytest.fixture
def advisor_ctx_session():
    engine = create_db_engine()
    tables = [
        Asset.__table__,
        Holding.__table__,
        MetricsSnapshot.__table__,
        JournalEntry.__table__,
        NewsItem.__table__,
    ]
    with engine.begin() as conn:
        for table in reversed(tables):
            conn.execute(text(f"DROP TABLE IF EXISTS {table.name} CASCADE"))
    Base.metadata.create_all(engine, tables=tables)
    factory = create_session_factory(engine)
    session = factory()
    try:
        yield session
        session.rollback()
    finally:
        session.close()
        with engine.begin() as conn:
            for table in reversed(tables):
                conn.execute(text(f"DROP TABLE IF EXISTS {table.name} CASCADE"))
        engine.dispose()


@pytest.mark.integration
def test_advisor_context_contains_python_computed_metrics(advisor_ctx_session) -> None:
    asset = Asset(ticker="VWCE", type=AssetType.ETF, currency="EUR", sector="Global")
    advisor_ctx_session.add(asset)
    advisor_ctx_session.flush()
    advisor_ctx_session.add(
        Holding(
            portfolio_id="default",
            asset_id=asset.id,
            quantity=10.0,
            avg_cost=100.0,
        )
    )
    advisor_ctx_session.add(
        MetricsSnapshot(
            time=datetime(2024, 6, 1, tzinfo=UTC),
            portfolio_id="default",
            sharpe=1.25,
            drawdown=-0.04,
            exposures_json={"by_asset": {"VWCE": 1.0}, "by_sector": {"Global": 1.0}},
        )
    )
    advisor_ctx_session.add(
        NewsItem(
            ticker="VWCE",
            title="VWCE AUM hits new high",
            published_at=datetime(2024, 5, 20, 8, 0, tzinfo=UTC),
            source="TestWire",
            url="https://example.com/vwce-aum",
            summary="Inflows continue",
        )
    )
    advisor_ctx_session.commit()

    provider = _FixedEmbeddings(
        {
            "prior hold": _basis(0),
            "advise on portfolio": _basis(0),
        }
    )
    journal = JournalAgent(advisor_ctx_session, embedding_provider=provider)
    journal.save_entry(
        "Hold",
        "prior hold",
        entry_date=date(2024, 5, 1),
        portfolio_id="default",
    )

    context = AdvisorContextBuilder(
        advisor_ctx_session,
        journal_agent=journal,
    ).build("default", query_text="advise on portfolio")

    prompt = context.to_prompt_dict()
    assert prompt["holdings"][0]["ticker"] == "VWCE"
    assert prompt["holdings"][0]["quantity"] == 10.0
    assert prompt["metrics"] is not None
    assert prompt["metrics"]["sharpe"] == pytest.approx(1.25)
    assert prompt["metrics"]["drawdown"] == pytest.approx(-0.04)
    assert prompt["metrics"]["exposures_json"]["by_asset"]["VWCE"] == 1.0
    assert prompt["recent_news"][0]["title"] == "VWCE AUM hits new high"
    assert prompt["recent_news"][0]["ticker"] == "VWCE"
    assert prompt["similar_journal_entries"][0]["decision"] == "Hold"


@pytest.mark.integration
def test_advisor_context_journal_isolated_to_same_portfolio(advisor_ctx_session) -> None:
    """Similar journal hits in Advisor context must not leak other portfolios."""
    provider = _FixedEmbeddings(
        {
            "alice hold": _basis(0),
            "bob hold": _basis(0),
            "legacy hold": _basis(0),
            "advise on portfolio": _basis(0),
        }
    )
    journal = JournalAgent(advisor_ctx_session, embedding_provider=provider)
    journal.save_entry(
        "Hold Alice",
        "alice hold",
        entry_date=date(2024, 5, 1),
        portfolio_id="alice",
    )
    journal.save_entry(
        "Hold Bob",
        "bob hold",
        entry_date=date(2024, 5, 2),
        portfolio_id="bob",
    )
    journal.save_entry(
        "Hold Legacy",
        "legacy hold",
        entry_date=date(2024, 5, 3),
    )

    from pis.agents.advisor.agent import format_advisor_prompt

    context = AdvisorContextBuilder(
        advisor_ctx_session,
        journal_agent=journal,
    ).build("alice", query_text="advise on portfolio")

    prompt = context.to_prompt_dict()
    decisions = [row["decision"] for row in prompt["similar_journal_entries"]]
    assert decisions == ["Hold Alice"]
    text = format_advisor_prompt(context, "advise on portfolio")
    assert "Hold Alice" in text
    assert "Hold Bob" not in text
    assert "Hold Legacy" not in text
