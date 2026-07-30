"""Pydantic + CRUD API for /portfolios (create → list → patch → delete)."""

from __future__ import annotations

from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError
from sqlalchemy import create_engine
from sqlalchemy.pool import StaticPool

from pis.api.main import create_app
from pis.api.schemas import PortfolioCreate, PortfolioUpdate
from pis.config import get_settings
from pis.models.asset import Asset
from pis.models.base import Base
from pis.models.holding import Holding
from pis.models.portfolio import Portfolio
from pis.models.user import User


@pytest.fixture
def sqlite_portfolios_client():
    """In-memory SQLite client with portfolios (+ assets/holdings for delete checks)."""
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    tables = [User.__table__, Portfolio.__table__, Asset.__table__, Holding.__table__]
    Base.metadata.create_all(engine, tables=tables)
    app = create_app(settings=get_settings(), engine=engine)
    with TestClient(app) as client:
        yield client
    engine.dispose()


def test_portfolio_schemas_validate_payload() -> None:
    created = PortfolioCreate(
        id="alpha",
        name="Alpha",
        base_currency="EUR",
        cash_balance=Decimal("100.50"),
    )
    assert created.id == "alpha"
    assert created.cash_balance == Decimal("100.50")

    with pytest.raises(ValidationError):
        PortfolioCreate(
            id="bad",
            name="Bad",
            base_currency="EUR",
            cash_balance=Decimal("-1"),
        )

    with pytest.raises(ValidationError):
        PortfolioUpdate(name="")


def test_portfolio_create_list_patch_delete(sqlite_portfolios_client) -> None:
    client = sqlite_portfolios_client

    created = client.post(
        "/portfolios",
        json={
            "id": "alpha",
            "name": "Alpha Fund",
            "base_currency": "EUR",
            "cash_balance": "250.00",
        },
    )
    assert created.status_code == 201
    body = created.json()
    assert body["id"] == "alpha"
    assert body["name"] == "Alpha Fund"
    assert body["base_currency"] == "EUR"
    assert Decimal(body["cash_balance"]) == Decimal("250.00")
    assert "created_at" in body

    listed = client.get("/portfolios")
    assert listed.status_code == 200
    assert any(row["id"] == "alpha" for row in listed.json())

    fetched = client.get("/portfolios/alpha")
    assert fetched.status_code == 200
    assert fetched.json()["name"] == "Alpha Fund"

    patched = client.patch(
        "/portfolios/alpha",
        json={"name": "Alpha Renamed", "cash_balance": "10"},
    )
    assert patched.status_code == 200
    assert patched.json()["name"] == "Alpha Renamed"
    assert Decimal(patched.json()["cash_balance"]) == Decimal("10")

    deleted = client.delete("/portfolios/alpha")
    assert deleted.status_code == 204
    assert client.get("/portfolios/alpha").status_code == 404


def test_portfolio_duplicate_id_conflict(sqlite_portfolios_client) -> None:
    client = sqlite_portfolios_client
    payload = {"id": "dup", "name": "One", "base_currency": "USD"}
    assert client.post("/portfolios", json=payload).status_code == 201
    assert client.post("/portfolios", json=payload).status_code == 409


def test_portfolio_delete_with_holdings_conflict(sqlite_portfolios_client) -> None:
    client = sqlite_portfolios_client

    assert (
        client.post(
            "/portfolios",
            json={"id": "busy", "name": "Busy", "base_currency": "EUR"},
        ).status_code
        == 201
    )
    asset = client.post(
        "/assets",
        json={"ticker": "AAPL", "type": "STOCK", "currency": "USD"},
    )
    assert asset.status_code == 201
    holding = client.post(
        "/holdings",
        json={
            "portfolio_id": "busy",
            "asset_id": asset.json()["id"],
            "quantity": 1.0,
            "avg_cost": 10.0,
        },
    )
    assert holding.status_code == 201

    blocked = client.delete("/portfolios/busy")
    assert blocked.status_code == 409
    assert "holdings" in blocked.json()["detail"].lower()

    # Still present after failed delete.
    assert client.get("/portfolios/busy").status_code == 200


def test_portfolio_get_missing_404(sqlite_portfolios_client) -> None:
    client = sqlite_portfolios_client
    assert client.get("/portfolios/missing").status_code == 404
    assert client.patch("/portfolios/missing", json={"name": "X"}).status_code == 404
    assert client.delete("/portfolios/missing").status_code == 404
