"""Verifica §16: Advisor prompt includes news headlines + Analytics sharpe only."""

from __future__ import annotations

import json

from langchain_core.runnables import RunnableLambda

from pis.agents.advisor.agent import AdvisorAgent
from pis.agents.advisor.context import AdvisorContext

HEADLINE_FIXTURE = "Acme Corp beats estimates on AI demand"
SHARPE_INJECT = 1.42


class _StubContextBuilder:
    def build(self, portfolio_id: str, *, query_text: str, journal_top_k: int = 3):
        return AdvisorContext(
            portfolio_id=portfolio_id,
            holdings=[{"ticker": "AAPL", "quantity": 8.0}],
            metrics={
                "sharpe": SHARPE_INJECT,
                "drawdown": -0.05,
                "exposures_json": {"by_asset": {"AAPL": 1.0}},
            },
            similar_journal_entries=[],
            recent_news=[
                {
                    "ticker": "AAPL",
                    "title": HEADLINE_FIXTURE,
                    "published_at": "2024-06-15T10:00:00+00:00",
                    "source": "TestWire",
                    "url": "https://example.com/acme-ai",
                    "summary": "Revenue guided higher",
                }
            ],
        )


def test_mock_llm_prompt_contains_headline_fixture_and_injected_sharpe() -> None:
    captured: list[str] = []

    def _capture(prompt: str) -> str:
        captured.append(prompt)
        return json.dumps(
            {
                "proposal": "Hold AAPL; review after earnings digest.",
                "rationale": "Cite Analytics Sharpe only; news is qualitative context.",
                "metric_references": [{"name": "sharpe", "value": SHARPE_INJECT}],
                "confidence": 0.7,
            }
        )

    agent = AdvisorAgent(
        session=None,  # type: ignore[arg-type]
        llm=RunnableLambda(_capture),
        context_builder=_StubContextBuilder(),
    )
    proposal = agent.advise("default", "Any action after recent headlines?")

    assert len(captured) == 1
    prompt = captured[0]
    assert agent.last_prompt == prompt
    assert HEADLINE_FIXTURE in prompt
    assert str(SHARPE_INJECT) in prompt
    assert "Do not recalculate metrics" in prompt
    assert "Headlines are qualitative insight" in prompt
    assert proposal.metric_references[0].value == SHARPE_INJECT
