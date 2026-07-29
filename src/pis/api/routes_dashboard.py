"""Dashboard HTML views."""

from __future__ import annotations

from pathlib import Path
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy import select
from sqlalchemy.orm import Session

from pis.agents.analytics.agent import AnalyticsAgent
from pis.api.deps import get_db_session
from pis.models.asset import Asset
from pis.models.holding import Holding

router = APIRouter(tags=["dashboard"])
templates = Jinja2Templates(directory=str(Path(__file__).resolve().parent / "templates"))


@router.get("/dashboard", response_class=HTMLResponse)
def dashboard(
    request: Request,
    session: Annotated[Session, Depends(get_db_session)],
    portfolio_id: str = Query(default="default"),
) -> HTMLResponse:
    rows = session.execute(
        select(Holding, Asset)
        .join(Asset, Holding.asset_id == Asset.id)
        .where(Holding.portfolio_id == portfolio_id)
    ).all()
    holdings = [
        {
            "ticker": asset.ticker,
            "quantity": float(holding.quantity),
            "avg_cost": float(holding.avg_cost),
            "sector": asset.sector,
        }
        for holding, asset in rows
    ]
    snapshot = AnalyticsAgent(session).latest_snapshot(portfolio_id)
    metrics: dict[str, Any] | None = None
    if snapshot is not None:
        metrics = {
            "portfolio_id": snapshot.portfolio_id,
            "sharpe": snapshot.sharpe,
            "drawdown": snapshot.drawdown,
            "exposures_json": snapshot.exposures_json,
        }
    return templates.TemplateResponse(
        request,
        "dashboard.html",
        {
            "holdings": holdings,
            "metrics": metrics,
            "portfolio_id": portfolio_id,
        },
    )
