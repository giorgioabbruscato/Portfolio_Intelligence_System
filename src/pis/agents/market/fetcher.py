"""PriceFetcher protocol for market data providers."""

from datetime import datetime
from decimal import Decimal
from typing import Protocol, runtime_checkable

from pydantic import BaseModel, ConfigDict


class OhlcvBar(BaseModel):
    """Single OHLCV bar returned by a ``PriceFetcher``."""

    model_config = ConfigDict(frozen=True)

    time: datetime
    open: Decimal
    high: Decimal
    low: Decimal
    close: Decimal
    volume: Decimal


@runtime_checkable
class PriceFetcher(Protocol):
    """Abstract market-data source injectable into ``MarketAgent``."""

    def fetch_ohlcv(self, ticker: str, period: str) -> list[OhlcvBar]:
        """Return OHLCV bars for ``ticker`` over ``period`` (e.g. ``1mo``, ``1y``)."""
        ...
