"""Analytics agent package — pure financial calculations (no LLM)."""

from pis.agents.analytics.agent import AnalyticsAgent
from pis.agents.analytics.metrics import (
    EmptySeriesError,
    compute_exposures,
    compute_max_drawdown,
    compute_returns,
    compute_sharpe,
    compute_volatility,
)

__all__ = [
    "AnalyticsAgent",
    "EmptySeriesError",
    "compute_exposures",
    "compute_max_drawdown",
    "compute_returns",
    "compute_sharpe",
    "compute_volatility",
]
