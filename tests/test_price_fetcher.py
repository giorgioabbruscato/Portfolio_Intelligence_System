"""Tests for PriceFetcher protocol with an injected fake."""

from datetime import UTC, datetime
from decimal import Decimal

from pis.agents.market.fetcher import OhlcvBar, PriceFetcher


class FakePriceFetcher:
    """In-memory fetcher for unit tests."""

    def __init__(self, bars: list[OhlcvBar] | None = None) -> None:
        self.bars = bars or []
        self.calls: list[tuple[str, str]] = []

    def fetch_ohlcv(self, ticker: str, period: str) -> list[OhlcvBar]:
        self.calls.append((ticker, period))
        return list(self.bars)


def test_fake_fetcher_satisfies_protocol() -> None:
    fetcher: PriceFetcher = FakePriceFetcher()
    assert isinstance(fetcher, PriceFetcher)


def test_fake_fetcher_returns_injected_bars() -> None:
    bar = OhlcvBar(
        time=datetime(2024, 1, 2, 15, 0, tzinfo=UTC),
        open=Decimal("100"),
        high=Decimal("110"),
        low=Decimal("95"),
        close=Decimal("105"),
        volume=Decimal("1000"),
    )
    fetcher = FakePriceFetcher(bars=[bar])

    result = fetcher.fetch_ohlcv("SPY", "1mo")

    assert fetcher.calls == [("SPY", "1mo")]
    assert result == [bar]
    assert result[0].close == Decimal("105")
