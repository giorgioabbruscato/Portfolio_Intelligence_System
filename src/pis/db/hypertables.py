"""TimescaleDB hypertable helpers."""

from sqlalchemy import text
from sqlalchemy.engine import Connection, Engine
from sqlalchemy.orm import Session

MARKET_PRICES_HYPERTABLE = "market_prices"


def _get_connection(connection: Engine | Session | Connection) -> Connection:
    if isinstance(connection, Session):
        return connection.connection()
    if isinstance(connection, Engine):
        raise TypeError("Pass a Connection (e.g. from engine.begin()), not an Engine")
    return connection


def create_market_prices_hypertable(connection: Engine | Session | Connection) -> None:
    """Convert ``market_prices`` into a TimescaleDB hypertable on ``time``.

    Idempotent via ``if_not_exists => TRUE``. The table must already exist.
    Callers should provide a transactional ``Connection`` or ``Session``.
    """
    conn = _get_connection(connection)
    conn.execute(
        text(
            "SELECT create_hypertable("
            "'market_prices', 'time', if_not_exists => TRUE"
            ")"
        )
    )
    if isinstance(connection, Session):
        connection.commit()


def is_hypertable(
    connection: Engine | Session | Connection,
    table_name: str = MARKET_PRICES_HYPERTABLE,
) -> bool:
    """Return True if ``table_name`` is registered as a TimescaleDB hypertable."""
    conn = _get_connection(connection)
    result = conn.execute(
        text(
            "SELECT 1 FROM timescaledb_information.hypertables "
            "WHERE hypertable_name = :table_name"
        ),
        {"table_name": table_name},
    ).scalar()
    return result is not None
