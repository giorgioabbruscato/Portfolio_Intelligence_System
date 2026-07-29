"""Build Advisor prompt context from holdings, metrics, and journal memory."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from pis.agents.analytics.agent import AnalyticsAgent
from pis.agents.journal.agent import JournalAgent
from pis.models.asset import Asset
from pis.models.holding import Holding
from pis.models.journal_entry import JournalEntry
from pis.models.metrics_snapshot import MetricsSnapshot


@dataclass(frozen=True)
class AdvisorContext:
    """Structured context passed to the Advisor LLM (numbers from Analytics/DB only)."""

    portfolio_id: str
    holdings: list[dict[str, Any]]
    metrics: dict[str, Any] | None
    similar_journal_entries: list[dict[str, Any]] = field(default_factory=list)

    def to_prompt_dict(self) -> dict[str, Any]:
        """Serialize context for prompt construction / assertions."""
        return {
            "portfolio_id": self.portfolio_id,
            "holdings": self.holdings,
            "metrics": self.metrics,
            "similar_journal_entries": self.similar_journal_entries,
        }


def _holding_row(holding: Holding, asset: Asset) -> dict[str, Any]:
    return {
        "ticker": asset.ticker,
        "type": asset.type.value if hasattr(asset.type, "value") else str(asset.type),
        "quantity": float(holding.quantity),
        "avg_cost": float(holding.avg_cost),
        "sector": asset.sector,
        "currency": asset.currency,
    }


def _journal_row(entry: JournalEntry) -> dict[str, Any]:
    return {
        "id": entry.id,
        "date": entry.date.isoformat(),
        "decision": entry.decision,
        "reasoning_text": entry.reasoning_text,
        "outcome_json": entry.outcome_json,
    }


def _metrics_dict(snapshot: MetricsSnapshot | None) -> dict[str, Any] | None:
    if snapshot is None:
        return None
    return {
        "time": snapshot.time.isoformat(),
        "portfolio_id": snapshot.portfolio_id,
        "sharpe": snapshot.sharpe,
        "drawdown": snapshot.drawdown,
        "exposures_json": snapshot.exposures_json,
    }


class AdvisorContextBuilder:
    """Assemble holdings + latest metrics + similar journal entries."""

    def __init__(
        self,
        session: Session,
        journal_agent: JournalAgent | None = None,
        analytics_agent: AnalyticsAgent | None = None,
    ) -> None:
        self._session = session
        self._journal = journal_agent or JournalAgent(session)
        self._analytics = analytics_agent or AnalyticsAgent(session)

    def build(
        self,
        portfolio_id: str,
        *,
        query_text: str,
        journal_top_k: int = 3,
    ) -> AdvisorContext:
        holdings_rows = self._session.execute(
            select(Holding, Asset).join(Asset, Holding.asset_id == Asset.id)
        ).all()
        holdings = [_holding_row(h, a) for h, a in holdings_rows]

        snapshot = self._analytics.latest_snapshot(portfolio_id)
        metrics = _metrics_dict(snapshot)

        similar = [
            _journal_row(entry)
            for entry in self._journal.search_similar(query_text, top_k=journal_top_k)
        ]

        return AdvisorContext(
            portfolio_id=portfolio_id,
            holdings=holdings,
            metrics=metrics,
            similar_journal_entries=similar,
        )
