"""§28 Verifica: advise+confirm produce ≥2 audit rows with user_id and action."""

from __future__ import annotations

from datetime import date
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock

from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from pis.agents.advisor.schema import AdvisorProposal
from pis.api.deps import API_KEY_HEADER, get_db_session
from pis.api.main import create_app
from pis.api.routes_advisor import get_advisor_agent
from pis.api.routes_journal import get_journal_agent
from pis.config import Settings
from pis.models.asset import Asset
from pis.models.audit_log import AuditLog
from pis.models.base import Base
from pis.models.holding import Holding
from pis.models.portfolio import DEFAULT_PORTFOLIO_ID, Portfolio
from pis.models.user import User, hash_api_key
from pis.services.audit import ACTION_ADVISE, ACTION_CONFIRM


def _multi_user_settings() -> Settings:
    return Settings(
        _env_file=None,
        database_url="postgresql+psycopg2://u:p@localhost/db",
        pis_multi_user=True,
    )


def test_advise_then_confirm_writes_two_audit_rows_with_user_and_action() -> None:
    """Verifica: dopo advise+confirm, ≥2 audit row con user_id e action."""
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(
        engine,
        tables=[
            User.__table__,
            Portfolio.__table__,
            Asset.__table__,
            Holding.__table__,
            AuditLog.__table__,
        ],
    )
    factory = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    session = factory()

    user = User(username="alice", api_key_hash=hash_api_key("alice-key"))
    session.add(user)
    session.flush()
    session.add(
        Portfolio(
            id=DEFAULT_PORTFOLIO_ID,
            name="Default",
            base_currency="USD",
            owner_user_id=user.id,
        )
    )
    session.commit()
    user_id = user.id

    mock_advisor = MagicMock()
    mock_advisor.last_journal_entry = None
    mock_advisor.advise.return_value = AdvisorProposal(
        proposal="Hold",
        rationale="Stable",
        metric_references=[{"name": "sharpe", "value": 1.0}],
        confidence=0.5,
    )
    mock_journal = MagicMock()
    mock_journal.save_entry.return_value = SimpleNamespace(
        id=99,
        date=date(2024, 7, 1),
        decision="Accepted: hold",
        reasoning_text="User confirmed",
        outcome_json={"status": "accepted"},
        status="accepted",
        portfolio_id=DEFAULT_PORTFOLIO_ID,
        proposal_json=None,
    )

    app = create_app(settings=_multi_user_settings(), engine=engine)

    def _session_override():
        try:
            yield session
        finally:
            pass

    app.dependency_overrides[get_db_session] = _session_override
    app.dependency_overrides[get_advisor_agent] = lambda: mock_advisor
    app.dependency_overrides[get_journal_agent] = lambda: mock_journal

    headers = {API_KEY_HEADER: "alice-key"}
    with TestClient(app) as client:
        advise = client.post(
            "/advisor/advise",
            json={"portfolio_id": DEFAULT_PORTFOLIO_ID, "query_text": "What next?"},
            headers=headers,
        )
        confirm = client.post(
            "/decisions/confirm",
            json={
                "decision": "Accepted: hold",
                "reasoning_text": "User confirmed",
                "portfolio_id": DEFAULT_PORTFOLIO_ID,
            },
            headers=headers,
        )

    assert advise.status_code == 200, advise.text
    assert confirm.status_code == 200, confirm.text

    session.expire_all()
    rows = list(session.scalars(select(AuditLog).order_by(AuditLog.id)).all())
    assert len(rows) >= 2
    actions = {row.action for row in rows}
    assert ACTION_ADVISE in actions
    assert ACTION_CONFIRM in actions
    for row in rows:
        assert row.user_id == user_id
        assert row.action

    schema = Path("docs/schema.md").read_text(encoding="utf-8")
    guide = Path("docs/user-guide.md").read_text(encoding="utf-8")
    assert "audit_log" in schema
    assert "audit" in guide.lower()

    session.close()
    engine.dispose()
