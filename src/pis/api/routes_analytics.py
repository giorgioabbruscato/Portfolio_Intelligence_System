"""Analytics API endpoints."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session

from pis.agents.analytics.agent import AnalyticsAgent
from pis.agents.analytics.metrics import (
    EmptySeriesError,
    MissingFxRateError,
    ZeroMarketValueError,
)
from pis.api.deps import get_current_user, get_db_session, require_api_key, require_portfolio
from pis.api.pagination import DEFAULT_LIST_LIMIT, ListLimitQuery, ListOffsetQuery
from pis.models.metrics_snapshot import MetricsSnapshot
from pis.models.portfolio import Portfolio
from pis.models.user import User

router = APIRouter(prefix="/analytics", tags=["analytics"])


class MetricsOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    time: datetime
    portfolio_id: str
    sharpe: float | None
    drawdown: float | None
    exposures_json: dict[str, Any]
    hhi: float | None = None
    beta: float | None = None
    extended_json: dict[str, Any] | None = None
    # Portfolio context (§14): cash / FX base / benchmark reflected on metrics reads.
    cash_balance: Decimal = Field(default=Decimal("0"))
    base_currency: str | None = None
    benchmark_ticker: str | None = None


class MetricsHistoryOut(BaseModel):
    """Time-ordered metrics snapshots (Python/Analytics only; no LLM)."""

    portfolio_id: str
    snapshots: list[MetricsOut]
    # Convenience series for charts (§17.6): scalars over snapshot times.
    series: dict[str, list[dict[str, Any]]]
    limit: int
    offset: int


def get_analytics_agent(session: Session = Depends(get_db_session)) -> AnalyticsAgent:
    return AnalyticsAgent(session)


def _metrics_out(snapshot: MetricsSnapshot, portfolio: Portfolio) -> MetricsOut:
    cash = portfolio.cash_balance
    return MetricsOut(
        time=snapshot.time,
        portfolio_id=snapshot.portfolio_id,
        sharpe=snapshot.sharpe,
        drawdown=snapshot.drawdown,
        exposures_json=snapshot.exposures_json,
        hhi=snapshot.hhi,
        beta=snapshot.beta,
        extended_json=snapshot.extended_json,
        cash_balance=Decimal("0") if cash is None else cash,
        base_currency=portfolio.base_currency,
        benchmark_ticker=portfolio.benchmark_ticker,
    )


def _history_series(snapshots: list[MetricsSnapshot]) -> dict[str, list[dict[str, Any]]]:
    """Build chart-friendly scalar series from persisted snapshot fields."""

    def _points(attr: str) -> list[dict[str, Any]]:
        points: list[dict[str, Any]] = []
        for snap in snapshots:
            val = getattr(snap, attr)
            points.append(
                {
                    "t": snap.time.isoformat(),
                    "v": None if val is None else float(val),
                }
            )
        return points

    return {
        "sharpe": _points("sharpe"),
        "drawdown": _points("drawdown"),
        "hhi": _points("hhi"),
        "beta": _points("beta"),
    }


@router.get(
    "/metrics/{portfolio_id}/history",
    response_model=MetricsHistoryOut,
    dependencies=[Depends(require_api_key)],
)
def get_metrics_history(
    portfolio_id: str,
    session: Annotated[Session, Depends(get_db_session)],
    agent: Annotated[AnalyticsAgent, Depends(get_analytics_agent)],
    user: Annotated[User | None, Depends(get_current_user)],
    start: datetime | None = Query(
        default=None, description="Inclusive start of snapshot time range"
    ),
    end: datetime | None = Query(
        default=None, description="Inclusive end of snapshot time range"
    ),
    limit: ListLimitQuery = DEFAULT_LIST_LIMIT,
    offset: ListOffsetQuery = 0,
) -> MetricsHistoryOut:
    """Return metrics history for a portfolio (DB/Analytics numbers only).

    Each snapshot may include ``beta`` and ``extended_json`` (correlation matrix,
    equity curve, rolling series, contributions) when previously persisted.
    Response rows also include current portfolio cash / base_currency / benchmark.
    Results are capped (default ``limit=50``, max 200) to the newest window,
    then returned in ascending time for charts. Use ``offset`` to page older
    snapshots past the cap.
    """
    portfolio = require_portfolio(session, portfolio_id, owner=user)
    if start is not None and end is not None and start > end:
        raise HTTPException(status_code=400, detail="start must be <= end")
    snapshots = agent.list_snapshots(
        portfolio_id,
        start=start,
        end=end,
        limit=limit,
        offset=offset,
        newest_first=True,
    )
    snapshots = list(reversed(snapshots))
    return MetricsHistoryOut(
        portfolio_id=portfolio_id,
        snapshots=[_metrics_out(s, portfolio) for s in snapshots],
        series=_history_series(snapshots),
        limit=limit,
        offset=offset,
    )


@router.post(
    "/metrics/{portfolio_id}/compute",
    response_model=MetricsOut,
    dependencies=[Depends(require_api_key)],
)
def compute_metrics(
    portfolio_id: str,
    session: Annotated[Session, Depends(get_db_session)],
    agent: Annotated[AnalyticsAgent, Depends(get_analytics_agent)],
    user: Annotated[User | None, Depends(get_current_user)],
) -> MetricsOut:
    """Recompute and persist a metrics snapshot (Python/Analytics only; no holdings mutate).

    Side-effecting write — requires ``X-API-Key`` when ``PIS_API_KEY`` is set.
    Prefer this over the former ``GET …?compute=true`` side effect.
    """
    portfolio = require_portfolio(session, portfolio_id, owner=user)
    try:
        snapshot = agent.compute_and_persist(portfolio_id)
    except (MissingFxRateError, EmptySeriesError, ZeroMarketValueError) as exc:
        # Domain failures (missing FX, empty/short series, absent benchmark,
        # zero invested market value) → 422, not 500 / ZeroDivisionError.
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(exc),
        ) from exc
    return _metrics_out(snapshot, portfolio)


@router.get(
    "/metrics/{portfolio_id}",
    response_model=MetricsOut,
    dependencies=[Depends(require_api_key)],
)
def get_metrics(
    portfolio_id: str,
    session: Annotated[Session, Depends(get_db_session)],
    agent: Annotated[AnalyticsAgent, Depends(get_analytics_agent)],
    user: Annotated[User | None, Depends(get_current_user)],
) -> MetricsOut:
    """Read the latest metrics snapshot (read-only; use POST …/compute to recompute)."""
    portfolio = require_portfolio(session, portfolio_id, owner=user)
    snapshot = agent.latest_snapshot(portfolio_id)
    if snapshot is None:
        raise HTTPException(status_code=404, detail="metrics snapshot not found")
    return _metrics_out(snapshot, portfolio)
