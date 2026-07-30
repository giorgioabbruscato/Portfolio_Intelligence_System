"""Integration tests for MarketAgent.fetch_and_store."""

from datetime import UTC, datetime
from decimal import Decimal

import pytest
from sqlalchemy import func, select, text

from pis.agents.market.agent import MarketAgent
from pis.agents.market.fetcher import OhlcvBar
from pis.db.engine import create_db_engine, create_session_factory
from pis.db.hypertables import create_market_prices_hypertable
from pis.models.asset import Asset
from pis.models.base import Base
from pis.models.enums import AssetType
from pis.models.market_price import MarketPrice


class _FakeFetcher:
    def __init__(self, bars: list[OhlcvBar]) -> None:
        self.bars = bars

    def fetch_ohlcv(self, ticker: str, period: str) -> list[OhlcvBar]:
        return list(self.bars)


@pytest.fixture
def fetch_session():
    engine = create_db_engine()
    with engine.begin() as conn:
        conn.execute(text("DROP TABLE IF EXISTS holdings CASCADE"))
        conn.execute(text("DROP TABLE IF EXISTS market_prices CASCADE"))
        conn.execute(text("DROP TABLE IF EXISTS assets CASCADE"))
    Base.metadata.create_all(engine, tables=[Asset.__table__, MarketPrice.__table__])
    with engine.begin() as conn:
        create_market_prices_hypertable(conn)
    factory = create_session_factory(engine)
    session = factory()
    try:
        yield session
        session.rollback()
    finally:
        session.close()
        with engine.begin() as conn:
            conn.execute(text("DROP TABLE IF EXISTS market_prices CASCADE"))
            conn.execute(text("DROP TABLE IF EXISTS assets CASCADE"))
        engine.dispose()


@pytest.mark.integration
def test_fetch_and_store_persists_ohlcv_with_asset_id(fetch_session) -> None:
    bars = [
        OhlcvBar(
            time=datetime(2024, 1, 2, 15, 0, tzinfo=UTC),
            open=Decimal("100"),
            high=Decimal("110"),
            low=Decimal("95"),
            close=Decimal("105"),
            volume=Decimal("1000"),
        ),
        OhlcvBar(
            time=datetime(2024, 1, 3, 15, 0, tzinfo=UTC),
            open=Decimal("105"),
            high=Decimal("112"),
            low=Decimal("104"),
            close=Decimal("111"),
            volume=Decimal("1500"),
        ),
    ]
    agent = MarketAgent(fetch_session, price_fetcher=_FakeFetcher(bars))

    stored = agent.fetch_and_store("spy", "5d", asset_type=AssetType.ETF)

    assert len(stored) == 2
    asset = fetch_session.scalar(select(Asset).where(Asset.ticker == "SPY"))
    assert asset is not None
    assert all(row.asset_id == asset.id for row in stored)
    assert [row.close for row in stored] == [Decimal("105.000000"), Decimal("111.000000")]
    count = fetch_session.scalar(select(func.count()).select_from(MarketPrice))
    assert count == 2


@pytest.mark.integration
@pytest.mark.parametrize(
    ("ticker", "asset_type"),
    [
        ("tlt", AssetType.BOND),
        ("btc-usd", AssetType.CRYPTO),
    ],
)
def test_fetch_and_store_bond_and_crypto_via_adapter(
    fetch_session,
    ticker: str,
    asset_type: AssetType,
) -> None:
    bars = [
        OhlcvBar(
            time=datetime(2024, 6, 1, 15, 0, tzinfo=UTC),
            open=Decimal("10"),
            high=Decimal("11"),
            low=Decimal("9"),
            close=Decimal("10.5"),
            volume=Decimal("500"),
        ),
    ]
    agent = MarketAgent(fetch_session, price_fetcher=_FakeFetcher(bars))

    stored = agent.fetch_and_store(ticker, "5d", asset_type=asset_type)

    assert len(stored) == 1
    asset = fetch_session.scalar(
        select(Asset).where(Asset.ticker == ticker.strip().upper())
    )
    assert asset is not None
    assert asset.type is asset_type
    assert stored[0].asset_id == asset.id
    assert stored[0].close == Decimal("10.500000")
