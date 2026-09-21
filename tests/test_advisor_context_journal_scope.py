"""Unit tests: Advisor context journal retrieval is scoped to the advised portfolio."""

from __future__ import annotations

from datetime import date
from types import SimpleNamespace
from typing import cast
from unittest.mock import MagicMock

from pis.agents.advisor.agent import format_advisor_prompt
from pis.agents.advisor.context import AdvisorContextBuilder
from pis.agents.journal.agent import JournalAgent


def _entry(*, entry_id: int, decision: str, portfolio_id: str | None) -> SimpleNamespace:
    return SimpleNamespace(
        id=entry_id,
        date=date(2024, 5, 1),
        decision=decision,
        reasoning_text=f"reasoning for {decision}",
        outcome_json=None,
        status=None,
        proposal_json=None,
        portfolio_id=portfolio_id,
    )


class _ScopedJournal:
    """Fake JournalAgent: returns only entries matching ``portfolio_id``."""

    def __init__(self, entries: list[SimpleNamespace]) -> None:
        self._entries = entries
        self.calls: list[dict[str, object]] = []

    def search_similar(
        self,
        query_text: str,
        top_k: int = 5,
        *,
        portfolio_id: str | None = None,
        portfolio_ids: list[str] | None = None,
        include_unscoped: bool = False,
    ) -> list[SimpleNamespace]:
        self.calls.append(
            {
                "query_text": query_text,
                "top_k": top_k,
                "portfolio_id": portfolio_id,
                "portfolio_ids": portfolio_ids,
                "include_unscoped": include_unscoped,
            }
        )
        if portfolio_id is None:
            return list(self._entries)[:top_k]
        return [e for e in self._entries if e.portfolio_id == portfolio_id][:top_k]


def _builder(journal: _ScopedJournal) -> AdvisorContextBuilder:
    session = MagicMock()
    session.execute.return_value.all.return_value = []
    analytics = MagicMock()
    analytics.latest_snapshot.return_value = None
    return AdvisorContextBuilder(
        session,
        journal_agent=cast(JournalAgent, journal),
        analytics_agent=analytics,
    )


def test_advisor_context_passes_portfolio_id_to_search_similar() -> None:
    journal = _ScopedJournal([])
    _builder(journal).build("alice-book", query_text="rebalance?", journal_top_k=4)
    assert journal.calls == [
        {
            "query_text": "rebalance?",
            "top_k": 4,
            "portfolio_id": "alice-book",
            "portfolio_ids": None,
            "include_unscoped": False,
        }
    ]


def test_advisor_prompt_only_includes_same_portfolio_journal() -> None:
    journal = _ScopedJournal(
        [
            _entry(entry_id=1, decision="Hold Alice", portfolio_id="alice-book"),
            _entry(entry_id=2, decision="Hold Bob", portfolio_id="bob-book"),
            _entry(entry_id=3, decision="Hold Legacy", portfolio_id=None),
        ]
    )
    context = _builder(journal).build("alice-book", query_text="rebalance?")
    decisions = [row["decision"] for row in context.similar_journal_entries]
    assert decisions == ["Hold Alice"]
    prompt = format_advisor_prompt(context, "rebalance?")
    assert "Hold Alice" in prompt
    assert "Hold Bob" not in prompt
    assert "Hold Legacy" not in prompt
