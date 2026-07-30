"""yfinance-backed ``PriceFetcher`` adapter (no LLM).

Limits (also in ``docs/agents.md``): unofficial/delayed Yahoo data; stocks/ETFs
are best supported; crypto often needs ``BTC-USD``-style tickers; individual
bonds are poorly covered (prefer bond ETFs); ``CASH`` is not a price series;
empty frames for unknown tickers; subject to rate limits / schema drift.
"""

from __future__ import annotations

from datetime import UTC
from decimal import Decimal
from typing import Any

import pandas as pd
import yfinance as yf

from pis.agents.market.fetcher import OhlcvBar


class YFinancePriceFetcher:
    """Fetch OHLCV bars via the ``yfinance`` library (see module limits)."""

    def __init__(self, download: Any | None = None) -> None:
        # Injectable for tests; defaults to ``yf.download``.
        self._download = download or yf.download

    def fetch_ohlcv(self, ticker: str, period: str) -> list[OhlcvBar]:
        frame = self._download(
            ticker,
            period=period,
            auto_adjust=False,
            progress=False,
        )
        return self._dataframe_to_bars(frame)

    @staticmethod
    def _dataframe_to_bars(frame: pd.DataFrame) -> list[OhlcvBar]:
        if frame is None or frame.empty:
            return []

        # yfinance may return MultiIndex columns when downloading a single ticker
        # with group_by defaults; flatten to Open/High/Low/Close/Volume.
        if isinstance(frame.columns, pd.MultiIndex):
            frame = frame.copy()
            frame.columns = frame.columns.get_level_values(0)

        required = ("Open", "High", "Low", "Close", "Volume")
        missing = [c for c in required if c not in frame.columns]
        if missing:
            raise ValueError(f"yfinance frame missing columns: {missing}")

        bars: list[OhlcvBar] = []
        for ts, row in frame.iterrows():
            when = pd.Timestamp(ts).to_pydatetime()
            if when.tzinfo is None:
                when = when.replace(tzinfo=UTC)
            bars.append(
                OhlcvBar(
                    time=when,
                    open=Decimal(str(row["Open"])),
                    high=Decimal(str(row["High"])),
                    low=Decimal(str(row["Low"])),
                    close=Decimal(str(row["Close"])),
                    volume=Decimal(str(row["Volume"])),
                )
            )
        return bars
