"""§25 API: GET/POST /alerts/rules, GET /alerts/events (portfolio-scoped)."""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select, text

from pis.agents.analytics.alerts import AlertEvaluator
from pis.api.main import create_app
from pis.config import get_settings
from pis.db.engine import create_db_engine, create_session_factory
from pis.models.alert_event import AlertEvent
from pis.models.alert_rule import AlertRule
from pis.models.asset import Asset
from pis.models.base import Base
from pis.models.enums import AlertMetric, AlertOperator, AssetType
from pis.models.holding import Holding
from pis.models.metrics_snapshot import MetricsSnapshot
from pis.models.portfolio import DEFAULT_PORTFOLIO_ID, Portfolio
from pis.models.user import User


@pytest.fixture
def alerts_client():
    """Postgres TestClient with alert + metrics tables (JSONB)."""
    settings = get_settings()
    engine = create_db_engine(settings.database_url)
    tables = [
        User.__table__,
        Portfolio.__table__,
        Asset.__table__,
        Holding.__table__,
        MetricsSnapshot.__table__,
        AlertRule.__table__,
        AlertEvent.__table__,
    ]
    with engine.begin() as conn:
        for table in reversed(tables):
            conn.execute(text(f"DROP TABLE IF EXISTS {table.name} CASCADE"))
    Base.metadata.create_all(engine, tables=tables)

    factory = create_session_factory(engine)
    session = factory()
    session.add_all(
        [
            Portfolio(
                id=DEFAULT_PORTFOLIO_ID,
                name="Default",
                base_currency="EUR",
                cash_balance=Decimal("250"),
            ),
            Portfolio(
                id="other",
                name="Other",
                base_currency="USD",
                cash_balance=Decimal("0"),
            ),
        ]
    )
    asset = Asset(
        ticker="AAPL",
        type=AssetType.STOCK,
        currency="USD",
        sector="Technology",
    )
    session.add(asset)
    session.flush()
    session.add(
        Holding(
            portfolio_id=DEFAULT_PORTFOLIO_ID,
            asset_id=asset.id,
            quantity=10.0,
            avg_cost=100.0,
        )
    )
    session.add(
        MetricsSnapshot(
            time=datetime(2024, 6, 1, tzinfo=UTC),
            portfolio_id=DEFAULT_PORTFOLIO_ID,
            sharpe=0.5,
            drawdown=-0.25,
            exposures_json={
                "by_asset": {"AAPL": 0.7, "CASH": 0.3},
                "by_sector": {"Technology": 0.7, "Cash": 0.3},
            },
        )
    )
    session.commit()
    session.close()

    app = create_app(settings=settings, engine=engine)
    with TestClient(app) as client:
        yield client, engine

    with engine.begin() as conn:
        for table in reversed(tables):
            conn.execute(text(f"DROP TABLE IF EXISTS {table.name} CASCADE"))
    engine.dispose()


@pytest.mark.integration
def test_create_rule_evaluate_list_events_portfolio_scoped(alerts_client) -> None:
    """Verifica §25: TestClient create rule → evaluate → event listabile."""
    client, engine = alerts_client

    created = client.post(
        "/alerts/rules",
        json={
            "portfolio_id": DEFAULT_PORTFOLIO_ID,
            "metric": "drawdown",
            "operator": "lt",
            "threshold": -0.15,
            "active": True,
        },
    )
    assert created.status_code == 201, created.text
    rule = created.json()
    assert rule["portfolio_id"] == DEFAULT_PORTFOLIO_ID
    assert rule["metric"] == "drawdown"
    assert rule["operator"] == "lt"
    assert rule["threshold"] == -0.15
    assert rule["active"] is True
    rule_id = rule["id"]

    listed = client.get(f"/alerts/rules?portfolio_id={DEFAULT_PORTFOLIO_ID}")
    assert listed.status_code == 200
    assert any(r["id"] == rule_id for r in listed.json())

    other_rules = client.get("/alerts/rules?portfolio_id=other")
    assert other_rules.status_code == 200
    assert other_rules.json() == []

    factory = create_session_factory(engine)
    session = factory()
    holding_before = session.scalar(
        select(Holding).where(Holding.portfolio_id == DEFAULT_PORTFOLIO_ID)
    )
    assert holding_before is not None
    qty_before = float(holding_before.quantity)
    count_before = session.scalar(select(func.count()).select_from(Holding))

    events = AlertEvaluator(session).evaluate(DEFAULT_PORTFOLIO_ID)
    assert len(events) == 1
    assert events[0].rule_id == rule_id

    session.expire_all()
    holding_after = session.scalar(
        select(Holding).where(Holding.portfolio_id == DEFAULT_PORTFOLIO_ID)
    )
    assert holding_after is not None
    assert float(holding_after.quantity) == qty_before
    assert session.scalar(select(func.count()).select_from(Holding)) == count_before
    session.close()

    response = client.get(f"/alerts/events?portfolio_id={DEFAULT_PORTFOLIO_ID}")
    assert response.status_code == 200
    body = response.json()
    assert len(body) == 1
    assert body[0]["rule_id"] == rule_id
    assert body[0]["portfolio_id"] == DEFAULT_PORTFOLIO_ID
    assert body[0]["metric_value"] == pytest.approx(-0.25)
    assert "drawdown" in (body[0]["message"] or "")

    other_events = client.get("/alerts/events?portfolio_id=other")
    assert other_events.status_code == 200
    assert other_events.json() == []


@pytest.mark.integration
def test_alerts_unknown_portfolio_404(alerts_client) -> None:
    client, _engine = alerts_client
    assert client.get("/alerts/rules?portfolio_id=missing").status_code == 404
    assert client.get("/alerts/events?portfolio_id=missing").status_code == 404
    assert (
        client.post(
            "/alerts/rules",
            json={
                "portfolio_id": "missing",
                "metric": "sharpe",
                "operator": "lt",
                "threshold": 0.0,
            },
        ).status_code
        == 404
    )


def test_api_docs_include_alerts_routes() -> None:
    """Catalogo API allineato: docs/api.md lists alerts paths."""
    text = Path(__file__).resolve().parents[1].joinpath("docs", "api.md").read_text(
        encoding="utf-8"
    )
    assert "`/alerts/rules`" in text
    assert "`/alerts/events`" in text
    assert "notify" in text.lower() or "don" in text.lower()
    # No trade wording tied to alerts path as execution
    for line in text.splitlines():
        if "/alerts/" in line and line.startswith("|"):
            assert "trade" not in line.lower() or "don" in line.lower() or "not" in line.lower()
