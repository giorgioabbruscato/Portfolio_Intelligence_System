"""Golden tests for excess return and tracking error vs benchmark (Python only)."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from pis.agents.analytics.metrics import (
    BenchmarkAbsentError,
    EmptySeriesError,
    compute_excess_return,
    compute_excess_returns,
    compute_returns,
    compute_tracking_error,
)


def test_excess_returns_series_golden() -> None:
    """Period active returns equal R_p - R_b on shared index."""
    portfolio = pd.Series([0.02, -0.01, 0.03, 0.0, 0.015])
    benchmark = pd.Series([0.01, -0.005, 0.02, -0.01, 0.005])
    excess = compute_excess_returns(portfolio, benchmark)
    expected = portfolio - benchmark
    pd.testing.assert_series_equal(excess, expected, check_names=False)
    assert list(excess) == pytest.approx([0.01, -0.005, 0.01, 0.01, 0.01])


def test_excess_return_mean_annualized_golden() -> None:
    """Arithmetic annualized mean excess: mean(R_p - R_b) * 252."""
    portfolio = pd.Series([0.02, -0.01, 0.03, 0.0, 0.015])
    benchmark = pd.Series([0.01, -0.005, 0.02, -0.01, 0.005])
    excess = portfolio - benchmark
    expected = float(excess.mean()) * 252
    assert compute_excess_return(portfolio, benchmark) == pytest.approx(
        expected, rel=1e-12
    )
    assert compute_excess_return(
        portfolio, benchmark, annualize=False
    ) == pytest.approx(float(excess.mean()), rel=1e-12)


def test_tracking_error_golden() -> None:
    """TE = std(R_p - R_b, ddof=1) * sqrt(252)."""
    portfolio = pd.Series([0.02, -0.01, 0.03, 0.0, 0.015])
    benchmark = pd.Series([0.01, -0.005, 0.02, -0.01, 0.005])
    excess = portfolio - benchmark
    expected = float(excess.std(ddof=1)) * np.sqrt(252)
    assert compute_tracking_error(portfolio, benchmark) == pytest.approx(
        expected, rel=1e-12
    )
    assert compute_tracking_error(
        portfolio, benchmark, annualize=False
    ) == pytest.approx(float(excess.std(ddof=1)), rel=1e-12)


def test_perfect_tracking_zero_te_and_zero_excess() -> None:
    """Identical returns → excess mean 0 and TE 0."""
    benchmark = pd.Series([0.01, -0.02, 0.015, -0.005, 0.0, 0.02])
    portfolio = benchmark.copy()
    assert compute_excess_return(portfolio, benchmark) == pytest.approx(0.0, abs=1e-15)
    assert compute_tracking_error(portfolio, benchmark) == pytest.approx(0.0, abs=1e-15)


def test_constant_excess_te_zero_mean_positive() -> None:
    """Constant active return → TE 0, annualized excess = c * 252."""
    benchmark = pd.Series([0.01, -0.02, 0.015, -0.005, 0.0])
    portfolio = benchmark + 0.002
    assert compute_tracking_error(portfolio, benchmark) == pytest.approx(0.0, abs=1e-15)
    assert compute_excess_return(portfolio, benchmark) == pytest.approx(
        0.002 * 252, rel=1e-12
    )


def test_aligns_on_index_intersection() -> None:
    idx_p = pd.to_datetime(["2024-01-01", "2024-01-02", "2024-01-03", "2024-01-04"])
    idx_b = pd.to_datetime(["2024-01-02", "2024-01-03", "2024-01-04", "2024-01-05"])
    portfolio = pd.Series([0.10, 0.20, 0.30, 0.40], index=idx_p)
    benchmark = pd.Series([0.05, 0.10, 0.15, 0.99], index=idx_b)
    # Overlap 01-02..01-04 → excess 0.15, 0.20, 0.25
    excess = compute_excess_returns(portfolio, benchmark)
    assert list(excess) == pytest.approx([0.15, 0.20, 0.25])
    expected_mean = float(np.mean([0.15, 0.20, 0.25])) * 252
    expected_te = float(pd.Series([0.15, 0.20, 0.25]).std(ddof=1)) * np.sqrt(252)
    assert compute_excess_return(portfolio, benchmark) == pytest.approx(
        expected_mean, rel=1e-12
    )
    assert compute_tracking_error(portfolio, benchmark) == pytest.approx(
        expected_te, rel=1e-12
    )


def test_from_price_returns_pipeline() -> None:
    """Portfolio beats flat benchmark by designed simple-return gap."""
    port_prices = pd.Series([100.0, 110.0, 121.0, 133.1])  # +10% each
    bench_prices = pd.Series([100.0, 105.0, 110.25, 115.7625])  # +5% each
    port_ret = compute_returns(port_prices, method="simple")
    bench_ret = compute_returns(bench_prices, method="simple")
    # Active return ≈ 0.05 each period
    assert compute_excess_return(port_ret, bench_ret, annualize=False) == pytest.approx(
        0.05, abs=1e-12
    )
    assert compute_tracking_error(port_ret, bench_ret) == pytest.approx(0.0, abs=1e-10)


def test_benchmark_absent_raises_documented_422() -> None:
    portfolio = pd.Series([0.01, -0.02, 0.015])
    with pytest.raises(BenchmarkAbsentError, match="422"):
        compute_excess_return(portfolio, None)
    with pytest.raises(BenchmarkAbsentError, match="422"):
        compute_tracking_error(portfolio, pd.Series(dtype=float))


def test_insufficient_overlap_raises() -> None:
    portfolio = pd.Series([0.01, 0.02], index=[0, 1])
    benchmark = pd.Series([0.01], index=[1])  # only one overlapping point
    with pytest.raises(EmptySeriesError, match="insufficient overlapping"):
        compute_tracking_error(portfolio, benchmark)
