"""Tests for portfolio exposure weights."""

import pandas as pd
import pytest

from pis.agents.analytics.metrics import CASH_SECTOR, CASH_TICKER, compute_exposures
from pis.models.enums import AssetType


def test_compute_exposures_golden_portfolio() -> None:
    holdings = pd.DataFrame(
        [
            {"ticker": "AAPL", "quantity": 10.0, "sector": "Technology", "type": "STOCK"},
            {
                "ticker": "VWCE",
                "quantity": 20.0,
                "sector": "Global Equity",
                "type": "ETF",
            },
            {"ticker": "MSFT", "quantity": 5.0, "sector": "Technology", "type": "STOCK"},
        ]
    )
    prices = pd.Series({"AAPL": 100.0, "VWCE": 50.0, "MSFT": 200.0})
    # MV: AAPL 1000, VWCE 1000, MSFT 1000 → equal 1/3 asset weights;
    # Technology 2000/3000, Global Equity 1000/3000;
    # STOCK 2000/3000, ETF 1000/3000.
    exposures = compute_exposures(holdings, prices)

    assert exposures["by_asset"]["AAPL"] == pytest.approx(1 / 3, rel=1e-12)
    assert exposures["by_asset"]["VWCE"] == pytest.approx(1 / 3, rel=1e-12)
    assert exposures["by_asset"]["MSFT"] == pytest.approx(1 / 3, rel=1e-12)
    assert exposures["by_sector"]["Technology"] == pytest.approx(2 / 3, rel=1e-12)
    assert exposures["by_sector"]["Global Equity"] == pytest.approx(1 / 3, rel=1e-12)
    assert exposures["by_type"]["STOCK"] == pytest.approx(2 / 3, rel=1e-12)
    assert exposures["by_type"]["ETF"] == pytest.approx(1 / 3, rel=1e-12)
    assert sum(exposures["by_asset"].values()) == pytest.approx(1.0, rel=1e-12)
    assert sum(exposures["by_sector"].values()) == pytest.approx(1.0, rel=1e-12)
    assert sum(exposures["by_type"].values()) == pytest.approx(1.0, rel=1e-12)
    assert CASH_TICKER not in exposures["by_asset"]
    assert set(exposures.keys()) == {"by_asset", "by_sector", "by_type"}


def test_compute_exposures_mixed_types_bond_crypto() -> None:
    """Mixed ETF/STOCK/BOND/CRYPTO portfolio → coherent by_type keys; ETF/STOCK intact."""
    holdings = pd.DataFrame(
        [
            {
                "ticker": "AAPL",
                "quantity": 10.0,
                "sector": "Technology",
                "type": AssetType.STOCK.value,
            },
            {
                "ticker": "VWCE",
                "quantity": 20.0,
                "sector": "Global Equity",
                "type": AssetType.ETF.value,
            },
            {
                "ticker": "BND",
                "quantity": 40.0,
                "sector": "Fixed Income",
                "type": AssetType.BOND.value,
            },
            {
                "ticker": "BTC-USD",
                "quantity": 0.5,
                "sector": "Crypto",
                "type": AssetType.CRYPTO.value,
            },
        ]
    )
    prices = pd.Series(
        {"AAPL": 100.0, "VWCE": 50.0, "BND": 25.0, "BTC-USD": 2000.0}
    )
    # MV: AAPL 1000, VWCE 1000, BND 1000, BTC-USD 1000 → each 0.25.
    exposures = compute_exposures(holdings, prices)

    assert exposures["by_asset"]["AAPL"] == pytest.approx(0.25, rel=1e-12)
    assert exposures["by_asset"]["VWCE"] == pytest.approx(0.25, rel=1e-12)
    assert exposures["by_asset"]["BND"] == pytest.approx(0.25, rel=1e-12)
    assert exposures["by_asset"]["BTC-USD"] == pytest.approx(0.25, rel=1e-12)

    assert exposures["by_sector"]["Technology"] == pytest.approx(0.25, rel=1e-12)
    assert exposures["by_sector"]["Global Equity"] == pytest.approx(0.25, rel=1e-12)
    assert exposures["by_sector"]["Fixed Income"] == pytest.approx(0.25, rel=1e-12)
    assert exposures["by_sector"]["Crypto"] == pytest.approx(0.25, rel=1e-12)

    assert exposures["by_type"][AssetType.STOCK.value] == pytest.approx(0.25, rel=1e-12)
    assert exposures["by_type"][AssetType.ETF.value] == pytest.approx(0.25, rel=1e-12)
    assert exposures["by_type"][AssetType.BOND.value] == pytest.approx(0.25, rel=1e-12)
    assert exposures["by_type"][AssetType.CRYPTO.value] == pytest.approx(0.25, rel=1e-12)
    assert set(exposures["by_type"]) == {
        AssetType.STOCK.value,
        AssetType.ETF.value,
        AssetType.BOND.value,
        AssetType.CRYPTO.value,
    }
    assert sum(exposures["by_type"].values()) == pytest.approx(1.0, rel=1e-12)
    assert sum(exposures["by_asset"].values()) == pytest.approx(1.0, rel=1e-12)
    assert sum(exposures["by_sector"].values()) == pytest.approx(1.0, rel=1e-12)


