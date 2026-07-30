"""Integration tests for TimescaleDB hypertable conversion."""

import pytest
from sqlalchemy import text

from pis.db.engine import create_db_engine
from pis.db.hypertables import create_market_prices_hypertable, is_hypertable
from pis.models.asset import Asset
from pis.models.base import Base
from pis.models.market_price import MarketPrice


@pytest.fixture
def hypertable_engine():
    engine = create_db_engine()
    with engine.begin() as conn:
        conn.execute(text("DROP TABLE IF EXISTS market_prices CASCADE"))
        conn.execute(text("DROP TABLE IF EXISTS assets CASCADE"))
    Base.metadata.create_all(engine, tables=[Asset.__table__, MarketPrice.__table__])
    try:
        yield engine
    finally:
        with engine.begin() as conn:
            conn.execute(text("DROP TABLE IF EXISTS market_prices CASCADE"))
            conn.execute(text("DROP TABLE IF EXISTS assets CASCADE"))
        engine.dispose()


@pytest.mark.integration
def test_market_prices_becomes_hypertable(hypertable_engine) -> None:
    with hypertable_engine.begin() as conn:
        assert is_hypertable(conn) is False
        create_market_prices_hypertable(conn)
        assert is_hypertable(conn) is True

        catalog = conn.execute(
            text(
                "SELECT hypertable_name, num_dimensions "
                "FROM timescaledb_information.hypertables "
                "WHERE hypertable_name = 'market_prices'"
            )
        ).one()
        assert catalog.hypertable_name == "market_prices"
        assert catalog.num_dimensions >= 1
