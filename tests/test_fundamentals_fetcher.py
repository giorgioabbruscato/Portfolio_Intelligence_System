"""Tests for FundamentalsFetcher protocol with FakeFundamentalsFetcher adapter."""

from pis.agents.market.fundamentals_fetcher import (
    FakeFundamentalsFetcher,
    FundamentalsData,
    FundamentalsFetcher,
)


def test_fake_is_fundamentals_fetcher() -> None:
    fetcher: FundamentalsFetcher = FakeFundamentalsFetcher()
    assert isinstance(fetcher, FundamentalsFetcher)


def test_fake_returns_configured_snapshot() -> None:
    snapshots = [
        FundamentalsData(ticker="AAPL", pe_ratio=28.5, sector="Technology"),
        FundamentalsData(ticker="MSFT", pe_ratio=35.0, sector="Technology"),
    ]
    fetcher = FakeFundamentalsFetcher(snapshots=snapshots)

    result = fetcher.fetch_fundamentals("AAPL")

    assert result.ticker == "AAPL"
    assert result.pe_ratio == 28.5
    assert result.sector == "Technology"
    assert fetcher.calls == ["AAPL"]


def test_fake_returns_empty_when_ticker_missing() -> None:
    fetcher = FakeFundamentalsFetcher(
        snapshots=[FundamentalsData(ticker="AAPL", pe_ratio=28.5)]
    )

    result = fetcher.fetch_fundamentals("MSFT")

    assert result.ticker == "MSFT"
    assert result.pe_ratio is None
    assert result.sector is None