def test_compute_exposures_includes_cash_balance() -> None:
    """Portfolio with cash + holdings → weights sum to ~1; cash in exposures_json."""
    holdings = pd.DataFrame(
        [
            {
                "ticker": "AAPL",
                "quantity": 10.0,
                "sector": "Technology",
                "type": AssetType.STOCK.value,
            },
            {
                "ticker": "VWCE",
                "quantity": 20.0,
                "sector": "Global Equity",
                "type": AssetType.ETF.value,
            },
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
    assert exposures["by_type"][AssetType.STOCK.value] == pytest.approx(1 / 3, rel=1e-12)
    assert exposures["by_type"][AssetType.ETF.value] == pytest.approx(1 / 3, rel=1e-12)
    assert exposures["by_type"][AssetType.CASH.value] == pytest.approx(1 / 3, rel=1e-12)
    assert sum(exposures["by_asset"].values()) == pytest.approx(1.0, rel=1e-12)
    assert sum(exposures["by_sector"].values()) == pytest.approx(1.0, rel=1e-12)
    assert sum(exposures["by_type"].values()) == pytest.approx(1.0, rel=1e-12)


def test_compute_exposures_cash_only() -> None:
    exposures = compute_exposures(
        pd.DataFrame(columns=["ticker", "quantity", "sector", "type"]),
        pd.Series(dtype=float),
        cash_balance=500.0,
    )
    assert exposures == {
        "by_asset": {CASH_TICKER: 1.0},
        "by_sector": {CASH_SECTOR: 1.0},
        "by_type": {CASH_TICKER: 1.0},
    }


def test_compute_exposures_negative_cash_raises() -> None:
    holdings = pd.DataFrame([{"ticker": "AAPL", "quantity": 1.0, "sector": "Tech"}])
    with pytest.raises(ValueError, match="cash_balance"):
        compute_exposures(holdings, pd.Series({"AAPL": 10.0}), cash_balance=-1.0)


def test_compute_exposures_empty_holdings() -> None:
    assert compute_exposures(
        pd.DataFrame(columns=["ticker", "quantity", "sector"]), pd.Series(dtype=float)
    ) == {
        "by_asset": {},
        "by_sector": {},
        "by_type": {},
    }


def test_compute_exposures_missing_type_defaults_unknown() -> None:
    """Legacy frames without ``type`` still produce by_asset/by_sector; type=Unknown."""
    holdings = pd.DataFrame(
        [{"ticker": "AAPL", "quantity": 1.0, "sector": "Technology"}]
    )
    exposures = compute_exposures(holdings, pd.Series({"AAPL": 10.0}))
    assert exposures["by_asset"] == {"AAPL": 1.0}
    assert exposures["by_sector"] == {"Technology": 1.0}
    assert exposures["by_type"] == {"Unknown": 1.0}


def test_compute_exposures_missing_price_raises() -> None:
    holdings = pd.DataFrame([{"ticker": "AAPL", "quantity": 1.0, "sector": "Tech"}])
    with pytest.raises(KeyError):
        compute_exposures(holdings, pd.Series({"MSFT": 1.0}))
