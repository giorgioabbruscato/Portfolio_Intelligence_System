"""SQLAlchemy engine and session factory (sync MVP)."""

from collections.abc import Callable
from functools import lru_cache

from pgvector.psycopg2 import register_vector
from sqlalchemy import Engine, create_engine, event
from sqlalchemy.orm import Session, sessionmaker

from pis.config import Settings, get_settings


def _register_pgvector(dbapi_connection: object, _connection_record: object) -> None:
    """Register pgvector adapters on each new DBAPI connection."""
    register_vector(dbapi_connection)


def create_db_engine(database_url: str | None = None, **engine_kwargs: object) -> Engine:
    """Create a sync SQLAlchemy engine.

    If ``database_url`` is omitted, uses ``Settings.database_url`` from the environment.
    """
    url = database_url if database_url is not None else get_settings().database_url
    engine = create_engine(url, pool_pre_ping=True, **engine_kwargs)
    if url.startswith("postgresql"):
        event.listen(engine, "connect", _register_pgvector)
    return engine


def create_session_factory(engine: Engine) -> Callable[..., Session]:
    """Return a ``sessionmaker`` bound to ``engine``."""
    return sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)


@lru_cache(maxsize=1)
def get_engine() -> Engine:
    """Process-wide default engine from current settings."""
    return create_db_engine()


@lru_cache(maxsize=1)
def get_session_factory() -> sessionmaker[Session]:
    """Process-wide default session factory bound to ``get_engine()``."""
    return create_session_factory(get_engine())


def configure_engine(settings: Settings | None = None) -> Engine:
    """(Re)configure the cached default engine from settings and return it."""
    get_engine.cache_clear()
    get_session_factory.cache_clear()
    if settings is not None:
        return create_db_engine(settings.database_url)
    return get_engine()
