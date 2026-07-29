"""Integration tests for assets/holdings list-get endpoints."""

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
