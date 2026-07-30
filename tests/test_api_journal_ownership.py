"""§32.1 Verifica: journal create/patch/search ownership + API-key on search."""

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
from pis.models.journal_entry import JournalEntry
from pis.models.portfolio import DEFAULT_PORTFOLIO_ID, Portfolio
from pis.models.user import User, hash_api_key


def _multi_user_settings() -> Settings:
    return Settings(
        _env_file=None,
        database_url="postgresql+psycopg2://u:p@localhost/db",
        pis_multi_user=True,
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


def test_user_a_cannot_create_journal_on_user_b_portfolio() -> None:
    """Alice create with Bob's portfolio_id → 404; own portfolio → 200."""
    engine, session = _seed_users_and_portfolios()
    mock_agent = MagicMock()
    mock_agent.save_entry.return_value = SimpleNamespace(
        id=1,
        date=date(2024, 6, 1),
        decision="Own book",
        reasoning_text="Alice only",
        outcome_json=None,
        status=None,
        proposal_json=None,
        portfolio_id="alice-book",
    )
    app = create_app(settings=_multi_user_settings(), engine=engine)

    def _session_override():
        try:
            yield session
        finally:
            pass

    app.dependency_overrides[get_db_session] = _session_override
    app.dependency_overrides[get_journal_agent] = lambda: mock_agent

    with TestClient(app) as client:
        denied = client.post(
            "/journal/entries",
            json={
                "decision": "Spy on Bob",
                "reasoning_text": "Should fail",
                "portfolio_id": "bob-book",
            },
            headers={API_KEY_HEADER: "alice-key"},
        )
        allowed = client.post(
            "/journal/entries",
            json={
                "decision": "Own book",
                "reasoning_text": "Alice only",
                "portfolio_id": "alice-book",
            },
            headers={API_KEY_HEADER: "alice-key"},
        )

    assert denied.status_code == 404
    assert denied.json()["detail"] == "portfolio not found"
    assert allowed.status_code == 200
    assert allowed.json()["portfolio_id"] == "alice-book"
    mock_agent.save_entry.assert_called_once()
    assert mock_agent.save_entry.call_args.kwargs["portfolio_id"] == "alice-book"

    session.close()
    engine.dispose()


def test_user_a_cannot_patch_outcome_on_user_b_entry() -> None:
    """Alice patch outcome on entry scoped to Bob's portfolio → 404; no update."""
    engine, session = _seed_users_and_portfolios()
    bob_entry = SimpleNamespace(
        id=42,
        date=date(2024, 6, 1),
        decision="Bob decision",
        reasoning_text="Bob reasoning",
        outcome_json=None,
        status="accepted",
        proposal_json=None,
        portfolio_id="bob-book",
    )
    alice_entry = SimpleNamespace(
        id=7,
        date=date(2024, 6, 2),
        decision="Alice decision",
        reasoning_text="Alice reasoning",
        outcome_json=None,
        status="accepted",
        proposal_json=None,
        portfolio_id="alice-book",
    )
    entries = {42: bob_entry, 7: alice_entry}

    real_get = session.get

    def _get(model: object, ident: object) -> object | None:
        if model is JournalEntry:
            return entries.get(ident)  # type: ignore[arg-type]
        return real_get(model, ident)

    session.get = _get  # type: ignore[method-assign]

    mock_agent = MagicMock()
    updated = SimpleNamespace(
        id=7,
        date=date(2024, 6, 2),
        decision="Alice decision",
        reasoning_text="Alice reasoning",
        outcome_json={"result": "ok"},
        status="outcome_recorded",
        proposal_json=None,
        portfolio_id="alice-book",
    )
    mock_agent.update_outcome.return_value = updated

    app = create_app(settings=_multi_user_settings(), engine=engine)

    def _session_override():
        try:
            yield session
        finally:
            pass

    app.dependency_overrides[get_db_session] = _session_override
    app.dependency_overrides[get_journal_agent] = lambda: mock_agent

    with TestClient(app) as client:
        denied = client.patch(
            "/journal/entries/42/outcome",
            json={"outcome_json": {"result": "hack"}},
            headers={API_KEY_HEADER: "alice-key"},
        )
        allowed = client.patch(
            "/journal/entries/7/outcome",
            json={"outcome_json": {"result": "ok"}},
            headers={API_KEY_HEADER: "alice-key"},
        )

    assert denied.status_code == 404
    assert denied.json()["detail"] == "portfolio not found"
    mock_agent.update_outcome.assert_called_once_with(7, {"result": "ok"})
    assert allowed.status_code == 200
    assert allowed.json()["outcome_json"] == {"result": "ok"}

    session.close()
    engine.dispose()


def test_journal_search_without_api_key_returns_401_when_gate_on() -> None:
    """Verifica: senza key → 401 se PIS_API_KEY set."""
    settings = Settings(
        _env_file=None,
        database_url="postgresql+psycopg2://u:p@localhost/db",
        pis_api_key="gate-secret",
        pis_multi_user=False,
    )
    app = create_app(settings=settings, engine=MagicMock())
    with TestClient(app) as client:
        resp = client.get("/journal/search", params={"q": "hold etf", "top_k": 1})
    assert resp.status_code == 401


def test_journal_search_does_not_return_other_owner_rows() -> None:
    """Alice search must not surface Bob's entries; optional portfolio_id scoped."""
    engine, session = _seed_users_and_portfolios()
    alice_hit = SimpleNamespace(
        id=1,
        date=date(2024, 6, 1),
        decision="Alice hold",
        reasoning_text="Alice only",
        outcome_json=None,
        status=None,
        proposal_json=None,
        portfolio_id="alice-book",
    )
    mock_agent = MagicMock()
    mock_agent.search_similar.return_value = [alice_hit]

    app = create_app(settings=_multi_user_settings(), engine=engine)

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
            params={"q": "spy", "top_k": 5, "portfolio_id": "bob-book"},
            headers={API_KEY_HEADER: "alice-key"},
        )
        allowed = client.get(
            "/journal/search",
            params={"q": "hold", "top_k": 5},
            headers={API_KEY_HEADER: "alice-key"},
        )
        scoped = client.get(
            "/journal/search",
            params={"q": "hold", "top_k": 5, "portfolio_id": "alice-book"},
            headers={API_KEY_HEADER: "alice-key"},
        )

    assert denied.status_code == 404
    assert denied.json()["detail"] == "portfolio not found"
    assert allowed.status_code == 200
    assert allowed.json()["results"][0]["portfolio_id"] == "alice-book"
    # Multi-user without portfolio_id → portfolio_ids = owned + unowned (not Bob).
    kwargs = mock_agent.search_similar.call_args_list[0].kwargs
    assert "portfolio_ids" in kwargs
    assert "bob-book" not in kwargs["portfolio_ids"]
    assert "alice-book" in kwargs["portfolio_ids"]
    assert DEFAULT_PORTFOLIO_ID in kwargs["portfolio_ids"]
    mock_agent.search_similar.assert_any_call(
        "hold", top_k=5, portfolio_id="alice-book"
    )
    assert scoped.status_code == 200

    session.close()
    engine.dispose()


def test_docs_document_journal_create_patch_ownership() -> None:
    root = Path(__file__).resolve().parents[1]
    api = (root / "docs" / "api.md").read_text(encoding="utf-8")
    guide = (root / "docs" / "user-guide.md").read_text(encoding="utf-8")
    assert "Journal create/patch ownership" in api
    assert "Journal search ownership" in api
    assert "require_portfolio" in api
    assert "/journal/entries" in api
    assert "/journal/search" in api
    assert "PIS_MULTI_USER" in guide
    assert "outcome patch" in guide.lower() or "outcome" in guide.lower()
    assert "ownership" in guide.lower()
    assert "search" in guide.lower()
