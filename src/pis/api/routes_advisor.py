"""Advisor API endpoints (proposal only — HITL)."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from pis.agents.advisor.agent import AdvisorAgent
from pis.agents.advisor.llm import get_llm
from pis.agents.advisor.schema import AdvisorProposal
from pis.api.deps import get_db_session, require_api_key
from pis.models.holding import Holding

router = APIRouter(prefix="/advisor", tags=["advisor"])


class AdviseRequest(BaseModel):
    portfolio_id: str = Field(default="default", min_length=1)
    query_text: str = Field(..., min_length=1)


class AdviseResponse(BaseModel):
    proposal: AdvisorProposal
    holdings_count: int


def get_advisor_agent(session: Session = Depends(get_db_session)) -> AdvisorAgent:
    # Factory picks OpenAI or stub from settings; override in tests.
    return AdvisorAgent(session, llm=get_llm())


@router.post(
    "/advise",
    response_model=AdviseResponse,
    dependencies=[Depends(require_api_key)],
)
def advise(
    body: AdviseRequest,
    session: Annotated[Session, Depends(get_db_session)],
    agent: Annotated[AdvisorAgent, Depends(get_advisor_agent)],
) -> AdviseResponse:
    before_count = session.scalar(select(func.count()).select_from(Holding)) or 0
    proposal = agent.advise(body.portfolio_id, body.query_text)
    after_count = session.scalar(select(func.count()).select_from(Holding)) or 0
    # HITL: advise must not create/delete holdings rows.
    if after_count != before_count:
        raise RuntimeError("advise mutated holdings unexpectedly")
    return AdviseResponse(proposal=proposal, holdings_count=after_count)
