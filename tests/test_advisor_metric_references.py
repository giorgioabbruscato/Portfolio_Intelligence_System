"""Post-validate Advisor metric_references against Analytics context."""

from unittest.mock import MagicMock

from langchain_core.runnables import RunnableLambda
from sqlalchemy.orm import Session

from pis.agents.advisor.agent import AdvisorAgent, static_json_llm
from pis.agents.advisor.context import AdvisorContext
from pis.agents.advisor.schema import (
    AdvisorProposal,
    MetricReference,
    analytics_metric_catalog,
    filter_metric_references,
    metric_values_equal,
)
from pis.models.enums import DecisionStatus
from pis.models.journal_entry import JournalEntry


class _StubContextBuilder:
    def __init__(self, metrics: dict | None) -> None:
        self._metrics = metrics

    def build(self, portfolio_id: str, *, query_text: str, journal_top_k: int = 3):
        return AdvisorContext(
            portfolio_id=portfolio_id,
            holdings=[{"ticker": "VWCE", "quantity": 10.0}],
            metrics=self._metrics,
            similar_journal_entries=[],
        )


_CONTEXT_METRICS = {
    "time": "2026-09-21T00:00:00+00:00",
    "portfolio_id": "default",
    "sharpe": 1.37,
    "drawdown": -0.081,
    "hhi": 0.55,
    "beta": 1.02,
    "exposures_json": {"by_asset": {"VWCE": 1.0}},
    "extended_json": {"excess_return": 0.04, "tracking_error": 0.11},
}


def test_analytics_metric_catalog_skips_metadata_and_flattens_bags() -> None:
    catalog = analytics_metric_catalog(_CONTEXT_METRICS)
    assert "time" not in catalog
    assert "portfolio_id" not in catalog
    assert catalog["sharpe"] == 1.37
    assert catalog["exposures"] == {"by_asset": {"VWCE": 1.0}}
    assert catalog["excess_return"] == 0.04
    assert catalog["exposures_json"]["by_asset"]["VWCE"] == 1.0


def test_metric_values_equal_numeric_tolerance_and_string_coercion() -> None:
    assert metric_values_equal(1.37, 1.3700000001)
    assert metric_values_equal(1.37, "1.37")
    assert not metric_values_equal(1.37, 9.99)
    assert metric_values_equal({"by_asset": {"VWCE": 1.0}}, {"by_asset": {"VWCE": 1.0}})
    assert not metric_values_equal({"by_asset": {"VWCE": 1.0}}, {"by_asset": {"AAPL": 1.0}})


def test_filter_keeps_matching_and_drops_invented_or_mismatched() -> None:
    refs = [
        MetricReference(name="sharpe", value=1.37),
        MetricReference(name="invented_alpha", value=42.0),
        MetricReference(name="drawdown", value=-0.5),
        MetricReference(name="excess_return", value=0.04),
        MetricReference(name="exposures", value={"by_asset": {"VWCE": 1.0}}),
    ]
    kept, dropped = filter_metric_references(refs, _CONTEXT_METRICS)
    assert [ref.name for ref in kept] == ["sharpe", "excess_return", "exposures"]
    assert [ref.name for ref in dropped] == ["invented_alpha", "drawdown"]
    assert dropped[0].value == 42.0
    assert dropped[1].value == -0.5


def test_filter_drops_all_when_metrics_missing() -> None:
    refs = [MetricReference(name="sharpe", value=1.37)]
    kept, dropped = filter_metric_references(refs, None)
    assert kept == []
    assert [ref.name for ref in dropped] == ["sharpe"]


def test_advise_drops_invented_metric_references() -> None:
    payload = {
        "proposal": "Hold VWCE",
        "rationale": "Cite Analytics Sharpe only.",
        "metric_references": [
            {"name": "sharpe", "value": 1.37},
            {"name": "made_up_ir", "value": 3.14},
            {"name": "hhi", "value": 0.99},
        ],
        "confidence": 0.7,
    }
    agent = AdvisorAgent(
        session=None,  # type: ignore[arg-type]
        llm=static_json_llm(payload),
        context_builder=_StubContextBuilder(_CONTEXT_METRICS),
    )
    proposal = agent.advise("default", "What should I do?")

    assert [ref.name for ref in proposal.metric_references] == ["sharpe"]
    assert proposal.metric_references[0].value == 1.37
    dropped_names = [ref.name for ref in agent.last_dropped_metric_references]
    assert dropped_names == ["made_up_ir", "hhi"]
    assert 3.14 not in [ref.value for ref in proposal.metric_references]


