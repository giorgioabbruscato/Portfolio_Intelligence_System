"""Tests for NewsFetcher protocol with FakeNewsFetcher adapter."""

from datetime import UTC, datetime

from pis.agents.market.news_fetcher import FakeNewsFetcher, NewsFetcher, NewsHeadline


def test_fake_news_fetcher_satisfies_protocol() -> None:
    fetcher: NewsFetcher = FakeNewsFetcher()
    assert isinstance(fetcher, NewsFetcher)


def test_fake_news_fetcher_returns_test_headlines() -> None:
    headlines = [
        NewsHeadline(
            ticker="AAPL",
            title="Apple reports strong quarter",
            published_at=datetime(2024, 1, 15, 12, 0, tzinfo=UTC),
            source="test-wire",
            url="https://example.test/aapl-1",
            summary="Revenue beat estimates.",
        ),
        NewsHeadline(
            ticker="AAPL",
            title="iPhone demand rises",
            published_at=datetime(2024, 1, 16, 9, 0, tzinfo=UTC),
            source="test-wire",
        ),
        NewsHeadline(
            ticker="MSFT",
            title="Microsoft cloud growth",
            source="test-wire",
        ),
    ]
    fetcher = FakeNewsFetcher(headlines=headlines)

    result = fetcher.fetch_headlines("AAPL", limit=10)

    assert fetcher.calls == [("AAPL", 10)]
    assert result == headlines[:2]
    assert [h.title for h in result] == [
        "Apple reports strong quarter",
        "iPhone demand rises",
    ]


def test_fake_news_fetcher_respects_limit() -> None:
    headlines = [
        NewsHeadline(ticker="SPY", title=f"Headline {i}") for i in range(5)
    ]
    fetcher = FakeNewsFetcher(headlines=headlines)

    result = fetcher.fetch_headlines("SPY", limit=2)

    assert len(result) == 2
    assert result[0].title == "Headline 0"
    assert result[1].title == "Headline 1"
