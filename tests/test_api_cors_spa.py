"""CORS (Vite) + SPA StaticFiles mount (§17.0)."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import MagicMock, patch

from fastapi.testclient import TestClient

from pis.api.main import CORS_ALLOW_HEADERS, CORS_ALLOW_METHODS, create_app
from pis.api.spa import SPA_MOUNT_PATH
from pis.config import Settings

VITE_ORIGIN = "http://127.0.0.1:5173"

REQUIRED_API_PATHS = {
    "/",
    "/health",
    "/assets",
    "/holdings",
    "/market/fetch",
    "/analytics/metrics/{portfolio_id}",
    "/advisor/advise",
    "/decisions",
    "/decisions/confirm",
    "/journal/search",
    "/dashboard",
}


def _settings(**kwargs: object) -> Settings:
    base = {
        "database_url": "postgresql+psycopg2://pis:pis@localhost:5433/pis",
        "serve_frontend": False,
        "_env_file": None,
    }
    base.update(kwargs)
    return Settings(**base)  # type: ignore[arg-type]


def _write_fake_dist(root: Path) -> Path:
    dist = root / "dist"
    assets = dist / "assets"
    assets.mkdir(parents=True)
    (dist / "index.html").write_text(
        "<!doctype html><html><body><div id='root'>PIS SPA</div>"
        "<script type='module' src='/app/assets/app.js'></script></body></html>",
        encoding="utf-8",
    )
    (assets / "app.js").write_text("console.log('pis-spa');", encoding="utf-8")
    return dist


def test_options_cors_allows_vite_origin() -> None:
    app = create_app(settings=_settings(), engine=MagicMock())
    with TestClient(app) as client:
        response = client.options(
            "/health",
            headers={
                "Origin": VITE_ORIGIN,
                "Access-Control-Request-Method": "GET",
            },
        )
    assert response.status_code == 200
    assert response.headers.get("access-control-allow-origin") == VITE_ORIGIN


def test_options_cors_vite_preflight_allows_spa_method_and_headers() -> None:
    """Vite SPA preflight: POST + Content-Type + X-API-Key (not wildcards)."""
    app = create_app(settings=_settings(), engine=MagicMock())
    with TestClient(app) as client:
        response = client.options(
            "/advisor/advise",
            headers={
                "Origin": VITE_ORIGIN,
                "Access-Control-Request-Method": "POST",
                "Access-Control-Request-Headers": "content-type,x-api-key,accept",
            },
        )
    assert response.status_code == 200
    assert response.headers.get("access-control-allow-origin") == VITE_ORIGIN
    allowed_methods = {
        part.strip().upper()
        for part in (response.headers.get("access-control-allow-methods") or "").split(",")
        if part.strip()
    }
    assert "*" not in allowed_methods
    assert {"GET", "POST", "PATCH", "DELETE"}.issubset(allowed_methods)
    allowed_headers = {
        part.strip().lower()
        for part in (response.headers.get("access-control-allow-headers") or "").split(",")
        if part.strip()
    }
    assert "*" not in allowed_headers
    assert {"content-type", "x-api-key", "accept"}.issubset(allowed_headers)


def test_cors_methods_and_headers_are_explicit_allowlists() -> None:
    from starlette.middleware.cors import CORSMiddleware

    app = create_app(settings=_settings(), engine=MagicMock())
    cors_kwargs = None
    for mw in app.user_middleware:
        if mw.cls is CORSMiddleware:
            cors_kwargs = mw.kwargs
            break
    assert cors_kwargs is not None
    methods = list(cors_kwargs["allow_methods"])
    headers = list(cors_kwargs["allow_headers"])
    assert methods == list(CORS_ALLOW_METHODS)
    assert headers == list(CORS_ALLOW_HEADERS)
    assert "*" not in methods
    assert "*" not in headers
    # Literal Verifica: source must not pass wildcard lists to CORSMiddleware.
    main_src = Path(__file__).resolve().parents[1] / "src" / "pis" / "api" / "main.py"
    text = main_src.read_text(encoding="utf-8")
    assert 'allow_methods=["*"]' not in text
    assert "allow_methods=['*']" not in text
    assert 'allow_headers=["*"]' not in text
    assert "allow_headers=['*']" not in text


def test_options_cors_rejects_unknown_request_header() -> None:
    app = create_app(settings=_settings(), engine=MagicMock())
    with TestClient(app) as client:
        response = client.options(
            "/health",
            headers={
                "Origin": VITE_ORIGIN,
                "Access-Control-Request-Method": "GET",
                "Access-Control-Request-Headers": "x-not-on-allowlist",
            },
        )
    assert response.status_code == 400


def test_get_with_vite_origin_includes_cors_header() -> None:
    app = create_app(settings=_settings(), engine=MagicMock())
    with patch("pis.api.main.check_db_ready", return_value=False):
        with TestClient(app) as client:
            response = client.get("/health", headers={"Origin": VITE_ORIGIN})
    assert response.status_code == 503
    assert response.headers.get("access-control-allow-origin") == VITE_ORIGIN
    assert response.json()["status"] == "degraded"


def test_health_and_api_json_unchanged_when_spa_mounted(tmp_path: Path) -> None:
    dist = _write_fake_dist(tmp_path)
    app = create_app(
        settings=_settings(serve_frontend=True),
        engine=MagicMock(),
        frontend_dist=dist,
    )
    with patch("pis.api.main.check_db_ready", return_value=True):
        with TestClient(app) as client:
            health = client.get("/health")
            root = client.get("/")
    assert health.status_code == 200
    assert health.json() == {"status": "ok", "database": "ready"}
    assert root.status_code == 200
    assert root.json() == {"service": "pis", "status": "ok"}

    paths = set(app.openapi()["paths"].keys())
    assert REQUIRED_API_PATHS.issubset(paths)


def test_spa_assets_served_after_build(tmp_path: Path) -> None:
    dist = _write_fake_dist(tmp_path)
    app = create_app(
        settings=_settings(serve_frontend=True),
        engine=MagicMock(),
        frontend_dist=dist,
    )
    with TestClient(app) as client:
        index = client.get(f"{SPA_MOUNT_PATH}/")
        asset = client.get(f"{SPA_MOUNT_PATH}/assets/app.js")
        # html=True SPA fallback for client routes under the mount
        fallback = client.get(f"{SPA_MOUNT_PATH}/holdings")
    assert index.status_code == 200
    assert "text/html" in index.headers.get("content-type", "")
    assert "PIS SPA" in index.text
    assert asset.status_code == 200
    assert "pis-spa" in asset.text
    assert fallback.status_code == 200
    assert "PIS SPA" in fallback.text


def test_spa_not_mounted_when_serve_frontend_false(tmp_path: Path) -> None:
    dist = _write_fake_dist(tmp_path)
    app = create_app(
        settings=_settings(serve_frontend=False),
        engine=MagicMock(),
        frontend_dist=dist,
    )
    with TestClient(app) as client:
        response = client.get(f"{SPA_MOUNT_PATH}/")
    assert response.status_code == 404
