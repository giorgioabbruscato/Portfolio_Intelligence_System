"""AdvisorAgent: LLM synthesis of HITL recommendations (no trade execution)."""

from __future__ import annotations

import json
from typing import Any, Protocol, runtime_checkable

from langchain_core.runnables import Runnable, RunnableLambda
from sqlalchemy.orm import Session

from pis.agents.advisor.context import AdvisorContext, AdvisorContextBuilder
from pis.agents.advisor.schema import AdvisorProposal
from pis.agents.journal.agent import JournalAgent
from pis.models.enums import DecisionStatus
from pis.models.journal_entry import JournalEntry


@runtime_checkable
class ContextBuilder(Protocol):
    def build(
        self,
        portfolio_id: str,
        *,
        query_text: str,
        journal_top_k: int = 3,
    ) -> AdvisorContext: ...


@runtime_checkable
class SupportsInvoke(Protocol):
    """Minimal LangChain-compatible LLM / Runnable surface."""

    def invoke(self, input: Any, config: Any | None = None, **kwargs: Any) -> Any: ...


def format_advisor_prompt(context: AdvisorContext, query_text: str) -> str:
    """Build a text prompt; numeric fields come only from ``context`` (Analytics/DB)."""
    payload = context.to_prompt_dict()
    return (
        "You are a portfolio advisor. Propose actions for a human decision-maker.\n"
        "Do not recalculate metrics; cite only numbers present in CONTEXT.\n"
        "Headlines are qualitative insight only; never invent numeric metrics from news.\n"
        "Respond with JSON matching AdvisorProposal "
        "(proposal, rationale, metric_references, confidence).\n\n"
        f"USER_QUERY:\n{query_text}\n\n"
        f"CONTEXT:\n{json.dumps(payload, default=str, indent=2)}\n"
    )


def _coerce_llm_text(result: Any) -> str:
    if isinstance(result, str):
        return result
    content = getattr(result, "content", None)
    if isinstance(content, str):
        return content
    return str(result)


class AdvisorAgent:
    """Synthesize a structured proposal via a mockable LangChain Runnable."""

    def __init__(
        self,
        session: Session,
        llm: SupportsInvoke | Runnable,
        *,
        context_builder: ContextBuilder | None = None,
        journal_agent: JournalAgent | None = None,
    ) -> None:
        self._session = session
        self._llm = llm
        self._journal_agent = journal_agent
        self._context_builder: ContextBuilder = context_builder or AdvisorContextBuilder(
            session,
            journal_agent=journal_agent,
        )
        self.last_prompt: str | None = None
        self.last_journal_entry: JournalEntry | None = None

    def advise(
        self,
        portfolio_id: str,
        query_text: str,
        *,
        journal_top_k: int = 3,
        persist: bool = False,
    ) -> AdvisorProposal:
        """Return a textual proposal only (Human-in-the-Loop; no trades).

        When ``persist=True``, also write a ``journal_entries`` row with
        ``status=proposed`` and ``proposal_json`` (metric refs included). Does
        not mutate holdings.
        """
        context = self._context_builder.build(
            portfolio_id,
            query_text=query_text,
            journal_top_k=journal_top_k,
        )
        prompt = format_advisor_prompt(context, query_text)
        self.last_prompt = prompt
        raw = _coerce_llm_text(self._llm.invoke(prompt))
        proposal = AdvisorProposal.model_validate_json(raw)
        self.last_journal_entry = None
        if persist:
            journal = self._journal_agent or JournalAgent(self._session)
            self.last_journal_entry = journal.save_entry(
                decision=proposal.proposal,
                reasoning_text=proposal.rationale,
                status=DecisionStatus.PROPOSED,
                proposal_json=proposal.model_dump(mode="json"),
                portfolio_id=portfolio_id,
            )
        return proposal


def static_json_llm(payload: dict[str, Any]) -> Runnable:
    """LangChain Runnable that always returns a fixed JSON proposal (tests)."""
    text = json.dumps(payload)

    def _run(_prompt: str) -> str:
        return text

    return RunnableLambda(_run)
