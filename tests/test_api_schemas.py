"""Validation tests for portfolio create/update Pydantic schemas."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from pis.api.schemas import AssetCreate, HoldingCreate, HoldingUpdate, HoldingUpsert
from pis.models.enums import AssetType


def test_asset_create_valid_payload() -> None:
    asset = AssetCreate(ticker="VWCE", type=AssetType.ETF, currency="EUR", sector="Global")
    assert asset.ticker == "VWCE"
    assert asset.type is AssetType.ETF


def test_holding_create_valid_payload() -> None:
    holding = HoldingCreate(asset_id=1, quantity=10.5, avg_cost=100.0)
    assert holding.quantity == 10.5
    assert holding.avg_cost == 100.0
    assert holding.portfolio_id == "default"


def test_holding_create_accepts_portfolio_id() -> None:
    holding = HoldingCreate(
        portfolio_id="alpha",
        asset_id=1,
        quantity=10.5,
        avg_cost=100.0,
    )
    assert holding.portfolio_id == "alpha"


def test_holding_create_rejects_negative_quantity() -> None:
    with pytest.raises(ValidationError):
        HoldingCreate(asset_id=1, quantity=-1.0, avg_cost=100.0)


def test_holding_update_rejects_negative_quantity() -> None:
    with pytest.raises(ValidationError):
        HoldingUpdate(quantity=-0.01)


def test_holding_upsert_valid_payload() -> None:
    upsert = HoldingUpsert(ticker="VWCE", quantity=5.0, avg_cost=80.0)
    assert upsert.ticker == "VWCE"
    assert upsert.type is AssetType.STOCK
    assert upsert.currency == "USD"
    assert upsert.portfolio_id == "default"


def test_holding_upsert_rejects_negative_quantity() -> None:
    with pytest.raises(ValidationError):
        HoldingUpsert(ticker="VWCE", quantity=-1.0, avg_cost=80.0)
