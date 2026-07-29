"""Integration tests for SQLAlchemy engine / session factory."""

import pytest
from sqlalchemy import text

from pis.db.engine import create_db_engine, create_session_factory


@pytest.mark.integration
def test_engine_opens_connection_and_select_1() -> None:
    engine = create_db_engine()
    SessionLocal = create_session_factory(engine)

    with SessionLocal() as session:
        result = session.execute(text("SELECT 1")).scalar_one()

    assert result == 1
    engine.dispose()
