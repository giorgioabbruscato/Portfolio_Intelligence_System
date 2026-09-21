"""Alert rules/events API — notify only; never trade or mutate holdings."""

from __future__ import annotations

from datetime import datetime
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from pis.api.deps import get_current_user, get_db_session, require_api_key, require_portfolio
from pis.api.pagination import DEFAULT_LIST_LIMIT, ListLimitQuery, ListOffsetQuery
from pis.models.alert_event import AlertEvent
from pis.models.alert_rule import AlertRule
from pis.models.enums import AlertMetric, AlertOperator
from pis.models.portfolio import DEFAULT_PORTFOLIO_ID
from pis.models.user import User

router = APIRouter(prefix="/alerts", tags=["alerts"])


class AlertRuleOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    portfolio_id: str
    metric: AlertMetric
    operator: AlertOperator
    threshold: float
    active: bool
    created_at: datetime


class AlertRuleCreate(BaseModel):
    """Payload to create a notify-only alert rule (no trade / holdings side effects)."""

    portfolio_id: str = Field(default=DEFAULT_PORTFOLIO_ID, min_length=1, max_length=64)
    metric: AlertMetric
    operator: AlertOperator
    threshold: float
    active: bool = True


class AlertEventOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    rule_id: int
    portfolio_id: str
    triggered_at: datetime
    metric_value: float
    message: str | None = None
    details_json: dict[str, Any] | None = None


@router.get(
    "/rules",
    response_model=list[AlertRuleOut],
    dependencies=[Depends(require_api_key)],
)
def list_alert_rules(
    session: Annotated[Session, Depends(get_db_session)],
    user: Annotated[User | None, Depends(get_current_user)],
    portfolio_id: str = Query(
        default=DEFAULT_PORTFOLIO_ID,
        min_length=1,
        max_length=64,
        description="Portfolio scope for alert rules",
    ),
) -> list[AlertRule]:
    """List alert rules for a portfolio (read-only; notify thresholds only)."""
    require_portfolio(session, portfolio_id, owner=user)
    return list(
        session.scalars(
            select(AlertRule)
            .where(AlertRule.portfolio_id == portfolio_id)
            .order_by(AlertRule.id)
        ).all()
    )


@router.post(
    "/rules",
    response_model=AlertRuleOut,
    status_code=201,
    dependencies=[Depends(require_api_key)],
)
def create_alert_rule(
    body: AlertRuleCreate,
    session: Annotated[Session, Depends(get_db_session)],
    user: Annotated[User | None, Depends(get_current_user)],
) -> AlertRule:
    """Create an alert rule. Persist only — does not evaluate, trade, or mutate holdings."""
    require_portfolio(session, body.portfolio_id, owner=user)
    rule = AlertRule(
        portfolio_id=body.portfolio_id,
        metric=body.metric,
        operator=body.operator,
        threshold=body.threshold,
        active=body.active,
    )
    session.add(rule)
    session.commit()
    session.refresh(rule)
    return rule


@router.get(
    "/events",
    response_model=list[AlertEventOut],
    dependencies=[Depends(require_api_key)],
)
def list_alert_events(
    session: Annotated[Session, Depends(get_db_session)],
    user: Annotated[User | None, Depends(get_current_user)],
    portfolio_id: str = Query(
        default=DEFAULT_PORTFOLIO_ID,
        min_length=1,
        max_length=64,
        description="Portfolio scope for alert events",
    ),
    limit: ListLimitQuery = DEFAULT_LIST_LIMIT,
    offset: ListOffsetQuery = 0,
) -> list[AlertEvent]:
    """List recorded alert events for a portfolio (breaches only; no trade).

    Newest-first. Results are capped (default ``limit=50``, max 200). Use
    ``offset`` to page past the cap. Notify-only — no holdings mutation.
    """
    require_portfolio(session, portfolio_id, owner=user)
    return list(
        session.scalars(
            select(AlertEvent)
            .where(AlertEvent.portfolio_id == portfolio_id)
            .order_by(AlertEvent.triggered_at.desc(), AlertEvent.id.desc())
            .limit(limit)
            .offset(offset)
        ).all()
    )
