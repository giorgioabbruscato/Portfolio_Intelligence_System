"""API response/request schemas for assets, holdings, and portfolios."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from pis.models.enums import AssetType


def _normalize_optional_ticker(value: str | None) -> str | None:
    if value is None:
        return None
    normalized = value.strip().upper()
    return normalized or None


class PortfolioOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    name: str
    base_currency: str
    cash_balance: Decimal
    benchmark_ticker: str | None = None
    created_at: datetime


class PortfolioCreate(BaseModel):
    """Payload to create a portfolio entity."""

    id: str = Field(min_length=1, max_length=64)
    name: str = Field(min_length=1, max_length=128)
    base_currency: str = Field(min_length=1, max_length=8)
    cash_balance: Decimal = Field(default=Decimal("0"), ge=0)
    benchmark_ticker: str | None = Field(default=None, max_length=32)

    @field_validator("benchmark_ticker")
    @classmethod
    def _normalize_benchmark_ticker(cls, value: str | None) -> str | None:
        return _normalize_optional_ticker(value)


class PortfolioUpdate(BaseModel):
    """Partial update for a portfolio; omitted fields are left unchanged."""

    name: str | None = Field(default=None, min_length=1, max_length=128)
    base_currency: str | None = Field(default=None, min_length=1, max_length=8)
    cash_balance: Decimal | None = Field(default=None, ge=0)
    benchmark_ticker: str | None = Field(default=None, max_length=32)

    @field_validator("benchmark_ticker")
    @classmethod
    def _normalize_benchmark_ticker(cls, value: str | None) -> str | None:
        return _normalize_optional_ticker(value)


class AssetOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    ticker: str
    type: AssetType
    currency: str
    sector: str | None = None


class AssetCreate(BaseModel):
    """Payload to create an asset."""

    ticker: str = Field(min_length=1, max_length=32)
    type: AssetType
    currency: str = Field(min_length=1, max_length=8)
    sector: str | None = Field(default=None, max_length=64)


class AssetUpdate(BaseModel):
    """Partial update for an asset; omitted fields are left unchanged."""

    ticker: str | None = Field(default=None, min_length=1, max_length=32)
    type: AssetType | None = None
    currency: str | None = Field(default=None, min_length=1, max_length=8)
    sector: str | None = Field(default=None, max_length=64)


class HoldingOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    portfolio_id: str
    asset_id: int
    quantity: float
    avg_cost: float
    updated_at: datetime


class HoldingCreate(BaseModel):
    """Payload to create a holding linked to an existing asset."""

    portfolio_id: str = Field(default="default", min_length=1, max_length=64)
    asset_id: int
    quantity: float = Field(ge=0)
    avg_cost: float = Field(ge=0)


class HoldingUpdate(BaseModel):
    """Partial update for a holding; omitted fields are left unchanged."""

    quantity: float | None = Field(default=None, ge=0)
    avg_cost: float | None = Field(default=None, ge=0)


class HoldingUpsert(BaseModel):
    """Upsert a holding by ticker (creates the asset when missing)."""

    portfolio_id: str = Field(default="default", min_length=1, max_length=64)
    ticker: str = Field(min_length=1, max_length=32)
    quantity: float = Field(ge=0)
    avg_cost: float = Field(ge=0)
    type: AssetType = AssetType.STOCK
    currency: str = Field(default="USD", min_length=1, max_length=8)
    sector: str | None = Field(default=None, max_length=64)


class HoldingImportRowOut(BaseModel):
    """One row in a holdings CSV import report (planned or applied)."""

    line_number: int
    status: str
    ticker: str | None = None
    portfolio_id: str | None = None
    quantity: float | None = None
    avg_cost: float | None = None
    holding_id: int | None = None
    message: str | None = None


class HoldingImportErrorOut(BaseModel):
    """Parse/validation error for a holdings CSV import."""

    line_number: int
    message: str


class HoldingImportReport(BaseModel):
    """HITL import report: dry-run never writes; apply upserts only when dry_run=false."""

    dry_run: bool
    applied_count: int
    planned_count: int
    error_count: int
    rows: list[HoldingImportRowOut]
    errors: list[HoldingImportErrorOut]
