"""Shared domain enumerations."""

from enum import StrEnum


class AssetType(StrEnum):
    """Supported instrument categories."""

    ETF = "ETF"
    STOCK = "STOCK"
    BOND = "BOND"
    CRYPTO = "CRYPTO"
    CASH = "CASH"


class DecisionStatus(StrEnum):
    """HITL decision lifecycle states (advise → accept/reject → outcome)."""

    PROPOSED = "proposed"
    ACCEPTED = "accepted"
    REJECTED = "rejected"
    OUTCOME_RECORDED = "outcome_recorded"


class AlertMetric(StrEnum):
    """Portfolio metrics that alert rules may watch (notify only; never trade)."""

    DRAWDOWN = "drawdown"
    SECTOR_WEIGHT_MAX = "sector_weight_max"
    CASH_MIN = "cash_min"
    SHARPE = "sharpe"


class AlertOperator(StrEnum):
    """Comparison operators for alert thresholds."""

    LT = "lt"
    LTE = "lte"
    GT = "gt"
    GTE = "gte"
    EQ = "eq"
