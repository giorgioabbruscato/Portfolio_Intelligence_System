"""Tests for FastAPI app bootstrap."""

from fastapi.testclient import TestClient

from pis.api.main import create_app
from pis.config import Settings


def test_app_starts_with_test_client(monkeypatch) -> None:
    monkeypatch.setenv(
        "DATABASE_URL",
        "postgresql+psycopg2://pis:pis_dev_password@localhost:5433/pis",
    )
    settings = Settings(_env_file=None)
    app = create_app(settings=settings)
    with TestClient(app) as client:
        response = client.get("/")
    assert response.status_code == 200
    assert response.json()["service"] == "pis"
