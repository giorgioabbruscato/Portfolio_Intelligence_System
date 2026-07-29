"""Tests for POST /decisions/confirm (HITL journal write, holdings untouched)."""

from datetime import date
from types import SimpleNamespace
from unittest.mock import MagicMock

from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from pis.api.deps import get_db_session
from pis.api.main import create_app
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

    holding = session.scalar(select(Holding))
    assert holding is not None
    assert holding.quantity == 10.0
    session.close()
    engine.dispose()
