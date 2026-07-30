"""Golden tests for holdings returns correlation matrix."""

import numpy as np
import pandas as pd
import pytest

from pis.agents.analytics.metrics import (
    EmptySeriesError,
    compute_correlation_matrix,
    compute_returns,
)


def test_correlation_matrix_two_synthetic_assets_golden() -> None:
    """Two synthetically correlated return series → off-diagonal ≈ designed ρ."""
    rng = np.random.default_rng(42)
    n = 2000
    rho = 0.75
    x = rng.normal(0.0, 1.0, n)
    noise = rng.normal(0.0, 1.0, n)
    y = rho * x + np.sqrt(1.0 - rho**2) * noise
    returns = pd.DataFrame({"AAA": x, "BBB": y})

    corr = compute_correlation_matrix(returns)

    assert list(corr.columns) == ["AAA", "BBB"]
    assert list(corr.index) == ["AAA", "BBB"]
    assert corr.loc["AAA", "AAA"] == pytest.approx(1.0, abs=1e-12)
    assert corr.loc["BBB", "BBB"] == pytest.approx(1.0, abs=1e-12)
    assert corr.loc["AAA", "BBB"] == pytest.approx(rho, abs=0.03)
    assert corr.loc["BBB", "AAA"] == pytest.approx(corr.loc["AAA", "BBB"], rel=1e-12)


def test_correlation_matrix_from_price_returns_pipeline() -> None:
    """Perfectly co-moving prices → simple returns correlation ≈ 1."""
    base = pd.Series(np.linspace(100.0, 120.0, 30))
    prices = pd.DataFrame({"X": base.to_numpy(), "Y": (base * 1.5).to_numpy()})
    returns = pd.DataFrame(
        {col: compute_returns(prices[col], method="simple") for col in prices.columns}
    )
    corr = compute_correlation_matrix(returns)
    assert corr.loc["X", "Y"] == pytest.approx(1.0, abs=1e-12)


def test_correlation_matrix_independent_near_zero() -> None:
    rng = np.random.default_rng(7)
    n = 3000
    returns = pd.DataFrame(
        {
            "A": rng.normal(0.0, 1.0, n),
            "B": rng.normal(0.0, 1.0, n),
        }
    )
    corr = compute_correlation_matrix(returns)
    assert corr.loc["A", "B"] == pytest.approx(0.0, abs=0.05)


def test_correlation_matrix_empty_raises() -> None:
    with pytest.raises(EmptySeriesError, match="empty"):
        compute_correlation_matrix(pd.DataFrame())


def test_correlation_matrix_single_asset_raises() -> None:
    returns = pd.DataFrame({"ONLY": [0.01, -0.02, 0.015]})
    with pytest.raises(EmptySeriesError, match="at least two"):
        compute_correlation_matrix(returns)


def test_correlation_matrix_too_short_raises() -> None:
    returns = pd.DataFrame({"A": [0.01], "B": [-0.02]})
    with pytest.raises(EmptySeriesError, match="too short"):
        compute_correlation_matrix(returns, min_periods=2)


def test_correlation_matrix_invalid_method_raises() -> None:
    returns = pd.DataFrame({"A": [0.01, 0.02], "B": [0.0, -0.01]})
    with pytest.raises(ValueError, match="method"):
        compute_correlation_matrix(returns, method="not-a-method")
