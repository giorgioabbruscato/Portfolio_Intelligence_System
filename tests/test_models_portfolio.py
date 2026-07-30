"""Integration tests for Portfolio ORM model."""

from decimal import Decimal

import pytest
from sqlalchemy import select, text

from pis.db.engine import create_db_engine, create_session_factory
from pis.models.base import Base
from pis.models.portfolio import DEFAULT_PORTFOLIO_ID, Portfolio
from pis.models.user import User


@pytest.fixture
def portfolio_session():
    engine = create_db_engine()
    with engine.begin() as conn:
        conn.execute(text("DROP TABLE IF EXISTS portfolios CASCADE"))
        conn.execute(text("DROP TABLE IF EXISTS audit_log CASCADE"))
        conn.execute(text("DROP TABLE IF EXISTS users CASCADE"))
    Base.metadata.create_all(engine, tables=[User.__table__, Portfolio.__table__])
    factory = create_session_factory(engine)
    session = factory()
    try:
        yield session
        session.rollback()
    finally:
        session.close()
        with engine.begin() as conn:
            conn.execute(text("DROP TABLE IF EXISTS portfolios CASCADE"))
            conn.execute(text("DROP TABLE IF EXISTS audit_log CASCADE"))
            conn.execute(text("DROP TABLE IF EXISTS users CASCADE"))
        engine.dispose()


@pytest.mark.integration
def test_portfolio_crud_round_trip_by_id_and_name(portfolio_session) -> None:
    portfolio = Portfolio(
        id=DEFAULT_PORTFOLIO_ID,
        name="Default",
        base_currency="EUR",
        cash_balance=Decimal("1000.50"),
    )
    portfolio_session.add(portfolio)
    portfolio_session.commit()

    by_id = portfolio_session.scalar(
        select(Portfolio).where(Portfolio.id == DEFAULT_PORTFOLIO_ID)
    )
    assert by_id is not None
    assert by_id.id == "default"
    assert by_id.name == "Default"
    assert by_id.base_currency == "EUR"
    assert by_id.cash_balance == Decimal("1000.500000")
    assert by_id.created_at is not None

    by_name = portfolio_session.scalar(
        select(Portfolio).where(Portfolio.name == "Default")
    )
    assert by_name is not None
    assert by_name.id == by_id.id
