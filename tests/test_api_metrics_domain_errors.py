"""§32.2 Verifica: Analytics domain errors on POST …/compute → HTTP 422 (not 500)."""

from __future__ import annotations

from unittest.mock import MagicMock

from fastapi.testclient import TestClient

from pis.agents.analytics.metrics import (
    EmptySeriesError,
    MissingFxRateError,
    ZeroMarketValueError,
)
from pis.api.deps import API_KEY_HEADER, get_db_session
from pis.api.main import create_app
from pis.api.routes_analytics import get_analytics_agent
from pis.config import Settings
from pis.models.portfolio import DEFAULT_PORTFOLIO_ID, Portfolio


def _settings() -> Settings:
    return Settings(
        _env_file=None,
        database_url="postgresql+psycopg2://u:p@localhost/db",
        pis_api_key="secret-key",
        pis_env="development",
        pis_allow_open_api=False,
    )


def _portfolio_session(portfolio_id: str = DEFAULT_PORTFOLIO_ID) -> MagicMock:
    portfolio = Portfolio(
        id=portfolio_id,
        name="Default",
        base_currency="USD",
    )
    session = MagicMock()
    session.get.return_value = portfolio
    return session


def _client(mock_agent: MagicMock) -> TestClient:
    session = _portfolio_session()

    def _session():
        yield session

    app = create_app(settings=_settings(), engine=MagicMock())
    app.dependency_overrides[get_analytics_agent] = lambda: mock_agent
    app.dependency_overrides[get_db_session] = _session
    return TestClient(app)


def test_compute_missing_fx_returns_422_not_500() -> None:
    """Verifica: FX assente → 422 non 500."""
    mock_agent = MagicMock()
    mock_agent.compute_and_persist.side_effect = MissingFxRateError(
        "missing FX rate for USD→EUR"
    )

    with _client(mock_agent) as client:
        response = client.post(
            "/analytics/metrics/default/compute",
            headers={API_KEY_HEADER: "secret-key"},
        )

    assert response.status_code == 422
    assert "USD→EUR" in response.json()["detail"]
    mock_agent.compute_and_persist.assert_called_once_with("default")


def test_compute_empty_series_returns_422_not_500() -> None:
    """Verifica: serie vuota → 422 non 500."""
    mock_agent = MagicMock()
    mock_agent.compute_and_persist.side_effect = EmptySeriesError(
        "prices series is empty"
    )

    with _client(mock_agent) as client:
        response = client.post(
            "/analytics/metrics/default/compute",
            headers={API_KEY_HEADER: "secret-key"},
        )

    assert response.status_code == 422
    assert "empty" in response.json()["detail"].lower()


def test_compute_zero_market_value_returns_422_not_500() -> None:
    """Verifica: MV zero → 422 non ZeroDivisionError / 500."""
    mock_agent = MagicMock()
    mock_agent.compute_and_persist.side_effect = ZeroMarketValueError(
        "invested market value is zero; cannot compute portfolio weights"
    )

    with _client(mock_agent) as client:
        response = client.post(
            "/analytics/metrics/default/compute",
            headers={API_KEY_HEADER: "secret-key"},
        )

    assert response.status_code == 422
    assert "market value is zero" in response.json()["detail"].lower()
    mock_agent.compute_and_persist.assert_called_once_with("default")


def test_docs_api_documents_compute_422() -> None:
    from pathlib import Path

    api = Path("docs/api.md").read_text(encoding="utf-8")
    assert "HTTP 422" in api
    assert "MissingFxRateError" in api
    assert "EmptySeriesError" in api
    assert "ZeroMarketValueError" in api
    assert "| `POST` | `/analytics/metrics/{portfolio_id}/compute`" in api

    agents = Path("docs/agents.md").read_text(encoding="utf-8")
    assert "ZeroMarketValueError" in agents

    user_guide = Path("docs/user-guide.md").read_text(encoding="utf-8")
    assert "market value" in user_guide.lower()
