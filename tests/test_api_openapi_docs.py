"""§32.2 Verifica: production profile hides OpenAPI /docs and /redoc."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import MagicMock

from fastapi.testclient import TestClient

from pis.api.main import create_app
from pis.config import Settings, openapi_docs_enabled

ROOT = Path(__file__).resolve().parents[1]


def _base_settings(**overrides: object) -> Settings:
    kwargs: dict[str, object] = {
        "_env_file": None,
        "database_url": "postgresql+psycopg2://u:p@localhost/db",
        "pis_api_key": None,
        "pis_env": "development",
        "pis_allow_open_api": False,
        "pis_expose_openapi": None,
        "serve_frontend": False,
    }
    kwargs.update(overrides)
    return Settings(**kwargs)  # type: ignore[arg-type]


def _get(app, path: str) -> int:
    with TestClient(app) as client:
        return client.get(path).status_code


def test_openapi_docs_enabled_auto_development() -> None:
    assert openapi_docs_enabled(_base_settings()) is True


def test_openapi_docs_enabled_auto_production() -> None:
    settings = _base_settings(pis_env="production", pis_api_key="prod-secret")
    assert openapi_docs_enabled(settings) is False


def test_openapi_docs_enabled_explicit_true_in_production() -> None:
    settings = _base_settings(
        pis_env="prod",
        pis_api_key="prod-secret",
        pis_expose_openapi=True,
    )
    assert openapi_docs_enabled(settings) is True


def test_openapi_docs_enabled_explicit_false_in_development() -> None:
    assert openapi_docs_enabled(_base_settings(pis_expose_openapi=False)) is False


def test_development_serves_docs_redoc_openapi() -> None:
    """Laptop/dev default: Swagger, ReDoc, and schema JSON are public."""
    app = create_app(settings=_base_settings(), engine=MagicMock())
    assert _get(app, "/docs") == 200
    assert _get(app, "/redoc") == 200
    assert _get(app, "/openapi.json") == 200
    with TestClient(app) as client:
        schema = client.get("/openapi.json").json()
    assert "openapi" in schema
    assert "/health" in schema.get("paths", {})


def test_production_openapi_docs_return_404() -> None:
    """Verifica: prod setting → /docs, /redoc, /openapi.json are 404."""
    settings = _base_settings(pis_env="production", pis_api_key="prod-secret")
    app = create_app(settings=settings, engine=MagicMock())
    assert _get(app, "/docs") == 404
    assert _get(app, "/redoc") == 404
    assert _get(app, "/openapi.json") == 404
    with TestClient(app) as client:
        health = client.get("/health")
    assert health.status_code in (200, 503)


def test_production_force_expose_openapi_serves_docs() -> None:
    settings = _base_settings(
        pis_env="production",
        pis_api_key="prod-secret",
        pis_expose_openapi=True,
    )
    app = create_app(settings=settings, engine=MagicMock())
    assert _get(app, "/docs") == 200
    assert _get(app, "/redoc") == 200
    assert _get(app, "/openapi.json") == 200


def test_development_can_disable_openapi_docs() -> None:
    settings = _base_settings(pis_expose_openapi=False)
    app = create_app(settings=settings, engine=MagicMock())
    assert _get(app, "/docs") == 404
    assert _get(app, "/redoc") == 404
    assert _get(app, "/openapi.json") == 404


def test_docs_document_openapi_production_hide() -> None:
    """Verifica: documented in deploy/configuration (and api/user-guide)."""
    config = (ROOT / "docs" / "configuration.md").read_text(encoding="utf-8")
    deploy = (ROOT / "docs" / "deploy.md").read_text(encoding="utf-8")
    api = (ROOT / "docs" / "api.md").read_text(encoding="utf-8")
    architecture = (ROOT / "docs" / "architecture.md").read_text(encoding="utf-8")
    user_guide = (ROOT / "docs" / "user-guide.md").read_text(encoding="utf-8")
    env_example = (ROOT / ".env.example").read_text(encoding="utf-8")
    assert "PIS_EXPOSE_OPENAPI" in config
    assert "/docs" in config and "/redoc" in config
    assert "PIS_EXPOSE_OPENAPI" in deploy
    assert "/docs" in deploy and "404" in deploy
    assert "/docs" in api and "/redoc" in api
    assert "PIS_EXPOSE_OPENAPI" in api or "production" in api.lower()
    assert "/docs" in architecture or "OpenAPI" in architecture
    assert "/docs" in user_guide or "OpenAPI" in user_guide
    assert "PIS_EXPOSE_OPENAPI" in env_example
