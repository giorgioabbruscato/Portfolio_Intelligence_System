"""Tests for POST /market/fetch with mocked MarketAgent."""

from unittest.mock import MagicMock

from fastapi.testclient import TestClient

from pis.api.main import create_app
from pis.api.routes_market import get_market_agent
from pis.config import get_settings


def test_market_fetch_calls_agent_and_returns_200() -> None:
    mock_agent = MagicMock()
    mock_agent.fetch_and_store.return_value = [object(), object(), object()]

    settings = get_settings()
    app = create_app(settings=settings, engine=MagicMock())
    app.dependency_overrides[get_market_agent] = lambda: mock_agent

    with TestClient(app) as client:
        response = client.post(
            "/market/fetch",
            json={"ticker": "spy", "period": "5d", "asset_type": "ETF"},
        )

    assert response.status_code == 200
    assert response.json() == {
        "ticker": "SPY",
        "period": "5d",
        "bars_stored": 3,
    }
    mock_agent.fetch_and_store.assert_called_once()
    args, kwargs = mock_agent.fetch_and_store.call_args
    assert args[0] == "spy"
    assert args[1] == "5d"
    assert kwargs["asset_type"].value == "ETF"
