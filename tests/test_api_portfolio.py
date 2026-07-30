"""Tests for assets/holdings list-get and write endpoints."""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.pool import StaticPool

from pis.api.main import create_app
from pis.config import get_settings
from pis.db.engine import create_db_engine, create_session_factory
from pis.models.asset import Asset
from pis.models.base import Base
from pis.models.enums import AssetType
from pis.models.holding import Holding
from pis.models.portfolio import DEFAULT_PORTFOLIO_ID, Portfolio
from pis.models.user import User


def _seed_portfolios(session, *portfolio_ids: str) -> None:
    for pid in portfolio_ids:
        session.add(
            Portfolio(id=pid, name=pid, base_currency="USD"),
        )
    session.flush()


@pytest.fixture
def portfolio_client():
    settings = get_settings()
    engine = create_db_engine(settings.database_url)
    tables = [User.__table__, Portfolio.__table__, Asset.__table__, Holding.__table__]
    with engine.begin() as conn:
        for table in reversed(tables):
            conn.execute(text(f"DROP TABLE IF EXISTS {table.name} CASCADE"))
    Base.metadata.create_all(engine, tables=tables)

    factory = create_session_factory(engine)
    session = factory()
    _seed_portfolios(session, DEFAULT_PORTFOLIO_ID)
    asset = Asset(ticker="VWCE", type=AssetType.ETF, currency="EUR", sector="Global")
    session.add(asset)
    session.flush()
    holding = Holding(asset_id=asset.id, quantity=10.0, avg_cost=100.0)
    session.add(holding)
    session.commit()
    asset_id = asset.id
    holding_id = holding.id
    session.close()

    app = create_app(settings=settings, engine=engine)
    with TestClient(app) as client:
        yield client, asset_id, holding_id

    with engine.begin() as conn:
        for table in reversed(tables):
            conn.execute(text(f"DROP TABLE IF EXISTS {table.name} CASCADE"))
    engine.dispose()


@pytest.fixture
def sqlite_portfolio_client():
    """In-memory SQLite client for write-path tests without Docker."""
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    tables = [User.__table__, Portfolio.__table__, Asset.__table__, Holding.__table__]
    Base.metadata.create_all(engine, tables=tables)
    factory = create_session_factory(engine)
    session = factory()
    _seed_portfolios(session, DEFAULT_PORTFOLIO_ID, "alpha", "beta")
    session.commit()
    session.close()
    app = create_app(settings=get_settings(), engine=engine)
    with TestClient(app) as client:
        yield client
    engine.dispose()


@pytest.mark.integration
def test_list_and_get_assets_and_holdings(portfolio_client) -> None:
    client, asset_id, holding_id = portfolio_client

    assets = client.get("/assets")
    assert assets.status_code == 200
    assert assets.json()[0]["ticker"] == "VWCE"

    asset = client.get(f"/assets/{asset_id}")
    assert asset.status_code == 200
    assert asset.json()["id"] == asset_id
    assert asset.json()["type"] == "ETF"

    holdings = client.get("/holdings")
    assert holdings.status_code == 200
    assert holdings.json()[0]["quantity"] == 10.0
    assert holdings.json()[0]["portfolio_id"] == "default"

    holding = client.get(f"/holdings/{holding_id}")
    assert holding.status_code == 200
    assert holding.json()["asset_id"] == asset_id
    assert holding.json()["portfolio_id"] == "default"


def test_asset_create_get_patch_delete_and_duplicate(sqlite_portfolio_client) -> None:
    client = sqlite_portfolio_client

    created = client.post(
        "/assets",
        json={
            "ticker": "AAPL",
            "type": "STOCK",
            "currency": "USD",
            "sector": "Tech",
        },
    )
    assert created.status_code == 201
    asset_id = created.json()["id"]
    assert created.json()["ticker"] == "AAPL"

    fetched = client.get(f"/assets/{asset_id}")
    assert fetched.status_code == 200
    assert fetched.json()["sector"] == "Tech"

    patched = client.patch(f"/assets/{asset_id}", json={"sector": "Technology"})
    assert patched.status_code == 200
    assert patched.json()["sector"] == "Technology"

    duplicate = client.post(
        "/assets",
        json={"ticker": "AAPL", "type": "STOCK", "currency": "USD"},
    )
    assert duplicate.status_code == 409

    deleted = client.delete(f"/assets/{asset_id}")
    assert deleted.status_code == 204
    assert client.get(f"/assets/{asset_id}").status_code == 404


