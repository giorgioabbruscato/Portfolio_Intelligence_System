"""Tests for domain enums."""

import pytest

from pis.models.enums import AssetType


def test_asset_type_values() -> None:
    assert AssetType.ETF.value == "ETF"
    assert AssetType.STOCK.value == "STOCK"


def test_asset_type_serialize_deserialize() -> None:
    assert AssetType("ETF") is AssetType.ETF
    assert AssetType("STOCK") is AssetType.STOCK
    assert list(AssetType) == [AssetType.ETF, AssetType.STOCK]


def test_asset_type_rejects_unknown() -> None:
    with pytest.raises(ValueError):
        AssetType("BOND")
