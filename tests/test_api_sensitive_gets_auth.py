"""§32.1 Verifica: sensitive GETs behind require_api_key; /health stays public."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import MagicMock, patch

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.pool import StaticPool

from pis.api.deps import API_KEY_HEADER
from pis.api.main import create_app
from pis.config import Settings

# Sensitive GETs that must return 401 without key when PIS_API_KEY is set.
_SENSITIVE_GETS: tuple[tuple[str, dict[str, str] | None], ...] = (
    ("/holdings", {"portfolio_id": "default"}),
    ("/holdings/1", None),
    ("/export/holdings", {"portfolio_id": "default"}),
    ("/export/metrics/history", {"portfolio_id": "default"}),
    ("/export/journal", {"portfolio_id": "default"}),
    ("/analytics/metrics/default", None),
    ("/analytics/metrics/default/history", None),
    ("/journal/search", {"q": "hold", "top_k": "1"}),
    ("/alerts/rules", {"portfolio_id": "default"}),
    ("/alerts/events", {"portfolio_id": "default"}),
)


def _settings_with_api_key(key: str = "gate-secret") -> Settings:
    return Settings(
        _env_file=None,
        database_url="postgresql+psycopg2://u:p@localhost/db",
        pis_api_key=key,
        pis_multi_user=False,
    )


def test_sensitive_gets_without_api_key_return_401_when_gate_on() -> None:
    """Matrice: each sensitive GET without key → 401 when PIS_API_KEY set."""
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    app = create_app(settings=_settings_with_api_key(), engine=engine)

    with TestClient(app) as client:
        for path, params in _SENSITIVE_GETS:
            resp = client.get(path, params=params)
            assert resp.status_code == 401, f"{path} expected 401, got {resp.status_code}"

    engine.dispose()


def test_health_remains_public_when_sensitive_gets_gated() -> None:
    """GET /health stays 200 without key even when the API key gate is on."""
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    app = create_app(settings=_settings_with_api_key(), engine=engine)

    with TestClient(app) as client:
        with patch("pis.api.main.check_db_ready", return_value=True):
            health = client.get("/health")
        assert health.status_code == 200
        assert health.json()["status"] == "ok"

        # Sanity: one gated path still 401 without key in the same app.
        denied = client.get("/holdings", params={"portfolio_id": "default"})
        assert denied.status_code == 401

    engine.dispose()


def test_sensitive_get_with_api_key_passes_auth_gate() -> None:
    """With a valid key, sensitive GET clears require_api_key (200 on seeded portfolio)."""
    from sqlalchemy.orm import sessionmaker

    from pis.models.base import Base
    from pis.models.holding import Holding
    from pis.models.portfolio import DEFAULT_PORTFOLIO_ID, Portfolio

    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine, tables=[Portfolio.__table__, Holding.__table__])
    factory = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    session = factory()
    session.add(
        Portfolio(id=DEFAULT_PORTFOLIO_ID, name="Default", base_currency="USD")
    )
    session.commit()
    session.close()

    app = create_app(settings=_settings_with_api_key("ok-key"), engine=engine)

    with TestClient(app) as client:
        resp = client.get(
            "/holdings",
            params={"portfolio_id": "default"},
            headers={API_KEY_HEADER: "ok-key"},
        )

    assert resp.status_code == 200
    assert resp.json() == []
    engine.dispose()


def test_docs_sensitive_gets_auth_aligned() -> None:
    """Docs api + user-guide describe gated sensitive GETs; health stays public."""
    root = Path(__file__).resolve().parents[1]
    api = (root / "docs" / "api.md").read_text(encoding="utf-8")
    guide = (root / "docs" / "user-guide.md").read_text(encoding="utf-8")

    assert "Sensitive GETs" in api or "sensitive GET" in api.lower()
    assert "| `/holdings` | yes |" in api
    assert "| `/export/holdings` | yes |" in api
    assert "| `/analytics/metrics/{portfolio_id}` | yes |" in api
    assert "| `/alerts/rules` | yes |" in api
    assert "| `/alerts/events` | yes |" in api
    assert "/health" in api
    assert "public" in api.lower()

    assert "X-API-Key" in guide
    assert "/health" in guide
    assert "holdings" in guide.lower()
    assert "metrics" in guide.lower() or "export" in guide.lower()
    # No longer claim that many GETs stay open when the gate is on.
    assert "Many **GET** reads stay open" not in guide
