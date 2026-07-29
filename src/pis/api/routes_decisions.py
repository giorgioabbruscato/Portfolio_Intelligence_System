"""HITL decision confirmation — journal only, no holdings mutation."""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from pis.agents.journal.agent import JournalAgent
from pis.api.deps import get_db_session, require_api_key
from pis.api.routes_journal import JournalEntryOut, get_journal_agent
from pis.models.holding import Holding

router = APIRouter(prefix="/decisions", tags=["decisions"])


class ConfirmDecisionRequest(BaseModel):
    decision: str = Field(..., min_length=1)
    reasoning_text: str = Field(..., min_length=1)
    outcome_json: dict[str, Any] | None = Field(
        default=None,
        description="Optional immediate outcome payload (e.g. accepted/rejected)",
    )


class ConfirmDecisionResponse(BaseModel):
    journal_entry: JournalEntryOut
    holdings_unchanged: bool = True


@router.post(
    "/confirm",
    response_model=ConfirmDecisionResponse,
    dependencies=[Depends(require_api_key)],
)
def confirm_decision(
    body: ConfirmDecisionRequest,
    session: Annotated[Session, Depends(get_db_session)],
    journal: Annotated[JournalAgent, Depends(get_journal_agent)],
) -> ConfirmDecisionResponse:
    """Record the user's decision in the journal without changing holdings."""
    before = {
        (h.id, float(h.quantity), float(h.avg_cost))
        for h in session.scalars(select(Holding)).all()
    }
    before_count = session.scalar(select(func.count()).select_from(Holding)) or 0

    outcome = body.outcome_json or {"status": "confirmed"}
    entry = journal.save_entry(
        body.decision,
        body.reasoning_text,
        outcome,
    )

    after = {
        (h.id, float(h.quantity), float(h.avg_cost))
        for h in session.scalars(select(Holding)).all()
    }
    after_count = session.scalar(select(func.count()).select_from(Holding)) or 0
    if before != after or before_count != after_count:
        raise RuntimeError("confirm must not mutate holdings")

    return ConfirmDecisionResponse(
        journal_entry=JournalEntryOut.model_validate(entry),
        holdings_unchanged=True,
    )
