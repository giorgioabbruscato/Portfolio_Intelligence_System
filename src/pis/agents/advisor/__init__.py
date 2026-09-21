"""Advisor agent package — LLM synthesis of recommendations (HITL)."""

from pis.agents.advisor.agent import (
    AdvisorAgent,
    AdvisorJsonError,
    AdvisorJsonParseError,
    AdvisorProposalValidationError,
    format_advisor_prompt,
    parse_advisor_proposal,
    static_json_llm,
    strip_json_fence,
)
from pis.agents.advisor.context import AdvisorContext, AdvisorContextBuilder
from pis.agents.advisor.llm import DEFAULT_STUB_PAYLOAD, get_llm
from pis.agents.advisor.schema import (
    AdvisorProposal,
    MetricReference,
    analytics_metric_catalog,
    filter_metric_references,
    metric_values_equal,
)

__all__ = [
    "AdvisorAgent",
    "AdvisorContext",
    "AdvisorContextBuilder",
    "AdvisorJsonError",
    "AdvisorJsonParseError",
    "AdvisorProposal",
    "AdvisorProposalValidationError",
    "DEFAULT_STUB_PAYLOAD",
    "MetricReference",
    "analytics_metric_catalog",
    "filter_metric_references",
    "format_advisor_prompt",
    "metric_values_equal",
    "get_llm",
    "parse_advisor_proposal",
    "static_json_llm",
    "strip_json_fence",
]
