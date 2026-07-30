"""CRUD-lite endpoints for portfolios, assets, and holdings."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from pis.api.deps import get_db_session, require_api_key, require_portfolio
from pis.api.schemas import (
    AssetCreate,
    AssetOut,
    AssetUpdate,
    HoldingCreate,
    HoldingOut,
    HoldingUpdate,
    HoldingUpsert,
    PortfolioCreate,
    PortfolioOut,
    PortfolioUpdate,
)
from pis.models.asset import Asset
from pis.models.holding import DEFAULT_PORTFOLIO_ID, Holding
from pis.models.portfolio import Portfolio

router = APIRouter(tags=["portfolio"])


@router.get("/portfolios", response_model=list[PortfolioOut])
def list_portfolios(session: Session = Depends(get_db_session)) -> list[Portfolio]:
    return list(session.scalars(select(Portfolio).order_by(Portfolio.id)).all())


@router.post(
    "/portfolios",
    response_model=PortfolioOut,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_api_key)],
)
def create_portfolio(
    body: PortfolioCreate,
    session: Session = Depends(get_db_session),
) -> Portfolio:
    portfolio = Portfolio(
        id=body.id,
        name=body.name,
        base_currency=body.base_currency,
        cash_balance=body.cash_balance,
        benchmark_ticker=body.benchmark_ticker,
    )
    session.add(portfolio)
    try:
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="portfolio id already exists",
        ) from exc
    session.refresh(portfolio)
    return portfolio


@router.get("/portfolios/{portfolio_id}", response_model=PortfolioOut)
def get_portfolio(
    portfolio_id: str,
    session: Session = Depends(get_db_session),
) -> Portfolio:
    portfolio = session.get(Portfolio, portfolio_id)
    if portfolio is None:
        raise HTTPException(status_code=404, detail="portfolio not found")
    return portfolio


@router.patch(
    "/portfolios/{portfolio_id}",
    response_model=PortfolioOut,
    dependencies=[Depends(require_api_key)],
)
def update_portfolio(
    portfolio_id: str,
    body: PortfolioUpdate,
    session: Session = Depends(get_db_session),
) -> Portfolio:
    portfolio = session.get(Portfolio, portfolio_id)
    if portfolio is None:
        raise HTTPException(status_code=404, detail="portfolio not found")
    data = body.model_dump(exclude_unset=True)
    for key, value in data.items():
        setattr(portfolio, key, value)
    session.commit()
    session.refresh(portfolio)
    return portfolio


@router.delete(
    "/portfolios/{portfolio_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    response_class=Response,
    response_model=None,
    dependencies=[Depends(require_api_key)],
)
def delete_portfolio(
    portfolio_id: str,
    session: Session = Depends(get_db_session),
) -> None:
    """Delete a portfolio only when it has no dependent child rows.

    Policy: restrict (4xx), not cascade — holdings/metrics must be removed first.
    """
    portfolio = session.get(Portfolio, portfolio_id)
    if portfolio is None:
        raise HTTPException(status_code=404, detail="portfolio not found")

    holdings_count = session.scalar(
        select(func.count()).select_from(Holding).where(Holding.portfolio_id == portfolio_id)
    )
    if holdings_count:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="portfolio has holdings; delete or reassign them first",
        )

    session.delete(portfolio)
    try:
        session.commit()
    except IntegrityError as exc:
        # FK restrict on metrics_snapshot (and any other dependents).
        session.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="portfolio has dependent rows; remove them first",
        ) from exc


@router.get("/assets", response_model=list[AssetOut])
def list_assets(session: Session = Depends(get_db_session)) -> list[Asset]:
    return list(session.scalars(select(Asset).order_by(Asset.ticker)).all())


@router.post(
    "/assets",
    response_model=AssetOut,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_api_key)],
)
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


@router.patch(
    "/assets/{asset_id}",
    response_model=AssetOut,
    dependencies=[Depends(require_api_key)],
)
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


@router.delete(
    "/assets/{asset_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    response_class=Response,
    response_model=None,
    dependencies=[Depends(require_api_key)],
)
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
def list_holdings(
    portfolio_id: str = Query(default=DEFAULT_PORTFOLIO_ID, min_length=1, max_length=64),
    session: Session = Depends(get_db_session),
) -> list[Holding]:
    require_portfolio(session, portfolio_id)
    return list(
        session.scalars(
            select(Holding)
            .where(Holding.portfolio_id == portfolio_id)
            .order_by(Holding.id)
        ).all()
    )


@router.post(
    "/holdings",
    response_model=HoldingOut,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_api_key)],
)
def create_holding(
    body: HoldingCreate,
    session: Session = Depends(get_db_session),
) -> Holding:
    require_portfolio(session, body.portfolio_id)
    if session.get(Asset, body.asset_id) is None:
        raise HTTPException(status_code=404, detail="asset not found")
    holding = Holding(
        portfolio_id=body.portfolio_id,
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
            detail="holding already exists for asset in portfolio",
        ) from exc
    session.refresh(holding)
    return holding


@router.post(
    "/holdings/upsert",
    response_model=HoldingOut,
    dependencies=[Depends(require_api_key)],
)
def upsert_holding(
    body: HoldingUpsert,
    session: Session = Depends(get_db_session),
) -> Holding:
    """Create or update a holding by ticker (HITL dashboard write path)."""
    require_portfolio(session, body.portfolio_id)
    normalized = body.ticker.strip().upper()
    asset = session.scalar(select(Asset).where(Asset.ticker == normalized))
    if asset is None:
        asset = Asset(
            ticker=normalized,
            type=body.type,
            currency=body.currency,
            sector=body.sector,
        )
        session.add(asset)
        session.flush()

    holding = session.scalar(
        select(Holding).where(
            Holding.portfolio_id == body.portfolio_id,
            Holding.asset_id == asset.id,
        )
    )
    if holding is None:
        holding = Holding(
            portfolio_id=body.portfolio_id,
            asset_id=asset.id,
            quantity=body.quantity,
            avg_cost=body.avg_cost,
        )
        session.add(holding)
    else:
        holding.quantity = body.quantity
        holding.avg_cost = body.avg_cost

    session.commit()
    session.refresh(holding)
    return holding


@router.get("/holdings/{holding_id}", response_model=HoldingOut)
def get_holding(holding_id: int, session: Session = Depends(get_db_session)) -> Holding:
    holding = session.get(Holding, holding_id)
    if holding is None:
        raise HTTPException(status_code=404, detail="holding not found")
    return holding


@router.patch(
    "/holdings/{holding_id}",
    response_model=HoldingOut,
    dependencies=[Depends(require_api_key)],
)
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


@router.delete(
    "/holdings/{holding_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    response_class=Response,
    response_model=None,
    dependencies=[Depends(require_api_key)],
)
def delete_holding(
    holding_id: int,
    session: Session = Depends(get_db_session),
) -> None:
    holding = session.get(Holding, holding_id)
    if holding is None:
        raise HTTPException(status_code=404, detail="holding not found")
    session.delete(holding)
    session.commit()
