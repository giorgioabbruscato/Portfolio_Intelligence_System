"""FundamentalsFetcher protocol for PE / sector providers (no LLM)."""

from typing import Protocol, runtime_checkable

from pydantic import BaseModel, ConfigDict, Field


class FundamentalsData(BaseModel):
    """Fundamentals snapshot returned by a ``FundamentalsFetcher``."""

    model_config = ConfigDict(frozen=True)

    ticker: str
    pe_ratio: float | None = None
    sector: str | None = Field(default=None, max_length=64)


@runtime_checkable
class FundamentalsFetcher(Protocol):
    """Abstract fundamentals source injectable into ``MarketAgent`` (context only)."""

    def fetch_fundamentals(self, ticker: str) -> FundamentalsData:
        """Return PE / sector (and related) fields for ``ticker``."""
        ...


class FakeFundamentalsFetcher:
    """In-memory ``FundamentalsFetcher`` for tests and local runs without external I/O."""

    def __init__(self, snapshots: list[FundamentalsData] | None = None) -> None:
        self.snapshots = list(snapshots) if snapshots is not None else []
        self.calls: list[str] = []

    def fetch_fundamentals(self, ticker: str) -> FundamentalsData:
        self.calls.append(ticker)
        for snap in self.snapshots:
            if snap.ticker == ticker:
                return snap
        return FundamentalsData(ticker=ticker)
