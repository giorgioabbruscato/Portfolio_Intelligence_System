"""Advisor API endpoints (proposal only — HITL)."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from pis.agents.advisor.agent import (
    AdvisorAgent,
    AdvisorJsonParseError,
    AdvisorProposalValidationError,
)
from pis.agents.advisor.llm import get_llm
from pis.agents.advisor.schema import AdvisorProposal
from pis.agents.journal.agent import JournalAgent
from pis.agents.journal.embeddings import get_embedding_provider
from pis.api.deps import get_current_user, get_db_session, require_api_key, require_portfolio
from pis.api.routes_journal import JournalEntryOut
from pis.models.holding import Holding
from pis.models.user import User
from pis.services.audit import ACTION_ADVISE, record_audit

router = APIRouter(prefix="/advisor", tags=["advisor"])


class AdviseRequest(BaseModel):
    portfolio_id: str = Field(default="default", min_length=1)
    query_text: str = Field(..., min_length=1)


class AdviseResponse(BaseModel):
    proposal: AdvisorProposal
    holdings_count: int
    journal_entry: JournalEntryOut | None = None


def get_advisor_agent(session: Session = Depends(get_db_session)) -> AdvisorAgent:
    # Factory picks OpenAI or stub from settings; override in tests.
    journal = JournalAgent(session, embedding_provider=get_embedding_provider())
    return AdvisorAgent(session, llm=get_llm(), journal_agent=journal)


@router.post(
    "/advise",
    response_model=AdviseResponse,
    dependencies=[Depends(require_api_key)],
)
def advise(
    body: AdviseRequest,
    session: Annotated[Session, Depends(get_db_session)],
    agent: Annotated[AdvisorAgent, Depends(get_advisor_agent)],
    user: Annotated[User | None, Depends(get_current_user)],
) -> AdviseResponse:
    require_portfolio(session, body.portfolio_id, owner=user)
    before_count = session.scalar(select(func.count()).select_from(Holding)) or 0
    try:
        proposal = agent.advise(body.portfolio_id, body.query_text, persist=True)
    except AdvisorProposalValidationError as exc:
        # Valid JSON that fails AdvisorProposal schema → 422, not 500.
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(exc),
        ) from exc
    except AdvisorJsonParseError as exc:
        # Unparseable LLM text (after fence strip) → 502, not 500.
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=str(exc),
        ) from exc
    after_count = session.scalar(select(func.count()).select_from(Holding)) or 0
    # HITL: advise must not create/delete holdings rows.
    if after_count != before_count:
        raise RuntimeError("advise mutated holdings unexpectedly")
    journal_out = None
    journal_id = None
    if agent.last_journal_entry is not None:
        journal_out = JournalEntryOut.model_validate(agent.last_journal_entry)
        journal_id = agent.last_journal_entry.id
    record_audit(
        session,
        action=ACTION_ADVISE,
        user=user,
        resource_type="portfolio",
        resource_id=body.portfolio_id,
        details={"query_text": body.query_text, "journal_entry_id": journal_id},
    )
    return AdviseResponse(
        proposal=proposal,
        holdings_count=after_count,
        journal_entry=journal_out,
    )
