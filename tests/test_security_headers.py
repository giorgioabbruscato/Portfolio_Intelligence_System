"""Verifica §32.2: security headers present on public responses."""

from __future__ import annotations

from unittest.mock import MagicMock

from fastapi.testclient import TestClient

from pis.api.main import create_app
from pis.api.security_headers import SECURITY_HEADERS
from pis.config import Settings


def _settings() -> Settings:
    return Settings(
        _env_file=None,
        database_url="postgresql+psycopg2://pis:pis@localhost:5433/pis",
        pis_api_key=None,
        pis_env="development",
        pis_allow_open_api=False,
        rate_limit_requests=0,
    )


def test_security_headers_on_health() -> None:
    app = create_app(settings=_settings(), engine=MagicMock())
    with TestClient(app) as client:
        response = client.get("/health")

    assert response.status_code in (200, 503)
    for name, value in SECURITY_HEADERS.items():
        assert response.headers.get(name) == value

    csp = response.headers["content-security-policy"]
    assert "frame-ancestors 'none'" in csp
    assert response.headers["x-frame-options"] == "DENY"
    assert response.headers["x-content-type-options"] == "nosniff"
    assert response.headers["referrer-policy"] == "strict-origin-when-cross-origin"


def test_security_headers_on_root() -> None:
    app = create_app(settings=_settings(), engine=MagicMock())
    with TestClient(app) as client:
        response = client.get("/")

    assert response.status_code == 200
    assert response.headers.get("x-content-type-options") == "nosniff"
    assert "frame-ancestors 'none'" in response.headers["content-security-policy"]
