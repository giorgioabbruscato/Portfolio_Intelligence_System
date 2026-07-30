"""FastAPI dependencies."""

from __future__ import annotations

import secrets
from collections.abc import Generator

from fastapi import Header, HTTPException, Request, status
from sqlalchemy.orm import Session, sessionmaker

from pis.config import Settings, get_settings
from pis.db.engine import create_session_factory
from pis.models.portfolio import Portfolio

API_KEY_HEADER = "X-API-Key"


def require_portfolio(session: Session, portfolio_id: str) -> Portfolio:
    """Return the portfolio row or raise 404 when ``portfolio_id`` is unknown."""
    portfolio = session.get(Portfolio, portfolio_id)
    if portfolio is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="portfolio not found",
        )
    return portfolio


def _app_settings(request: Request) -> Settings:
    """Prefer lifespan-injected settings; fall back to env."""
    settings = getattr(request.app.state, "settings", None)
    if isinstance(settings, Settings):
        return settings
    return get_settings()


def require_api_key(
    request: Request,
    x_api_key: str | None = Header(default=None, alias=API_KEY_HEADER),
) -> None:
    """Enforce ``X-API-Key`` on write/advise when ``PIS_API_KEY`` is configured.

    When ``pis_api_key`` is empty/unset, auth is disabled (local/dev/tests).
    ``GET /health`` and other read routes must not depend on this.
    """
    expected = (_app_settings(request).pis_api_key or "").strip()
    if not expected:
        return
    provided = (x_api_key or "").strip()
    if not provided or not secrets.compare_digest(provided, expected):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or missing API key",
            headers={"WWW-Authenticate": API_KEY_HEADER},
        )


def get_db_session(request: Request) -> Generator[Session, None, None]:
    """Yield a session bound to the app lifespan engine."""
    engine = request.app.state.engine
    factory: sessionmaker[Session] = create_session_factory(engine)
    session = factory()
    try:
        yield session
    finally:
        session.close()
