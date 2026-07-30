"""FxFetcher protocol for FX rate providers (no LLM)."""

from datetime import datetime
from decimal import Decimal
from typing import Protocol, runtime_checkable

from pydantic import BaseModel, ConfigDict


class FxRateBar(BaseModel):
    """Single FX observation returned by a ``FxFetcher``."""

    model_config = ConfigDict(frozen=True)

    time: datetime
    rate: Decimal


@runtime_checkable
class FxFetcher(Protocol):
    """Abstract FX source injectable into ``MarketAgent``."""

    def fetch_fx_rates(
        self,
        from_currency: str,
        to_currency: str,
        period: str,
    ) -> list[FxRateBar]:
        """Return FX bars converting ``from_currency`` → ``to_currency``.

        ``rate`` multiplies an amount in ``from_currency`` to yield ``to_currency``.
        ``period`` follows market conventions (e.g. ``1mo``, ``1y``).
        """
        ...
