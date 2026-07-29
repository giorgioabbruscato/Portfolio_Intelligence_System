"""Integration tests for MarketPrice ORM model."""

from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest
from sqlalchemy import and_, select

from pis.db.engine import create_db_engine, create_session_factory
from pis.models.asset import Asset
from pis.models.base import Base
from pis.models.enums import AssetType
from pis.models.market_price import MarketPrice


@pytest.fixture
def price_session():
    engine = create_db_engine()
    Base.metadata.create_all(engine, tables=[Asset.__table__, MarketPrice.__table__])
    factory = create_session_factory(engine)
    session = factory()
    try:
        yield session
        session.rollback()
    finally:
        session.close()
        MarketPrice.__table__.drop(engine, checkfirst=True)
        Asset.__table__.drop(engine, checkfirst=True)
        engine.dispose()


def _bar(
    asset_id: int,
    when: datetime,
    *,
    open_: str = "100",
    high: str = "110",
    low: str = "95",
    close: str = "105",
    volume: str = "1000",
) -> MarketPrice:
    return MarketPrice(
        time=when,
        asset_id=asset_id,
        open=Decimal(open_),
        high=Decimal(high),
        low=Decimal(low),
        close=Decimal(close),
        volume=Decimal(volume),
    )


@pytest.mark.integration
def test_market_price_insert_and_range_query(price_session) -> None:
    asset = Asset(ticker="SPY", type=AssetType.ETF, currency="USD", sector="Index")
    price_session.add(asset)
    price_session.flush()

    t0 = datetime(2024, 1, 2, 15, 0, tzinfo=UTC)
    bars = [
        _bar(asset.id, t0, close="100"),
        _bar(asset.id, t0 + timedelta(days=1), close="101"),
        _bar(asset.id, t0 + timedelta(days=2), close="102"),
        _bar(asset.id, t0 + timedelta(days=10), close="110"),
    ]
    price_session.add_all(bars)
    price_session.commit()

    start = t0
    end = t0 + timedelta(days=2)
    rows = price_session.scalars(
        select(MarketPrice)
        .where(
            and_(
                MarketPrice.asset_id == asset.id,
                MarketPrice.time >= start,
                MarketPrice.time <= end,
            )
        )
        .order_by(MarketPrice.time)
    ).all()

    assert len(rows) == 3
    assert [r.close for r in rows] == [Decimal("100"), Decimal("101"), Decimal("102")]
    assert all(r.asset_id == asset.id for r in rows)
    assert rows[0].open == Decimal("100")
    assert rows[0].high == Decimal("110")
    assert rows[0].low == Decimal("95")
    assert rows[0].volume == Decimal("1000")
