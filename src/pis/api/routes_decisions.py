"""HITL decision confirm/reject/list — journal only, no holdings mutation."""

from __future__ import annotations

from datetime import date
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from pis.agents.journal.agent import JournalAgent
from pis.api.deps import get_current_user, get_db_session, require_api_key, require_portfolio
from pis.api.routes_journal import JournalEntryOut, get_journal_agent
from pis.models.enums import DecisionStatus
from pis.models.holding import Holding
from pis.models.portfolio import Portfolio
from pis.models.user import User
from pis.services.audit import ACTION_CONFIRM, ACTION_REJECT, record_audit

router = APIRouter(prefix="/decisions", tags=["decisions"])


class ConfirmDecisionRequest(BaseModel):
    decision: str = Field(..., min_length=1)
    reasoning_text: str = Field(..., min_length=1)
    outcome_json: dict[str, Any] | None = Field(
        default=None,
        description="Optional immediate outcome payload (defaults to accepted)",
    )
    portfolio_id: str | None = Field(default=None, min_length=1, max_length=64)


class ConfirmDecisionResponse(BaseModel):
    journal_entry: JournalEntryOut
    holdings_unchanged: bool = True


class RejectDecisionRequest(BaseModel):
    decision: str = Field(..., min_length=1)
    reasoning_text: str = Field(..., min_length=1)
    outcome_json: dict[str, Any] | None = Field(
        default=None,
        description="Optional immediate outcome payload (defaults to rejected)",
    )
    portfolio_id: str | None = Field(default=None, min_length=1, max_length=64)


class RejectDecisionResponse(BaseModel):
    journal_entry: JournalEntryOut
    holdings_unchanged: bool = True


class DecisionsListResponse(BaseModel):
    results: list[JournalEntryOut]


def _holdings_fingerprint(session: Session) -> tuple[set[tuple[int, float, float]], int]:
    rows = {
        (h.id, float(h.quantity), float(h.avg_cost))
        for h in session.scalars(select(Holding)).all()
    }
    count = session.scalar(select(func.count()).select_from(Holding)) or 0
    return rows, count


@router.get("", response_model=DecisionsListResponse)
def list_decisions(
    session: Annotated[Session, Depends(get_db_session)],
    journal: Annotated[JournalAgent, Depends(get_journal_agent)],
    user: Annotated[User | None, Depends(get_current_user)],
    portfolio_id: str | None = Query(
        default=None,
        min_length=1,
        max_length=64,
        description="Filter by portfolio id (ownership-checked when multi-user)",
    ),
    status: DecisionStatus | None = Query(
        default=None,
        description="Filter by decision lifecycle status",
    ),
    start: date | None = Query(
        default=None,
        description="Inclusive start of entry date range",
    ),
    end: date | None = Query(
        default=None,
        description="Inclusive end of entry date range",
    ),
) -> DecisionsListResponse:
    """List journal decisions newest-first; optional portfolio/status/date filters.

    With a resolved multi-user owner, results are limited to that user's
    portfolios (and unowned/legacy books); optional ``portfolio_id`` is checked
    via ``require_portfolio``. Does not mutate holdings (§15 timeline).
    """
    if start is not None and end is not None and start > end:
        raise HTTPException(status_code=400, detail="start must be <= end")
    if portfolio_id is not None:
        require_portfolio(session, portfolio_id, owner=user)
        entries = journal.list_entries(
            portfolio_id=portfolio_id,
            status=status,
            start=start,
            end=end,
        )
    elif user is not None:
        visible_ids = list(
            session.scalars(
                select(Portfolio.id).where(
                    (Portfolio.owner_user_id == user.id)
                    | (Portfolio.owner_user_id.is_(None))
                )
            ).all()
        )
        entries = journal.list_entries(
            portfolio_ids=visible_ids,
            include_unscoped=True,
            status=status,
            start=start,
            end=end,
        )
    else:
        entries = journal.list_entries(
            portfolio_id=None,
            status=status,
            start=start,
            end=end,
        )
    return DecisionsListResponse(
        results=[JournalEntryOut.model_validate(e) for e in entries]
    )


@router.post(
    "/confirm",
    response_model=ConfirmDecisionResponse,
    dependencies=[Depends(require_api_key)],
)
def confirm_decision(
    body: ConfirmDecisionRequest,
    session: Annotated[Session, Depends(get_db_session)],
    journal: Annotated[JournalAgent, Depends(get_journal_agent)],
    user: Annotated[User | None, Depends(get_current_user)],
) -> ConfirmDecisionResponse:
    """Record acceptance in the journal with status ``accepted``; never mutates holdings."""
    if body.portfolio_id is not None:
        require_portfolio(session, body.portfolio_id, owner=user)
    before, before_count = _holdings_fingerprint(session)

    outcome = body.outcome_json or {"status": "accepted"}
    entry = journal.save_entry(
        body.decision,
        body.reasoning_text,
        outcome,
        status=DecisionStatus.ACCEPTED,
        portfolio_id=body.portfolio_id,
    )

    after, after_count = _holdings_fingerprint(session)
    if before != after or before_count != after_count:
        raise RuntimeError("confirm must not mutate holdings")

    record_audit(
        session,
        action=ACTION_CONFIRM,
        user=user,
        resource_type="journal_entry",
        resource_id=str(entry.id),
        details={
            "decision": body.decision,
            "portfolio_id": body.portfolio_id,
        },
    )

    return ConfirmDecisionResponse(
        journal_entry=JournalEntryOut.model_validate(entry),
        holdings_unchanged=True,
    )


@router.post(
    "/reject",
    response_model=RejectDecisionResponse,
    dependencies=[Depends(require_api_key)],
)
def reject_decision(
    body: RejectDecisionRequest,
    session: Annotated[Session, Depends(get_db_session)],
    journal: Annotated[JournalAgent, Depends(get_journal_agent)],
    user: Annotated[User | None, Depends(get_current_user)],
) -> RejectDecisionResponse:
    """Record a rejection in the journal with status ``rejected``; never mutates holdings."""
    if body.portfolio_id is not None:
        require_portfolio(session, body.portfolio_id, owner=user)
    before, before_count = _holdings_fingerprint(session)

    outcome = body.outcome_json or {"status": "rejected"}
    entry = journal.save_entry(
        body.decision,
        body.reasoning_text,
        outcome,
        status=DecisionStatus.REJECTED,
        portfolio_id=body.portfolio_id,
    )

    after, after_count = _holdings_fingerprint(session)
    if before != after or before_count != after_count:
        raise RuntimeError("reject must not mutate holdings")

    record_audit(
        session,
        action=ACTION_REJECT,
        user=user,
        resource_type="journal_entry",
        resource_id=str(entry.id),
        details={
            "decision": body.decision,
            "portfolio_id": body.portfolio_id,
        },
    )

    return RejectDecisionResponse(
        journal_entry=JournalEntryOut.model_validate(entry),
        holdings_unchanged=True,
    )
