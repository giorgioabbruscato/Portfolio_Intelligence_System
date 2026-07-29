"""FastAPI application entrypoint with lifespan (settings + engine)."""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.responses import JSONResponse
from sqlalchemy.engine import Engine

from pis.config import Settings, get_settings
from pis.db.engine import create_db_engine
from pis.db.ready import check_db_ready
from pis.api.routes_portfolio import router as portfolio_router
from pis.api.routes_market import router as market_router
from pis.api.routes_analytics import router as analytics_router
from pis.api.routes_advisor import router as advisor_router
from pis.api.routes_journal import router as journal_router
from pis.api.routes_decisions import router as decisions_router
from pis.api.routes_dashboard import router as dashboard_router


def create_app(
    *,
    settings: Settings | None = None,
    engine: Engine | None = None,
) -> FastAPI:
    """Application factory (testable with injected settings/engine)."""

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        resolved_settings = settings or get_settings()
        resolved_engine = engine or create_db_engine(resolved_settings.database_url)
        app.state.settings = resolved_settings
        app.state.engine = resolved_engine
        owns_engine = engine is None
        try:
            yield
        finally:
            if owns_engine:
                resolved_engine.dispose()

    app = FastAPI(title="Portfolio Intelligence System", lifespan=lifespan)

    @app.get("/")
    def root() -> dict[str, str]:
        return {"service": "pis", "status": "ok"}

    @app.get("/health")
    def health() -> JSONResponse:
        engine = getattr(app.state, "engine", None)
        ready = check_db_ready(engine=engine)
        body = {
            "status": "ok" if ready else "degraded",
            "database": "ready" if ready else "unavailable",
        }
        return JSONResponse(content=body, status_code=200 if ready else 503)

    app.include_router(portfolio_router)
    app.include_router(market_router)
    app.include_router(analytics_router)
    app.include_router(advisor_router)
    app.include_router(journal_router)
    app.include_router(decisions_router)
    app.include_router(dashboard_router)
    return app


def get_app() -> FastAPI:
    """Lazy default app instance for ASGI servers (`uvicorn pis.api.main:get_app`)."""
    return create_app()


# ASGI entry used by uvicorn: ``uvicorn pis.api.main:app``
app = create_app()
