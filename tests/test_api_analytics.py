"""Tests for GET /analytics/metrics/{portfolio_id}."""

from datetime import UTC, datetime
from types import SimpleNamespace
from unittest.mock import MagicMock

from fastapi.testclient import TestClient

from pis.api.main import create_app
from pis.api.routes_analytics import get_analytics_agent
from pis.config import get_settings


def test_get_metrics_returns_fixture_snapshot() -> None:
    snapshot = SimpleNamespace(
        time=datetime(2024, 6, 1, tzinfo=UTC),
        portfolio_id="default",
        sharpe=1.25,
        drawdown=-0.04,
        exposures_json={"by_asset": {"VWCE": 1.0}, "by_sector": {"Global": 1.0}},
    )
    mock_agent = MagicMock()
    mock_agent.latest_snapshot.return_value = snapshot

    app = create_app(settings=get_settings(), engine=MagicMock())
    app.dependency_overrides[get_analytics_agent] = lambda: mock_agent

    with TestClient(app) as client:
        response = client.get("/analytics/metrics/default")

    assert response.status_code == 200
    body = response.json()
    assert body["portfolio_id"] == "default"
    assert body["sharpe"] == 1.25
    assert body["drawdown"] == -0.04
    assert body["exposures_json"]["by_asset"]["VWCE"] == 1.0
    mock_agent.latest_snapshot.assert_called_once_with("default")
