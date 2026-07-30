"""Integration tests for MarketAgent fundamentals snapshot persistence."""

import pytest
from sqlalchemy import func, select, text

from pis.agents.market.agent import MarketAgent
from pis.agents.market.fundamentals_fetcher import (
    FakeFundamentalsFetcher,
    FundamentalsData,
)
from pis.db.engine import create_db_engine, create_session_factory
from pis.models.asset import Asset
from pis.models.base import Base
from pis.models.enums import AssetType
from pis.models.fundamentals_snapshot import FundamentalsSnapshot


@pytest.fixture
def fundamentals_session():
    engine = create_db_engine()
    with engine.begin() as conn:
        conn.execute(text("DROP TABLE IF EXISTS fundamentals_snapshots CASCADE"))
        conn.execute(text("DROP TABLE IF EXISTS assets CASCADE"))
    Base.metadata.create_all(
        engine,
        tables=[Asset.__table__, FundamentalsSnapshot.__table__],
    )
    factory = create_session_factory(engine)
    session = factory()
    try:
        yield session
        session.rollback()
    finally:
        session.close()
        with engine.begin() as conn:
            conn.execute(text("DROP TABLE IF EXISTS fundamentals_snapshots CASCADE"))
            conn.execute(text("DROP TABLE IF EXISTS assets CASCADE"))
        engine.dispose()


@pytest.mark.integration
def test_fetch_and_store_fundamentals_persists_row(fundamentals_session) -> None:
    fetcher = FakeFundamentalsFetcher(
        snapshots=[
            FundamentalsData(ticker="AAPL", pe_ratio=28.5, sector="Technology"),
        ]
    )
    agent = MarketAgent(fundamentals_session, fundamentals_fetcher=fetcher)

    stored = agent.fetch_and_store_fundamentals("aapl")

    assert stored.ticker == "AAPL"
    assert stored.pe_ratio == pytest.approx(28.5)
    assert stored.sector == "Technology"
    count = fundamentals_session.scalar(
        select(func.count())
        .select_from(FundamentalsSnapshot)
        .where(FundamentalsSnapshot.ticker == "AAPL")
    )
    assert count == 1


@pytest.mark.integration
def test_fetch_and_store_fundamentals_refreshes_asset_sector(
    fundamentals_session,
) -> None:
    asset = Asset(
        ticker="AAPL",
        type=AssetType.STOCK,
        currency="USD",
        sector="OldSector",
    )
    fundamentals_session.add(asset)
    fundamentals_session.commit()

    agent = MarketAgent(
        fundamentals_session,
        fundamentals_fetcher=FakeFundamentalsFetcher(
            snapshots=[
                FundamentalsData(ticker="AAPL", pe_ratio=30.0, sector="Technology"),
            ]
        ),
    )

    agent.fetch_and_store_fundamentals("AAPL")

    fundamentals_session.refresh(asset)
    assert asset.sector == "Technology"


@pytest.mark.integration
def test_fetch_and_store_fundamentals_upserts_same_ticker(
    fundamentals_session,
) -> None:
    agent = MarketAgent(
        fundamentals_session,
        fundamentals_fetcher=FakeFundamentalsFetcher(
            snapshots=[
                FundamentalsData(ticker="AAPL", pe_ratio=20.0, sector="Tech"),
            ]
        ),
    )
    agent.fetch_and_store_fundamentals("AAPL")

    agent_refresh = MarketAgent(
        fundamentals_session,
        fundamentals_fetcher=FakeFundamentalsFetcher(
            snapshots=[
                FundamentalsData(ticker="AAPL", pe_ratio=25.5, sector="Technology"),
            ]
        ),
    )
    stored = agent_refresh.fetch_and_store_fundamentals("AAPL")

    assert stored.pe_ratio == pytest.approx(25.5)
    assert stored.sector == "Technology"
    count = fundamentals_session.scalar(
        select(func.count()).select_from(FundamentalsSnapshot)
    )
    assert count == 1
