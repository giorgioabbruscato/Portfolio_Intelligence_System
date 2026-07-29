"""Integration tests for AnalyticsAgent.compute_and_persist."""

from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest
from sqlalchemy import text

from pis.agents.analytics.agent import AnalyticsAgent
from pis.db.engine import create_db_engine, create_session_factory
from pis.models.asset import Asset
from pis.models.base import Base
from pis.models.enums import AssetType
from pis.models.holding import Holding
from pis.models.market_price import MarketPrice
from pis.models.metrics_snapshot import MetricsSnapshot


@pytest.fixture
def analytics_session():
    engine = create_db_engine()
    tables = [
        Asset.__table__,
        Holding.__table__,
        MarketPrice.__table__,
        MetricsSnapshot.__table__,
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
def test_compute_and_persist_writes_coherent_snapshot(analytics_session) -> None:
    aapl = Asset(ticker="AAPL", type=AssetType.STOCK, currency="USD", sector="Technology")
    vwce = Asset(ticker="VWCE", type=AssetType.ETF, currency="EUR", sector="Global Equity")
    analytics_session.add_all([aapl, vwce])
    analytics_session.flush()

    analytics_session.add_all(
        [
            Holding(asset_id=aapl.id, quantity=10.0, avg_cost=100.0),
            Holding(asset_id=vwce.id, quantity=20.0, avg_cost=50.0),
        ]
    )

    t0 = datetime(2024, 1, 2, tzinfo=UTC)
    bars = []
    for i, close_aapl, close_vwce in [
        (0, "100", "50"),
        (1, "110", "55"),
        (2, "105", "52"),
    ]:
        when = t0 + timedelta(days=i)
        bars.append(
            MarketPrice(
                time=when,
                asset_id=aapl.id,
                open=Decimal(close_aapl),
                high=Decimal(close_aapl),
                low=Decimal(close_aapl),
                close=Decimal(close_aapl),
                volume=Decimal("1000"),
            )
        )
        bars.append(
            MarketPrice(
                time=when,
                asset_id=vwce.id,
                open=Decimal(close_vwce),
                high=Decimal(close_vwce),
                low=Decimal(close_vwce),
                close=Decimal(close_vwce),
                volume=Decimal("1000"),
            )
        )
    analytics_session.add_all(bars)
    analytics_session.commit()

    agent = AnalyticsAgent(analytics_session)
    snapshot = agent.compute_and_persist("default")
    latest = agent.latest_snapshot("default")

    assert latest is not None
    assert latest.portfolio_id == "default"
    assert latest.sharpe is not None
    assert latest.drawdown is not None
    assert latest.drawdown <= 0
    # Mark prices: AAPL 105*10=1050, VWCE 52*20=1040 → ≈ equal weights.
    assert latest.exposures_json["by_asset"]["AAPL"] == pytest.approx(1050 / 2090, rel=1e-9)
    assert latest.exposures_json["by_asset"]["VWCE"] == pytest.approx(1040 / 2090, rel=1e-9)
    assert latest.exposures_json["by_sector"]["Technology"] == pytest.approx(1050 / 2090, rel=1e-9)
    assert snapshot.time == latest.time
