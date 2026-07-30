"""Tests for domain enums."""

import pytest

from pis.models.enums import AlertMetric, AlertOperator, AssetType, DecisionStatus


def test_asset_type_values() -> None:
    assert AssetType.ETF.value == "ETF"
    assert AssetType.STOCK.value == "STOCK"
    assert AssetType.BOND.value == "BOND"
    assert AssetType.CRYPTO.value == "CRYPTO"
    assert AssetType.CASH.value == "CASH"


def test_asset_type_serialize_deserialize() -> None:
    assert AssetType("ETF") is AssetType.ETF
    assert AssetType("STOCK") is AssetType.STOCK
    assert AssetType("BOND") is AssetType.BOND
    assert AssetType("CRYPTO") is AssetType.CRYPTO
    assert AssetType("CASH") is AssetType.CASH
    assert list(AssetType) == [
        AssetType.ETF,
        AssetType.STOCK,
        AssetType.BOND,
        AssetType.CRYPTO,
        AssetType.CASH,
    ]


def test_asset_type_rejects_unknown() -> None:
    with pytest.raises(ValueError):
        AssetType("OPTION")
    with pytest.raises(ValueError):
        AssetType("FUTURE")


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


def test_alert_metric_serialize_deserialize() -> None:
    assert AlertMetric("drawdown") is AlertMetric.DRAWDOWN
    assert AlertMetric("sector_weight_max") is AlertMetric.SECTOR_WEIGHT_MAX
    assert AlertMetric("cash_min") is AlertMetric.CASH_MIN
    assert AlertMetric("sharpe") is AlertMetric.SHARPE
    assert list(AlertMetric) == [
        AlertMetric.DRAWDOWN,
        AlertMetric.SECTOR_WEIGHT_MAX,
        AlertMetric.CASH_MIN,
        AlertMetric.SHARPE,
    ]


def test_alert_metric_rejects_unknown() -> None:
    with pytest.raises(ValueError):
        AlertMetric("price")
    with pytest.raises(ValueError):
        AlertMetric("DRAWDOWN")


def test_alert_operator_serialize_deserialize() -> None:
    assert AlertOperator("lt") is AlertOperator.LT
    assert AlertOperator("lte") is AlertOperator.LTE
    assert AlertOperator("gt") is AlertOperator.GT
    assert AlertOperator("gte") is AlertOperator.GTE
    assert AlertOperator("eq") is AlertOperator.EQ
    assert list(AlertOperator) == [
        AlertOperator.LT,
        AlertOperator.LTE,
        AlertOperator.GT,
        AlertOperator.GTE,
        AlertOperator.EQ,
    ]


def test_alert_operator_rejects_unknown() -> None:
    with pytest.raises(ValueError):
        AlertOperator("ne")
    with pytest.raises(ValueError):
        AlertOperator("GT")
