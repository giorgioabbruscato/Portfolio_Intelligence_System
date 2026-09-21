"""FastAPI application entrypoint with lifespan (settings + engine)."""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy.engine import Engine

from pis.config import (
    Settings,
    get_settings,
    openapi_docs_enabled,
    validate_auth_settings,
)
from pis.db.engine import create_db_engine
from pis.db.ready import check_db_ready
from pis.api.rate_limit import RateLimitMiddleware, SlidingWindowCounter
from pis.api.security_headers import SecurityHeadersMiddleware
from pis.api.routes_portfolio import router as portfolio_router
from pis.api.routes_market import router as market_router
from pis.api.routes_analytics import router as analytics_router
from pis.api.routes_advisor import router as advisor_router
from pis.api.routes_journal import router as journal_router
from pis.api.routes_decisions import router as decisions_router
from pis.api.routes_alerts import router as alerts_router
from pis.api.routes_export import router as export_router
from pis.api.routes_brokers import router as brokers_router
from pis.api.routes_dashboard import router as dashboard_router
from pis.api.spa import mount_frontend_spa, resolve_frontend_dist


def _cors_origin_list(raw: str) -> list[str]:
    return [part.strip() for part in raw.split(",") if part.strip()]


# §32.2: explicit CORS allowlists (origins still come from Settings.cors_origins).
# SPA uses GET/POST/PATCH/DELETE plus Accept / Content-Type / X-API-Key.
# OPTIONS is listed so preflight is covered; HEAD for benign probes.
CORS_ALLOW_METHODS: tuple[str, ...] = (
    "GET",
    "HEAD",
    "POST",
    "PUT",
    "PATCH",
    "DELETE",
    "OPTIONS",
)
CORS_ALLOW_HEADERS: tuple[str, ...] = (
    "Accept",
    "Content-Type",
    "X-API-Key",
)


def create_app(
    *,
    settings: Settings | None = None,
    engine: Engine | None = None,
    frontend_dist: Path | None = None,
) -> FastAPI:
    """Application factory (testable with injected settings/engine).

    ``frontend_dist`` overrides ``settings.frontend_dist_dir`` when provided
    (used by tests). SPA is mounted only when ``settings.serve_frontend`` is
    true and a dist directory with ``index.html`` is found.
    """

    resolved_settings = settings or get_settings()
    # §32.1: fail-closed production — refuse start if API key empty without
    # explicit PIS_ALLOW_OPEN_API (dev/test defaults stay open).
    validate_auth_settings(resolved_settings)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        resolved_engine = engine or create_db_engine(resolved_settings.database_url)
        app.state.settings = resolved_settings
        app.state.engine = resolved_engine
        owns_engine = engine is None
        try:
            yield
        finally:
            if owns_engine:
                resolved_engine.dispose()

    # §32.2: production profile does not mount Swagger/ReDoc/OpenAPI JSON
    # unless PIS_EXPOSE_OPENAPI=true. Disabled routes return 404.
    docs_on = openapi_docs_enabled(resolved_settings)
    app = FastAPI(
        title="Portfolio Intelligence System",
        lifespan=lifespan,
        docs_url="/docs" if docs_on else None,
        redoc_url="/redoc" if docs_on else None,
        openapi_url="/openapi.json" if docs_on else None,
    )

    # §32.2: security headers on every response (CSP, nosniff, referrer, frame deny).
    # Added first so it runs outermost after later middlewares (Starlette reverse order).
    app.add_middleware(SecurityHeadersMiddleware)

    cors_origins = _cors_origin_list(resolved_settings.cors_origins)
    if cors_origins:
        app.add_middleware(
            CORSMiddleware,
            allow_origins=cors_origins,
            allow_credentials=True,
            allow_methods=list(CORS_ALLOW_METHODS),
            allow_headers=list(CORS_ALLOW_HEADERS),
        )

    # §30: write/advise rate limit (POST/PUT/PATCH/DELETE). 0 = off. /health excluded.
    if resolved_settings.rate_limit_requests > 0:
        app.add_middleware(
            RateLimitMiddleware,
            counter=SlidingWindowCounter(
                max_requests=resolved_settings.rate_limit_requests,
                window_seconds=float(resolved_settings.rate_limit_window_seconds),
            ),
        )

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
    app.include_router(alerts_router)
    app.include_router(export_router)
    app.include_router(brokers_router)
    app.include_router(dashboard_router)

    # Mount SPA last so /health and API routers keep priority for their paths.
    if resolved_settings.serve_frontend:
        if frontend_dist is not None:
            candidate = Path(frontend_dist)
            dist = (
                candidate
                if candidate.is_dir() and (candidate / "index.html").is_file()
                else None
            )
        else:
            dist = resolve_frontend_dist(resolved_settings.frontend_dist_dir)
        if dist is not None:
            mount_frontend_spa(app, dist)

    return app


def get_app() -> FastAPI:
    """Lazy default app instance for ASGI servers (`uvicorn pis.api.main:get_app`)."""
    return create_app()


# ASGI entry used by uvicorn: ``uvicorn pis.api.main:app``
app = create_app()
