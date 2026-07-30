"""Verifica §11: API-key auth on write/advise; /health public."""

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


def _settings_with_api_key(key: str = "test-api-key") -> Settings:
    return Settings(
        _env_file=None,
        database_url="postgresql+psycopg2://u:p@localhost/db",
        pis_api_key=key,
    )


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
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine, tables=[Asset.__table__, Holding.__table__])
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
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(
        engine, tables=[Portfolio.__table__, Asset.__table__, Holding.__table__]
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
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine, tables=[Asset.__table__, Holding.__table__])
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
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine, tables=[Asset.__table__, Holding.__table__])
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
