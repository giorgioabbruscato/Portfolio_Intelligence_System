"""AdvisorAgent: LLM synthesis of HITL recommendations (no trade execution)."""

from __future__ import annotations

import json
import re
from typing import Any, Protocol, runtime_checkable

from langchain_core.runnables import Runnable, RunnableLambda
from pydantic import ValidationError
from sqlalchemy.orm import Session

from pis.agents.advisor.context import AdvisorContext, AdvisorContextBuilder
from pis.agents.advisor.schema import (
    AdvisorProposal,
    MetricReference,
    filter_metric_references,
)
from pis.agents.journal.agent import JournalAgent
from pis.models.enums import DecisionStatus
from pis.models.journal_entry import JournalEntry

_FENCE_RE = re.compile(
    r"^\s*```(?:json)?\s*\r?\n?(.*?)\r?\n?```\s*$",
    re.IGNORECASE | re.DOTALL,
)


class AdvisorJsonError(ValueError):
    """Base for Advisor LLM JSON failures (mapped to HTTP 422/502)."""


class AdvisorJsonParseError(AdvisorJsonError):
    """LLM text is not valid JSON after markdown-fence stripping."""


class AdvisorProposalValidationError(AdvisorJsonError):
    """JSON parsed but failed ``AdvisorProposal`` schema validation."""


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
        "metric_references must use names and values from CONTEXT metrics exactly; "
        "invented citations are dropped.\n"
        "Headlines are qualitative insight only; never invent numeric metrics from news.\n"
        "Respond with JSON matching AdvisorProposal "
        "(proposal, rationale, metric_references, confidence).\n"
        "Return raw JSON only — do not wrap it in markdown fences.\n\n"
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


def strip_json_fence(text: str) -> str:
    """Remove a surrounding markdown code fence (`` ```json `` / `` ``` ``)."""
    stripped = text.strip()
    match = _FENCE_RE.fullmatch(stripped)
    if match:
        return match.group(1).strip()
    if stripped.startswith("```"):
        lines = stripped.splitlines()
        if lines and lines[0].lstrip().startswith("```"):
            lines = lines[1:]
        if lines and lines[-1].strip().startswith("```"):
            lines = lines[:-1]
        return "\n".join(lines).strip()
    return stripped


def parse_advisor_proposal(raw: Any) -> AdvisorProposal:
    """Parse LLM output into ``AdvisorProposal``.

    Accepts a proposal instance, a dict, or text (optionally fenced). Invalid
    JSON raises ``AdvisorJsonParseError``; schema failures raise
    ``AdvisorProposalValidationError`` (never an uncaught ``ValidationError``).
    """
    if isinstance(raw, AdvisorProposal):
        return raw
    if isinstance(raw, dict):
        try:
            return AdvisorProposal.model_validate(raw)
        except ValidationError as exc:
            raise AdvisorProposalValidationError(
                f"AdvisorProposal validation failed: {exc}"
            ) from exc

    text = strip_json_fence(_coerce_llm_text(raw))
    if not text:
        raise AdvisorJsonParseError("LLM returned empty text")
    try:
        payload = json.loads(text)
    except json.JSONDecodeError as exc:
        raise AdvisorJsonParseError("LLM output is not valid JSON") from exc
    if not isinstance(payload, dict):
        raise AdvisorJsonParseError("LLM JSON must be an object")
    try:
        return AdvisorProposal.model_validate(payload)
    except ValidationError as exc:
        raise AdvisorProposalValidationError(
            f"AdvisorProposal validation failed: {exc}"
        ) from exc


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
        self.last_dropped_metric_references: list[MetricReference] = []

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
        not mutate holdings. Malformed LLM JSON raises before persist.
        ``metric_references`` that do not match Analytics context metrics are
        dropped (flagged on ``last_dropped_metric_references``) before return
        or persist.
        """
        context = self._context_builder.build(
            portfolio_id,
            query_text=query_text,
            journal_top_k=journal_top_k,
        )
        prompt = format_advisor_prompt(context, query_text)
        self.last_prompt = prompt
        self.last_journal_entry = None
        self.last_dropped_metric_references = []
        raw = self._llm.invoke(prompt)
        proposal = parse_advisor_proposal(raw)
        kept, dropped = filter_metric_references(
            proposal.metric_references,
            context.metrics,
        )
        self.last_dropped_metric_references = dropped
        if dropped:
            proposal = proposal.model_copy(update={"metric_references": kept})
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
