"""Tests for dashboard HTML view."""

from unittest.mock import MagicMock

from fastapi.testclient import TestClient

from pis.api.deps import get_db_session
from pis.api.main import create_app
from pis.config import get_settings


def test_dashboard_returns_html_with_form_and_sections() -> None:
    app = create_app(settings=get_settings(), engine=MagicMock())

    def _empty_session():
        session = MagicMock()
        session.execute.return_value.all.return_value = []
        # AnalyticsAgent.latest_snapshot path uses session.scalar via agent —
        # override by making execute/scalars safe; agent will call latest_snapshot.
        yield session

    # Patch AnalyticsAgent on the dashboard module to avoid DB.
    import pis.api.routes_dashboard as dash

    original = dash.AnalyticsAgent

    class _NoMetrics:
        def __init__(self, _session) -> None:
            pass

        def latest_snapshot(self, _portfolio_id: str):
            return None

    dash.AnalyticsAgent = _NoMetrics  # type: ignore[misc, assignment]
    app.dependency_overrides[get_db_session] = _empty_session
    try:
        with TestClient(app) as client:
            response = client.get("/dashboard")
    finally:
        dash.AnalyticsAgent = original  # type: ignore[misc]

    assert response.status_code == 200
    assert "text/html" in response.headers["content-type"]
    html = response.text
    assert "Holdings" in html
    assert "Latest metrics" in html
    assert 'id="confirm-form"' in html
    assert "/decisions/confirm" in html
    assert "<form" in html
