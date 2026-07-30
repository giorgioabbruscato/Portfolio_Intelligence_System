"""Tests for deprecated /dashboard redirect and related API write paths."""

from unittest.mock import MagicMock

from fastapi.testclient import TestClient
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from pis.agents.advisor.schema import AdvisorProposal
from pis.api.deps import get_db_session
from pis.api.main import create_app
from pis.api.routes_advisor import get_advisor_agent
from pis.api.spa import SPA_MOUNT_PATH
from pis.config import get_settings
from pis.models.asset import Asset
from pis.models.base import Base
from pis.models.enums import AssetType
from pis.models.holding import Holding
from pis.models.portfolio import DEFAULT_PORTFOLIO_ID, Portfolio
from pis.models.user import User


def test_dashboard_redirects_to_spa() -> None:
    """Verifica §17.0: GET /dashboard redirects to SPA mount (no Jinja HTML)."""
    app = create_app(settings=get_settings(), engine=MagicMock())
    with TestClient(app, follow_redirects=False) as client:
        response = client.get("/dashboard")
    assert response.status_code == 302
    assert response.headers["location"] == f"{SPA_MOUNT_PATH}/"
    assert "text/html" not in response.headers.get("content-type", "")
    assert "confirm-form" not in (response.text or "")
    assert "upsert-holding-form" not in (response.text or "")


def test_dashboard_redirect_target_served_when_spa_mounted(tmp_path) -> None:
    dist = tmp_path / "dist"
    dist.mkdir()
    (dist / "index.html").write_text(
        "<!doctype html><html><body>PIS SPA</body></html>",
        encoding="utf-8",
    )
    settings = get_settings().model_copy(update={"serve_frontend": True})
    app = create_app(
        settings=settings,
        engine=MagicMock(),
        frontend_dist=dist,
    )
    with TestClient(app, follow_redirects=True) as client:
        response = client.get("/dashboard")
    assert response.status_code == 200
    assert "PIS SPA" in response.text


def test_holdings_upsert_creates_and_updates_holding() -> None:
    """POST /holdings/upsert creates then updates a holding (API path; was dashboard form)."""
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    tables = [User.__table__, Portfolio.__table__, Asset.__table__, Holding.__table__]
    Base.metadata.create_all(engine, tables=tables)
    factory = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    seed = factory()
    seed.add(Portfolio(id=DEFAULT_PORTFOLIO_ID, name="Default", base_currency="USD"))
    seed.commit()
    seed.close()
    app = create_app(settings=get_settings(), engine=engine)

    try:
        with TestClient(app) as client:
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
        engine.dispose()


def test_advise_does_not_mutate_holdings() -> None:
    """POST /advisor/advise returns proposal without mutating holdings."""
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
    session.add(Portfolio(id=DEFAULT_PORTFOLIO_ID, name="Default", base_currency="USD"))
    asset = Asset(ticker="VWCE", type=AssetType.ETF, currency="EUR", sector="World")
    session.add(asset)
    session.flush()
    session.add(Holding(asset_id=asset.id, quantity=5.0, avg_cost=90.0))
    session.commit()

    before_count = session.scalar(select(func.count()).select_from(Holding))
    before_qty = session.scalar(select(Holding.quantity))

    mock_agent = MagicMock()
    mock_agent.last_journal_entry = None
    mock_agent.advise.return_value = AdvisorProposal(
        proposal="Hold VWCE",
        rationale="Diversified core position",
        metric_references=[{"name": "sharpe", "value": 1.2}],
        confidence=0.8,
    )

    app = create_app(settings=get_settings(), engine=engine)

    def _session_override():
        try:
            yield session
        finally:
            pass

    app.dependency_overrides[get_db_session] = _session_override
    app.dependency_overrides[get_advisor_agent] = lambda: mock_agent
    try:
        with TestClient(app) as client:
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
            mock_agent.advise.assert_called_once_with(
                "default", "Review risk", persist=True
            )
    finally:
        session.close()
        engine.dispose()
