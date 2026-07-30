"""Tests for portfolio exposure weights."""

import pandas as pd
import pytest

from pis.agents.analytics.metrics import CASH_SECTOR, CASH_TICKER, compute_exposures
from pis.models.enums import AssetType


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
    assert CASH_TICKER not in exposures["by_asset"]


def test_compute_exposures_includes_cash_balance() -> None:
    """Portfolio with cash + holdings → weights sum to ~1; cash in exposures_json."""
    holdings = pd.DataFrame(
        [
            {"ticker": "AAPL", "quantity": 10.0, "sector": "Technology"},
            {"ticker": "VWCE", "quantity": 20.0, "sector": "Global Equity"},
        ]
    )
    prices = pd.Series({"AAPL": 100.0, "VWCE": 50.0})
    # MV: AAPL 1000, VWCE 1000, cash 1000 → each 1/3.
    cash = 1000.0
    exposures = compute_exposures(holdings, prices, cash_balance=cash)

    assert CASH_TICKER == AssetType.CASH.value
    assert exposures["by_asset"]["AAPL"] == pytest.approx(1 / 3, rel=1e-12)
    assert exposures["by_asset"]["VWCE"] == pytest.approx(1 / 3, rel=1e-12)
    assert exposures["by_asset"][CASH_TICKER] == pytest.approx(cash / 3000.0, rel=1e-12)
    assert exposures["by_sector"]["Technology"] == pytest.approx(1 / 3, rel=1e-12)
    assert exposures["by_sector"]["Global Equity"] == pytest.approx(1 / 3, rel=1e-12)
    assert exposures["by_sector"][CASH_SECTOR] == pytest.approx(1 / 3, rel=1e-12)
    assert sum(exposures["by_asset"].values()) == pytest.approx(1.0, rel=1e-12)
    assert sum(exposures["by_sector"].values()) == pytest.approx(1.0, rel=1e-12)


def test_compute_exposures_cash_only() -> None:
    exposures = compute_exposures(
        pd.DataFrame(columns=["ticker", "quantity", "sector"]),
        pd.Series(dtype=float),
        cash_balance=500.0,
    )
    assert exposures == {
        "by_asset": {CASH_TICKER: 1.0},
        "by_sector": {CASH_SECTOR: 1.0},
    }


def test_compute_exposures_negative_cash_raises() -> None:
    holdings = pd.DataFrame([{"ticker": "AAPL", "quantity": 1.0, "sector": "Tech"}])
    with pytest.raises(ValueError, match="cash_balance"):
        compute_exposures(holdings, pd.Series({"AAPL": 10.0}), cash_balance=-1.0)


def test_compute_exposures_empty_holdings() -> None:
    assert compute_exposures(pd.DataFrame(columns=["ticker", "quantity", "sector"]), pd.Series(dtype=float)) == {
        "by_asset": {},
        "by_sector": {},
    }


def test_compute_exposures_missing_price_raises() -> None:
    holdings = pd.DataFrame([{"ticker": "AAPL", "quantity": 1.0, "sector": "Tech"}])
    with pytest.raises(KeyError):
        compute_exposures(holdings, pd.Series({"MSFT": 1.0}))
