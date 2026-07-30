"""Golden tests for portfolio beta versus a benchmark return series."""

import numpy as np
import pandas as pd
import pytest

from pis.agents.analytics.metrics import (
    BenchmarkAbsentError,
    EmptySeriesError,
    compute_beta,
    compute_returns,
)


def test_compute_beta_golden_exact_multiple() -> None:
    """R_p = 1.5 * R_b → beta == 1.5 (zero residual)."""
    benchmark = pd.Series([0.01, -0.02, 0.015, -0.005, 0.0, 0.02, -0.01])
    portfolio = 1.5 * benchmark
    assert compute_beta(portfolio, benchmark) == pytest.approx(1.5, rel=1e-12)


def test_compute_beta_golden_ols_hand_check() -> None:
    """Hand-checked Cov/Var with known series (ddof=1)."""
    portfolio = pd.Series([0.02, -0.01, 0.03, 0.0, 0.015])
    benchmark = pd.Series([0.01, -0.005, 0.02, -0.01, 0.005])
    expected = float(portfolio.cov(benchmark, ddof=1)) / float(benchmark.var(ddof=1))
    assert compute_beta(portfolio, benchmark) == pytest.approx(expected, rel=1e-12)


def test_compute_beta_synthetic_designed_slope() -> None:
    """Noisy single-factor series with designed beta ≈ recovered."""
    rng = np.random.default_rng(42)
    n = 5000
    true_beta = 1.25
    benchmark = pd.Series(rng.normal(0.0, 0.01, n))
    noise = pd.Series(rng.normal(0.0, 0.001, n))
    portfolio = true_beta * benchmark + noise
    assert compute_beta(portfolio, benchmark) == pytest.approx(true_beta, abs=0.02)


def test_compute_beta_from_price_returns_pipeline() -> None:
    """Benchmark prices scaled → simple-return beta ≈ 1."""
    base = pd.Series(np.linspace(100.0, 130.0, 40))
    # Portfolio prices move in lockstep with benchmark (same simple returns).
    port_prices = base * 2.0
    bench_prices = base
    port_ret = compute_returns(port_prices, method="simple")
    bench_ret = compute_returns(bench_prices, method="simple")
    assert compute_beta(port_ret, bench_ret) == pytest.approx(1.0, abs=1e-12)


def test_compute_beta_aligns_on_index_intersection() -> None:
    idx_p = pd.to_datetime(["2024-01-01", "2024-01-02", "2024-01-03", "2024-01-04"])
    idx_b = pd.to_datetime(["2024-01-02", "2024-01-03", "2024-01-04", "2024-01-05"])
    portfolio = pd.Series([0.1, 0.2, 0.3, 0.4], index=idx_p)
    # Overlap days: 01-02..01-04 → values 0.2,0.3,0.4 vs 1.0,1.5,2.0 → beta = 0.2
    benchmark = pd.Series([1.0, 1.5, 2.0, 9.0], index=idx_b)
    expected = float(
        pd.Series([0.2, 0.3, 0.4]).cov(pd.Series([1.0, 1.5, 2.0]), ddof=1)
    ) / float(pd.Series([1.0, 1.5, 2.0]).var(ddof=1))
    assert compute_beta(portfolio, benchmark) == pytest.approx(expected, rel=1e-12)


def test_benchmark_absent_none_raises_documented_422() -> None:
    portfolio = pd.Series([0.01, -0.02, 0.015])
    with pytest.raises(BenchmarkAbsentError, match="422"):
        compute_beta(portfolio, None)


def test_benchmark_absent_empty_raises_documented_422() -> None:
    portfolio = pd.Series([0.01, -0.02, 0.015])
    with pytest.raises(BenchmarkAbsentError, match="422"):
        compute_beta(portfolio, pd.Series(dtype=float))


def test_benchmark_all_nan_raises_documented_422() -> None:
    portfolio = pd.Series([0.01, -0.02, 0.015])
    benchmark = pd.Series([np.nan, np.nan, np.nan])
    with pytest.raises(BenchmarkAbsentError, match="422"):
        compute_beta(portfolio, benchmark)


def test_portfolio_empty_raises() -> None:
    with pytest.raises(EmptySeriesError, match="portfolio"):
        compute_beta(pd.Series(dtype=float), pd.Series([0.01, 0.02]))


def test_insufficient_overlap_raises() -> None:
    portfolio = pd.Series([0.01], index=[0])
    benchmark = pd.Series([0.02], index=[1])  # no shared index
    with pytest.raises(EmptySeriesError, match="insufficient"):
        compute_beta(portfolio, benchmark)


def test_zero_benchmark_variance_raises() -> None:
    portfolio = pd.Series([0.01, -0.02, 0.015])
    benchmark = pd.Series([0.0, 0.0, 0.0])
    with pytest.raises(EmptySeriesError, match="variance"):
        compute_beta(portfolio, benchmark)


def test_invalid_min_periods_raises() -> None:
    portfolio = pd.Series([0.01, -0.02])
    benchmark = pd.Series([0.0, 0.01])
    with pytest.raises(ValueError, match="min_periods"):
        compute_beta(portfolio, benchmark, min_periods=1)
