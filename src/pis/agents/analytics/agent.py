"""AnalyticsAgent: compute portfolio metrics and persist snapshots (no LLM)."""

from __future__ import annotations

from datetime import UTC, datetime

import pandas as pd
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from pis.agents.analytics.metrics import (
    compute_exposures,
    compute_max_drawdown,
    compute_returns,
    compute_sharpe,
)
from pis.models.asset import Asset
from pis.models.holding import Holding
from pis.models.market_price import MarketPrice
from pis.models.metrics_snapshot import MetricsSnapshot


class AnalyticsAgent:
    """Pure-Python analytics over holdings + prices; writes ``metrics_snapshot``."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def compute_and_persist(self, portfolio_id: str) -> MetricsSnapshot:
        """Compute Sharpe, drawdown, exposures and insert a metrics snapshot."""
        holdings_frame, price_marks, portfolio_prices = self._load_inputs(portfolio_id)
        returns = compute_returns(portfolio_prices, method="simple")
        sharpe = compute_sharpe(returns) if len(returns) >= 2 else None
        drawdown = compute_max_drawdown(portfolio_prices)
        exposures = compute_exposures(holdings_frame, price_marks)

        snapshot = MetricsSnapshot(
            time=datetime.now(tz=UTC),
            portfolio_id=portfolio_id,
            sharpe=sharpe,
            drawdown=drawdown,
            exposures_json=exposures,
        )
        self._session.add(snapshot)
        self._session.commit()
        self._session.refresh(snapshot)
        return snapshot

    def latest_snapshot(self, portfolio_id: str) -> MetricsSnapshot | None:
        return self._session.scalar(
            select(MetricsSnapshot)
            .where(MetricsSnapshot.portfolio_id == portfolio_id)
            .order_by(desc(MetricsSnapshot.time))
            .limit(1)
        )

    def _load_inputs(self, portfolio_id: str) -> tuple[pd.DataFrame, pd.Series, pd.Series]:
        rows = self._session.execute(
            select(
                Holding.quantity,
                Asset.ticker,
                Asset.sector,
                Asset.id,
            )
            .join(Asset, Holding.asset_id == Asset.id)
            .where(Holding.portfolio_id == portfolio_id)
        ).all()
        if not rows:
            raise ValueError(f"no holdings found for portfolio_id={portfolio_id!r}")

        holdings_frame = pd.DataFrame(
            [
                {
                    "ticker": row.ticker,
                    "quantity": float(row.quantity),
                    "sector": row.sector or "Unknown",
                    "asset_id": row.id,
                }
                for row in rows
            ]
        )

        marks: dict[str, float] = {}
        series_by_ticker: dict[str, pd.Series] = {}
        for row in rows:
            prices = self._session.scalars(
                select(MarketPrice)
                .where(MarketPrice.asset_id == row.id)
                .order_by(MarketPrice.time)
            ).all()
            if not prices:
                raise ValueError(f"no market prices for ticker {row.ticker}")
            series = pd.Series(
                {p.time: float(p.close) for p in prices},
                name=row.ticker,
            ).sort_index()
            series_by_ticker[row.ticker] = series
            marks[row.ticker] = float(series.iloc[-1])

        price_marks = pd.Series(marks)
        # Equal-weight proxy portfolio path from available close series
        # (aligned on intersection of timestamps).
        aligned = pd.DataFrame(series_by_ticker).dropna(how="any")
        if aligned.empty:
            raise ValueError("no overlapping price history for portfolio path")
        weights = holdings_frame.set_index("ticker")["quantity"] * price_marks
        weights = weights / float(weights.sum())
        portfolio_prices = (aligned * weights.reindex(aligned.columns)).sum(axis=1)
        portfolio_prices.name = "portfolio"
        return holdings_frame.drop(columns=["asset_id"]), price_marks, portfolio_prices
