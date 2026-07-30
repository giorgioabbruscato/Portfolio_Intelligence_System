"""Journal API endpoints."""

from __future__ import annotations

from datetime import date
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session

from pis.agents.journal.agent import JournalAgent
from pis.agents.journal.embeddings import get_embedding_provider
from pis.api.deps import get_db_session, require_api_key
from pis.models.enums import DecisionStatus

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
    agent: Annotated[JournalAgent, Depends(get_journal_agent)],
) -> JournalEntryOut:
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
    agent: Annotated[JournalAgent, Depends(get_journal_agent)],
) -> JournalEntryOut:
    try:
        entry = agent.update_outcome(entry_id, body.outcome_json)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="journal entry not found") from exc
    return JournalEntryOut.model_validate(entry)


@router.get("/search", response_model=JournalSearchResponse)
def search_entries(
    agent: Annotated[JournalAgent, Depends(get_journal_agent)],
    q: str = Query(..., min_length=1, description="Similarity query text"),
    top_k: int = Query(default=5, ge=1, le=50),
) -> JournalSearchResponse:
    hits = agent.search_similar(q, top_k=top_k)
    return JournalSearchResponse(results=[JournalEntryOut.model_validate(h) for h in hits])
