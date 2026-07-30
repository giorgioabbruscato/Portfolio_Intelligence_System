"""API portfolio scoping: holdings list/create + metrics/advise share portfolio_id."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from pis.api.main import create_app
from pis.config import get_settings
from pis.db.engine import create_db_engine, create_session_factory
from pis.models.asset import Asset
from pis.models.base import Base
from pis.models.enums import AssetType
from pis.models.holding import Holding
from pis.models.market_price import MarketPrice
from pis.models.metrics_snapshot import MetricsSnapshot
from pis.models.portfolio import Portfolio
from pis.models.user import User


@pytest.fixture
def scoped_client():
    settings = get_settings()
    engine = create_db_engine(settings.database_url)
    tables = [
        User.__table__,
        Portfolio.__table__,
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
    session.add_all(
        [
            Portfolio(id="alpha", name="Alpha", base_currency="USD"),
            Portfolio(id="beta", name="Beta", base_currency="EUR"),
        ]
    )
    aapl = Asset(ticker="AAPL", type=AssetType.STOCK, currency="USD", sector="Technology")
    vwce = Asset(ticker="VWCE", type=AssetType.ETF, currency="EUR", sector="Global Equity")
    session.add_all([aapl, vwce])
    session.flush()

    t0 = datetime(2024, 1, 2, tzinfo=UTC)
    bars = []
    for i, close_aapl, close_vwce in [(0, "100", "50"), (1, "110", "55"), (2, "105", "52")]:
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
    session.add_all(bars)
    session.commit()
    aapl_id = aapl.id
    vwce_id = vwce.id
    session.close()

    app = create_app(settings=settings, engine=engine)
    with TestClient(app) as client:
        yield client, aapl_id, vwce_id

    with engine.begin() as conn:
        for table in reversed(tables):
            conn.execute(text(f"DROP TABLE IF EXISTS {table.name} CASCADE"))
    engine.dispose()


@pytest.mark.integration
def test_api_holdings_and_metrics_isolated_by_portfolio(scoped_client) -> None:
    """Verifica §10: holdings of A absent from B; metrics A ≠ mix of B."""
    client, aapl_id, vwce_id = scoped_client

    created_a = client.post(
        "/holdings",
        json={
            "portfolio_id": "alpha",
            "asset_id": aapl_id,
            "quantity": 10.0,
            "avg_cost": 100.0,
        },
    )
    created_b = client.post(
        "/holdings",
        json={
            "portfolio_id": "beta",
            "asset_id": vwce_id,
            "quantity": 20.0,
            "avg_cost": 50.0,
        },
    )
    assert created_a.status_code == 201
    assert created_b.status_code == 201

    list_a = client.get("/holdings", params={"portfolio_id": "alpha"})
    list_b = client.get("/holdings", params={"portfolio_id": "beta"})
    assert list_a.status_code == 200 and list_b.status_code == 200
    assert [row["asset_id"] for row in list_a.json()] == [aapl_id]
    assert [row["asset_id"] for row in list_b.json()] == [vwce_id]
    assert all(row["asset_id"] != vwce_id for row in list_a.json())
    assert all(row["asset_id"] != aapl_id for row in list_b.json())

    metrics_a = client.get("/analytics/metrics/alpha", params={"compute": True})
    metrics_b = client.get("/analytics/metrics/beta", params={"compute": True})
    assert metrics_a.status_code == 200 and metrics_b.status_code == 200
    body_a = metrics_a.json()
    body_b = metrics_b.json()
    assert body_a["portfolio_id"] == "alpha"
    assert body_b["portfolio_id"] == "beta"
    assert set(body_a["exposures_json"]["by_asset"]) == {"AAPL"}
    assert "VWCE" not in body_a["exposures_json"]["by_asset"]
    assert set(body_b["exposures_json"]["by_asset"]) == {"VWCE"}
    assert "AAPL" not in body_b["exposures_json"]["by_asset"]
    assert body_a["exposures_json"] != body_b["exposures_json"]
