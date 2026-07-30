"""Tests for POST /market/news/fetch with mocked MarketAgent."""

from unittest.mock import MagicMock

from fastapi.testclient import TestClient

from pis.api.main import create_app
from pis.api.routes_market import get_market_agent
from pis.config import get_settings


def test_market_news_fetch_by_ticker_calls_agent() -> None:
    mock_agent = MagicMock()
    mock_agent.fetch_and_store_news.return_value = [object(), object()]

    settings = get_settings()
    app = create_app(settings=settings, engine=MagicMock())
    app.dependency_overrides[get_market_agent] = lambda: mock_agent

    with TestClient(app) as client:
        response = client.post(
            "/market/news/fetch",
            json={"ticker": "aapl", "limit": 5},
        )

    assert response.status_code == 200
    assert response.json() == {
        "ticker": "AAPL",
        "portfolio_id": None,
        "limit": 5,
        "items_stored": 2,
    }
    mock_agent.fetch_and_store_news.assert_called_once_with("AAPL", limit=5)
    mock_agent.fetch_and_store_news_for_portfolio.assert_not_called()


def test_market_news_fetch_by_portfolio_calls_agent() -> None:
    mock_agent = MagicMock()
    mock_agent.fetch_and_store_news_for_portfolio.return_value = [object()]

    settings = get_settings()
    app = create_app(settings=settings, engine=MagicMock())
    app.dependency_overrides[get_market_agent] = lambda: mock_agent

    with TestClient(app) as client:
        response = client.post(
            "/market/news/fetch",
            json={"portfolio_id": "default", "limit": 3},
        )

    assert response.status_code == 200
    assert response.json() == {
        "ticker": None,
        "portfolio_id": "default",
        "limit": 3,
        "items_stored": 1,
    }
    mock_agent.fetch_and_store_news_for_portfolio.assert_called_once_with(
        "default",
        limit=3,
    )


def test_market_news_fetch_requires_exactly_one_target() -> None:
    settings = get_settings()
    app = create_app(settings=settings, engine=MagicMock())
    app.dependency_overrides[get_market_agent] = lambda: MagicMock()

    with TestClient(app) as client:
        both = client.post(
            "/market/news/fetch",
            json={"ticker": "AAPL", "portfolio_id": "default"},
        )
        neither = client.post("/market/news/fetch", json={"limit": 2})

    assert both.status_code == 422
    assert neither.status_code == 422
