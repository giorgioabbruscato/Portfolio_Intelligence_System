"""Tests for YFinancePriceFetcher with mocked yfinance download."""

from datetime import UTC, datetime
from decimal import Decimal
from unittest.mock import MagicMock

import pandas as pd

from pis.agents.market.fetcher import PriceFetcher
from pis.agents.market.yfinance_fetcher import YFinancePriceFetcher


def test_yfinance_fetcher_satisfies_protocol() -> None:
    fetcher: PriceFetcher = YFinancePriceFetcher(download=MagicMock())
    assert isinstance(fetcher, PriceFetcher)


def test_yfinance_fetcher_maps_dataframe_to_ohlcv_bars() -> None:
    index = pd.to_datetime(["2024-01-02", "2024-01-03"])
    frame = pd.DataFrame(
        {
            "Open": [100.0, 105.0],
            "High": [110.0, 112.0],
            "Low": [95.0, 104.0],
            "Close": [108.0, 111.0],
            "Volume": [1000, 1500],
        },
        index=index,
    )
    download = MagicMock(return_value=frame)
    fetcher = YFinancePriceFetcher(download=download)

    bars = fetcher.fetch_ohlcv("SPY", "5d")

    download.assert_called_once_with(
        "SPY",
        period="5d",
        auto_adjust=False,
        progress=False,
    )
    assert len(bars) == 2
    assert bars[0].time == datetime(2024, 1, 2, tzinfo=UTC)
    assert bars[0].open == Decimal("100.0")
    assert bars[0].high == Decimal("110.0")
    assert bars[0].low == Decimal("95.0")
    assert bars[0].close == Decimal("108.0")
    assert bars[0].volume == Decimal("1000")
    assert bars[1].close == Decimal("111.0")
    assert bars[1].volume == Decimal("1500")


def test_yfinance_fetcher_empty_frame_returns_empty_list() -> None:
    download = MagicMock(return_value=pd.DataFrame())
    fetcher = YFinancePriceFetcher(download=download)
    assert fetcher.fetch_ohlcv("NONE", "1d") == []
