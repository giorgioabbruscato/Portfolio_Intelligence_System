"""Tests for portfolio exposure weights."""

import pandas as pd
import pytest

from pis.agents.analytics.metrics import compute_exposures


def test_compute_exposures_golden_portfolio() -> None:
    holdings = pd.DataFrame(
        [
            {"ticker": "AAPL", "quantity": 10.0, "sector": "Technology"},
            {"ticker": "VWCE", "quantity": 20.0, "sector": "Global Equity"},
            {"ticker": "MSFT", "quantity": 5.0, "sector": "Technology"},
        ]
    )
    prices = pd.Series({"AAPL": 100.0, "VWCE": 50.0, "MSFT": 200.0})
    # MV: AAPL 1000, VWCE 1000, MSFT 1000 → equal 1/3 asset weights;
    # Technology 2000/3000, Global Equity 1000/3000.
    exposures = compute_exposures(holdings, prices)

    assert exposures["by_asset"]["AAPL"] == pytest.approx(1 / 3, rel=1e-12)
    assert exposures["by_asset"]["VWCE"] == pytest.approx(1 / 3, rel=1e-12)
    assert exposures["by_asset"]["MSFT"] == pytest.approx(1 / 3, rel=1e-12)
    assert exposures["by_sector"]["Technology"] == pytest.approx(2 / 3, rel=1e-12)
    assert exposures["by_sector"]["Global Equity"] == pytest.approx(1 / 3, rel=1e-12)
    assert sum(exposures["by_asset"].values()) == pytest.approx(1.0, rel=1e-12)
    assert sum(exposures["by_sector"].values()) == pytest.approx(1.0, rel=1e-12)


def test_compute_exposures_empty_holdings() -> None:
    assert compute_exposures(pd.DataFrame(columns=["ticker", "quantity", "sector"]), pd.Series(dtype=float)) == {
        "by_asset": {},
        "by_sector": {},
    }


def test_compute_exposures_missing_price_raises() -> None:
    holdings = pd.DataFrame([{"ticker": "AAPL", "quantity": 1.0, "sector": "Tech"}])
    with pytest.raises(KeyError):
        compute_exposures(holdings, pd.Series({"MSFT": 1.0}))
