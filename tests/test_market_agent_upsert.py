"""Integration tests for MarketAgent.upsert_asset."""

import pytest
from sqlalchemy import func, select, text

from pis.agents.market.agent import MarketAgent
from pis.db.engine import create_db_engine, create_session_factory
from pis.models.asset import Asset
from pis.models.base import Base
from pis.models.enums import AssetType


@pytest.fixture
def market_session():
    engine = create_db_engine()
    with engine.begin() as conn:
        conn.execute(text("DROP TABLE IF EXISTS holdings CASCADE"))
        conn.execute(text("DROP TABLE IF EXISTS market_prices CASCADE"))
        conn.execute(text("DROP TABLE IF EXISTS assets CASCADE"))
    Base.metadata.create_all(engine, tables=[Asset.__table__])
    factory = create_session_factory(engine)
    session = factory()
    try:
        yield session
        session.rollback()
    finally:
        session.close()
        with engine.begin() as conn:
            conn.execute(text("DROP TABLE IF EXISTS assets CASCADE"))
        engine.dispose()


@pytest.mark.integration
def test_upsert_asset_does_not_duplicate_ticker(market_session) -> None:
    agent = MarketAgent(market_session)

    first = agent.upsert_asset("aapl", AssetType.STOCK, currency="USD", sector="Tech")
    second = agent.upsert_asset("AAPL", AssetType.STOCK, currency="USD", sector="Tech")

    assert first.id == second.id
    assert first.ticker == "AAPL"
    count = market_session.scalar(select(func.count()).select_from(Asset))
    assert count == 1
