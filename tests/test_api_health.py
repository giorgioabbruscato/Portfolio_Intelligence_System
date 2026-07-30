"""Tests for GET /health."""

from unittest.mock import MagicMock, patch

import pytest
from fastapi.testclient import TestClient

from pis.api.main import create_app
from pis.config import get_settings
from pis.db.engine import create_db_engine


@pytest.mark.integration
def test_health_ok_when_db_up() -> None:
    settings = get_settings()
    engine = create_db_engine(settings.database_url)
    app = create_app(settings=settings, engine=engine)
    with TestClient(app) as client:
        response = client.get("/health")
    engine.dispose()
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["database"] == "ready"


def test_health_degraded_when_db_check_fails() -> None:
    settings = get_settings()
    fake_engine = MagicMock()
    app = create_app(settings=settings, engine=fake_engine)
    with patch("pis.api.main.check_db_ready", return_value=False):
        with TestClient(app) as client:
            response = client.get("/health")
    assert response.status_code == 503
    body = response.json()
    assert body["status"] == "degraded"
    assert body["database"] == "unavailable"
