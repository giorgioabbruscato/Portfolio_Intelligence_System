"""Tests for dashboard HTML view, holding upsert form, Advise, and journal search."""

from unittest.mock import MagicMock

from fastapi.testclient import TestClient
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from pis.agents.advisor.schema import AdvisorProposal
from pis.api.deps import get_db_session
from pis.api.main import create_app
from pis.api.routes_advisor import get_advisor_agent
from pis.config import get_settings
from pis.models.asset import Asset
from pis.models.base import Base
from pis.models.enums import AssetType
from pis.models.holding import Holding


def test_dashboard_returns_html_with_form_and_sections() -> None:
    app = create_app(settings=get_settings(), engine=MagicMock())

    def _empty_session():
        session = MagicMock()
        session.execute.return_value.all.return_value = []
        yield session

    import pis.api.routes_dashboard as dash

    original = dash.AnalyticsAgent

    class _NoMetrics:
        def __init__(self, _session) -> None:
            pass

        def latest_snapshot(self, _portfolio_id: str):
            return None

    dash.AnalyticsAgent = _NoMetrics  # type: ignore[misc, assignment]
    app.dependency_overrides[get_db_session] = _empty_session
    try:
        with TestClient(app) as client:
            response = client.get("/dashboard")
    finally:
        dash.AnalyticsAgent = original  # type: ignore[misc]

    assert response.status_code == 200
    assert "text/html" in response.headers["content-type"]
    html = response.text
    assert "Holdings" in html
    assert "Latest metrics" in html
    assert 'id="confirm-form"' in html
    assert "/decisions/confirm" in html
    assert 'id="upsert-holding-form"' in html
    assert "/holdings/upsert" in html
    assert 'name="portfolio_id"' in html
    assert 'name="ticker"' in html
    assert 'name="quantity"' in html
    assert 'name="avg_cost"' in html
    assert 'id="advise-form"' in html
    assert 'id="advise-button"' in html
    assert "/advisor/advise" in html
    assert 'id="advise-proposal"' in html
    assert 'id="advise-proposal-text"' in html
    assert "fetch(\"/advisor/advise\"" in html or "fetch('/advisor/advise'" in html
    assert 'id="journal-search-form"' in html
    assert 'id="journal-search-query"' in html
    assert 'id="journal-search-results"' in html
    assert 'id="journal-search-list"' in html
    assert "/journal/search" in html
    assert "<form" in html


def test_dashboard_journal_search_markup_present() -> None:
    """Verifica §9.6: input query + results area for GET /journal/search."""
    app = create_app(settings=get_settings(), engine=MagicMock())

    def _empty_session():
        session = MagicMock()
        session.execute.return_value.all.return_value = []
        yield session

    import pis.api.routes_dashboard as dash

    original = dash.AnalyticsAgent

    class _NoMetrics:
        def __init__(self, _session) -> None:
            pass

        def latest_snapshot(self, _portfolio_id: str):
            return None

    dash.AnalyticsAgent = _NoMetrics  # type: ignore[misc, assignment]
    app.dependency_overrides[get_db_session] = _empty_session
    try:
        with TestClient(app) as client:
            response = client.get("/dashboard")
    finally:
        dash.AnalyticsAgent = original  # type: ignore[misc]

    assert response.status_code == 200
    html = response.text
    assert 'id="journal-search-form"' in html
    assert 'id="journal-search-query"' in html
    assert 'name="q"' in html
    assert 'id="journal-search-button"' in html
    assert 'id="journal-search-results"' in html
    assert 'id="journal-search-list"' in html
    assert 'id="journal-search-status"' in html
    assert "/journal/search" in html
    assert "fetch(`/journal/search?" in html or 'fetch("/journal/search' in html or "fetch('/journal/search" in html


