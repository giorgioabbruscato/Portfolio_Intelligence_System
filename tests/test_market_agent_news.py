"""Integration tests for MarketAgent news headline persistence."""

from datetime import UTC, datetime

import pytest
from sqlalchemy import func, select, text

from pis.agents.market.agent import MarketAgent
from pis.agents.market.news_fetcher import FakeNewsFetcher, NewsHeadline
from pis.db.engine import create_db_engine, create_session_factory
from pis.models.asset import Asset
from pis.models.base import Base
from pis.models.enums import AssetType
from pis.models.holding import Holding
from pis.models.news_item import NewsItem
from pis.models.portfolio import DEFAULT_PORTFOLIO_ID, Portfolio
from pis.models.user import User


@pytest.fixture
def news_session():
    engine = create_db_engine()
    with engine.begin() as conn:
        conn.execute(text("DROP TABLE IF EXISTS news_items CASCADE"))
        conn.execute(text("DROP TABLE IF EXISTS holdings CASCADE"))
        conn.execute(text("DROP TABLE IF EXISTS portfolios CASCADE"))
        conn.execute(text("DROP TABLE IF EXISTS audit_log CASCADE"))
        conn.execute(text("DROP TABLE IF EXISTS users CASCADE"))
        conn.execute(text("DROP TABLE IF EXISTS assets CASCADE"))
    Base.metadata.create_all(
        engine,
        tables=[
            User.__table__,
            Portfolio.__table__,
            Asset.__table__,
            Holding.__table__,
            NewsItem.__table__,
        ],
    )
    factory = create_session_factory(engine)
    session = factory()
    session.add(
        Portfolio(
            id=DEFAULT_PORTFOLIO_ID,
            name="Default",
            base_currency="USD",
            cash_balance=0.0,
        )
    )
    session.commit()
    try:
        yield session
        session.rollback()
    finally:
        session.close()
        with engine.begin() as conn:
            conn.execute(text("DROP TABLE IF EXISTS news_items CASCADE"))
            conn.execute(text("DROP TABLE IF EXISTS holdings CASCADE"))
            conn.execute(text("DROP TABLE IF EXISTS portfolios CASCADE"))
            conn.execute(text("DROP TABLE IF EXISTS audit_log CASCADE"))
            conn.execute(text("DROP TABLE IF EXISTS users CASCADE"))
            conn.execute(text("DROP TABLE IF EXISTS assets CASCADE"))
        engine.dispose()


@pytest.mark.integration
def test_fetch_and_store_news_persists_rows(news_session) -> None:
    headlines = [
        NewsHeadline(
            ticker="AAPL",
            title="Apple reports strong quarter",
            published_at=datetime(2024, 6, 1, 12, 0, tzinfo=UTC),
            source="TestWire",
            url="https://example.com/aapl-1",
            summary="Revenue up",
        ),
        NewsHeadline(
            ticker="AAPL",
            title="New product lineup teased",
            published_at=datetime(2024, 6, 2, 9, 0, tzinfo=UTC),
            source="TestWire",
            url="https://example.com/aapl-2",
        ),
        NewsHeadline(
            ticker="MSFT",
            title="Ignored other ticker",
            published_at=datetime(2024, 6, 1, tzinfo=UTC),
        ),
    ]
    agent = MarketAgent(
        news_session,
        news_fetcher=FakeNewsFetcher(headlines=headlines),
    )

    stored = agent.fetch_and_store_news("aapl", limit=10)

    assert len(stored) == 2
    assert all(row.ticker == "AAPL" for row in stored)
    count = news_session.scalar(
        select(func.count()).select_from(NewsItem).where(NewsItem.ticker == "AAPL")
    )
    assert count == 2
    titles = {row.title for row in stored}
    assert titles == {
        "Apple reports strong quarter",
        "New product lineup teased",
    }


@pytest.mark.integration
def test_fetch_and_store_news_for_portfolio(news_session) -> None:
    aapl = Asset(ticker="AAPL", type=AssetType.STOCK, currency="USD", sector="Tech")
    spy = Asset(ticker="SPY", type=AssetType.ETF, currency="USD", sector="Index")
    news_session.add_all([aapl, spy])
    news_session.flush()
    news_session.add_all(
        [
            Holding(
                portfolio_id=DEFAULT_PORTFOLIO_ID,
                asset_id=aapl.id,
                quantity=10,
                avg_cost=100.0,
            ),
            Holding(
                portfolio_id=DEFAULT_PORTFOLIO_ID,
                asset_id=spy.id,
                quantity=5,
                avg_cost=400.0,
            ),
        ]
    )
    news_session.commit()

    headlines = [
        NewsHeadline(
            ticker="AAPL",
            title="AAPL headline",
            published_at=datetime(2024, 7, 1, tzinfo=UTC),
        ),
        NewsHeadline(
            ticker="SPY",
            title="SPY headline",
            published_at=datetime(2024, 7, 1, tzinfo=UTC),
        ),
    ]
    agent = MarketAgent(
        news_session,
        news_fetcher=FakeNewsFetcher(headlines=headlines),
    )

    stored = agent.fetch_and_store_news_for_portfolio(
        DEFAULT_PORTFOLIO_ID,
        limit=5,
    )

    assert len(stored) == 2
    count = news_session.scalar(select(func.count()).select_from(NewsItem))
    assert count == 2
