"""Golden tests for HHI concentration and return/risk contributions."""

import numpy as np
import pandas as pd
import pytest

from pis.agents.analytics.metrics import (
    EmptySeriesError,
    compute_exposures,
    compute_hhi,
    compute_return_contributions,
    compute_risk_contributions,
    compute_volatility,
)


def _equal_weight_fixture() -> tuple[dict[str, float], pd.DataFrame]:
    """Three equal-weight assets with known returns (matches exposures MV fixture)."""
    holdings = pd.DataFrame(
        [
            {"ticker": "AAPL", "quantity": 10.0, "sector": "Technology"},
            {"ticker": "VWCE", "quantity": 20.0, "sector": "Global Equity"},
            {"ticker": "MSFT", "quantity": 5.0, "sector": "Technology"},
        ]
    )
    prices = pd.Series({"AAPL": 100.0, "VWCE": 50.0, "MSFT": 200.0})
    weights = compute_exposures(holdings, prices)["by_asset"]
    # Synthetic returns with designed covariance for risk contribution checks.
    rng = np.random.default_rng(0)
    n = 800
    z = rng.normal(0.0, 0.01, size=(n, 3))
    # Mild correlation structure.
    returns = pd.DataFrame(
        {
            "AAPL": z[:, 0],
            "VWCE": 0.6 * z[:, 0] + 0.8 * z[:, 1],
            "MSFT": 0.3 * z[:, 0] + 0.4 * z[:, 1] + 0.7 * z[:, 2],
        }
    )
    return weights, returns


def test_hhi_equal_weights_golden() -> None:
    weights, _ = _equal_weight_fixture()
    # Three equal weights → HHI = 3 * (1/3)^2 = 1/3
    assert compute_hhi(weights) == pytest.approx(1 / 3, rel=1e-12)


def test_hhi_concentrated_and_single_asset() -> None:
    assert compute_hhi({"AAA": 0.7, "BBB": 0.3}) == pytest.approx(0.58, rel=1e-12)
    assert compute_hhi({"ONLY": 1.0}) == pytest.approx(1.0, rel=1e-12)


def test_hhi_empty_raises() -> None:
    with pytest.raises(EmptySeriesError, match="weights"):
        compute_hhi({})


def test_return_contributions_coherent_with_weights() -> None:
    weights = {"AAPL": 1 / 3, "VWCE": 1 / 3, "MSFT": 1 / 3}
    asset_returns = {"AAPL": 0.12, "VWCE": 0.06, "MSFT": -0.03}
    contrib = compute_return_contributions(weights, asset_returns)

    assert contrib["AAPL"] == pytest.approx((1 / 3) * 0.12, rel=1e-12)
    assert contrib["VWCE"] == pytest.approx((1 / 3) * 0.06, rel=1e-12)
    assert contrib["MSFT"] == pytest.approx((1 / 3) * -0.03, rel=1e-12)
    portfolio_return = sum(weights[t] * asset_returns[t] for t in weights)
    assert sum(contrib.values()) == pytest.approx(portfolio_return, rel=1e-12)


def test_return_contributions_from_portfolio_fixture() -> None:
    weights, _ = _equal_weight_fixture()
    asset_returns = {"AAPL": 0.10, "VWCE": 0.05, "MSFT": 0.08}
    contrib = compute_return_contributions(weights, asset_returns)
    for ticker, w in weights.items():
        assert contrib[ticker] == pytest.approx(w * asset_returns[ticker], rel=1e-12)
    assert sum(contrib.values()) == pytest.approx(
        sum(w * asset_returns[t] for t, w in weights.items()), rel=1e-12
    )


def test_return_contributions_missing_ticker_raises() -> None:
    with pytest.raises(KeyError, match="missing returns"):
        compute_return_contributions({"A": 0.5, "B": 0.5}, {"A": 0.01})


def test_risk_contributions_sum_to_portfolio_vol() -> None:
    weights, returns = _equal_weight_fixture()
    ctr = compute_risk_contributions(weights, returns, annualize=True)

    w = pd.Series(weights)
    frame = returns.loc[:, w.index]
    cov = frame.cov(ddof=1) * 252.0
    var_p = float(w.to_numpy() @ cov.to_numpy() @ w.to_numpy())
    sigma_p = float(np.sqrt(var_p))

    assert sum(ctr.values()) == pytest.approx(sigma_p, rel=1e-10)
    # Euler identity: CTR_i = w_i * (Σw)_i / σ_p
    sigma_w = cov.to_numpy() @ w.to_numpy()
    for i, ticker in enumerate(w.index):
        expected = float(w.iloc[i] * sigma_w[i] / sigma_p)
        assert ctr[ticker] == pytest.approx(expected, rel=1e-10)


def test_risk_contributions_uncorrelated_proportional_to_weight_times_vol() -> None:
    """Independent assets → CTR_i ≈ w_i² σ_i / σ_p (diagonal cov)."""
    rng = np.random.default_rng(1)
    n = 5000
    returns = pd.DataFrame(
        {
            "A": rng.normal(0.0, 0.02, n),
            "B": rng.normal(0.0, 0.01, n),
        }
    )
    weights = {"A": 0.6, "B": 0.4}
    ctr = compute_risk_contributions(weights, returns, annualize=False)

    vols = {t: float(returns[t].std(ddof=1)) for t in weights}
    # Portfolio vol from weighted independent vars.
    var_p = sum((weights[t] * vols[t]) ** 2 for t in weights)
    sigma_p = float(np.sqrt(var_p))
    for ticker, w in weights.items():
        expected = (w**2) * (vols[ticker] ** 2) / sigma_p
        assert ctr[ticker] == pytest.approx(expected, abs=0.0005)

    assert sum(ctr.values()) == pytest.approx(
        compute_volatility(
            returns["A"] * weights["A"] + returns["B"] * weights["B"],
            annualize=False,
        ),
        abs=0.0005,
    )


def test_risk_contributions_empty_or_short_raises() -> None:
    with pytest.raises(EmptySeriesError, match="empty"):
        compute_risk_contributions({"A": 1.0}, pd.DataFrame())
    with pytest.raises(EmptySeriesError, match="too short"):
        compute_risk_contributions(
            {"A": 0.5, "B": 0.5},
            pd.DataFrame({"A": [0.01], "B": [-0.01]}),
            annualize=False,
        )


def test_risk_contributions_zero_variance_raises() -> None:
    returns = pd.DataFrame({"A": [0.0, 0.0, 0.0], "B": [0.0, 0.0, 0.0]})
    with pytest.raises(EmptySeriesError, match="variance"):
        compute_risk_contributions({"A": 0.5, "B": 0.5}, returns, annualize=False)
