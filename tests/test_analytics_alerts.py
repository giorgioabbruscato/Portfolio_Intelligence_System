"""AlertEvaluator: pure-Python threshold checks (notify, don't trade)."""

from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path

import pytest
from sqlalchemy import select, text

from pis.agents.analytics.alerts import (
    AlertEvaluator,
    compare_threshold,
    resolve_metric_observation,
)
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

ROOT = Path(__file__).resolve().parents[1]


def _snapshot(
    *,
    drawdown: float | None = -0.12,
    sharpe: float | None = 1.2,
    by_sector: dict[str, float] | None = None,
    by_asset: dict[str, float] | None = None,
) -> MetricsSnapshot:
    exposures = {
        "by_asset": by_asset
        or {"AAPL": 0.55, "CASH": 0.05, "VWCE": 0.40},
        "by_sector": by_sector
        or {"Technology": 0.55, "Global Equity": 0.40, "Cash": 0.05},
    }
    return MetricsSnapshot(
        time=datetime(2024, 6, 1, tzinfo=UTC),
        portfolio_id=DEFAULT_PORTFOLIO_ID,
        sharpe=sharpe,
        drawdown=drawdown,
        exposures_json=exposures,
        hhi=0.5,
        beta=None,
        extended_json={},
    )


@pytest.mark.parametrize(
    ("operator", "value", "threshold", "expected"),
    [
        (AlertOperator.LT, 0.2, 0.5, True),
        (AlertOperator.LT, 0.5, 0.5, False),
        (AlertOperator.LTE, 0.5, 0.5, True),
        (AlertOperator.GT, 0.6, 0.5, True),
        (AlertOperator.GTE, 0.5, 0.5, True),
        (AlertOperator.EQ, 0.5, 0.5, True),
        (AlertOperator.EQ, 0.5, 0.5000001, False),
    ],
)
def test_compare_threshold(
    operator: AlertOperator,
    value: float,
    threshold: float,
    expected: bool,
) -> None:
    assert compare_threshold(operator, value, threshold) is expected


def test_resolve_drawdown_sector_max_cash_min() -> None:
    snap = _snapshot(drawdown=-0.18, by_sector={"Tech": 0.7, "Cash": 0.3})

    dd = resolve_metric_observation(
        AlertMetric.DRAWDOWN, snap, cash_balance=250.0
    )
    assert dd is not None
    assert dd.value == pytest.approx(-0.18)

    sector = resolve_metric_observation(
        AlertMetric.SECTOR_WEIGHT_MAX, snap, cash_balance=250.0
    )
    assert sector is not None
    assert sector.value == pytest.approx(0.7)
    assert sector.details["sector"] == "Tech"

    cash = resolve_metric_observation(
        AlertMetric.CASH_MIN, snap, cash_balance=250.0
    )
    assert cash is not None
    assert cash.value == pytest.approx(250.0)
    assert cash.details["cash_weight"] == pytest.approx(0.05)

    missing = resolve_metric_observation(
        AlertMetric.DRAWDOWN,
        _snapshot(drawdown=None),
        cash_balance=0.0,
    )
    assert missing is None


