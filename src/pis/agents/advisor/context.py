"""Build Advisor prompt context from holdings, metrics, news, and journal memory."""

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
from pis.models.news_item import NewsItem

DEFAULT_NEWS_LIMIT = 10


@dataclass(frozen=True)
class AdvisorContext:
    """Structured context passed to the Advisor LLM (numbers from Analytics/DB only)."""

    portfolio_id: str
    holdings: list[dict[str, Any]]
    metrics: dict[str, Any] | None
    similar_journal_entries: list[dict[str, Any]] = field(default_factory=list)
    recent_news: list[dict[str, Any]] = field(default_factory=list)

    def to_prompt_dict(self) -> dict[str, Any]:
        """Serialize context for prompt construction / assertions."""
        return {
            "portfolio_id": self.portfolio_id,
            "holdings": self.holdings,
            "metrics": self.metrics,
            "recent_news": self.recent_news,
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
    status = entry.status
    return {
        "id": entry.id,
        "date": entry.date.isoformat(),
        "decision": entry.decision,
        "reasoning_text": entry.reasoning_text,
        "outcome_json": entry.outcome_json,
        "status": status.value if status is not None else None,
        "proposal_json": entry.proposal_json,
    }


def _news_row(item: NewsItem) -> dict[str, Any]:
    return {
        "ticker": item.ticker,
        "title": item.title,
        "published_at": item.published_at.isoformat(),
        "source": item.source,
        "url": item.url,
        "summary": item.summary,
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
        "hhi": snapshot.hhi,
        "beta": snapshot.beta,
        "extended_json": snapshot.extended_json,
    }


class AdvisorContextBuilder:
    """Assemble holdings + latest metrics + recent news + similar journal entries."""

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
        news_limit: int = DEFAULT_NEWS_LIMIT,
    ) -> AdvisorContext:
        holdings_rows = self._session.execute(
            select(Holding, Asset)
            .join(Asset, Holding.asset_id == Asset.id)
            .where(Holding.portfolio_id == portfolio_id)
        ).all()
        holdings = [_holding_row(h, a) for h, a in holdings_rows]

        snapshot = self._analytics.latest_snapshot(portfolio_id)
        metrics = _metrics_dict(snapshot)

        tickers = sorted({row["ticker"] for row in holdings})
        recent_news: list[dict[str, Any]] = []
        if tickers and news_limit > 0:
            news_items = self._session.scalars(
                select(NewsItem)
                .where(NewsItem.ticker.in_(tickers))
                .order_by(NewsItem.published_at.desc())
                .limit(news_limit)
            ).all()
            recent_news = [_news_row(item) for item in news_items]

        similar = [
            _journal_row(entry)
            for entry in self._journal.search_similar(
                query_text,
                top_k=journal_top_k,
                portfolio_id=portfolio_id,
            )
        ]

        return AdvisorContext(
            portfolio_id=portfolio_id,
            holdings=holdings,
            metrics=metrics,
            similar_journal_entries=similar,
            recent_news=recent_news,
        )