def test_holding_create_update_delete_and_missing_asset(sqlite_portfolio_client) -> None:
    client = sqlite_portfolio_client

    missing = client.post(
        "/holdings",
        json={"asset_id": 9999, "quantity": 1.0, "avg_cost": 10.0},
    )
    assert missing.status_code == 404

    asset = client.post(
        "/assets",
        json={"ticker": "VWCE", "type": "ETF", "currency": "EUR"},
    )
    assert asset.status_code == 201
    asset_id = asset.json()["id"]

    created = client.post(
        "/holdings",
        json={"asset_id": asset_id, "quantity": 5.0, "avg_cost": 80.0},
    )
    assert created.status_code == 201
    holding_id = created.json()["id"]
    assert created.json()["quantity"] == 5.0
    assert created.json()["portfolio_id"] == "default"

    patched = client.patch(f"/holdings/{holding_id}", json={"quantity": 7.5})
    assert patched.status_code == 200
    assert patched.json()["quantity"] == 7.5

    deleted = client.delete(f"/holdings/{holding_id}")
    assert deleted.status_code == 204
    assert client.get(f"/holdings/{holding_id}").status_code == 404


def test_holding_upsert_by_ticker_creates_and_updates(sqlite_portfolio_client) -> None:
    client = sqlite_portfolio_client

    created = client.post(
        "/holdings/upsert",
        json={"ticker": "aapl", "quantity": 3.0, "avg_cost": 150.0, "type": "STOCK"},
    )
    assert created.status_code == 200
    holding_id = created.json()["id"]
    assert created.json()["quantity"] == 3.0

    assets = client.get("/assets")
    assert assets.status_code == 200
    assert assets.json()[0]["ticker"] == "AAPL"

    updated = client.post(
        "/holdings/upsert",
        json={"ticker": "AAPL", "quantity": 4.0, "avg_cost": 155.0},
    )
    assert updated.status_code == 200
    assert updated.json()["id"] == holding_id
    assert updated.json()["quantity"] == 4.0
    assert updated.json()["avg_cost"] == 155.0

    holdings = client.get("/holdings")
    assert len(holdings.json()) == 1
    assert holdings.json()[0]["portfolio_id"] == "default"


