"""Verifica §14: TestClient patch cash/benchmark/base_currency → metrics reflect them."""

from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import MagicMock

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from pis.api.main import create_app
from pis.api.routes_analytics import get_analytics_agent
from pis.config import get_settings
from pis.models.asset import Asset
from pis.models.base import Base
from pis.models.holding import Holding
from pis.models.portfolio import Portfolio
from pis.models.user import User


def test_patch_portfolio_metrics_reflect_cash_benchmark_base_currency() -> None:
    """PATCH cash/benchmark/base_currency → GET metrics includes related fields + cash."""
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    tables = [User.__table__, Portfolio.__table__, Asset.__table__, Holding.__table__]
    Base.metadata.create_all(engine, tables=tables)
    factory = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    session = factory()
    session.add(
        Portfolio(
            id="alpha",
            name="Alpha",
            base_currency="USD",
            cash_balance=Decimal("0"),
            benchmark_ticker=None,
        )
    )
    session.commit()
    session.close()

    app = create_app(settings=get_settings(), engine=engine)
    with TestClient(app) as client:
        created_asset = client.post(
            "/assets",
            json={
                "ticker": "AAPL",
                "type": "STOCK",
                "currency": "USD",
                "sector": "Tech",
            },
        )
        assert created_asset.status_code == 201
        holding = client.post(
            "/holdings",
            json={
                "portfolio_id": "alpha",
                "asset_id": created_asset.json()["id"],
                "quantity": 10.0,
                "avg_cost": 100.0,
            },
        )
        assert holding.status_code == 201

        patched = client.patch(
            "/portfolios/alpha",
            json={
                "cash_balance": "500.00",
                "benchmark_ticker": " spy ",
                "base_currency": "EUR",
            },
        )
        assert patched.status_code == 200
        body = patched.json()
        assert Decimal(body["cash_balance"]) == Decimal("500.00")
        assert body["benchmark_ticker"] == "SPY"
        assert body["base_currency"] == "EUR"

        # Analytics returns exposures/beta consistent with patched cash + benchmark.
        snapshot = SimpleNamespace(
            time=datetime(2024, 6, 1, tzinfo=UTC),
            portfolio_id="alpha",
            sharpe=1.0,
            drawdown=-0.03,
            exposures_json={
                "by_asset": {"AAPL": 0.75, "CASH": 0.25},
                "by_sector": {"Tech": 0.75, "Cash": 0.25},
            },
            hhi=0.625,
            beta=1.05,
            extended_json={
                "benchmark_present": True,
                "excess_return": 0.02,
                "tracking_error": 0.01,
            },
        )
        mock_agent = MagicMock()
        mock_agent.compute_and_persist.return_value = snapshot
        mock_agent.latest_snapshot.return_value = snapshot
        app.dependency_overrides[get_analytics_agent] = lambda: mock_agent
        try:
            metrics = client.get(
                "/analytics/metrics/alpha",
                params={"compute": "true"},
            )
        finally:
            app.dependency_overrides.pop(get_analytics_agent, None)

        assert metrics.status_code == 200
        out = metrics.json()
        assert Decimal(out["cash_balance"]) == Decimal("500.00")
        assert out["base_currency"] == "EUR"
        assert out["benchmark_ticker"] == "SPY"
        assert out["exposures_json"]["by_asset"]["CASH"] == 0.25
        assert out["beta"] == 1.05
        assert out["extended_json"]["benchmark_present"] is True
        assert out["extended_json"]["excess_return"] == 0.02
        mock_agent.compute_and_persist.assert_called_once_with("alpha")

    engine.dispose()
