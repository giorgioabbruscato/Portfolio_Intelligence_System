"""CRUD-lite endpoints for assets and holdings."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from pis.api.deps import get_db_session
from pis.api.schemas import AssetOut, HoldingOut
from pis.models.asset import Asset
from pis.models.holding import Holding

router = APIRouter(tags=["portfolio"])


@router.get("/assets", response_model=list[AssetOut])
def list_assets(session: Session = Depends(get_db_session)) -> list[Asset]:
    return list(session.scalars(select(Asset).order_by(Asset.ticker)).all())


@router.get("/assets/{asset_id}", response_model=AssetOut)
def get_asset(asset_id: int, session: Session = Depends(get_db_session)) -> Asset:
    asset = session.get(Asset, asset_id)
    if asset is None:
        raise HTTPException(status_code=404, detail="asset not found")
    return asset


@router.get("/holdings", response_model=list[HoldingOut])
def list_holdings(session: Session = Depends(get_db_session)) -> list[Holding]:
    return list(session.scalars(select(Holding).order_by(Holding.id)).all())


@router.get("/holdings/{holding_id}", response_model=HoldingOut)
def get_holding(holding_id: int, session: Session = Depends(get_db_session)) -> Holding:
    holding = session.get(Holding, holding_id)
    if holding is None:
        raise HTTPException(status_code=404, detail="holding not found")
    return holding
