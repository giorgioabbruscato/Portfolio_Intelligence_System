"""Golden tests for rolling Sharpe and rolling volatility."""

import numpy as np
import pandas as pd
import pytest

from pis.agents.analytics.metrics import (
    EmptySeriesError,
    compute_rolling_sharpe,
    compute_rolling_volatility,
    compute_sharpe,
    compute_volatility,
)


def test_compute_rolling_volatility_golden() -> None:
    returns = pd.Series([0.01, -0.02, 0.015, -0.005, 0.0, 0.02])
    window = 3
    rolling = compute_rolling_volatility(returns, window=window)

    assert rolling.name == "rolling_volatility"
    assert pd.isna(rolling.iloc[0]) and pd.isna(rolling.iloc[1])

    for i in range(window - 1, len(returns)):
        window_slice = returns.iloc[i - window + 1 : i + 1]
        expected = compute_volatility(window_slice)
        assert rolling.iloc[i] == pytest.approx(expected, rel=1e-12)


def test_compute_rolling_volatility_not_annualized() -> None:
    returns = pd.Series([0.01, -0.02, 0.015, -0.005])
    window = 3
    rolling = compute_rolling_volatility(returns, window=window, annualize=False)
    sample_std = float(returns.iloc[0:3].std(ddof=1))
    assert rolling.iloc[2] == pytest.approx(sample_std, rel=1e-12)


def test_compute_rolling_sharpe_golden() -> None:
    returns = pd.Series([0.01, -0.005, 0.015, 0.0, 0.02, -0.01])
    window = 4
    rf = 0.0
    rolling = compute_rolling_sharpe(returns, window=window, risk_free_rate=rf)

    assert rolling.name == "rolling_sharpe"
    assert all(pd.isna(rolling.iloc[: window - 1]))

    for i in range(window - 1, len(returns)):
        window_slice = returns.iloc[i - window + 1 : i + 1]
        expected = compute_sharpe(window_slice, risk_free_rate=rf)
        assert rolling.iloc[i] == pytest.approx(expected, rel=1e-12)


def test_compute_rolling_sharpe_zero_vol_window_is_nan() -> None:
    # First full window has identical returns → std 0 → Sharpe undefined (NaN).
    returns = pd.Series([0.01, 0.01, 0.01, 0.02, -0.01])
    rolling = compute_rolling_sharpe(returns, window=3)
    assert pd.isna(rolling.iloc[2])
    assert not pd.isna(rolling.iloc[3])


def test_rolling_too_short_raises() -> None:
    returns = pd.Series([0.01, -0.02])
    with pytest.raises(EmptySeriesError, match="too short"):
        compute_rolling_volatility(returns, window=5)
    with pytest.raises(EmptySeriesError, match="too short"):
        compute_rolling_sharpe(returns, window=5)


def test_rolling_empty_raises() -> None:
    empty = pd.Series(dtype=float)
    with pytest.raises(EmptySeriesError):
        compute_rolling_volatility(empty, window=3)
    with pytest.raises(EmptySeriesError):
        compute_rolling_sharpe(empty, window=3)


def test_rolling_invalid_window_raises() -> None:
    returns = pd.Series([0.01, -0.02, 0.015])
    with pytest.raises(ValueError, match="window"):
        compute_rolling_volatility(returns, window=1)
    with pytest.raises(ValueError, match="window"):
        compute_rolling_sharpe(returns, window=0)


def test_rolling_matches_numpy_hand_check() -> None:
    """Hand-checked window at a fixed index (no dependency on helper reuse)."""
    returns = pd.Series([0.01, -0.02, 0.015, -0.005, 0.0])
    window = 3
    slice_ = returns.iloc[1:4]  # indices 1,2,3 → last point index 3
    expected_vol = float(slice_.std(ddof=1)) * np.sqrt(252)
    excess = slice_  # rf=0
    expected_sharpe = float(excess.mean()) / float(excess.std(ddof=1)) * np.sqrt(252)

    vol = compute_rolling_volatility(returns, window=window)
    sharpe = compute_rolling_sharpe(returns, window=window)
    assert vol.iloc[3] == pytest.approx(expected_vol, rel=1e-12)
    assert sharpe.iloc[3] == pytest.approx(expected_sharpe, rel=1e-12)
