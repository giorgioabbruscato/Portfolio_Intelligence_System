"""Advisor agent package — LLM synthesis of recommendations (HITL)."""

from pis.agents.advisor.agent import AdvisorAgent, format_advisor_prompt, static_json_llm
from pis.agents.advisor.context import AdvisorContext, AdvisorContextBuilder
from pis.agents.advisor.llm import DEFAULT_STUB_PAYLOAD, get_llm
from pis.agents.advisor.schema import AdvisorProposal, MetricReference

__all__ = [
    "AdvisorAgent",
    "AdvisorContext",
    "AdvisorContextBuilder",
    "AdvisorProposal",
    "DEFAULT_STUB_PAYLOAD",
    "MetricReference",
    "format_advisor_prompt",
    "get_llm",
    "static_json_llm",
]
