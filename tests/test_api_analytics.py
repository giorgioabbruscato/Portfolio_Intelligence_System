"""Tests for GET /analytics/metrics/{portfolio_id} and /history."""

from datetime import UTC, datetime
from types import SimpleNamespace
from unittest.mock import MagicMock

from fastapi.testclient import TestClient

from pis.api.deps import get_db_session
from pis.api.main import create_app
from pis.api.routes_analytics import get_analytics_agent
from pis.config import get_settings
from pis.models.portfolio import DEFAULT_PORTFOLIO_ID, Portfolio


def _portfolio_session(portfolio_id: str = DEFAULT_PORTFOLIO_ID) -> MagicMock:
    portfolio = Portfolio(
        id=portfolio_id,
        name="Default",
        base_currency="USD",
    )
    session = MagicMock()
    session.get.return_value = portfolio
    return session


def test_get_metrics_returns_fixture_snapshot() -> None:
    snapshot = SimpleNamespace(
        time=datetime(2024, 6, 1, tzinfo=UTC),
        portfolio_id="default",
        sharpe=1.25,
        drawdown=-0.04,
        exposures_json={"by_asset": {"VWCE": 1.0}, "by_sector": {"Global": 1.0}},
        hhi=1.0,
        beta=None,
        extended_json=None,
    )
    mock_agent = MagicMock()
    mock_agent.latest_snapshot.return_value = snapshot

    session = _portfolio_session()

    def _session():
        yield session

    app = create_app(settings=get_settings(), engine=MagicMock())
    app.dependency_overrides[get_analytics_agent] = lambda: mock_agent
    app.dependency_overrides[get_db_session] = _session

    with TestClient(app) as client:
        response = client.get("/analytics/metrics/default")

    assert response.status_code == 200
    body = response.json()
    assert body["portfolio_id"] == "default"
    assert body["sharpe"] == 1.25
    assert body["drawdown"] == -0.04
    assert body["exposures_json"]["by_asset"]["VWCE"] == 1.0
    assert body["hhi"] == 1.0
    mock_agent.latest_snapshot.assert_called_once_with("default")
    session.get.assert_called_with(Portfolio, "default")


def test_get_metrics_history_returns_snapshots_and_series() -> None:
    """Verifica §13: history JSON from Analytics/DB mock — not LLM."""
    snap_a = SimpleNamespace(
        time=datetime(2024, 1, 1, tzinfo=UTC),
        portfolio_id="default",
        sharpe=0.5,
        drawdown=-0.02,
        exposures_json={"by_asset": {"AAPL": 1.0}},
        hhi=1.0,
        beta=0.8,
        extended_json={
            "correlation_matrix": {
                "tickers": ["AAPL"],
                "matrix": [[1.0]],
            }
        },
    )
    snap_b = SimpleNamespace(
        time=datetime(2024, 2, 1, tzinfo=UTC),
        portfolio_id="default",
        sharpe=1.1,
        drawdown=-0.05,
        exposures_json={"by_asset": {"AAPL": 0.6, "VWCE": 0.4}},
        hhi=0.52,
        beta=1.2,
        extended_json={"correlation_matrix": None},
    )
    mock_agent = MagicMock()

    def _list_snapshots(_portfolio_id: str, **kwargs):
        rows = [snap_a, snap_b]
        if kwargs.get("newest_first"):
            rows = list(reversed(rows))
        offset = kwargs.get("offset") or 0
        limit = kwargs.get("limit")
        if offset:
            rows = rows[offset:]
        if limit is not None:
            rows = rows[:limit]
        return rows

    mock_agent.list_snapshots.side_effect = _list_snapshots

    session = _portfolio_session()

    def _session():
        yield session

    app = create_app(settings=get_settings(), engine=MagicMock())
    app.dependency_overrides[get_analytics_agent] = lambda: mock_agent
    app.dependency_overrides[get_db_session] = _session

    with TestClient(app) as client:
        response = client.get(
            "/analytics/metrics/default/history",
            params={
                "start": "2024-01-01T00:00:00Z",
                "end": "2024-12-31T00:00:00Z",
            },
        )

    assert response.status_code == 200
    body = response.json()
    assert body["portfolio_id"] == "default"
    assert len(body["snapshots"]) == 2
    assert body["snapshots"][0]["sharpe"] == 0.5
    assert body["snapshots"][0]["beta"] == 0.8
    assert body["snapshots"][0]["extended_json"]["correlation_matrix"]["matrix"] == [
        [1.0]
    ]
    assert body["snapshots"][1]["drawdown"] == -0.05
    assert body["snapshots"][1]["hhi"] == 0.52
    # Series built from Analytics snapshot scalars (no LLM).
    assert body["series"]["sharpe"] == [
        {"t": "2024-01-01T00:00:00+00:00", "v": 0.5},
        {"t": "2024-02-01T00:00:00+00:00", "v": 1.1},
    ]
    assert body["series"]["beta"][1]["v"] == 1.2
    call_kw = mock_agent.list_snapshots.call_args
    assert call_kw.args[0] == "default"
    assert call_kw.kwargs["start"] is not None
    assert call_kw.kwargs["end"] is not None
    assert call_kw.kwargs["limit"] == 50
    assert call_kw.kwargs["offset"] == 0
    assert call_kw.kwargs["newest_first"] is True
    # Prove path is agent/DB-backed: LLM advise path never invoked.
    mock_agent.advise.assert_not_called()
    mock_agent.list_snapshots.assert_called_once()


def test_get_metrics_history_empty_ok() -> None:
    mock_agent = MagicMock()
    mock_agent.list_snapshots.return_value = []
    session = _portfolio_session()

    def _session():
        yield session

    app = create_app(settings=get_settings(), engine=MagicMock())
    app.dependency_overrides[get_analytics_agent] = lambda: mock_agent
    app.dependency_overrides[get_db_session] = _session

    with TestClient(app) as client:
        response = client.get("/analytics/metrics/default/history")

    assert response.status_code == 200
    body = response.json()
    assert body["snapshots"] == []
    assert body["series"]["sharpe"] == []
    assert body["series"]["drawdown"] == []


def test_get_metrics_history_unknown_portfolio_404() -> None:
    mock_agent = MagicMock()
    session = MagicMock()
    session.get.return_value = None

    def _session():
        yield session

    app = create_app(settings=get_settings(), engine=MagicMock())
    app.dependency_overrides[get_analytics_agent] = lambda: mock_agent
    app.dependency_overrides[get_db_session] = _session

    with TestClient(app) as client:
        response = client.get("/analytics/metrics/missing/history")

    assert response.status_code == 404
    mock_agent.list_snapshots.assert_not_called()


def test_get_metrics_history_invalid_range_400() -> None:
    mock_agent = MagicMock()
    session = _portfolio_session()

    def _session():
        yield session

    app = create_app(settings=get_settings(), engine=MagicMock())
    app.dependency_overrides[get_analytics_agent] = lambda: mock_agent
    app.dependency_overrides[get_db_session] = _session

    with TestClient(app) as client:
        response = client.get(
            "/analytics/metrics/default/history",
            params={
                "start": "2024-06-01T00:00:00Z",
                "end": "2024-01-01T00:00:00Z",
            },
        )

    assert response.status_code == 400
    mock_agent.list_snapshots.assert_not_called()
