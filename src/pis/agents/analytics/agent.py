"""AnalyticsAgent: compute portfolio metrics and persist snapshots (no LLM)."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

import pandas as pd
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from pis.agents.analytics.metrics import (
    CASH_TICKER,
    BenchmarkAbsentError,
    EmptySeriesError,
    MissingFxRateError,
    convert_price_frame_to_base,
    convert_prices_to_base,
    compute_beta,
    compute_correlation_matrix,
    compute_cumulative_returns,
    compute_equity_curve,
    compute_excess_return,
    compute_exposures,
    compute_hhi,
    compute_max_drawdown,
    compute_return_contributions,
    compute_returns,
    compute_risk_contributions,
    compute_rolling_sharpe,
    compute_rolling_volatility,
    compute_sharpe,
    compute_tracking_error,
    normalize_currency,
)
from pis.models.asset import Asset
from pis.models.fx_rate import FxRate
from pis.models.holding import Holding
from pis.models.market_price import MarketPrice
from pis.models.metrics_snapshot import MetricsSnapshot
from pis.models.portfolio import Portfolio

# Default rolling window (trading days). Shorter histories omit rolling fields.
DEFAULT_ROLLING_WINDOW = 21


def _series_to_points(series: pd.Series) -> list[dict[str, Any]]:
    """Serialize a time-indexed series to JSON-friendly ``[{t, v}, ...]`` points."""
    points: list[dict[str, Any]] = []
    for idx, val in series.items():
        t = idx.isoformat() if hasattr(idx, "isoformat") else str(idx)
        v: float | None
        if val is None or (isinstance(val, float) and pd.isna(val)) or pd.isna(val):
            v = None
        else:
            v = float(val)
        points.append({"t": t, "v": v})
    return points


class AnalyticsAgent:
    """Pure-Python analytics over holdings + prices; writes ``metrics_snapshot``."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def compute_and_persist(
        self,
        portfolio_id: str,
        *,
        rolling_window: int = DEFAULT_ROLLING_WINDOW,
        benchmark_returns: pd.Series | None = None,
    ) -> MetricsSnapshot:
        """Compute core + extended metrics and insert a metrics snapshot.

        Extended fields (``hhi``, ``beta``, ``extended_json``) are populated
        where inputs allow; beta stays ``None`` without benchmark returns;
        rolling series are omitted from ``extended_json`` when history is shorter
        than ``rolling_window``.

        When ``benchmark_returns`` is omitted, returns are loaded from
        ``portfolios.benchmark_ticker`` market prices when configured.
        """
        holdings_frame, price_marks, portfolio_prices, prices_frame = self._load_inputs(
            portfolio_id
        )
        cash_balance = self._load_cash_balance(portfolio_id)
        if benchmark_returns is None:
            benchmark_returns = self._load_benchmark_returns(portfolio_id)
        returns = compute_returns(portfolio_prices, method="simple")
        sharpe = compute_sharpe(returns) if len(returns) >= 2 else None
        drawdown = compute_max_drawdown(portfolio_prices)
        exposures = compute_exposures(
            holdings_frame, price_marks, cash_balance=cash_balance
        )
        weights = exposures["by_asset"]
        # Price-based contributions/correlation exclude synthetic cash weight.
        investable_weights = {
            ticker: weight
            for ticker, weight in weights.items()
            if ticker != CASH_TICKER
        }

        hhi = compute_hhi(weights)
        beta = self._safe_beta(returns, benchmark_returns)
        extended = self._build_extended_json(
            holdings_frame=holdings_frame,
            prices_frame=prices_frame,
            weights=investable_weights,
            portfolio_returns=returns,
            rolling_window=rolling_window,
            benchmark_returns=benchmark_returns,
            benchmark_present=benchmark_returns is not None
            and not (
                isinstance(benchmark_returns, pd.Series) and benchmark_returns.empty
            ),
        )

        snapshot = MetricsSnapshot(
            time=datetime.now(tz=UTC),
            portfolio_id=portfolio_id,
            sharpe=sharpe,
            drawdown=drawdown,
            exposures_json=exposures,
            hhi=hhi,
            beta=beta,
            extended_json=extended,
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

    def list_snapshots(
        self,
        portfolio_id: str,
        *,
        start: datetime | None = None,
        end: datetime | None = None,
    ) -> list[MetricsSnapshot]:
        """Return metrics snapshots for ``portfolio_id`` in ascending time order.

        Optional ``start`` / ``end`` (inclusive) filter the Timescale time range.
        """
        stmt = select(MetricsSnapshot).where(
            MetricsSnapshot.portfolio_id == portfolio_id
        )
        if start is not None:
            stmt = stmt.where(MetricsSnapshot.time >= start)
        if end is not None:
            stmt = stmt.where(MetricsSnapshot.time <= end)
        stmt = stmt.order_by(MetricsSnapshot.time.asc())
        return list(self._session.scalars(stmt).all())

    @staticmethod
    def _safe_beta(
        portfolio_returns: pd.Series,
        benchmark_returns: pd.Series | None,
    ) -> float | None:
        if benchmark_returns is None:
            return None
        try:
            return compute_beta(portfolio_returns, benchmark_returns)
        except (BenchmarkAbsentError, EmptySeriesError, ValueError):
            return None

    def _build_extended_json(
        self,
        *,
        holdings_frame: pd.DataFrame,
        prices_frame: pd.DataFrame,
        weights: dict[str, float],
        portfolio_returns: pd.Series,
        rolling_window: int,
        benchmark_returns: pd.Series | None,
        benchmark_present: bool,
    ) -> dict[str, Any]:
        extended: dict[str, Any] = {
            "rolling_window": rolling_window,
            "benchmark_present": benchmark_present,
            "excess_return": None,
            "tracking_error": None,
        }
        if benchmark_present:
            try:
                extended["excess_return"] = compute_excess_return(
                    portfolio_returns, benchmark_returns
                )
                extended["tracking_error"] = compute_tracking_error(
                    portfolio_returns, benchmark_returns
                )
            except (BenchmarkAbsentError, EmptySeriesError, ValueError):
                extended["excess_return"] = None
                extended["tracking_error"] = None

        equity = compute_equity_curve(holdings_frame, prices_frame)
        cumulative = compute_cumulative_returns(equity)
        extended["equity_curve"] = _series_to_points(equity)
        extended["cumulative_returns"] = _series_to_points(cumulative)

        asset_returns = prices_frame.pct_change().dropna(how="any")
        if not asset_returns.empty:
            last_returns = {
                str(ticker): float(asset_returns[ticker].iloc[-1])
                for ticker in asset_returns.columns
            }
            try:
                extended["return_contributions"] = compute_return_contributions(
                    weights, last_returns
                )
            except (EmptySeriesError, KeyError, ValueError):
                extended["return_contributions"] = None

            try:
                extended["risk_contributions"] = compute_risk_contributions(
                    weights, asset_returns
                )
            except (EmptySeriesError, KeyError, ValueError):
                extended["risk_contributions"] = None

            try:
                corr = compute_correlation_matrix(asset_returns)
                tickers = [str(t) for t in corr.columns]
                extended["correlation_matrix"] = {
                    "tickers": tickers,
                    "matrix": [
                        [None if pd.isna(v) else float(v) for v in row]
                        for row in corr.to_numpy().tolist()
                    ],
                }
            except (EmptySeriesError, ValueError):
                extended["correlation_matrix"] = None
        else:
            extended["return_contributions"] = None
            extended["risk_contributions"] = None
            extended["correlation_matrix"] = None

        try:
            roll_vol = compute_rolling_volatility(
                portfolio_returns, window=rolling_window
            )
            roll_sharpe = compute_rolling_sharpe(
                portfolio_returns, window=rolling_window
            )
            extended["rolling_volatility"] = _series_to_points(roll_vol)
            extended["rolling_sharpe"] = _series_to_points(roll_sharpe)
        except (EmptySeriesError, ValueError):
            extended["rolling_volatility"] = None
            extended["rolling_sharpe"] = None

        return extended

    def _load_cash_balance(self, portfolio_id: str) -> float:
        """Return portfolio cash in base currency, or 0 when no portfolio row."""
        portfolio = self._session.get(Portfolio, portfolio_id)
        if portfolio is None:
            return 0.0
        return float(portfolio.cash_balance)

    def _load_benchmark_returns(self, portfolio_id: str) -> pd.Series | None:
        """Load simple returns for ``portfolios.benchmark_ticker`` from DB prices.

        Returns ``None`` when no ticker is set, the asset is missing, or there
        are fewer than two close prices (beta stays null).
        """
        portfolio = self._session.get(Portfolio, portfolio_id)
        if portfolio is None or not portfolio.benchmark_ticker:
            return None
        ticker = portfolio.benchmark_ticker.strip().upper()
        if not ticker:
            return None
        asset = self._session.scalar(select(Asset).where(Asset.ticker == ticker))
        if asset is None:
            return None
        prices = self._session.scalars(
            select(MarketPrice)
            .where(MarketPrice.asset_id == asset.id)
            .order_by(MarketPrice.time)
        ).all()
        if len(prices) < 2:
            return None
        series = pd.Series(
            {p.time: float(p.close) for p in prices},
            name=ticker,
        ).sort_index()
        return compute_returns(series, method="simple")

    def _load_base_currency(self, portfolio_id: str) -> str | None:
        """Return portfolio ``base_currency``, or None when no portfolio row."""
        portfolio = self._session.get(Portfolio, portfolio_id)
        if portfolio is None:
            return None
        return normalize_currency(portfolio.base_currency)

    def _load_latest_fx_rates(self) -> dict[tuple[str, str], float]:
        """Latest FX rate per (from, to) pair from ``fx_rates``."""
        rows = self._session.scalars(select(FxRate).order_by(FxRate.time.asc())).all()
        rates: dict[tuple[str, str], float] = {}
        for row in rows:
            key = (
                normalize_currency(row.from_currency),
                normalize_currency(row.to_currency),
            )
            rates[key] = float(row.rate)
        return rates

    def _load_inputs(
        self, portfolio_id: str
    ) -> tuple[pd.DataFrame, pd.Series, pd.Series, pd.DataFrame]:
        rows = self._session.execute(
            select(
                Holding.quantity,
                Asset.ticker,
                Asset.sector,
                Asset.type,
                Asset.currency,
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
                    "type": (
                        row.type.value
                        if hasattr(row.type, "value")
                        else str(row.type or "Unknown")
                    ),
                    "asset_id": row.id,
                }
                for row in rows
            ]
        )
        currencies = {
            row.ticker: normalize_currency(row.currency) for row in rows
        }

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
        aligned = pd.DataFrame(series_by_ticker).dropna(how="any")
        if aligned.empty:
            raise ValueError("no overlapping price history for portfolio path")

        base_currency = self._load_base_currency(portfolio_id)
        distinct = set(currencies.values())
        if base_currency is None:
            if len(distinct) > 1:
                raise MissingFxRateError(
                    f"portfolio {portfolio_id!r} has mixed asset currencies "
                    f"{sorted(distinct)} but no portfolios.base_currency / FX context"
                )
        elif any(ccy != base_currency for ccy in distinct):
            fx_rates = self._load_latest_fx_rates()
            price_marks = convert_prices_to_base(
                price_marks, currencies, base_currency, fx_rates
            )
            aligned = convert_price_frame_to_base(
                aligned, currencies, base_currency, fx_rates
            )

        weights = holdings_frame.set_index("ticker")["quantity"] * price_marks
        weights = weights / float(weights.sum())
        portfolio_prices = (aligned * weights.reindex(aligned.columns)).sum(axis=1)
        portfolio_prices.name = "portfolio"
        return (
            holdings_frame.drop(columns=["asset_id"]),
            price_marks,
            portfolio_prices,
            aligned,
        )
