"""Verifica §26: GET /export/* CSV/JSON portfolio-scoped; B excludes A."""

from __future__ import annotations

from datetime import UTC, date, datetime
from types import SimpleNamespace
from unittest.mock import MagicMock

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from pis.api.main import create_app
from pis.api.routes_analytics import get_analytics_agent
from pis.api.routes_journal import get_journal_agent
from pis.config import get_settings
from pis.models.asset import Asset
from pis.models.base import Base
from pis.models.enums import AssetType
from pis.models.holding import Holding
from pis.models.portfolio import DEFAULT_PORTFOLIO_ID, Portfolio
from pis.models.user import User


def _sqlite_client():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    tables = [User.__table__, Portfolio.__table__, Asset.__table__, Holding.__table__]
    Base.metadata.create_all(engine, tables=tables)
    factory = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    seed = factory()
    seed.add_all(
        [
            Portfolio(id=DEFAULT_PORTFOLIO_ID, name="Default", base_currency="USD"),
            Portfolio(id="alpha", name="Alpha", base_currency="USD"),
            Portfolio(id="beta", name="Beta", base_currency="USD"),
        ]
    )
    aapl = Asset(ticker="AAPL", type=AssetType.STOCK, currency="USD", sector="Tech")
    vwce = Asset(ticker="VWCE", type=AssetType.ETF, currency="EUR", sector="Global")
    seed.add_all([aapl, vwce])
    seed.flush()
    seed.add_all(
        [
            Holding(
                portfolio_id="alpha",
                asset_id=aapl.id,
                quantity=10.0,
                avg_cost=100.0,
            ),
            Holding(
                portfolio_id="beta",
                asset_id=vwce.id,
                quantity=5.0,
                avg_cost=80.0,
            ),
        ]
    )
    seed.commit()
    seed.close()
    app = create_app(settings=get_settings(), engine=engine)
    return engine, app


def test_export_holdings_json_and_csv_portfolio_scoped() -> None:
    engine, app = _sqlite_client()
    try:
        with TestClient(app) as client:
            ja = client.get("/export/holdings", params={"portfolio_id": "alpha"})
            jb = client.get("/export/holdings", params={"portfolio_id": "beta"})
            ca = client.get(
                "/export/holdings",
                params={"portfolio_id": "alpha", "format": "csv"},
            )
        assert ja.status_code == 200
        assert jb.status_code == 200
        body_a = ja.json()
        body_b = jb.json()
        assert body_a["portfolio_id"] == "alpha"
        assert body_b["portfolio_id"] == "beta"
        tickers_a = {h["ticker"] for h in body_a["holdings"]}
        tickers_b = {h["ticker"] for h in body_b["holdings"]}
        assert tickers_a == {"AAPL"}
        assert tickers_b == {"VWCE"}
        assert "VWCE" not in tickers_a
        assert "AAPL" not in tickers_b

        assert ca.status_code == 200
        assert "text/csv" in ca.headers["content-type"]
        assert "AAPL,10.0,100.0,alpha" in ca.text
        assert "VWCE" not in ca.text
    finally:
        engine.dispose()


def test_export_metrics_and_journal_scoped_via_agents() -> None:
    engine, app = _sqlite_client()
    try:
        snap_a = SimpleNamespace(
            time=datetime(2024, 1, 1, tzinfo=UTC),
            portfolio_id="alpha",
            sharpe=1.1,
            drawdown=-0.02,
            hhi=0.5,
            beta=0.9,
            exposures_json={"by_asset": {"AAPL": 1.0}},
        )
        snap_b = SimpleNamespace(
            time=datetime(2024, 2, 1, tzinfo=UTC),
            portfolio_id="beta",
            sharpe=0.3,
            drawdown=-0.1,
            hhi=1.0,
            beta=None,
            exposures_json={"by_asset": {"VWCE": 1.0}},
        )
        mock_analytics = MagicMock()

        def _list_snapshots(portfolio_id: str, **_kwargs):
            return [snap_a] if portfolio_id == "alpha" else [snap_b]

        mock_analytics.list_snapshots.side_effect = _list_snapshots

        entry_a = SimpleNamespace(
            id=1,
            date=date(2024, 6, 1),
            decision="Hold AAPL",
            reasoning_text="alpha only",
            status=None,
            portfolio_id="alpha",
            outcome_json=None,
        )
        entry_b = SimpleNamespace(
            id=2,
            date=date(2024, 6, 2),
            decision="Hold VWCE",
            reasoning_text="beta only",
            status=None,
            portfolio_id="beta",
            outcome_json={"ok": True},
        )
        mock_journal = MagicMock()

        def _list_entries(*, portfolio_id=None, **_kwargs):
            if portfolio_id == "alpha":
                return [entry_a]
            if portfolio_id == "beta":
                return [entry_b]
            return []

        mock_journal.list_entries.side_effect = _list_entries

        app.dependency_overrides[get_analytics_agent] = lambda: mock_analytics
        app.dependency_overrides[get_journal_agent] = lambda: mock_journal

        with TestClient(app) as client:
            ma = client.get(
                "/export/metrics/history", params={"portfolio_id": "alpha"}
            )
            mb = client.get(
                "/export/metrics/history",
                params={"portfolio_id": "beta", "format": "csv"},
            )
            ja = client.get("/export/journal", params={"portfolio_id": "alpha"})
            jb = client.get(
                "/export/journal",
                params={"portfolio_id": "beta", "format": "csv"},
            )

        assert ma.status_code == 200
        assert ma.json()["portfolio_id"] == "alpha"
        assert ma.json()["snapshots"][0]["sharpe"] == 1.1
        assert all(s["portfolio_id"] == "alpha" for s in ma.json()["snapshots"])

        assert mb.status_code == 200
        assert "beta" in mb.text
        assert "alpha" not in mb.text
        assert "VWCE" in mb.text

        assert ja.status_code == 200
        assert ja.json()["entries"][0]["decision"] == "Hold AAPL"
        assert all(e["portfolio_id"] == "alpha" for e in ja.json()["entries"])

        assert jb.status_code == 200
        assert "Hold VWCE" in jb.text
        assert "Hold AAPL" not in jb.text

        mock_analytics.list_snapshots.assert_any_call("alpha", start=None, end=None)
        mock_journal.list_entries.assert_any_call(portfolio_id="alpha")
    finally:
        engine.dispose()


def test_export_unknown_portfolio_404() -> None:
    engine, app = _sqlite_client()
    try:
        with TestClient(app) as client:
            response = client.get(
                "/export/holdings", params={"portfolio_id": "missing"}
            )
        assert response.status_code == 404
    finally:
        engine.dispose()
