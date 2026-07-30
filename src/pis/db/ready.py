"""Database readiness checks for application health endpoints."""

from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.engine import Engine

from pis.db.engine import create_db_engine, get_engine


def check_db_ready(engine: Engine | None = None, database_url: str | None = None) -> bool:
    """Return ``True`` if the database accepts connections and ``SELECT 1``.

    On connection/query failure returns ``False`` instead of raising, so callers
    (e.g. ``GET /health``) can report readiness without crashing.
    """
    owned_engine = False
    if engine is None:
        if database_url is not None:
            engine = create_db_engine(database_url)
            owned_engine = True
        else:
            engine = get_engine()

    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        return True
    except SQLAlchemyError:
        return False
    finally:
        if owned_engine:
            engine.dispose()
