"""API response/request schemas for assets and holdings."""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from pis.models.enums import AssetType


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
