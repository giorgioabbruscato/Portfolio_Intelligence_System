"""Shared domain enumerations."""

from enum import StrEnum


class AssetType(StrEnum):
    """Supported instrument categories."""

    ETF = "ETF"
    STOCK = "STOCK"
    CASH = "CASH"


class DecisionStatus(StrEnum):
    """HITL decision lifecycle states (advise → accept/reject → outcome)."""

    PROPOSED = "proposed"
    ACCEPTED = "accepted"
    REJECTED = "rejected"
    OUTCOME_RECORDED = "outcome_recorded"
