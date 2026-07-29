"""Integration tests for MetricsSnapshot ORM model."""

from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import desc, select

from pis.db.engine import create_db_engine, create_session_factory
from pis.models.base import Base
from pis.models.metrics_snapshot import MetricsSnapshot


@pytest.fixture
def metrics_session():
    engine = create_db_engine()
    Base.metadata.create_all(engine, tables=[MetricsSnapshot.__table__])
    factory = create_session_factory(engine)
    session = factory()
    try:
        yield session
        session.rollback()
    finally:
        session.close()
        MetricsSnapshot.__table__.drop(engine, checkfirst=True)
        engine.dispose()


@pytest.mark.integration
def test_metrics_snapshot_insert_and_latest_by_portfolio(metrics_session) -> None:
    portfolio_id = "default"
    t0 = datetime(2024, 3, 1, 12, 0, tzinfo=UTC)
    metrics_session.add_all(
        [
            MetricsSnapshot(
                time=t0,
                portfolio_id=portfolio_id,
                sharpe=0.8,
                drawdown=-0.05,
                exposures_json={"AAPL": 0.4, "VWCE": 0.6},
            ),
            MetricsSnapshot(
                time=t0 + timedelta(days=1),
                portfolio_id=portfolio_id,
                sharpe=1.1,
                drawdown=-0.03,
                exposures_json={"AAPL": 0.35, "VWCE": 0.65},
            ),
            MetricsSnapshot(
                time=t0 + timedelta(days=1),
                portfolio_id="other",
                sharpe=0.5,
                drawdown=-0.1,
                exposures_json={"CASH": 1.0},
            ),
        ]
    )
    metrics_session.commit()

    latest = metrics_session.scalar(
        select(MetricsSnapshot)
        .where(MetricsSnapshot.portfolio_id == portfolio_id)
        .order_by(desc(MetricsSnapshot.time))
        .limit(1)
    )
    assert latest is not None
    assert latest.portfolio_id == portfolio_id
    assert latest.sharpe == pytest.approx(1.1)
    assert latest.drawdown == pytest.approx(-0.03)
    assert latest.exposures_json == {"AAPL": 0.35, "VWCE": 0.65}
    assert latest.time == t0 + timedelta(days=1)
