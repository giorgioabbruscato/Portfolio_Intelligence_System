"""Advisor API endpoints (proposal only — HITL)."""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from pis.agents.advisor.agent import AdvisorAgent, static_json_llm
from pis.agents.advisor.schema import AdvisorProposal
from pis.api.deps import get_db_session
from pis.models.holding import Holding

router = APIRouter(prefix="/advisor", tags=["advisor"])


class AdviseRequest(BaseModel):
    portfolio_id: str = Field(default="default", min_length=1)
    query_text: str = Field(..., min_length=1)


class AdviseResponse(BaseModel):
    proposal: AdvisorProposal
    holdings_count: int


def get_advisor_agent(session: Session = Depends(get_db_session)) -> AdvisorAgent:
    # Default stub LLM for local/dev without API keys; override in tests / production wiring.
    default_payload: dict[str, Any] = {
        "proposal": "No live LLM configured; review metrics manually.",
        "rationale": "Placeholder Advisor response.",
        "metric_references": [],
        "confidence": 0.0,
    }
    return AdvisorAgent(session, llm=static_json_llm(default_payload))


@router.post("/advise", response_model=AdviseResponse)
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
