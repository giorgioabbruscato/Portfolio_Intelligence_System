"""Pure financial metrics (Pandas/NumPy only — no LLM)."""

from __future__ import annotations

import numpy as np
import pandas as pd


class EmptySeriesError(ValueError):
    """Raised when a metric is requested on an empty price/return series."""


def compute_returns(prices: pd.Series, *, method: str = "log") -> pd.Series:
    """Compute period returns from a price series.

    ``method='log'`` uses log returns; ``method='simple'`` uses pct_change.
    The first observation is dropped (NaN).
    """
    if prices.empty:
        raise EmptySeriesError("prices series is empty")
    if method == "log":
        returns = np.log(prices / prices.shift(1))
    elif method == "simple":
        returns = prices.pct_change()
    else:
        raise ValueError(f"unsupported returns method: {method!r}")
    return returns.dropna()


def compute_volatility(
    returns: pd.Series,
    *,
    periods_per_year: int = 252,
    annualize: bool = True,
) -> float:
    """Sample standard deviation of returns; optionally annualized."""
    if returns.empty:
        raise EmptySeriesError("returns series is empty")
    vol = float(returns.std(ddof=1))
    if annualize:
        vol *= float(np.sqrt(periods_per_year))
    return vol


def compute_sharpe(
    returns: pd.Series,
    *,
    risk_free_rate: float = 0.0,
    periods_per_year: int = 252,
) -> float:
    """Annualized Sharpe ratio from period returns.

    ``risk_free_rate`` is annualized; it is converted to a per-period rate.
    """
    if returns.empty:
        raise EmptySeriesError("returns series is empty")
    rf_period = risk_free_rate / periods_per_year
    excess = returns - rf_period
    vol = float(excess.std(ddof=1))
    if vol == 0.0:
        raise EmptySeriesError("returns volatility is zero; Sharpe undefined")
    mean_excess = float(excess.mean())
    return mean_excess / vol * float(np.sqrt(periods_per_year))


def compute_max_drawdown(prices: pd.Series) -> float:
    """Maximum drawdown as a negative fraction of peak (e.g. ``-0.25`` for -25%).

    Empty series raises ``EmptySeriesError``.
    """
    if prices.empty:
        raise EmptySeriesError("prices series is empty")
    cumulative_max = prices.cummax()
    drawdowns = prices / cumulative_max - 1.0
    return float(drawdowns.min())


def compute_exposures(
    holdings: pd.DataFrame,
    prices: pd.Series,
) -> dict[str, dict[str, float]]:
    """Compute portfolio weights by ticker and by sector.

    ``holdings`` must include columns ``ticker``, ``quantity``, and optionally
    ``sector``. ``prices`` is indexed by ticker (latest mark price).

    Returns ``{"by_asset": {...}, "by_sector": {...}}`` with weights summing to 1.0
    when total market value is positive.
    """
    required = {"ticker", "quantity"}
    missing = required - set(holdings.columns)
    if missing:
        raise ValueError(f"holdings missing columns: {sorted(missing)}")
    if holdings.empty:
        return {"by_asset": {}, "by_sector": {}}

    frame = holdings.copy()
    if "sector" not in frame.columns:
        frame["sector"] = "Unknown"

    frame = frame.set_index("ticker", drop=False)
    missing_prices = sorted(set(frame.index) - set(prices.index))
    if missing_prices:
        raise KeyError(f"missing prices for tickers: {missing_prices}")

    frame["price"] = prices.reindex(frame.index).astype(float)
    frame["market_value"] = frame["quantity"].astype(float) * frame["price"]
    total = float(frame["market_value"].sum())
    if total <= 0:
        raise ValueError("total portfolio market value must be positive")

    by_asset = {
        str(ticker): float(value / total)
        for ticker, value in frame["market_value"].items()
    }
    by_sector_series = frame.groupby("sector", sort=True)["market_value"].sum() / total
    by_sector = {str(sector): float(weight) for sector, weight in by_sector_series.items()}
    return {"by_asset": by_asset, "by_sector": by_sector}
