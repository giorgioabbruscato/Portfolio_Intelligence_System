"""Tests for session context manager lifecycle."""

from sqlalchemy import text
from sqlalchemy.orm import Session, sessionmaker

from pis.db.engine import create_db_engine
from pis.db.session import get_session


class _TrackingSession(Session):
    """Session that records whether ``close()`` was called."""

    def __init__(self, *args: object, **kwargs: object) -> None:
        super().__init__(*args, **kwargs)
        self.was_closed = False

    def close(self) -> None:
        self.was_closed = True
        super().close()


def test_get_session_closes_after_with() -> None:
    engine = create_db_engine("sqlite:///:memory:")
    factory = sessionmaker(
        bind=engine,
        class_=_TrackingSession,
        autoflush=False,
        autocommit=False,
    )

    with get_session(session_factory=factory) as session:
        assert session.execute(text("SELECT 1")).scalar_one() == 1
        assert not session.was_closed

    assert session.was_closed
    engine.dispose()
