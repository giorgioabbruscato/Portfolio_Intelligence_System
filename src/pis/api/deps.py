"""FastAPI dependencies."""

from __future__ import annotations

from collections.abc import Generator

from fastapi import Request
from sqlalchemy.orm import Session, sessionmaker

from pis.db.engine import create_session_factory


def get_db_session(request: Request) -> Generator[Session, None, None]:
    """Yield a session bound to the app lifespan engine."""
    engine = request.app.state.engine
    factory: sessionmaker[Session] = create_session_factory(engine)
    session = factory()
    try:
        yield session
    finally:
        session.close()
