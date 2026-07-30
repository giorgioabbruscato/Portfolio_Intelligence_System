"""Journal API endpoints."""

from __future__ import annotations

from datetime import date
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from pis.agents.journal.agent import JournalAgent
from pis.agents.journal.embeddings import get_embedding_provider
from pis.api.deps import get_current_user, get_db_session, require_api_key, require_portfolio
from pis.models.enums import DecisionStatus
from pis.models.journal_entry import JournalEntry
from pis.models.portfolio import Portfolio
from pis.models.user import User

router = APIRouter(prefix="/journal", tags=["journal"])


class JournalEntryCreate(BaseModel):
    decision: str = Field(..., min_length=1)
    reasoning_text: str = Field(..., min_length=1)
    outcome_json: dict[str, Any] | None = None
    entry_date: date | None = None
    status: DecisionStatus | None = None
    proposal_json: dict[str, Any] | None = None
    portfolio_id: str | None = Field(default=None, min_length=1, max_length=64)


class JournalOutcomeUpdate(BaseModel):
    """PATCH body: ``outcome_json`` must be a JSON object (not array/scalar/null)."""

    outcome_json: dict[str, Any] = Field(
        ...,
        description="Outcome payload as a JSON object",
    )


class JournalEntryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    date: date
    decision: str
    reasoning_text: str
    outcome_json: dict[str, Any] | None = None
    status: DecisionStatus | None = None
    proposal_json: dict[str, Any] | None = None
    portfolio_id: str | None = None


class JournalSearchResponse(BaseModel):
    results: list[JournalEntryOut]


def get_journal_agent(session: Session = Depends(get_db_session)) -> JournalAgent:
    return JournalAgent(session, embedding_provider=get_embedding_provider())


@router.post(
    "/entries",
    response_model=JournalEntryOut,
    status_code=200,
    dependencies=[Depends(require_api_key)],
)
def create_entry(
    body: JournalEntryCreate,
    session: Annotated[Session, Depends(get_db_session)],
    agent: Annotated[JournalAgent, Depends(get_journal_agent)],
    user: Annotated[User | None, Depends(get_current_user)],
) -> JournalEntryOut:
    """Insert a journal entry; scope ``portfolio_id`` to the caller when set."""
    if body.portfolio_id is not None:
        require_portfolio(session, body.portfolio_id, owner=user)
    entry = agent.save_entry(
        body.decision,
        body.reasoning_text,
        body.outcome_json,
        entry_date=body.entry_date,
        status=body.status,
        proposal_json=body.proposal_json,
        portfolio_id=body.portfolio_id,
    )
    return JournalEntryOut.model_validate(entry)


@router.patch(
    "/entries/{entry_id}/outcome",
    response_model=JournalEntryOut,
    dependencies=[Depends(require_api_key)],
)
def patch_entry_outcome(
    entry_id: int,
    body: JournalOutcomeUpdate,
    session: Annotated[Session, Depends(get_db_session)],
    agent: Annotated[JournalAgent, Depends(get_journal_agent)],
    user: Annotated[User | None, Depends(get_current_user)],
) -> JournalEntryOut:
    """Update outcome; entry's portfolio must be owned (or unowned) when multi-user."""
    existing = session.get(JournalEntry, entry_id)
    if existing is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="journal entry not found",
        )
    if existing.portfolio_id is not None:
        require_portfolio(session, existing.portfolio_id, owner=user)
    try:
        entry = agent.update_outcome(entry_id, body.outcome_json)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="journal entry not found") from exc
    return JournalEntryOut.model_validate(entry)


@router.get(
    "/search",
    response_model=JournalSearchResponse,
    dependencies=[Depends(require_api_key)],
)
def search_entries(
    session: Annotated[Session, Depends(get_db_session)],
    agent: Annotated[JournalAgent, Depends(get_journal_agent)],
    user: Annotated[User | None, Depends(get_current_user)],
    q: str = Query(..., min_length=1, description="Similarity query text"),
    top_k: int = Query(default=5, ge=1, le=50),
    portfolio_id: str | None = Query(
        default=None,
        min_length=1,
        max_length=64,
        description="Optional portfolio scope (ownership-checked when multi-user)",
    ),
) -> JournalSearchResponse:
    """Vector similarity search; auth + ownership-scoped when multi-user.

    When ``PIS_API_KEY`` is set, requires ``X-API-Key``. With a resolved owner,
    results are limited to that user's portfolios (and unowned/legacy books);
    optional ``portfolio_id`` is checked via ``require_portfolio``.
    """
    if portfolio_id is not None:
        require_portfolio(session, portfolio_id, owner=user)
        hits = agent.search_similar(q, top_k=top_k, portfolio_id=portfolio_id)
    elif user is not None:
        visible_ids = list(
            session.scalars(
                select(Portfolio.id).where(
                    (Portfolio.owner_user_id == user.id)
                    | (Portfolio.owner_user_id.is_(None))
                )
            ).all()
        )
        hits = agent.search_similar(
            q,
            top_k=top_k,
            portfolio_ids=visible_ids,
            include_unscoped=True,
        )
    else:
        hits = agent.search_similar(q, top_k=top_k)
    return JournalSearchResponse(results=[JournalEntryOut.model_validate(h) for h in hits])
