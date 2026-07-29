"""API response/request schemas for assets and holdings."""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict

from pis.models.enums import AssetType


class AssetOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    ticker: str
    type: AssetType
    currency: str
    sector: str | None = None


class HoldingOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    asset_id: int
    quantity: float
    avg_cost: float
    updated_at: datetime