def test_dashboard_upsert_form_submit_creates_and_updates_holding() -> None:
    """Markup + route: POST /holdings/upsert creates then updates a holding."""
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    tables = [Asset.__table__, Holding.__table__]
    Base.metadata.create_all(engine, tables=tables)
    app = create_app(settings=get_settings(), engine=engine)

    import pis.api.routes_dashboard as dash

    original = dash.AnalyticsAgent

    class _NoMetrics:
        def __init__(self, _session) -> None:
            pass

        def latest_snapshot(self, _portfolio_id: str):
            return None

    dash.AnalyticsAgent = _NoMetrics  # type: ignore[misc, assignment]
    try:
        with TestClient(app) as client:
            page = client.get("/dashboard")
            assert page.status_code == 200
            assert 'id="upsert-holding-form"' in page.text

            created = client.post(
                "/holdings/upsert",
                json={"ticker": "vwce", "quantity": 10.0, "avg_cost": 100.0},
            )
            assert created.status_code == 200
            body = created.json()
            holding_id = body["id"]
            assert body["quantity"] == 10.0
            assert body["avg_cost"] == 100.0

            updated = client.post(
                "/holdings/upsert",
                json={"ticker": "VWCE", "quantity": 12.5, "avg_cost": 98.0},
            )
            assert updated.status_code == 200
            assert updated.json()["id"] == holding_id
            assert updated.json()["quantity"] == 12.5
            assert updated.json()["avg_cost"] == 98.0

            with engine.connect() as conn:
                assets = conn.execute(select(Asset)).all()
                holdings = conn.execute(select(Holding)).all()
            assert len(assets) == 1
            assert assets[0].ticker == "VWCE"
            assert len(holdings) == 1
            assert holdings[0].quantity == 12.5
    finally:
        dash.AnalyticsAgent = original  # type: ignore[misc]
        engine.dispose()


def test_dashboard_advise_markup_and_advise_does_not_mutate_holdings() -> None:
    """Advise UI present; POST /advisor/advise returns proposal without mutating holdings."""
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine, tables=[Asset.__table__, Holding.__table__])
    factory = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    session = factory()
    asset = Asset(ticker="VWCE", type=AssetType.ETF, currency="EUR", sector="World")
    session.add(asset)
    session.flush()
    session.add(Holding(asset_id=asset.id, quantity=5.0, avg_cost=90.0))
    session.commit()

    before_count = session.scalar(select(func.count()).select_from(Holding))
    before_qty = session.scalar(select(Holding.quantity))

    mock_agent = MagicMock()
    mock_agent.advise.return_value = AdvisorProposal(
        proposal="Hold VWCE",
        rationale="Diversified core position",
        metric_references=[{"name": "sharpe", "value": 1.2}],
        confidence=0.8,
    )

    app = create_app(settings=get_settings(), engine=engine)

    import pis.api.routes_dashboard as dash

    original = dash.AnalyticsAgent

    class _NoMetrics:
        def __init__(self, _session) -> None:
            pass

        def latest_snapshot(self, _portfolio_id: str):
            return None

    def _session_override():
        try:
            yield session
        finally:
            pass

    dash.AnalyticsAgent = _NoMetrics  # type: ignore[misc, assignment]
    app.dependency_overrides[get_db_session] = _session_override
    app.dependency_overrides[get_advisor_agent] = lambda: mock_agent
    try:
        with TestClient(app) as client:
            page = client.get("/dashboard")
            assert page.status_code == 200
            html = page.text
            assert 'id="advise-form"' in html
            assert 'id="advise-button"' in html
            assert "/advisor/advise" in html
            assert 'id="advise-proposal-text"' in html
            assert "advise-proposal-text" in html

            advised = client.post(
                "/advisor/advise",
                json={"portfolio_id": "default", "query_text": "Review risk"},
            )
            assert advised.status_code == 200
            body = advised.json()
            assert body["proposal"]["proposal"] == "Hold VWCE"
            assert body["proposal"]["rationale"] == "Diversified core position"
            assert body["holdings_count"] == 1

            session.expire_all()
            after_count = session.scalar(select(func.count()).select_from(Holding))
            after_qty = session.scalar(select(Holding.quantity))
            assert after_count == before_count == 1
            assert after_qty == before_qty == 5.0
            mock_agent.advise.assert_called_once_with("default", "Review risk")
    finally:
        dash.AnalyticsAgent = original  # type: ignore[misc]
        session.close()
        engine.dispose()
