"""yfinance-backed ``FxFetcher`` adapter (no LLM)."""

from __future__ import annotations

from datetime import UTC
from decimal import Decimal
from typing import Any

import pandas as pd
import yfinance as yf

from pis.agents.market.fx_fetcher import FxRateBar


class YFinanceFxFetcher:
    """Fetch FX rates via ``yfinance`` forex tickers (e.g. ``EURUSD=X``)."""

    def __init__(self, download: Any | None = None) -> None:
        self._download = download or yf.download

    def fetch_fx_rates(
        self,
        from_currency: str,
        to_currency: str,
        period: str,
    ) -> list[FxRateBar]:
        src = from_currency.strip().upper()
        dst = to_currency.strip().upper()
        if src == dst:
            raise ValueError("from_currency and to_currency must differ")
        ticker = f"{src}{dst}=X"
        frame = self._download(
            ticker,
            period=period,
            auto_adjust=False,
            progress=False,
        )
        return self._dataframe_to_bars(frame)

    @staticmethod
    def _dataframe_to_bars(frame: pd.DataFrame) -> list[FxRateBar]:
        if frame is None or frame.empty:
            return []

        if isinstance(frame.columns, pd.MultiIndex):
            frame = frame.copy()
            frame.columns = frame.columns.get_level_values(0)

        if "Close" not in frame.columns:
            raise ValueError("yfinance FX frame missing Close column")

        bars: list[FxRateBar] = []
        for ts, row in frame.iterrows():
            when = pd.Timestamp(ts).to_pydatetime()
            if when.tzinfo is None:
                when = when.replace(tzinfo=UTC)
            bars.append(
                FxRateBar(
                    time=when,
                    rate=Decimal(str(row["Close"])),
                )
            )
        return bars
