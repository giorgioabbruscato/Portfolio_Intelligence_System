"""Reusable database session helpers."""

from collections.abc import Generator, Iterator
from contextlib import contextmanager

from sqlalchemy.orm import Session, sessionmaker

from pis.db.engine import get_session_factory


@contextmanager
def get_session(
    session_factory: sessionmaker[Session] | None = None,
) -> Iterator[Session]:
    """Yield a SQLAlchemy session and always close it afterward.

    Suitable as a FastAPI dependency (generator) or a plain ``with`` block.
    """
    factory = session_factory or get_session_factory()
    session = factory()
    try:
        yield session
    finally:
        session.close()


def session_dependency() -> Generator[Session, None, None]:
    """FastAPI-style dependency that yields a closed-after-request session."""
    with get_session() as session:
        yield session
