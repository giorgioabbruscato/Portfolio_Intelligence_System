"""Verifica §11 / §28: API-key auth on write/advise/confirm/import; /health public."""

from unittest.mock import MagicMock, patch

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from pis.agents.advisor.schema import AdvisorProposal
from pis.api.deps import API_KEY_HEADER, get_db_session
from pis.api.main import create_app
from pis.api.routes_advisor import get_advisor_agent
from pis.config import Settings
from pis.models.asset import Asset
from pis.models.base import Base
from pis.models.holding import Holding
from pis.models.portfolio import DEFAULT_PORTFOLIO_ID, Portfolio
from pis.models.user import User, hash_api_key


def _settings_with_api_key(
    key: str = "test-api-key",
    *,
    multi_user: bool = False,
) -> Settings:
    return Settings(
        _env_file=None,
        database_url="postgresql+psycopg2://u:p@localhost/db",
        pis_api_key=key,
        pis_multi_user=multi_user,
    )


def _sqlite_engine(*tables):
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine, tables=list(tables))
    return engine


def test_health_is_public_without_api_key() -> None:
    settings = _settings_with_api_key()
    fake_engine = MagicMock()
    app = create_app(settings=settings, engine=fake_engine)
    with patch("pis.api.main.check_db_ready", return_value=True):
        with TestClient(app) as client:
            response = client.get("/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_advise_without_api_key_returns_401() -> None:
    settings = _settings_with_api_key()
    engine = _sqlite_engine(Asset.__table__, Holding.__table__)
    app = create_app(settings=settings, engine=engine)
    with TestClient(app) as client:
        response = client.post(
            "/advisor/advise",
            json={"portfolio_id": "default", "query_text": "What next?"},
        )
    assert response.status_code == 401
    engine.dispose()


def test_advise_with_api_key_returns_200() -> None:
    settings = _settings_with_api_key("secret-key")
    engine = _sqlite_engine(
        User.__table__, Portfolio.__table__, Asset.__table__, Holding.__table__
    )
    factory = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    session = factory()
    session.add(
        Portfolio(id=DEFAULT_PORTFOLIO_ID, name="Default", base_currency="USD")
    )
    session.commit()

    mock_agent = MagicMock()
    mock_agent.last_journal_entry = None
    mock_agent.advise.return_value = AdvisorProposal(
        proposal="Hold",
        rationale="Stable",
        metric_references=[{"name": "sharpe", "value": 1.0}],
        confidence=0.5,
    )

    app = create_app(settings=settings, engine=engine)

    def _session_override():
        try:
            yield session
        finally:
            pass

    app.dependency_overrides[get_db_session] = _session_override
    app.dependency_overrides[get_advisor_agent] = lambda: mock_agent

    with TestClient(app) as client:
        response = client.post(
            "/advisor/advise",
            json={"portfolio_id": "default", "query_text": "What next?"},
            headers={API_KEY_HEADER: "secret-key"},
        )

    assert response.status_code == 200
    assert response.json()["proposal"]["proposal"] == "Hold"
    session.close()
    engine.dispose()


def test_write_route_without_api_key_returns_401() -> None:
    settings = _settings_with_api_key()
    engine = _sqlite_engine(Asset.__table__, Holding.__table__)
    app = create_app(settings=settings, engine=engine)
    with TestClient(app) as client:
        response = client.post(
            "/assets",
            json={
                "ticker": "AAPL",
                "type": "STOCK",
                "currency": "USD",
                "sector": "Tech",
            },
        )
    assert response.status_code == 401
    engine.dispose()


def test_write_route_with_api_key_returns_201() -> None:
    settings = _settings_with_api_key("write-key")
    engine = _sqlite_engine(Asset.__table__, Holding.__table__)
    app = create_app(settings=settings, engine=engine)
    with TestClient(app) as client:
        response = client.post(
            "/assets",
            json={
                "ticker": "AAPL",
                "type": "STOCK",
                "currency": "USD",
                "sector": "Tech",
            },
            headers={API_KEY_HEADER: "write-key"},
        )
    assert response.status_code == 201
    assert response.json()["ticker"] == "AAPL"
    engine.dispose()


def test_confirm_and_import_without_api_key_return_401() -> None:
    """§28 Verifica: confirm + import protected when PIS_API_KEY is set."""
    settings = _settings_with_api_key("gate-key")
    engine = _sqlite_engine(
        User.__table__,
        Portfolio.__table__,
        Asset.__table__,
        Holding.__table__,
    )
    app = create_app(settings=settings, engine=engine)
    with TestClient(app) as client:
        confirm = client.post(
            "/decisions/confirm",
            json={
                "decision": "Buy more",
                "reasoning_text": "Thesis",
                "portfolio_id": "default",
            },
        )
        assert confirm.status_code == 401

        import_resp = client.post(
            "/holdings/import",
            params={"dry_run": "true"},
            files={"file": ("holdings.csv", b"ticker,quantity,avg_cost\nAAPL,1,10\n", "text/csv")},
        )
        assert import_resp.status_code == 401

        # Public liveness still ok without credentials.
        with patch("pis.api.main.check_db_ready", return_value=True):
            health = client.get("/health")
        assert health.status_code == 200
    engine.dispose()


def test_protected_routes_accept_per_user_api_key() -> None:
    """§28: with multi-user on, per-user key satisfies the global gate."""
    settings = _settings_with_api_key("global-shared-key", multi_user=True)
    engine = _sqlite_engine(
        User.__table__,
        Portfolio.__table__,
        Asset.__table__,
        Holding.__table__,
    )
    factory = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    session = factory()
    session.add(User(username="alice", api_key_hash=hash_api_key("alice-personal")))
    session.add(
        Portfolio(id=DEFAULT_PORTFOLIO_ID, name="Default", base_currency="USD")
    )
    session.commit()
    session.close()

    app = create_app(settings=settings, engine=engine)
    with TestClient(app) as client:
        denied = client.post(
            "/assets",
            json={
                "ticker": "MSFT",
                "type": "STOCK",
                "currency": "USD",
                "sector": "Tech",
            },
        )
        assert denied.status_code == 401

        allowed = client.post(
            "/assets",
            json={
                "ticker": "MSFT",
                "type": "STOCK",
                "currency": "USD",
                "sector": "Tech",
            },
            headers={API_KEY_HEADER: "alice-personal"},
        )
        assert allowed.status_code == 201
        assert allowed.json()["ticker"] == "MSFT"
    engine.dispose()


def test_single_tenant_rejects_per_user_key_when_multi_user_off() -> None:
    """§28 retrocompat: multi-user off → only global PIS_API_KEY satisfies the gate."""
    settings = _settings_with_api_key("global-only-key", multi_user=False)
    engine = _sqlite_engine(
        User.__table__,
        Portfolio.__table__,
        Asset.__table__,
        Holding.__table__,
    )
    factory = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    session = factory()
    session.add(User(username="alice", api_key_hash=hash_api_key("alice-personal")))
    session.commit()
    session.close()

    app = create_app(settings=settings, engine=engine)
    payload = {
        "ticker": "MSFT",
        "type": "STOCK",
        "currency": "USD",
        "sector": "Tech",
    }
    with TestClient(app) as client:
        denied = client.post(
            "/assets",
            json=payload,
            headers={API_KEY_HEADER: "alice-personal"},
        )
        assert denied.status_code == 401

        allowed = client.post(
            "/assets",
            json=payload,
            headers={API_KEY_HEADER: "global-only-key"},
        )
        assert allowed.status_code == 201
    engine.dispose()


def test_docs_auth_matrix_covers_protected_and_public() -> None:
    """§28 Verifica: auth matrix in docs; user-guide lists what needs a key."""
    from pathlib import Path

    root = Path(__file__).resolve().parents[1]
    api = (root / "docs" / "api.md").read_text(encoding="utf-8")
    guide = (root / "docs" / "user-guide.md").read_text(encoding="utf-8")
    config = (root / "docs" / "configuration.md").read_text(encoding="utf-8")

    assert "Auth" in api
    assert "/health" in api
    for path in (
        "/advisor/advise",
        "/decisions/confirm",
        "/holdings/import",
    ):
        assert path in api
    assert "yes" in api.lower() and "no" in api.lower()
    assert "X-API-Key" in guide
    assert "/health" in guide
    assert "advise" in guide.lower() or "/advisor/advise" in guide
    assert "confirm" in guide.lower() or "/decisions/confirm" in guide
    assert "import" in guide.lower() or "/holdings/import" in guide
    assert "PIS_MULTI_USER" in config
    assert "PIS_MULTI_USER" in guide or "multi-user" in guide.lower()
    assert "single-tenant" in guide.lower() or "single tenant" in guide.lower()
