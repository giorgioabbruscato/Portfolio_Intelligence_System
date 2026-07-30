"""Tests for domain enums."""

import pytest

from pis.models.enums import AssetType, DecisionStatus


def test_asset_type_values() -> None:
    assert AssetType.ETF.value == "ETF"
    assert AssetType.STOCK.value == "STOCK"
    assert AssetType.CASH.value == "CASH"


def test_asset_type_serialize_deserialize() -> None:
    assert AssetType("ETF") is AssetType.ETF
    assert AssetType("STOCK") is AssetType.STOCK
    assert AssetType("CASH") is AssetType.CASH
    assert list(AssetType) == [AssetType.ETF, AssetType.STOCK, AssetType.CASH]


def test_asset_type_rejects_unknown() -> None:
    with pytest.raises(ValueError):
        AssetType("BOND")


def test_decision_status_values() -> None:
    assert DecisionStatus.PROPOSED.value == "proposed"
    assert DecisionStatus.ACCEPTED.value == "accepted"
    assert DecisionStatus.REJECTED.value == "rejected"
    assert DecisionStatus.OUTCOME_RECORDED.value == "outcome_recorded"


def test_decision_status_serialize_deserialize() -> None:
    assert DecisionStatus("proposed") is DecisionStatus.PROPOSED
    assert DecisionStatus("accepted") is DecisionStatus.ACCEPTED
    assert DecisionStatus("rejected") is DecisionStatus.REJECTED
    assert DecisionStatus("outcome_recorded") is DecisionStatus.OUTCOME_RECORDED
    assert list(DecisionStatus) == [
        DecisionStatus.PROPOSED,
        DecisionStatus.ACCEPTED,
        DecisionStatus.REJECTED,
        DecisionStatus.OUTCOME_RECORDED,
    ]
    assert DecisionStatus.PROPOSED == "proposed"
    assert str(DecisionStatus.ACCEPTED) == "accepted"


def test_decision_status_rejects_unknown() -> None:
    with pytest.raises(ValueError):
        DecisionStatus("executed")
    with pytest.raises(ValueError):
        DecisionStatus("pending")
    with pytest.raises(ValueError):
        DecisionStatus("PROPOSED")
