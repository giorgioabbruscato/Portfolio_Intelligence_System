"""§32.1 Verifica: journal search require_api_key + ownership filter."""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from pis.api.deps import API_KEY_HEADER, get_db_session
from pis.api.main import create_app
from pis.api.routes_journal import get_journal_agent
from pis.config import Settings
from pis.models.base import Base
from pis.models.portfolio import DEFAULT_PORTFOLIO_ID, Portfolio
from pis.models.user import User, hash_api_key


def _settings(*, api_key: str | None = None, multi_user: bool = False) -> Settings:
    return Settings(
        _env_file=None,
        database_url="postgresql+psycopg2://u:p@localhost/db",
        pis_api_key=api_key,
        pis_multi_user=multi_user,
    )


def _seed_users_and_portfolios():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine, tables=[User.__table__, Portfolio.__table__])
    factory = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    session = factory()
    alice = User(username="alice", api_key_hash=hash_api_key("alice-key"))
    bob = User(username="bob", api_key_hash=hash_api_key("bob-key"))
    session.add_all([alice, bob])
    session.flush()
    session.add_all(
        [
            Portfolio(
                id="alice-book",
                name="Alice Book",
                base_currency="EUR",
                cash_balance=Decimal("0"),
                owner_user_id=alice.id,
            ),
            Portfolio(
                id="bob-book",
                name="Bob Book",
                base_currency="USD",
                cash_balance=Decimal("0"),
                owner_user_id=bob.id,
            ),
            Portfolio(
                id=DEFAULT_PORTFOLIO_ID,
                name="Default",
                base_currency="USD",
                cash_balance=Decimal("0"),
                owner_user_id=None,
            ),
        ]
    )
    session.commit()
    return engine, session


def test_journal_search_without_api_key_returns_401_when_gate_on() -> None:
    """When PIS_API_KEY is set, GET /journal/search without key → 401."""
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    mock_agent = MagicMock()
    app = create_app(settings=_settings(api_key="gate-secret"), engine=engine)
    app.dependency_overrides[get_journal_agent] = lambda: mock_agent

    with TestClient(app) as client:
        resp = client.get("/journal/search", params={"q": "hold", "top_k": 1})

    assert resp.status_code == 401
    mock_agent.search_similar.assert_not_called()
    engine.dispose()


def test_journal_search_with_api_key_ok_when_gate_on() -> None:
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    hit = SimpleNamespace(
        id=1,
        date=date(2024, 6, 1),
        decision="Hold",
        reasoning_text="stay",
        outcome_json=None,
        status=None,
        proposal_json=None,
        portfolio_id=None,
    )
    mock_agent = MagicMock()
    mock_agent.search_similar.return_value = [hit]
    app = create_app(settings=_settings(api_key="gate-secret"), engine=engine)
    app.dependency_overrides[get_journal_agent] = lambda: mock_agent

    with TestClient(app) as client:
        resp = client.get(
            "/journal/search",
            params={"q": "hold", "top_k": 1},
            headers={API_KEY_HEADER: "gate-secret"},
        )

    assert resp.status_code == 200
    assert resp.json()["results"][0]["id"] == 1
    mock_agent.search_similar.assert_called_once_with("hold", top_k=1)
    engine.dispose()


def test_journal_search_multi_user_scopes_to_owned_portfolios() -> None:
    """Alice search must not query Bob's portfolio_ids."""
    engine, session = _seed_users_and_portfolios()
    mock_agent = MagicMock()
    mock_agent.search_similar.return_value = []
    app = create_app(
        settings=_settings(api_key="gate-secret", multi_user=True),
        engine=engine,
    )

    def _session_override():
        try:
            yield session
        finally:
            pass

    app.dependency_overrides[get_db_session] = _session_override
    app.dependency_overrides[get_journal_agent] = lambda: mock_agent

    with TestClient(app) as client:
        resp = client.get(
            "/journal/search",
            params={"q": "hold etf", "top_k": 5},
            headers={API_KEY_HEADER: "alice-key"},
        )

    assert resp.status_code == 200
    mock_agent.search_similar.assert_called_once()
    call = mock_agent.search_similar.call_args
    assert call.args[0] == "hold etf"
    assert call.kwargs["top_k"] == 5
    assert call.kwargs["include_unscoped"] is True
    scoped = set(call.kwargs["portfolio_ids"])
    assert "alice-book" in scoped
    assert DEFAULT_PORTFOLIO_ID in scoped
    assert "bob-book" not in scoped

    session.close()
    engine.dispose()


def test_journal_search_multi_user_portfolio_id_other_owner_404() -> None:
    engine, session = _seed_users_and_portfolios()
    mock_agent = MagicMock()
    app = create_app(
        settings=_settings(api_key="gate-secret", multi_user=True),
        engine=engine,
    )

    def _session_override():
        try:
            yield session
        finally:
            pass

    app.dependency_overrides[get_db_session] = _session_override
    app.dependency_overrides[get_journal_agent] = lambda: mock_agent

    with TestClient(app) as client:
        denied = client.get(
            "/journal/search",
            params={"q": "spy", "top_k": 1, "portfolio_id": "bob-book"},
            headers={API_KEY_HEADER: "alice-key"},
        )
        allowed = client.get(
            "/journal/search",
            params={"q": "own", "top_k": 1, "portfolio_id": "alice-book"},
            headers={API_KEY_HEADER: "alice-key"},
        )

    assert denied.status_code == 404
    assert denied.json()["detail"] == "portfolio not found"
    mock_agent.search_similar.assert_called_once_with(
        "own", top_k=1, portfolio_id="alice-book"
    )
    assert allowed.status_code == 200

    session.close()
    engine.dispose()


def test_docs_document_journal_search_authz() -> None:
    root = Path(__file__).resolve().parents[1]
    api = (root / "docs" / "api.md").read_text(encoding="utf-8")
    guide = (root / "docs" / "user-guide.md").read_text(encoding="utf-8")
    assert "Journal search" in api
    assert "/journal/search" in api
    assert "require_api_key" in api or "Auth" in api
    # Route matrix: search must be auth-gated when key set
    assert "| `GET` | `/journal/search` | yes |" in api
    assert "ownership" in api.lower()
    assert "/journal/search" in guide
    assert "PIS_API_KEY" in guide or "X-API-Key" in guide
