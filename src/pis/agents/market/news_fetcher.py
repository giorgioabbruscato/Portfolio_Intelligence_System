"""NewsFetcher protocol for market news/headline providers (no LLM)."""

from datetime import datetime
from typing import Protocol, runtime_checkable

from pydantic import BaseModel, ConfigDict


class NewsHeadline(BaseModel):
    """Single headline returned by a ``NewsFetcher``."""

    model_config = ConfigDict(frozen=True)

    ticker: str
    title: str
    published_at: datetime | None = None
    source: str | None = None
    url: str | None = None
    summary: str | None = None


@runtime_checkable
class NewsFetcher(Protocol):
    """Abstract news source injectable into ``MarketAgent`` (insight context only)."""

    def fetch_headlines(self, ticker: str, limit: int = 10) -> list[NewsHeadline]:
        """Return recent headlines for ``ticker`` (at most ``limit`` items)."""
        ...


class FakeNewsFetcher:
    """In-memory ``NewsFetcher`` for tests and local runs without external I/O."""

    def __init__(self, headlines: list[NewsHeadline] | None = None) -> None:
        self.headlines = list(headlines) if headlines is not None else []
        self.calls: list[tuple[str, int]] = []

    def fetch_headlines(self, ticker: str, limit: int = 10) -> list[NewsHeadline]:
        self.calls.append((ticker, limit))
        matched = [h for h in self.headlines if h.ticker == ticker]
        return matched[:limit]
