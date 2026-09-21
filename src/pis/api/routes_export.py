"""Portfolio-scoped data export (CSV / JSON). Read-only; never mutates holdings."""

from __future__ import annotations

import re
from datetime import datetime
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import JSONResponse, PlainTextResponse, Response
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from pis.agents.analytics.agent import AnalyticsAgent
from pis.agents.journal.agent import JournalAgent
from pis.api.deps import get_current_user, get_db_session, require_api_key, require_portfolio
from pis.models.user import User
from pis.api.routes_analytics import get_analytics_agent
from pis.api.routes_journal import get_journal_agent
from pis.models.holding import DEFAULT_PORTFOLIO_ID, Holding
from pis.services.export_data import (
    holdings_export_rows,
    holdings_to_csv,
    journal_export_rows,
    journal_to_csv,
    metrics_export_rows,
    metrics_to_csv,
)

router = APIRouter(prefix="/export", tags=["export"])

ExportFormat = Literal["json", "csv"]

# ASCII token for Content-Disposition filenames: no quotes, CR/LF, paths, or unicode.
_UNSAFE_FILENAME_CHARS = re.compile(r"[^A-Za-z0-9_-]+")
_SAFE_CSV_FILENAME = re.compile(r"^[A-Za-z0-9_-]+\.csv$")


def sanitize_export_filename_token(portfolio_id: str) -> str:
    """Reduce ``portfolio_id`` to a charset-safe token for download filenames."""
    token = _UNSAFE_FILENAME_CHARS.sub("_", portfolio_id)
    token = re.sub(r"_+", "_", token).strip("_-")
    return token or "portfolio"


def export_csv_filename(kind: str, portfolio_id: str) -> str:
    """Build ``{kind}_{safe_id}.csv`` for a Content-Disposition ``filename``."""
    prefix = _UNSAFE_FILENAME_CHARS.sub("_", kind).strip("_-") or "export"
    return f"{prefix}_{sanitize_export_filename_token(portfolio_id)}.csv"


def _csv_response(body: str, filename: str) -> Response:
    if not _SAFE_CSV_FILENAME.fullmatch(filename):
        filename = "export.csv"
    return PlainTextResponse(
        content=body,
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.get("/holdings", dependencies=[Depends(require_api_key)])
def export_holdings(
    session: Annotated[Session, Depends(get_db_session)],
    user: Annotated[User | None, Depends(get_current_user)],
    portfolio_id: str = Query(
        default=DEFAULT_PORTFOLIO_ID,
        min_length=1,
        max_length=64,
        description="Portfolio to export (scoped; other portfolios excluded)",
    ),
    format: ExportFormat = Query(
        default="json",
        description="Response format: json (default) or csv",
    ),
) -> Response:
    """Export holdings for one portfolio as JSON or import-compatible CSV."""
    require_portfolio(session, portfolio_id, owner=user)
    holdings = list(
        session.scalars(
            select(Holding)
            .options(joinedload(Holding.asset))
            .where(Holding.portfolio_id == portfolio_id)
            .order_by(Holding.id)
        ).unique().all()
    )
    rows = [
        {
            "ticker": h.asset.ticker,
            "quantity": h.quantity,
            "avg_cost": h.avg_cost,
            "portfolio_id": h.portfolio_id,
        }
        for h in holdings
    ]
    if format == "csv":
        return _csv_response(
            holdings_to_csv(rows),
            filename=export_csv_filename("holdings", portfolio_id),
        )
    return JSONResponse(
        content={
            "portfolio_id": portfolio_id,
            "holdings": holdings_export_rows(rows),
        }
    )


@router.get("/metrics/history", dependencies=[Depends(require_api_key)])
def export_metrics_history(
    session: Annotated[Session, Depends(get_db_session)],
    agent: Annotated[AnalyticsAgent, Depends(get_analytics_agent)],
    user: Annotated[User | None, Depends(get_current_user)],
    portfolio_id: str = Query(
        default=DEFAULT_PORTFOLIO_ID,
        min_length=1,
        max_length=64,
        description="Portfolio whose metrics history to export",
    ),
    format: ExportFormat = Query(
        default="json",
        description="Response format: json (default) or csv",
    ),
    start: datetime | None = Query(
        default=None, description="Inclusive start of snapshot time range"
    ),
    end: datetime | None = Query(
        default=None, description="Inclusive end of snapshot time range"
    ),
) -> Response:
    """Export metrics snapshots for one portfolio as JSON or CSV (read-only)."""
    require_portfolio(session, portfolio_id, owner=user)
    if start is not None and end is not None and start > end:
        raise HTTPException(status_code=400, detail="start must be <= end")
    snapshots = agent.list_snapshots(portfolio_id, start=start, end=end)
    raw: list[dict[str, Any]] = [
        {
            "time": s.time,
            "portfolio_id": s.portfolio_id,
            "sharpe": s.sharpe,
            "drawdown": s.drawdown,
            "hhi": s.hhi,
            "beta": s.beta,
            "exposures_json": s.exposures_json,
        }
        for s in snapshots
    ]
    if format == "csv":
        return _csv_response(
            metrics_to_csv(raw),
            filename=export_csv_filename("metrics_history", portfolio_id),
        )
    return JSONResponse(
        content={
            "portfolio_id": portfolio_id,
            "snapshots": metrics_export_rows(raw),
        }
    )


@router.get("/journal", dependencies=[Depends(require_api_key)])
def export_journal(
    session: Annotated[Session, Depends(get_db_session)],
    agent: Annotated[JournalAgent, Depends(get_journal_agent)],
    user: Annotated[User | None, Depends(get_current_user)],
    portfolio_id: str = Query(
        default=DEFAULT_PORTFOLIO_ID,
        min_length=1,
        max_length=64,
        description="Portfolio whose journal entries to export",
    ),
    format: ExportFormat = Query(
        default="json",
        description="Response format: json (default) or csv",
    ),
) -> Response:
    """Export journal entries for one portfolio as JSON or CSV (no embeddings)."""
    require_portfolio(session, portfolio_id, owner=user)
    entries = agent.list_entries(portfolio_id=portfolio_id)
    raw: list[dict[str, Any]] = [
        {
            "id": e.id,
            "date": e.date,
            "decision": e.decision,
            "reasoning_text": e.reasoning_text,
            "status": e.status,
            "portfolio_id": e.portfolio_id,
            "outcome_json": e.outcome_json,
        }
        for e in entries
    ]
    if format == "csv":
        return _csv_response(
            journal_to_csv(raw),
            filename=export_csv_filename("journal", portfolio_id),
        )
    return JSONResponse(
        content={
            "portfolio_id": portfolio_id,
            "entries": journal_export_rows(raw),
        }
    )
