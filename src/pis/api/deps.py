"""FastAPI dependencies."""

from __future__ import annotations

import secrets
from collections.abc import Generator

from fastapi import Depends, Header, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from pis.config import Settings, get_settings, open_api_allowed
from pis.db.engine import create_session_factory
from pis.models.portfolio import Portfolio
from pis.models.user import User, hash_api_key

API_KEY_HEADER = "X-API-Key"


def resolve_user_by_api_key(session: Session, raw_key: str | None) -> User | None:
    """Look up a ``User`` by SHA-256 of the provided API key, or ``None``."""
    provided = (raw_key or "").strip()
    if not provided:
        return None
    digest = hash_api_key(provided)
    return session.scalar(select(User).where(User.api_key_hash == digest))


def require_portfolio(
    session: Session,
    portfolio_id: str,
    *,
    owner: User | None = None,
) -> Portfolio:
    """Return the portfolio row or raise 404 when missing / not owned.

    When ``owner`` is set (multi-user key resolved), portfolios owned by another
    user are treated as not found (404) so existence is not leaked. Unowned
    rows (``owner_user_id IS NULL``, e.g. seeded ``default``) remain visible
    for single-tenant / legacy compatibility.
    """
    portfolio = session.get(Portfolio, portfolio_id)
    if portfolio is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="portfolio not found",
        )
    if owner is not None and portfolio.owner_user_id is not None:
        if portfolio.owner_user_id != owner.id:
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


def get_db_session(request: Request) -> Generator[Session, None, None]:
    """Yield a session bound to the app lifespan engine."""
    engine = request.app.state.engine
    factory: sessionmaker[Session] = create_session_factory(engine)
    session = factory()
    try:
        yield session
    finally:
        session.close()


def require_api_key(
    request: Request,
    session: Session = Depends(get_db_session),
    x_api_key: str | None = Header(default=None, alias=API_KEY_HEADER),
) -> None:
    """Enforce ``X-API-Key`` when ``PIS_API_KEY`` is set.

    Covers write/advise/confirm/import and sensitive GETs (holdings, export,
    metrics, journal search, alerts). When ``pis_api_key`` is empty/unset, the
    global gate is off for local/dev/tests. In ``PIS_ENV=production`` with an
    empty key and ``PIS_ALLOW_OPEN_API`` false, gated routes fail closed
    (503) — ``create_app`` also refuses to start in that case.
    When the key is set, the header must match the global key. If
    ``pis_multi_user`` is on, a key that resolves to a ``User`` via
    ``users.api_key_hash`` is also accepted.
    ``GET /health`` and SPA static mounts must not depend on this.
    """
    settings = _app_settings(request)
    expected = (settings.pis_api_key or "").strip()
    if not expected:
        if open_api_allowed(settings):
            return
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=(
                "API auth misconfigured: PIS_ENV=production requires a "
                "non-empty PIS_API_KEY (or PIS_ALLOW_OPEN_API=true)"
            ),
        )
    provided = (x_api_key or "").strip()
    if not provided:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or missing API key",
            headers={"WWW-Authenticate": API_KEY_HEADER},
        )
    if secrets.compare_digest(provided, expected):
        return
    if settings.pis_multi_user and resolve_user_by_api_key(session, provided) is not None:
        return
    raise HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Invalid or missing API key",
        headers={"WWW-Authenticate": API_KEY_HEADER},
    )


def get_current_user(
    request: Request,
    session: Session = Depends(get_db_session),
    x_api_key: str | None = Header(default=None, alias=API_KEY_HEADER),
) -> User | None:
    """Resolve optional multi-user identity from ``X-API-Key`` (hash lookup).

    Returns ``None`` when ``pis_multi_user`` is off (single-tenant), or when the
    header is missing/empty or does not match any ``users.api_key_hash``.
    """
    if not _app_settings(request).pis_multi_user:
        return None
    return resolve_user_by_api_key(session, x_api_key)
