"""Tests for POST /decisions/confirm (HITL journal write, holdings untouched)."""

from datetime import date
from types import SimpleNamespace
from unittest.mock import MagicMock

from fastapi.testclient import TestClient
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from pis.agents.advisor.schema import AdvisorProposal
from pis.api.deps import get_db_session
from pis.api.main import create_app
from pis.api.routes_advisor import get_advisor_agent
from pis.api.routes_journal import get_journal_agent
from pis.config import get_settings
from pis.models.asset import Asset
from pis.models.base import Base
from pis.models.enums import AssetType
from pis.models.holding import Holding


def test_confirm_creates_journal_entry_without_changing_holdings() -> None:
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine, tables=[Asset.__table__, Holding.__table__])
    factory = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    session = factory()
    asset = Asset(ticker="VWCE", type=AssetType.ETF, currency="EUR", sector="Global")
    session.add(asset)
    session.flush()
    session.add(Holding(asset_id=asset.id, quantity=10.0, avg_cost=100.0))
    session.commit()

    before_count = session.scalar(select(func.count()).select_from(Holding))
    before_qty = session.scalar(select(Holding.quantity))

    mock_journal = MagicMock()
    mock_journal.save_entry.return_value = SimpleNamespace(
        id=42,
        date=date(2024, 7, 1),
        decision="Accepted: hold VWCE",
        reasoning_text="User confirmed advisor proposal",
        outcome_json={"status": "confirmed"},
    )

    app = create_app(settings=get_settings(), engine=engine)

    def _session_override():
        try:
            yield session
        finally:
            pass

    app.dependency_overrides[get_db_session] = _session_override
    app.dependency_overrides[get_journal_agent] = lambda: mock_journal

    with TestClient(app) as client:
        response = client.post(
            "/decisions/confirm",
            json={
                "decision": "Accepted: hold VWCE",
                "reasoning_text": "User confirmed advisor proposal",
            },
        )

    assert response.status_code == 200
    body = response.json()
    assert body["holdings_unchanged"] is True
    assert body["journal_entry"]["id"] == 42
    mock_journal.save_entry.assert_called_once()

    session.expire_all()
    after_count = session.scalar(select(func.count()).select_from(Holding))
    after_qty = session.scalar(select(Holding.quantity))
    assert after_count == before_count == 1
    assert after_qty == before_qty == 10.0
    session.close()
    engine.dispose()


def test_advise_then_confirm_leave_holdings_count_and_quantity_unchanged() -> None:
    """Regression: advise + confirm must not mutate holdings row count or quantities."""
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine, tables=[Asset.__table__, Holding.__table__])
    factory = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    session = factory()
    asset = Asset(ticker="AAPL", type=AssetType.STOCK, currency="USD", sector="Tech")
    session.add(asset)
    session.flush()
    session.add(Holding(asset_id=asset.id, quantity=3.0, avg_cost=50.0))
    session.commit()

    before_count = session.scalar(select(func.count()).select_from(Holding))
    before_qty = session.scalar(select(Holding.quantity))

    mock_advisor = MagicMock()
    mock_advisor.advise.return_value = AdvisorProposal(
        proposal="Hold",
        rationale="Stable",
        metric_references=[],
        confidence=0.6,
    )
    mock_journal = MagicMock()
    mock_journal.save_entry.return_value = SimpleNamespace(
        id=1,
        date=date(2024, 7, 1),
        decision="Accepted: Hold",
        reasoning_text="ok",
        outcome_json={"status": "confirmed"},
    )

    app = create_app(settings=get_settings(), engine=engine)

    def _session_override():
        try:
            yield session
        finally:
            pass

    app.dependency_overrides[get_db_session] = _session_override
    app.dependency_overrides[get_advisor_agent] = lambda: mock_advisor
    app.dependency_overrides[get_journal_agent] = lambda: mock_journal

    with TestClient(app) as client:
        advise = client.post(
            "/advisor/advise",
            json={"portfolio_id": "default", "query_text": "rebalance?"},
        )
        confirm = client.post(
            "/decisions/confirm",
            json={"decision": "Accepted: Hold", "reasoning_text": "ok"},
        )

    assert advise.status_code == 200
    assert confirm.status_code == 200
    session.expire_all()
    assert session.scalar(select(func.count()).select_from(Holding)) == before_count == 1
    assert session.scalar(select(Holding.quantity)) == before_qty == 3.0
    session.close()
    engine.dispose()
