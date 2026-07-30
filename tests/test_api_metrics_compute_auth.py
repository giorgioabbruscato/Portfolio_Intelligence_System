"""§32.2 Verifica: metrics recompute via POST …/compute; no persist without API key."""

from __future__ import annotations

from datetime import UTC, datetime
from types import SimpleNamespace
from unittest.mock import MagicMock

from fastapi.testclient import TestClient

from pis.api.deps import API_KEY_HEADER, get_db_session
from pis.api.main import create_app
from pis.api.routes_analytics import get_analytics_agent
from pis.config import Settings
from pis.models.portfolio import DEFAULT_PORTFOLIO_ID, Portfolio


def _settings(*, api_key: str | None) -> Settings:
    return Settings(
        _env_file=None,
        database_url="postgresql+psycopg2://u:p@localhost/db",
        pis_api_key=api_key,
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


def _snapshot(portfolio_id: str = DEFAULT_PORTFOLIO_ID) -> SimpleNamespace:
    return SimpleNamespace(
        time=datetime(2024, 6, 1, tzinfo=UTC),
        portfolio_id=portfolio_id,
        sharpe=1.25,
        drawdown=-0.04,
        exposures_json={"by_asset": {"VWCE": 1.0}, "by_sector": {"Global": 1.0}},
        hhi=1.0,
        beta=None,
        extended_json=None,
    )


def test_compute_without_api_key_returns_401_and_does_not_persist() -> None:
    """Verifica: senza key, compute non persiste snapshot."""
    mock_agent = MagicMock()
    mock_agent.compute_and_persist.return_value = _snapshot()
    session = _portfolio_session()

    def _session():
        yield session

    app = create_app(settings=_settings(api_key="secret-key"), engine=MagicMock())
    app.dependency_overrides[get_analytics_agent] = lambda: mock_agent
    app.dependency_overrides[get_db_session] = _session

    with TestClient(app) as client:
        response = client.post("/analytics/metrics/default/compute")

    assert response.status_code == 401
    mock_agent.compute_and_persist.assert_not_called()


def test_compute_with_api_key_persists_snapshot() -> None:
    mock_agent = MagicMock()
    mock_agent.compute_and_persist.return_value = _snapshot()
    session = _portfolio_session()

    def _session():
        yield session

    app = create_app(settings=_settings(api_key="secret-key"), engine=MagicMock())
    app.dependency_overrides[get_analytics_agent] = lambda: mock_agent
    app.dependency_overrides[get_db_session] = _session

    with TestClient(app) as client:
        response = client.post(
            "/analytics/metrics/default/compute",
            headers={API_KEY_HEADER: "secret-key"},
        )

    assert response.status_code == 200
    body = response.json()
    assert body["portfolio_id"] == "default"
    assert body["sharpe"] == 1.25
    mock_agent.compute_and_persist.assert_called_once_with("default")


def test_get_metrics_no_longer_accepts_compute_query_side_effect() -> None:
    """GET is read-only: ?compute=true must not call compute_and_persist."""
    mock_agent = MagicMock()
    mock_agent.latest_snapshot.return_value = _snapshot()
    session = _portfolio_session()

    def _session():
        yield session

    app = create_app(settings=_settings(api_key=None), engine=MagicMock())
    app.dependency_overrides[get_analytics_agent] = lambda: mock_agent
    app.dependency_overrides[get_db_session] = _session

    with TestClient(app) as client:
        response = client.get(
            "/analytics/metrics/default",
            params={"compute": "true"},
        )

    assert response.status_code == 200
    mock_agent.compute_and_persist.assert_not_called()
    mock_agent.latest_snapshot.assert_called_once_with("default")


def test_docs_api_lists_post_compute() -> None:
    from pathlib import Path

    api = Path("docs/api.md").read_text(encoding="utf-8")
    assert "| `POST` | `/analytics/metrics/{portfolio_id}/compute` | yes |" in api
    assert "?compute=true" not in api
