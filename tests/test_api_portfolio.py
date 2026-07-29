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


@pytest.fixture
def portfolio_client():
    settings = get_settings()
    engine = create_db_engine(settings.database_url)
    tables = [Asset.__table__, Holding.__table__]
    with engine.begin() as conn:
        for table in reversed(tables):
            conn.execute(text(f"DROP TABLE IF EXISTS {table.name} CASCADE"))
    Base.metadata.create_all(engine, tables=tables)

    factory = create_session_factory(engine)
    session = factory()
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
    tables = [Asset.__table__, Holding.__table__]
    Base.metadata.create_all(engine, tables=tables)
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

    holding = client.get(f"/holdings/{holding_id}")
    assert holding.status_code == 200
    assert holding.json()["asset_id"] == asset_id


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

    patched = client.patch(f"/holdings/{holding_id}", json={"quantity": 7.5})
    assert patched.status_code == 200
    assert patched.json()["quantity"] == 7.5

    deleted = client.delete(f"/holdings/{holding_id}")
    assert deleted.status_code == 204
    assert client.get(f"/holdings/{holding_id}").status_code == 404
