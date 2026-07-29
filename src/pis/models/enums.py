"""Shared domain enumerations."""

from enum import StrEnum


class AssetType(StrEnum):
    """Supported instrument categories."""

    ETF = "ETF"
    STOCK = "STOCK"
