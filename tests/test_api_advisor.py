"""Tests for POST /advisor/advise (proposal only; holdings unchanged)."""

from unittest.mock import MagicMock

from fastapi.testclient import TestClient
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from pis.agents.advisor.llm import DEFAULT_STUB_PAYLOAD, get_llm
from pis.agents.advisor.schema import AdvisorProposal
from pis.api.deps import get_db_session
from pis.api.main import create_app
from pis.api.routes_advisor import get_advisor_agent
from pis.config import get_settings
from pis.models.asset import Asset
from pis.models.base import Base
from pis.models.enums import AssetType
from pis.models.holding import Holding
from pis.models.portfolio import DEFAULT_PORTFOLIO_ID, Portfolio
from pis.models.user import User


def test_get_advisor_agent_uses_llm_factory(monkeypatch) -> None:
    """Default dependency wires AdvisorAgent through get_llm (stub without key)."""
    monkeypatch.setenv("DATABASE_URL", "postgresql+psycopg2://u:p@localhost/db")
    monkeypatch.setenv("LLM_PROVIDER", "stub")
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)

    session = MagicMock()
    agent = get_advisor_agent(session)
    stub = get_llm()
    assert agent._llm.invoke("ping") == stub.invoke("ping")
    assert DEFAULT_STUB_PAYLOAD["proposal"] in agent._llm.invoke("ping")


def test_advise_returns_proposal_without_mutating_holdings() -> None:
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(
        engine, tables=[User.__table__, Portfolio.__table__, Asset.__table__, Holding.__table__]
    )
    factory = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    session = factory()
    session.add(
        Portfolio(id=DEFAULT_PORTFOLIO_ID, name="Default", base_currency="USD")
    )
    asset = Asset(ticker="AAPL", type=AssetType.STOCK, currency="USD", sector="Tech")
    session.add(asset)
    session.flush()
    session.add(Holding(asset_id=asset.id, quantity=7.0, avg_cost=100.0))
    session.commit()

    before_count = session.scalar(select(func.count()).select_from(Holding))
    before_qty = session.scalar(select(Holding.quantity))

    mock_agent = MagicMock()
    mock_agent.last_journal_entry = None
    mock_agent.advise.return_value = AdvisorProposal(
        proposal="Hold AAPL",
        rationale="No change warranted",
        metric_references=[{"name": "sharpe", "value": 1.0}],
        confidence=0.7,
    )

    app = create_app(settings=get_settings(), engine=engine)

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
            json={"portfolio_id": "default", "query_text": "Should I sell?"},
        )

    assert response.status_code == 200
    body = response.json()
    assert body["proposal"]["proposal"] == "Hold AAPL"
    assert body["holdings_count"] == 1
    session.expire_all()
    after_count = session.scalar(select(func.count()).select_from(Holding))
    after_qty = session.scalar(select(Holding.quantity))
    assert after_count == before_count == 1
    assert after_qty == before_qty == 7.0
    mock_agent.advise.assert_called_once_with("default", "Should I sell?", persist=True)
    session.close()
    engine.dispose()
