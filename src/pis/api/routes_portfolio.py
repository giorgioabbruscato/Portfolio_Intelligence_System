"""CRUD-lite endpoints for portfolios, assets, and holdings."""

from __future__ import annotations

from fastapi import (
    APIRouter,
    Depends,
    File,
    HTTPException,
    Query,
    Response,
    UploadFile,
    status,
)
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from pis.api.deps import get_current_user, get_db_session, require_api_key, require_portfolio
from pis.api.schemas import (
    AssetCreate,
    AssetOut,
    AssetUpdate,
    HoldingCreate,
    HoldingImportErrorOut,
    HoldingImportReport,
    HoldingImportRowOut,
    HoldingOut,
    HoldingUpdate,
    HoldingUpsert,
    PortfolioCreate,
    PortfolioOut,
    PortfolioUpdate,
)
from pis.models.asset import Asset
from pis.models.enums import AssetType
from pis.models.holding import DEFAULT_PORTFOLIO_ID, Holding
from pis.models.portfolio import Portfolio
from pis.models.user import User
from pis.services.audit import (
    ACTION_HOLDINGS_CREATE,
    ACTION_HOLDINGS_DELETE,
    ACTION_HOLDINGS_IMPORT,
    ACTION_HOLDINGS_UPDATE,
    ACTION_HOLDINGS_UPSERT,
    record_audit,
)
from pis.services.holdings_import import import_holdings_csv

router = APIRouter(tags=["portfolio"])


@router.get("/portfolios", response_model=list[PortfolioOut])
def list_portfolios(
    session: Session = Depends(get_db_session),
    user: User | None = Depends(get_current_user),
) -> list[Portfolio]:
    stmt = select(Portfolio).order_by(Portfolio.id)
    if user is not None:
        # Own portfolios + unowned (legacy/default); never another user's.
        stmt = stmt.where(
            (Portfolio.owner_user_id == user.id) | (Portfolio.owner_user_id.is_(None))
        )
    return list(session.scalars(stmt).all())


@router.post(
    "/portfolios",
    response_model=PortfolioOut,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_api_key)],
)
def create_portfolio(
    body: PortfolioCreate,
    session: Session = Depends(get_db_session),
    user: User | None = Depends(get_current_user),
) -> Portfolio:
    portfolio = Portfolio(
        id=body.id,
        name=body.name,
        base_currency=body.base_currency,
        cash_balance=body.cash_balance,
        benchmark_ticker=body.benchmark_ticker,
        owner_user_id=user.id if user is not None else None,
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
    user: User | None = Depends(get_current_user),
) -> Portfolio:
    return require_portfolio(session, portfolio_id, owner=user)


@router.patch(
    "/portfolios/{portfolio_id}",
    response_model=PortfolioOut,
    dependencies=[Depends(require_api_key)],
)
def update_portfolio(
    portfolio_id: str,
    body: PortfolioUpdate,
    session: Session = Depends(get_db_session),
    user: User | None = Depends(get_current_user),
) -> Portfolio:
    portfolio = require_portfolio(session, portfolio_id, owner=user)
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
    user: User | None = Depends(get_current_user),
) -> None:
    """Delete a portfolio only when it has no dependent child rows.

    Policy: restrict (4xx), not cascade — holdings/metrics must be removed first.
    """
    portfolio = require_portfolio(session, portfolio_id, owner=user)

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


@router.get(
    "/holdings",
    response_model=list[HoldingOut],
    dependencies=[Depends(require_api_key)],
)
def list_holdings(
    portfolio_id: str = Query(default=DEFAULT_PORTFOLIO_ID, min_length=1, max_length=64),
    session: Session = Depends(get_db_session),
    user: User | None = Depends(get_current_user),
) -> list[Holding]:
    require_portfolio(session, portfolio_id, owner=user)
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
    user: User | None = Depends(get_current_user),
) -> Holding:
    require_portfolio(session, body.portfolio_id, owner=user)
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
        session.flush()
        record_audit(
            session,
            action=ACTION_HOLDINGS_CREATE,
            user=user,
            resource_type="holding",
            resource_id=str(holding.id),
            details={
                "portfolio_id": body.portfolio_id,
                "asset_id": body.asset_id,
                "quantity": float(body.quantity),
                "avg_cost": float(body.avg_cost),
            },
            commit=False,
        )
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
    user: User | None = Depends(get_current_user),
) -> Holding:
    """Create or update a holding by ticker (HITL dashboard write path)."""
    require_portfolio(session, body.portfolio_id, owner=user)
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

    record_audit(
        session,
        action=ACTION_HOLDINGS_UPSERT,
        user=user,
        resource_type="holding",
        resource_id=str(holding.id) if holding.id is not None else None,
        details={
            "portfolio_id": body.portfolio_id,
            "ticker": normalized,
            "quantity": float(body.quantity),
            "avg_cost": float(body.avg_cost),
        },
        commit=False,
    )
    session.commit()
    session.refresh(holding)
    return holding


