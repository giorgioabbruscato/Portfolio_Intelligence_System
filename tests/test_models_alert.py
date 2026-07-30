"""Integration tests for AlertRule + AlertEvent ORM models (§25)."""

from decimal import Decimal

import pytest
from sqlalchemy import select

from pis.db.engine import create_db_engine, create_session_factory
from pis.models.alert_event import AlertEvent
from pis.models.alert_rule import AlertRule
from pis.models.base import Base
from pis.models.enums import AlertMetric, AlertOperator
from pis.models.portfolio import DEFAULT_PORTFOLIO_ID, Portfolio
from pis.models.audit_log import AuditLog
from pis.models.user import User


@pytest.fixture
def alert_session():
    engine = create_db_engine()
    Base.metadata.create_all(
        engine,
        tables=[User.__table__, Portfolio.__table__, AlertRule.__table__, AlertEvent.__table__],
    )
    factory = create_session_factory(engine)
    session = factory()
    session.add(
        Portfolio(
            id=DEFAULT_PORTFOLIO_ID,
            name="Default",
            base_currency="EUR",
            cash_balance=Decimal("0"),
        )
    )
    session.commit()
    try:
        yield session
        session.rollback()
    finally:
        session.close()
        AlertEvent.__table__.drop(engine, checkfirst=True)
        AlertRule.__table__.drop(engine, checkfirst=True)
        Portfolio.__table__.drop(engine, checkfirst=True)
        AuditLog.__table__.drop(engine, checkfirst=True)
        User.__table__.drop(engine, checkfirst=True)
        engine.dispose()


@pytest.mark.integration
def test_alert_rule_crud_round_trip(alert_session) -> None:
    rule = AlertRule(
        portfolio_id=DEFAULT_PORTFOLIO_ID,
        metric=AlertMetric.DRAWDOWN,
        operator=AlertOperator.GT,
        threshold=0.15,
        active=True,
    )
    alert_session.add(rule)
    alert_session.commit()

    loaded = alert_session.scalar(
        select(AlertRule).where(AlertRule.id == rule.id)
    )
    assert loaded is not None
    assert loaded.portfolio_id == "default"
    assert loaded.metric is AlertMetric.DRAWDOWN
    assert loaded.operator is AlertOperator.GT
    assert loaded.threshold == pytest.approx(0.15)
    assert loaded.active is True
    assert loaded.created_at is not None

    loaded.active = False
    loaded.threshold = 0.20
    alert_session.commit()

    updated = alert_session.scalar(
        select(AlertRule).where(AlertRule.id == rule.id)
    )
    assert updated is not None
    assert updated.active is False
    assert updated.threshold == pytest.approx(0.20)

    alert_session.delete(updated)
    alert_session.commit()
    assert (
        alert_session.scalar(select(AlertRule).where(AlertRule.id == rule.id))
        is None
    )


@pytest.mark.integration
def test_alert_event_insert_linked_to_rule(alert_session) -> None:
    rule = AlertRule(
        portfolio_id=DEFAULT_PORTFOLIO_ID,
        metric=AlertMetric.CASH_MIN,
        operator=AlertOperator.LT,
        threshold=1000.0,
        active=True,
    )
    alert_session.add(rule)
    alert_session.commit()

    event = AlertEvent(
        rule_id=rule.id,
        portfolio_id=DEFAULT_PORTFOLIO_ID,
        metric_value=250.0,
        message="cash below minimum",
        details_json={"cash_balance": 250.0},
    )
    alert_session.add(event)
    alert_session.commit()

    loaded = alert_session.scalar(
        select(AlertEvent).where(AlertEvent.id == event.id)
    )
    assert loaded is not None
    assert loaded.rule_id == rule.id
    assert loaded.portfolio_id == "default"
    assert loaded.metric_value == pytest.approx(250.0)
    assert loaded.message == "cash below minimum"
    assert loaded.details_json == {"cash_balance": 250.0}
    assert loaded.triggered_at is not None
    assert loaded.rule.metric is AlertMetric.CASH_MIN
