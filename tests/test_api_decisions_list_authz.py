"""§32.1 Verifica: GET /decisions multi-user ownership scope."""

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
from pis.models.enums import DecisionStatus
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


def test_decisions_list_multi_user_scopes_to_owned_portfolios() -> None:
    """Alice list without portfolio_id must not query Bob's books."""
    engine, session = _seed_users_and_portfolios()
    mock_journal = MagicMock()
    mock_journal.list_entries.return_value = []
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
    app.dependency_overrides[get_journal_agent] = lambda: mock_journal

    with TestClient(app) as client:
        resp = client.get(
            "/decisions",
            headers={API_KEY_HEADER: "alice-key"},
        )

    assert resp.status_code == 200
    mock_journal.list_entries.assert_called_once()
    call = mock_journal.list_entries.call_args
    assert call.kwargs["include_unscoped"] is True
    assert call.kwargs["status"] is None
    assert call.kwargs["start"] is None
    assert call.kwargs["end"] is None
    assert call.kwargs["limit"] == 50
    assert call.kwargs["offset"] == 0
    scoped = set(call.kwargs["portfolio_ids"])
    assert "alice-book" in scoped
    assert DEFAULT_PORTFOLIO_ID in scoped
    assert "bob-book" not in scoped

    session.close()
    engine.dispose()


def test_decisions_list_multi_user_portfolio_id_other_owner_404() -> None:
    engine, session = _seed_users_and_portfolios()
    mock_journal = MagicMock()
    mock_journal.list_entries.return_value = [
        SimpleNamespace(
            id=1,
            date=date(2024, 7, 1),
            decision="Alice hold",
            reasoning_text="own book",
            outcome_json=None,
            status=DecisionStatus.ACCEPTED,
            proposal_json=None,
            portfolio_id="alice-book",
        )
    ]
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
    app.dependency_overrides[get_journal_agent] = lambda: mock_journal

    with TestClient(app) as client:
        denied = client.get(
            "/decisions",
            params={"portfolio_id": "bob-book"},
            headers={API_KEY_HEADER: "alice-key"},
        )
        allowed = client.get(
            "/decisions",
            params={"portfolio_id": "alice-book", "status": "accepted"},
            headers={API_KEY_HEADER: "alice-key"},
        )

    assert denied.status_code == 404
    assert denied.json()["detail"] == "portfolio not found"
    mock_journal.list_entries.assert_called_once_with(
        portfolio_id="alice-book",
        status=DecisionStatus.ACCEPTED,
        start=None,
        end=None,
        limit=50,
        offset=0,
    )
    assert allowed.status_code == 200
    assert allowed.json()["results"][0]["portfolio_id"] == "alice-book"

    session.close()
    engine.dispose()


def test_decisions_list_single_tenant_unscoped_still_lists_all() -> None:
    """Without a resolved owner, list keeps unscoped portfolio_id=None behavior."""
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    mock_journal = MagicMock()
    mock_journal.list_entries.return_value = []
    app = create_app(settings=_settings(api_key=None, multi_user=False), engine=engine)
    app.dependency_overrides[get_journal_agent] = lambda: mock_journal

    with TestClient(app) as client:
        resp = client.get("/decisions")

    assert resp.status_code == 200
    mock_journal.list_entries.assert_called_once_with(
        portfolio_id=None,
        status=None,
        start=None,
        end=None,
        limit=50,
        offset=0,
    )
    engine.dispose()


def test_docs_document_decisions_list_ownership() -> None:
    root = Path(__file__).resolve().parents[1]
    api = (root / "docs" / "api.md").read_text(encoding="utf-8")
    guide = (root / "docs" / "user-guide.md").read_text(encoding="utf-8")
    assert "Decisions list ownership" in api
    assert "| `GET` | `/decisions` | no |" in api
    assert "multi-user scoped" in api
    assert "ownership" in api.lower()
    assert "GET /decisions" in guide
    assert "multi-user" in guide.lower()
