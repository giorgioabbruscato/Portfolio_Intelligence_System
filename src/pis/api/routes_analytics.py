"""Analytics API endpoints."""

from __future__ import annotations

from datetime import datetime
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, ConfigDict
from sqlalchemy.orm import Session

from pis.agents.analytics.agent import AnalyticsAgent
from pis.api.deps import get_db_session

router = APIRouter(prefix="/analytics", tags=["analytics"])


class MetricsOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    time: datetime
    portfolio_id: str
    sharpe: float | None
    drawdown: float | None
    exposures_json: dict[str, Any]


def get_analytics_agent(session: Session = Depends(get_db_session)) -> AnalyticsAgent:
    return AnalyticsAgent(session)


@router.get("/metrics/{portfolio_id}", response_model=MetricsOut)
def get_metrics(
    portfolio_id: str,
    agent: Annotated[AnalyticsAgent, Depends(get_analytics_agent)],
    compute: bool = Query(default=False, description="Recompute and persist before return"),
) -> MetricsOut:
    if compute:
        snapshot = agent.compute_and_persist(portfolio_id)
    else:
        snapshot = agent.latest_snapshot(portfolio_id)
        if snapshot is None:
            raise HTTPException(status_code=404, detail="metrics snapshot not found")
    return MetricsOut(
        time=snapshot.time,
        portfolio_id=snapshot.portfolio_id,
        sharpe=snapshot.sharpe,
        drawdown=snapshot.drawdown,
        exposures_json=snapshot.exposures_json,
    )
