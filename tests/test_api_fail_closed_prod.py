"""§32.1 Verifica: fail-closed production when PIS_API_KEY empty."""

from __future__ import annotations

from unittest.mock import MagicMock, patch

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.pool import StaticPool

from pis.api.main import create_app
from pis.config import (
    Settings,
    open_api_allowed,
    validate_auth_settings,
)
from pis.models.asset import Asset
from pis.models.base import Base
from pis.models.holding import Holding
from pis.models.portfolio import Portfolio


def _base_settings(**overrides: object) -> Settings:
    kwargs: dict[str, object] = {
        "_env_file": None,
        "database_url": "postgresql+psycopg2://u:p@localhost/db",
        "pis_api_key": None,
        "pis_env": "development",
        "pis_allow_open_api": False,
    }
    kwargs.update(overrides)
    return Settings(**kwargs)  # type: ignore[arg-type]


def test_open_api_allowed_in_development_with_empty_key() -> None:
    assert open_api_allowed(_base_settings()) is True


def test_open_api_not_allowed_in_production_without_flag() -> None:
    settings = _base_settings(pis_env="production")
    assert open_api_allowed(settings) is False
    with pytest.raises(RuntimeError, match="PIS_ENV=production"):
        validate_auth_settings(settings)


def test_open_api_allowed_in_production_with_explicit_flag() -> None:
    settings = _base_settings(pis_env="prod", pis_allow_open_api=True)
    assert open_api_allowed(settings) is True
    validate_auth_settings(settings)  # does not raise


def test_open_api_not_open_when_key_set() -> None:
    settings = _base_settings(pis_env="development", pis_api_key="secret")
    assert open_api_allowed(settings) is False
    validate_auth_settings(settings)  # key present — ok


def test_create_app_refuses_production_without_api_key() -> None:
    settings = _base_settings(pis_env="production")
    with pytest.raises(RuntimeError, match="PIS_API_KEY"):
        create_app(settings=settings, engine=MagicMock())


def test_create_app_production_with_key_starts() -> None:
    settings = _base_settings(pis_env="production", pis_api_key="prod-secret")
    fake_engine = MagicMock()
    app = create_app(settings=settings, engine=fake_engine)
    with patch("pis.api.main.check_db_ready", return_value=True):
        with TestClient(app) as client:
            assert client.get("/health").status_code == 200


def test_create_app_production_allow_open_api_keeps_mutants_open() -> None:
    """Explicit open-API flag: production + empty key still starts; advise ungated."""
    settings = _base_settings(pis_env="production", pis_allow_open_api=True)
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(
        engine,
        tables=[Portfolio.__table__, Asset.__table__, Holding.__table__],
    )
    app = create_app(settings=settings, engine=engine)
    with TestClient(app) as client:
        # Gated route without key — open because allow_open_api
        response = client.post(
            "/advisor/advise",
            json={"portfolio_id": "default", "query_text": "What next?"},
        )
    # May 404 (no portfolio) or 200 with stub — must not be 503/401 from fail-closed
    assert response.status_code not in (401, 503)
    engine.dispose()


def test_require_api_key_returns_503_when_settings_fail_closed_after_start() -> None:
    """Defense: gated routes 503 if app.state.settings become fail-closed."""
    settings = _base_settings(pis_env="production", pis_allow_open_api=True)
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(
        engine,
        tables=[Portfolio.__table__, Asset.__table__, Holding.__table__],
    )
    app = create_app(settings=settings, engine=engine)
    with TestClient(app) as client:
        # Swap after lifespan so fail-closed settings stick on app.state
        app.state.settings = _base_settings(
            pis_env="production", pis_allow_open_api=False
        )
        health = client.get("/health")
        advise = client.post(
            "/advisor/advise",
            json={"portfolio_id": "default", "query_text": "What next?"},
        )
    assert health.status_code == 200
    assert advise.status_code == 503
    assert "PIS_API_KEY" in advise.json()["detail"]
    engine.dispose()


def test_dev_empty_key_path_still_green() -> None:
    """Verifica: path test/dev with empty key still starts and serves health."""
    settings = _base_settings(pis_env="development", pis_api_key=None)
    fake_engine = MagicMock()
    app = create_app(settings=settings, engine=fake_engine)
    with patch("pis.api.main.check_db_ready", return_value=True):
        with TestClient(app) as client:
            assert client.get("/health").status_code == 200


def test_docs_document_fail_closed_knobs() -> None:
    """Verifica: setting documentato; docs allineati."""
    from pathlib import Path

    root = Path(__file__).resolve().parents[1]
    config = (root / "docs" / "configuration.md").read_text(encoding="utf-8")
    deploy = (root / "docs" / "deploy.md").read_text(encoding="utf-8")
    api = (root / "docs" / "api.md").read_text(encoding="utf-8")
    env_example = (root / ".env.example").read_text(encoding="utf-8")
    assert "PIS_ENV" in config and "PIS_ALLOW_OPEN_API" in config
    assert "PIS_ENV" in deploy and "PIS_ALLOW_OPEN_API" in deploy
    assert "fail-closed" in api.lower() or "Fail-closed" in api or "fail closed" in api.lower()
    assert "PIS_ENV=" in env_example
    assert "PIS_ALLOW_OPEN_API=" in env_example
