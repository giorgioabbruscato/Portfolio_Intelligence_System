"""Assert Advisor prompts carry Analytics numbers; LLM does not invent metrics."""

import json

from langchain_core.runnables import RunnableLambda

from pis.agents.advisor.agent import AdvisorAgent
from pis.agents.advisor.context import AdvisorContext


class _StubContextBuilder:
    def build(self, portfolio_id: str, *, query_text: str, journal_top_k: int = 3):
        return AdvisorContext(
            portfolio_id=portfolio_id,
            holdings=[{"ticker": "VWCE", "quantity": 12.0}],
            metrics={
                "sharpe": 1.37,
                "drawdown": -0.081,
                "exposures_json": {"by_asset": {"VWCE": 1.0}},
            },
            similar_journal_entries=[],
        )


def test_prompt_contains_injected_analytics_metrics_not_llm_recomputed() -> None:
    captured: list[str] = []

    def _capture(prompt: str) -> str:
        captured.append(prompt)
        return json.dumps(
            {
                "proposal": "Hold",
                "rationale": "Use provided Sharpe only",
                "metric_references": [{"name": "sharpe", "value": 1.37}],
                "confidence": 0.6,
            }
        )

    agent = AdvisorAgent(
        session=None,  # type: ignore[arg-type]
        llm=RunnableLambda(_capture),
        context_builder=_StubContextBuilder(),
    )
    proposal = agent.advise("default", "What should I do?")

    assert len(captured) == 1
    prompt = captured[0]
    assert agent.last_prompt == prompt
    assert "1.37" in prompt
    assert "-0.081" in prompt
    assert '"VWCE"' in prompt or "VWCE" in prompt
    assert "Do not recalculate metrics" in prompt
    assert "markdown fences" in prompt
    # Proposal cites the injected Analytics value, not a different invented number.
    assert proposal.metric_references[0].value == 1.37