def test_holdings_and_metrics_scoped_by_portfolio_id(sqlite_portfolio_client) -> None:
    """Verifica §10: holdings of A absent from B; metrics A ≠ mix of B (via advise id)."""
    from datetime import UTC, datetime
    from unittest.mock import MagicMock

    from pis.api.routes_advisor import get_advisor_agent
    from pis.api.routes_analytics import get_analytics_agent
    from pis.agents.advisor.schema import AdvisorProposal

    client = sqlite_portfolio_client

    aapl = client.post(
        "/assets",
        json={"ticker": "AAPL", "type": "STOCK", "currency": "USD", "sector": "Tech"},
    )
    vwce = client.post(
        "/assets",
        json={"ticker": "VWCE", "type": "ETF", "currency": "EUR", "sector": "Global"},
    )
    assert aapl.status_code == 201 and vwce.status_code == 201
    aapl_id = aapl.json()["id"]
    vwce_id = vwce.json()["id"]

    h_a = client.post(
        "/holdings",
        json={
            "portfolio_id": "alpha",
            "asset_id": aapl_id,
            "quantity": 10.0,
            "avg_cost": 100.0,
        },
    )
    h_b = client.post(
        "/holdings",
        json={
            "portfolio_id": "beta",
            "asset_id": vwce_id,
            "quantity": 20.0,
            "avg_cost": 50.0,
        },
    )
    assert h_a.status_code == 201 and h_b.status_code == 201
    assert h_a.json()["portfolio_id"] == "alpha"
    assert h_b.json()["portfolio_id"] == "beta"

    list_a = client.get("/holdings", params={"portfolio_id": "alpha"})
    list_b = client.get("/holdings", params={"portfolio_id": "beta"})
    assert list_a.status_code == 200 and list_b.status_code == 200
    assert len(list_a.json()) == 1
    assert len(list_b.json()) == 1
    assert list_a.json()[0]["asset_id"] == aapl_id
    assert list_b.json()[0]["asset_id"] == vwce_id
    # Holdings of A must not appear when listing B (and vice versa).
    assert all(row["asset_id"] != vwce_id for row in list_a.json())
    assert all(row["asset_id"] != aapl_id for row in list_b.json())

    snap_a = MagicMock()
    snap_a.time = datetime(2024, 6, 1, tzinfo=UTC)
    snap_a.portfolio_id = "alpha"
    snap_a.sharpe = 1.1
    snap_a.drawdown = -0.05
    snap_a.exposures_json = {"by_asset": {"AAPL": 1.0}, "by_sector": {"Tech": 1.0}}
    snap_a.hhi = None
    snap_a.beta = None
    snap_a.extended_json = None

    snap_b = MagicMock()
    snap_b.time = datetime(2024, 6, 1, tzinfo=UTC)
    snap_b.portfolio_id = "beta"
    snap_b.sharpe = 0.4
    snap_b.drawdown = -0.12
    snap_b.exposures_json = {"by_asset": {"VWCE": 1.0}, "by_sector": {"Global": 1.0}}
    snap_b.hhi = None
    snap_b.beta = None
    snap_b.extended_json = None

    mock_analytics = MagicMock()

    def _latest(portfolio_id: str):
        return {"alpha": snap_a, "beta": snap_b}[portfolio_id]

    mock_analytics.latest_snapshot.side_effect = _latest

    mock_advisor = MagicMock()
    mock_advisor.last_journal_entry = None
    mock_advisor.advise.return_value = AdvisorProposal(
        proposal="Hold",
        rationale="Scoped",
        metric_references=[{"name": "sharpe", "value": 1.0}],
        confidence=0.5,
    )

    app = client.app
    app.dependency_overrides[get_analytics_agent] = lambda: mock_analytics
    app.dependency_overrides[get_advisor_agent] = lambda: mock_advisor
    try:
        metrics_a = client.get("/analytics/metrics/alpha")
        metrics_b = client.get("/analytics/metrics/beta")
        assert metrics_a.status_code == 200 and metrics_b.status_code == 200
        body_a = metrics_a.json()
        body_b = metrics_b.json()
        assert body_a["portfolio_id"] == "alpha"
        assert body_b["portfolio_id"] == "beta"
        # Metrics for A must not be a mix of B's holdings.
        assert set(body_a["exposures_json"]["by_asset"]) == {"AAPL"}
        assert "VWCE" not in body_a["exposures_json"]["by_asset"]
        assert set(body_b["exposures_json"]["by_asset"]) == {"VWCE"}
        assert "AAPL" not in body_b["exposures_json"]["by_asset"]
        assert body_a["exposures_json"] != body_b["exposures_json"]

        advise_a = client.post(
            "/advisor/advise",
            json={"portfolio_id": "alpha", "query_text": "Review alpha"},
        )
        advise_b = client.post(
            "/advisor/advise",
            json={"portfolio_id": "beta", "query_text": "Review beta"},
        )
        assert advise_a.status_code == 200 and advise_b.status_code == 200
        mock_advisor.advise.assert_any_call("alpha", "Review alpha", persist=True)
        mock_advisor.advise.assert_any_call("beta", "Review beta", persist=True)
    finally:
        app.dependency_overrides.pop(get_analytics_agent, None)
        app.dependency_overrides.pop(get_advisor_agent, None)


def test_holding_upsert_isolates_portfolios(sqlite_portfolio_client) -> None:
    client = sqlite_portfolio_client

    client.post(
        "/holdings/upsert",
        json={
            "portfolio_id": "alpha",
            "ticker": "AAPL",
            "quantity": 1.0,
            "avg_cost": 10.0,
        },
    )
    client.post(
        "/holdings/upsert",
        json={
            "portfolio_id": "beta",
            "ticker": "AAPL",
            "quantity": 99.0,
            "avg_cost": 11.0,
        },
    )

    alpha = client.get("/holdings", params={"portfolio_id": "alpha"}).json()
    beta = client.get("/holdings", params={"portfolio_id": "beta"}).json()
    assert len(alpha) == 1 and len(beta) == 1
    assert alpha[0]["quantity"] == 1.0
    assert beta[0]["quantity"] == 99.0
    assert alpha[0]["id"] != beta[0]["id"]
