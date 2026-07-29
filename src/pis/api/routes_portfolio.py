"""CRUD-lite endpoints for assets and holdings."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from pis.api.deps import get_db_session
from pis.api.schemas import (
    AssetCreate,
    AssetOut,
    AssetUpdate,
    HoldingCreate,
    HoldingOut,
    HoldingUpdate,
)
from pis.models.asset import Asset
from pis.models.holding import Holding

router = APIRouter(tags=["portfolio"])


@router.get("/assets", response_model=list[AssetOut])
def list_assets(session: Session = Depends(get_db_session)) -> list[Asset]:
    return list(session.scalars(select(Asset).order_by(Asset.ticker)).all())


@router.post("/assets", response_model=AssetOut, status_code=status.HTTP_201_CREATED)
def create_asset(
    body: AssetCreate,
    session: Session = Depends(get_db_session),
) -> Asset:
    asset = Asset(
        ticker=body.ticker,
        type=body.type,
        currency=body.currency,
        sector=body.sector,
    )
    session.add(asset)
    try:
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="ticker already exists",
        ) from exc
    session.refresh(asset)
    return asset


@router.get("/assets/{asset_id}", response_model=AssetOut)
def get_asset(asset_id: int, session: Session = Depends(get_db_session)) -> Asset:
    asset = session.get(Asset, asset_id)
    if asset is None:
        raise HTTPException(status_code=404, detail="asset not found")
    return asset


@router.patch("/assets/{asset_id}", response_model=AssetOut)
def update_asset(
    asset_id: int,
    body: AssetUpdate,
    session: Session = Depends(get_db_session),
) -> Asset:
    asset = session.get(Asset, asset_id)
    if asset is None:
        raise HTTPException(status_code=404, detail="asset not found")
    data = body.model_dump(exclude_unset=True)
    for key, value in data.items():
        setattr(asset, key, value)
    try:
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="ticker already exists",
        ) from exc
    session.refresh(asset)
    return asset


@router.delete("/assets/{asset_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_asset(
    asset_id: int,
    session: Session = Depends(get_db_session),
) -> None:
    asset = session.get(Asset, asset_id)
    if asset is None:
        raise HTTPException(status_code=404, detail="asset not found")
    session.delete(asset)
    session.commit()


@router.get("/holdings", response_model=list[HoldingOut])
def list_holdings(session: Session = Depends(get_db_session)) -> list[Holding]:
    return list(session.scalars(select(Holding).order_by(Holding.id)).all())


@router.post("/holdings", response_model=HoldingOut, status_code=status.HTTP_201_CREATED)
def create_holding(
    body: HoldingCreate,
    session: Session = Depends(get_db_session),
) -> Holding:
    if session.get(Asset, body.asset_id) is None:
        raise HTTPException(status_code=404, detail="asset not found")
    holding = Holding(
        asset_id=body.asset_id,
        quantity=body.quantity,
        avg_cost=body.avg_cost,
    )
    session.add(holding)
    try:
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="holding already exists for asset",
        ) from exc
    session.refresh(holding)
    return holding


@router.get("/holdings/{holding_id}", response_model=HoldingOut)
def get_holding(holding_id: int, session: Session = Depends(get_db_session)) -> Holding:
    holding = session.get(Holding, holding_id)
    if holding is None:
        raise HTTPException(status_code=404, detail="holding not found")
    return holding


@router.patch("/holdings/{holding_id}", response_model=HoldingOut)
def update_holding(
    holding_id: int,
    body: HoldingUpdate,
    session: Session = Depends(get_db_session),
) -> Holding:
    holding = session.get(Holding, holding_id)
    if holding is None:
        raise HTTPException(status_code=404, detail="holding not found")
    data = body.model_dump(exclude_unset=True)
    for key, value in data.items():
        setattr(holding, key, value)
    session.commit()
    session.refresh(holding)
    return holding


@router.delete("/holdings/{holding_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_holding(
    holding_id: int,
    session: Session = Depends(get_db_session),
) -> None:
    holding = session.get(Holding, holding_id)
    if holding is None:
        raise HTTPException(status_code=404, detail="holding not found")
    session.delete(holding)
    session.commit()