def test_advise_persist_stores_filtered_metric_references() -> None:
    payload = {
        "proposal": "Hold",
        "rationale": "Drop invented citations before journal persist.",
        "metric_references": [
            {"name": "drawdown", "value": -0.081},
            {"name": "fantasy_sharpe", "value": 99.0},
        ],
        "confidence": 0.5,
    }
    journal = MagicMock()
    journal.save_entry.return_value = MagicMock(spec=JournalEntry)

    agent = AdvisorAgent(
        session=MagicMock(spec=Session),
        llm=static_json_llm(payload),
        context_builder=_StubContextBuilder(_CONTEXT_METRICS),
        journal_agent=journal,
    )
    proposal = agent.advise("default", "q", persist=True)

    assert [ref.name for ref in proposal.metric_references] == ["drawdown"]
    kwargs = journal.save_entry.call_args.kwargs
    assert kwargs["status"] is DecisionStatus.PROPOSED
    stored_refs = kwargs["proposal_json"]["metric_references"]
    assert stored_refs == [{"name": "drawdown", "value": -0.081}]
    assert agent.last_dropped_metric_references[0].name == "fantasy_sharpe"


def test_advise_keeps_matching_nested_and_alias_citations() -> None:
    payload = {
        "proposal": "Hold",
        "rationale": "Nested Analytics keys are allowed when values match.",
        "metric_references": [
            {"name": "Sharpe", "value": "1.37"},
            {"name": "excess_return", "value": 0.04},
            {"name": "exposures", "value": {"by_asset": {"VWCE": 1.0}}},
        ],
        "confidence": 0.6,
    }
    agent = AdvisorAgent(
        session=None,  # type: ignore[arg-type]
        llm=static_json_llm(payload),
        context_builder=_StubContextBuilder(_CONTEXT_METRICS),
    )
    proposal = agent.advise("default", "q")
    assert [ref.name for ref in proposal.metric_references] == [
        "Sharpe",
        "excess_return",
        "exposures",
    ]
    assert agent.last_dropped_metric_references == []


def test_prompt_warns_invented_citations_are_dropped() -> None:
    captured: list[str] = []

    def _capture(prompt: str) -> str:
        captured.append(prompt)
        return (
            '{"proposal":"Hold","rationale":"ok","metric_references":[],"confidence":0.1}'
        )

    agent = AdvisorAgent(
        session=None,  # type: ignore[arg-type]
        llm=RunnableLambda(_capture),
        context_builder=_StubContextBuilder(_CONTEXT_METRICS),
    )
    agent.advise("default", "q")
    assert "invented citations are dropped" in captured[0]


def test_parse_does_not_filter_without_context() -> None:
    """Schema parse still accepts invented refs; advise() post-validates."""
    raw = AdvisorProposal.model_validate(
        {
            "proposal": "Hold",
            "rationale": "ok",
            "metric_references": [{"name": "invented", "value": 1}],
        }
    )
    assert raw.metric_references[0].name == "invented"


def test_docs_agents_note_metric_references_post_validated() -> None:
    """Verifica: philosophy note in docs/agents.md (invented numbers dropped)."""
    from pathlib import Path

    agents = Path("docs/agents.md").read_text(encoding="utf-8")
    assert "filter_metric_references" in agents
    assert "dropped" in agents.lower()
    assert "Analytics" in agents
    architecture = Path("docs/architecture.md").read_text(encoding="utf-8")
    assert "metric_references" in architecture
    guide = Path("docs/user-guide.md").read_text(encoding="utf-8")
    assert "metric_references" in guide
    assert "omitted" in guide.lower() or "dropped" in guide.lower()

