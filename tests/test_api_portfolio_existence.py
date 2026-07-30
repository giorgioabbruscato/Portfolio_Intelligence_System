"""Verifica §12: metrics/advise/holdings require an existing portfolio (404 if missing)."""

from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal
from unittest.mock import MagicMock

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from pis.agents.advisor.schema import AdvisorProposal
from pis.api.main import create_app
from pis.api.routes_advisor import get_advisor_agent
from pis.api.routes_analytics import get_analytics_agent
from pis.config import get_settings
from pis.models.asset import Asset
from pis.models.base import Base
from pis.models.holding import Holding
from pis.models.portfolio import DEFAULT_PORTFOLIO_ID, Portfolio
from pis.models.user import User


@pytest.fixture
def existence_client():
    """SQLite app with seeded ``default`` portfolio (+ assets/holdings tables)."""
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
            id=DEFAULT_PORTFOLIO_ID,
            name="Default",
            base_currency="USD",
            cash_balance=Decimal("0"),
        )
    )
    session.commit()
    session.close()

    app = create_app(settings=get_settings(), engine=engine)
    with TestClient(app) as client:
        yield client
    engine.dispose()


def test_metrics_advise_holdings_missing_portfolio_404(existence_client) -> None:
    """metrics/advise on missing portfolio → 404; holdings list/create/upsert too."""
    client = existence_client
    missing = "does-not-exist"

    assert client.get(f"/analytics/metrics/{missing}").status_code == 404
    assert (
        client.post(
            "/advisor/advise",
            json={"portfolio_id": missing, "query_text": "What next?"},
        ).status_code
        == 404
    )
    assert client.get("/holdings", params={"portfolio_id": missing}).status_code == 404

    asset = client.post(
        "/assets",
        json={"ticker": "AAPL", "type": "STOCK", "currency": "USD"},
    )
    assert asset.status_code == 201
    assert (
        client.post(
            "/holdings",
            json={
                "portfolio_id": missing,
                "asset_id": asset.json()["id"],
                "quantity": 1.0,
                "avg_cost": 10.0,
            },
        ).status_code
        == 404
    )
    assert (
        client.post(
            "/holdings/upsert",
            json={
                "portfolio_id": missing,
                "ticker": "MSFT",
                "quantity": 1.0,
                "avg_cost": 10.0,
            },
        ).status_code
        == 404
    )


def test_metrics_advise_holdings_on_default_unchanged(existence_client) -> None:
    """On seeded ``default``, metrics/advise/holdings behave as before (no 404)."""
    client = existence_client

    listed = client.get("/holdings", params={"portfolio_id": DEFAULT_PORTFOLIO_ID})
    assert listed.status_code == 200
    assert listed.json() == []

    asset = client.post(
        "/assets",
        json={"ticker": "VWCE", "type": "ETF", "currency": "EUR", "sector": "Global"},
    )
    assert asset.status_code == 201
    created = client.post(
        "/holdings",
        json={
            "portfolio_id": DEFAULT_PORTFOLIO_ID,
            "asset_id": asset.json()["id"],
            "quantity": 2.0,
            "avg_cost": 100.0,
        },
    )
    assert created.status_code == 201
    assert created.json()["portfolio_id"] == DEFAULT_PORTFOLIO_ID

    snap = MagicMock()
    snap.time = datetime(2024, 6, 1, tzinfo=UTC)
    snap.portfolio_id = DEFAULT_PORTFOLIO_ID
    snap.sharpe = 1.0
    snap.drawdown = -0.02
    snap.exposures_json = {"by_asset": {"VWCE": 1.0}, "by_sector": {"Global": 1.0}}
    snap.hhi = None
    snap.beta = None
    snap.extended_json = None

    mock_analytics = MagicMock()
    mock_analytics.latest_snapshot.return_value = snap
    mock_advisor = MagicMock()
    mock_advisor.last_journal_entry = None
    mock_advisor.advise.return_value = AdvisorProposal(
        proposal="Hold",
        rationale="Stable",
        metric_references=[{"name": "sharpe", "value": 1.0}],
        confidence=0.5,
    )

    app = client.app
    app.dependency_overrides[get_analytics_agent] = lambda: mock_analytics
    app.dependency_overrides[get_advisor_agent] = lambda: mock_advisor
    try:
        metrics = client.get(f"/analytics/metrics/{DEFAULT_PORTFOLIO_ID}")
        assert metrics.status_code == 200
        assert metrics.json()["portfolio_id"] == DEFAULT_PORTFOLIO_ID
        assert metrics.json()["sharpe"] == 1.0

        advised = client.post(
            "/advisor/advise",
            json={"portfolio_id": DEFAULT_PORTFOLIO_ID, "query_text": "Review"},
        )
        assert advised.status_code == 200
        assert advised.json()["proposal"]["proposal"] == "Hold"
        mock_advisor.advise.assert_called_once_with(
            DEFAULT_PORTFOLIO_ID, "Review", persist=True
        )
    finally:
        app.dependency_overrides.pop(get_analytics_agent, None)
        app.dependency_overrides.pop(get_advisor_agent, None)
