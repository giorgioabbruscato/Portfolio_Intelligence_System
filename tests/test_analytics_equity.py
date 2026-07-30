"""Golden tests for equity curve and cumulative returns."""

import pandas as pd
import pytest

from pis.agents.analytics.metrics import (
    EmptySeriesError,
    compute_cumulative_returns,
    compute_equity_curve,
)


def test_compute_equity_curve_golden() -> None:
    """Known prices + holdings → mark-to-market equity series."""
    holdings = pd.DataFrame(
        {
            "ticker": ["AAPL", "VWCE"],
            "quantity": [2.0, 1.0],
        }
    )
    prices = pd.DataFrame(
        {
            "AAPL": [100.0, 110.0, 99.0],
            "VWCE": [200.0, 200.0, 220.0],
        },
        index=pd.to_datetime(["2024-01-01", "2024-01-02", "2024-01-03"]),
    )
    # t0: 2*100 + 1*200 = 400
    # t1: 2*110 + 1*200 = 420
    # t2: 2*99  + 1*220 = 418
    equity = compute_equity_curve(holdings, prices)
    expected = pd.Series(
        [400.0, 420.0, 418.0],
        index=prices.index,
        name="equity",
    )
    pd.testing.assert_series_equal(equity, expected, rtol=1e-12)


def test_compute_cumulative_returns_golden() -> None:
    equity = pd.Series([400.0, 420.0, 418.0], name="equity")
    cumulative = compute_cumulative_returns(equity)
    expected = pd.Series(
        [0.0, 420.0 / 400.0 - 1.0, 418.0 / 400.0 - 1.0],
        name="equity",
    )
    pd.testing.assert_series_equal(cumulative, expected, rtol=1e-12)


def test_equity_then_cumulative_pipeline_golden() -> None:
    holdings = pd.DataFrame({"ticker": ["AAPL"], "quantity": [10.0]})
    prices = pd.DataFrame(
        {"AAPL": [50.0, 55.0, 45.0]},
        index=pd.to_datetime(["2024-01-01", "2024-01-02", "2024-01-03"]),
    )
    equity = compute_equity_curve(holdings, prices)
    cumulative = compute_cumulative_returns(equity)
    assert list(equity.to_numpy()) == pytest.approx([500.0, 550.0, 450.0], rel=1e-12)
    assert list(cumulative.to_numpy()) == pytest.approx(
        [0.0, 0.10, -0.10],
        rel=1e-12,
    )


def test_compute_equity_curve_missing_ticker_raises() -> None:
    holdings = pd.DataFrame({"ticker": ["AAPL", "MSFT"], "quantity": [1.0, 1.0]})
    prices = pd.DataFrame({"AAPL": [100.0, 101.0]})
    with pytest.raises(KeyError, match="MSFT"):
        compute_equity_curve(holdings, prices)


def test_compute_equity_curve_empty_raises() -> None:
    with pytest.raises(EmptySeriesError):
        compute_equity_curve(
            pd.DataFrame(columns=["ticker", "quantity"]),
            pd.DataFrame({"AAPL": [100.0]}),
        )
    with pytest.raises(EmptySeriesError):
        compute_equity_curve(
            pd.DataFrame({"ticker": ["AAPL"], "quantity": [1.0]}),
            pd.DataFrame(columns=["AAPL"]),
        )


def test_compute_cumulative_returns_empty_raises() -> None:
    with pytest.raises(EmptySeriesError):
        compute_cumulative_returns(pd.Series(dtype=float))
