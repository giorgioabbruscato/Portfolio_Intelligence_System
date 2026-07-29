"""Journal API endpoints."""

from __future__ import annotations

from datetime import date
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session

from pis.agents.journal.agent import JournalAgent
from pis.agents.journal.embeddings import get_embedding_provider
from pis.api.deps import get_db_session

router = APIRouter(prefix="/journal", tags=["journal"])


class JournalEntryCreate(BaseModel):
    decision: str = Field(..., min_length=1)
    reasoning_text: str = Field(..., min_length=1)
    outcome_json: dict[str, Any] | None = None
    entry_date: date | None = None


class JournalEntryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    date: date
    decision: str
    reasoning_text: str
    outcome_json: dict[str, Any] | None = None


class JournalSearchResponse(BaseModel):
    results: list[JournalEntryOut]


def get_journal_agent(session: Session = Depends(get_db_session)) -> JournalAgent:
    return JournalAgent(session, embedding_provider=get_embedding_provider())


@router.post("/entries", response_model=JournalEntryOut, status_code=200)
def create_entry(
    body: JournalEntryCreate,
    agent: Annotated[JournalAgent, Depends(get_journal_agent)],
) -> JournalEntryOut:
    entry = agent.save_entry(
        body.decision,
        body.reasoning_text,
        body.outcome_json,
        entry_date=body.entry_date,
    )
    return JournalEntryOut.model_validate(entry)


@router.get("/search", response_model=JournalSearchResponse)
def search_entries(
    agent: Annotated[JournalAgent, Depends(get_journal_agent)],
    q: str = Query(..., min_length=1, description="Similarity query text"),
    top_k: int = Query(default=5, ge=1, le=50),
) -> JournalSearchResponse:
    hits = agent.search_similar(q, top_k=top_k)
    return JournalSearchResponse(results=[JournalEntryOut.model_validate(h) for h in hits])
