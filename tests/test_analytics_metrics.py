"""Golden tests for returns and volatility metrics."""

import numpy as np
import pandas as pd
import pytest

from pis.agents.analytics.metrics import (
    EmptySeriesError,
    compute_max_drawdown,
    compute_returns,
    compute_sharpe,
    compute_volatility,
)


def test_compute_returns_simple_golden() -> None:
    prices = pd.Series([100.0, 110.0, 99.0, 108.9])
    returns = compute_returns(prices, method="simple")
    expected = pd.Series([0.10, -0.10, 0.10])
    pd.testing.assert_series_equal(
        returns.reset_index(drop=True),
        expected.reset_index(drop=True),
        rtol=1e-12,
    )


def test_compute_returns_log_golden() -> None:
    prices = pd.Series([100.0, 110.0, 121.0])
    returns = compute_returns(prices, method="log")
    expected = pd.Series([np.log(1.1), np.log(1.1)])
    pd.testing.assert_series_equal(
        returns.reset_index(drop=True),
        expected.reset_index(drop=True),
        rtol=1e-12,
    )


def test_compute_volatility_golden() -> None:
    returns = pd.Series([0.01, -0.02, 0.015, -0.005, 0.0])
    # Hand-checked sample std (ddof=1), then annualized by sqrt(252).
    sample_std = float(returns.std(ddof=1))
    expected = sample_std * np.sqrt(252)
    assert compute_volatility(returns) == pytest.approx(expected, rel=1e-12)
    assert compute_volatility(returns, annualize=False) == pytest.approx(sample_std, rel=1e-12)


def test_empty_prices_raises() -> None:
    with pytest.raises(EmptySeriesError):
        compute_returns(pd.Series(dtype=float))


def test_empty_returns_raises() -> None:
    with pytest.raises(EmptySeriesError):
        compute_volatility(pd.Series(dtype=float))


def test_compute_sharpe_golden() -> None:
    # Constant positive excess return → finite Sharpe.
    returns = pd.Series([0.01, 0.01, 0.01, 0.01])
    # With zero std after identical returns, Sharpe is undefined.
    with pytest.raises(EmptySeriesError):
        compute_sharpe(returns)

    returns = pd.Series([0.01, -0.005, 0.015, 0.0, 0.02])
    rf = 0.0
    excess = returns - rf / 252
    expected = float(excess.mean()) / float(excess.std(ddof=1)) * np.sqrt(252)
    assert compute_sharpe(returns, risk_free_rate=rf) == pytest.approx(expected, rel=1e-12)


def test_compute_max_drawdown_golden() -> None:
    # Peak 110 → trough 80 ⇒ max DD = 80/110 - 1 ≈ -27.27%.
    prices = pd.Series([100.0, 110.0, 100.0, 80.0, 90.0])
    assert compute_max_drawdown(prices) == pytest.approx(80.0 / 110.0 - 1.0, rel=1e-12)


def test_compute_max_drawdown_empty_raises() -> None:
    with pytest.raises(EmptySeriesError):
        compute_max_drawdown(pd.Series(dtype=float))


def test_compute_sharpe_empty_raises() -> None:
    with pytest.raises(EmptySeriesError):
        compute_sharpe(pd.Series(dtype=float))