@router.post(
    "/holdings/import",
    response_model=HoldingImportReport,
    dependencies=[Depends(require_api_key)],
)
async def import_holdings(
    file: UploadFile = File(..., description="Holdings CSV (ticker, quantity, avg_cost)"),
    dry_run: bool = Query(
        True,
        description="If true (default), report only — no DB writes. Set false to apply upserts.",
    ),
    portfolio_id: str = Query(
        default=DEFAULT_PORTFOLIO_ID,
        min_length=1,
        max_length=64,
        description="Default portfolio when CSV omits portfolio / portfolio_id",
    ),
    asset_type: AssetType = Query(
        default=AssetType.STOCK,
        description="Asset type used when creating missing tickers on apply",
    ),
    currency: str = Query(
        default="USD",
        min_length=1,
        max_length=8,
        description="Currency used when creating missing tickers on apply",
    ),
    session: Session = Depends(get_db_session),
    user: User | None = Depends(get_current_user),
) -> HoldingImportReport:
    """Import holdings from CSV with HITL dry-run → explicit apply.

    ``dry_run=true`` (default): parse + plan upserts; **does not** write the DB.
    ``dry_run=false``: upsert assets/holdings for valid rows only; parse/row errors
    are reported and skipped. Requires ``X-API-Key`` when ``PIS_API_KEY`` is set.
    """
    require_portfolio(session, portfolio_id, owner=user)
    raw = await file.read()
    if not raw and file.filename is None:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="CSV file is required",
        )

    outcome = import_holdings_csv(
        session,
        raw,
        dry_run=dry_run,
        default_portfolio_id=portfolio_id,
        default_asset_type=asset_type,
        default_currency=currency,
        owner=user,
    )
    if not dry_run:
        record_audit(
            session,
            action=ACTION_HOLDINGS_IMPORT,
            user=user,
            resource_type="portfolio",
            resource_id=portfolio_id,
            details={
                "applied_count": outcome.applied_count,
                "planned_count": outcome.planned_count,
                "error_count": outcome.error_count,
                "dry_run": False,
            },
        )
    return HoldingImportReport(
        dry_run=outcome.dry_run,
        applied_count=outcome.applied_count,
        planned_count=outcome.planned_count,
        error_count=outcome.error_count,
        rows=[
            HoldingImportRowOut(
                line_number=r.line_number,
                status=r.status,
                ticker=r.ticker,
                portfolio_id=r.portfolio_id,
                quantity=r.quantity,
                avg_cost=r.avg_cost,
                holding_id=r.holding_id,
                message=r.message,
            )
            for r in outcome.rows
        ],
        errors=[
            HoldingImportErrorOut(line_number=e.line_number, message=e.message)
            for e in outcome.parse_errors
        ],
    )


@router.get(
    "/holdings/{holding_id}",
    response_model=HoldingOut,
    dependencies=[Depends(require_api_key)],
)
def get_holding(
    holding_id: int,
    session: Session = Depends(get_db_session),
    user: User | None = Depends(get_current_user),
) -> Holding:
    holding = session.get(Holding, holding_id)
    if holding is None:
        raise HTTPException(status_code=404, detail="holding not found")
    require_portfolio(session, holding.portfolio_id, owner=user)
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
    user: User | None = Depends(get_current_user),
) -> Holding:
    holding = session.get(Holding, holding_id)
    if holding is None:
        raise HTTPException(status_code=404, detail="holding not found")
    require_portfolio(session, holding.portfolio_id, owner=user)
    data = body.model_dump(exclude_unset=True)
    for key, value in data.items():
        setattr(holding, key, value)
    record_audit(
        session,
        action=ACTION_HOLDINGS_UPDATE,
        user=user,
        resource_type="holding",
        resource_id=str(holding_id),
        details={"fields": sorted(data.keys()), "portfolio_id": holding.portfolio_id},
        commit=False,
    )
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
    user: User | None = Depends(get_current_user),
) -> None:
    holding = session.get(Holding, holding_id)
    if holding is None:
        raise HTTPException(status_code=404, detail="holding not found")
    require_portfolio(session, holding.portfolio_id, owner=user)
    portfolio_id = holding.portfolio_id
    record_audit(
        session,
        action=ACTION_HOLDINGS_DELETE,
        user=user,
        resource_type="holding",
        resource_id=str(holding_id),
        details={"portfolio_id": portfolio_id},
        commit=False,
    )
    session.delete(holding)
    session.commit()