@pytest.fixture
def alert_eval_session():
    engine = create_db_engine()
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
    session.add(
        Portfolio(
            id=DEFAULT_PORTFOLIO_ID,
            name="Default",
            base_currency="EUR",
            cash_balance=Decimal("250"),
        )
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
    session.commit()
    try:
        yield session
        session.rollback()
    finally:
        session.close()
        with engine.begin() as conn:
            for table in reversed(tables):
                conn.execute(text(f"DROP TABLE IF EXISTS {table.name} CASCADE"))
        engine.dispose()


@pytest.mark.integration
def test_evaluate_creates_event_above_threshold_not_below(
    alert_eval_session,
) -> None:
    snap = _snapshot(
        drawdown=-0.20,
        by_sector={"Technology": 0.62, "Cash": 0.38},
        by_asset={"AAPL": 0.62, "CASH": 0.38},
    )
    alert_eval_session.add(snap)
    alert_eval_session.add_all(
        [
            AlertRule(
                portfolio_id=DEFAULT_PORTFOLIO_ID,
                metric=AlertMetric.DRAWDOWN,
                operator=AlertOperator.LT,
                threshold=-0.15,
                active=True,
            ),
            AlertRule(
                portfolio_id=DEFAULT_PORTFOLIO_ID,
                metric=AlertMetric.DRAWDOWN,
                operator=AlertOperator.LT,
                threshold=-0.50,
                active=True,
            ),
            AlertRule(
                portfolio_id=DEFAULT_PORTFOLIO_ID,
                metric=AlertMetric.SECTOR_WEIGHT_MAX,
                operator=AlertOperator.GT,
                threshold=0.50,
                active=True,
            ),
            AlertRule(
                portfolio_id=DEFAULT_PORTFOLIO_ID,
                metric=AlertMetric.SECTOR_WEIGHT_MAX,
                operator=AlertOperator.GT,
                threshold=0.90,
                active=True,
            ),
            AlertRule(
                portfolio_id=DEFAULT_PORTFOLIO_ID,
                metric=AlertMetric.CASH_MIN,
                operator=AlertOperator.LT,
                threshold=1000.0,
                active=True,
            ),
            AlertRule(
                portfolio_id=DEFAULT_PORTFOLIO_ID,
                metric=AlertMetric.CASH_MIN,
                operator=AlertOperator.LT,
                threshold=100.0,
                active=True,
            ),
            AlertRule(
                portfolio_id=DEFAULT_PORTFOLIO_ID,
                metric=AlertMetric.CASH_MIN,
                operator=AlertOperator.LT,
                threshold=50.0,
                active=False,
            ),
        ]
    )
    alert_eval_session.commit()

    holding_before = alert_eval_session.scalar(
        select(Holding).where(Holding.portfolio_id == DEFAULT_PORTFOLIO_ID)
    )
    assert holding_before is not None
    qty_before = float(holding_before.quantity)

    events = AlertEvaluator(alert_eval_session).evaluate(
        DEFAULT_PORTFOLIO_ID, snapshot=snap
    )

    assert len(events) == 3
    metrics_fired = {e.rule.metric for e in events}
    assert metrics_fired == {
        AlertMetric.DRAWDOWN,
        AlertMetric.SECTOR_WEIGHT_MAX,
        AlertMetric.CASH_MIN,
    }

    stored = list(alert_eval_session.scalars(select(AlertEvent)).all())
    assert len(stored) == 3

    holding_after = alert_eval_session.scalar(
        select(Holding).where(Holding.portfolio_id == DEFAULT_PORTFOLIO_ID)
    )
    assert holding_after is not None
    assert float(holding_after.quantity) == qty_before


@pytest.mark.integration
def test_evaluate_no_event_when_snapshot_within_thresholds(
    alert_eval_session,
) -> None:
    snap = _snapshot(
        drawdown=-0.05,
        by_sector={"Technology": 0.40, "Cash": 0.60},
        by_asset={"AAPL": 0.40, "CASH": 0.60},
    )
    alert_eval_session.add(snap)
    portfolio = alert_eval_session.get(Portfolio, DEFAULT_PORTFOLIO_ID)
    assert portfolio is not None
    portfolio.cash_balance = Decimal("1500")
    alert_eval_session.add_all(
        [
            AlertRule(
                portfolio_id=DEFAULT_PORTFOLIO_ID,
                metric=AlertMetric.DRAWDOWN,
                operator=AlertOperator.LT,
                threshold=-0.15,
                active=True,
            ),
            AlertRule(
                portfolio_id=DEFAULT_PORTFOLIO_ID,
                metric=AlertMetric.SECTOR_WEIGHT_MAX,
                operator=AlertOperator.GT,
                threshold=0.80,
                active=True,
            ),
            AlertRule(
                portfolio_id=DEFAULT_PORTFOLIO_ID,
                metric=AlertMetric.CASH_MIN,
                operator=AlertOperator.LT,
                threshold=1000.0,
                active=True,
            ),
        ]
    )
    alert_eval_session.commit()

    events = AlertEvaluator(alert_eval_session).evaluate(
        DEFAULT_PORTFOLIO_ID, snapshot=snap
    )
    assert events == []
    assert alert_eval_session.scalars(select(AlertEvent)).first() is None


def test_docs_describe_alert_evaluator_notify_dont_trade() -> None:
    agents = (ROOT / "docs" / "agents.md").read_text(encoding="utf-8")
    architecture = (ROOT / "docs" / "architecture.md").read_text(encoding="utf-8")

    assert "AlertEvaluator" in agents
    assert "alerts.py" in agents
    assert "notify" in agents.lower()
    assert "don't trade" in agents.lower() or "do not" in agents.lower()
    assert "AlertEvaluator" in architecture or "alert evaluator" in architecture.lower()
    assert "notify" in architecture.lower()
    assert "holdings" in architecture.lower()
