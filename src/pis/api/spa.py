"""Serve the Vite SPA build from ``frontend/dist`` (prod same-origin)."""

from __future__ import annotations

from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse

# Mount under /app so Vite assets and client routes never collide with API
# paths such as GET /assets, GET /holdings, GET /decisions.
SPA_MOUNT_PATH = "/app"


def resolve_frontend_dist(configured: str, *, cwd: Path | None = None) -> Path | None:
    """Return dist dir if it exists and contains ``index.html``, else None."""
    path = Path(configured)
    if not path.is_absolute():
        path = (cwd or Path.cwd()) / path
    path = path.resolve()
    if path.is_dir() and (path / "index.html").is_file():
        return path
    return None


def mount_frontend_spa(
    app: FastAPI,
    dist: Path,
    *,
    mount_path: str = SPA_MOUNT_PATH,
) -> None:
    """Serve ``dist`` under ``mount_path`` with SPA ``index.html`` fallback.

    Known files (JS/CSS/favicon) are returned as-is; unknown paths under the
    mount return ``index.html`` for client-side routing. API routes outside
    ``mount_path`` are unaffected.
    """
    dist = dist.resolve()
    mount = mount_path.rstrip("/") or "/app"
    index = dist / "index.html"

    def _safe_file(rel: str) -> Path | None:
        if not rel or rel.endswith("/"):
            return None
        candidate = (dist / rel).resolve()
        try:
            candidate.relative_to(dist)
        except ValueError:
            return None
        return candidate if candidate.is_file() else None

    async def spa_root() -> FileResponse:
        return FileResponse(index)

    async def spa_path(full_path: str) -> FileResponse:
        file_path = _safe_file(full_path)
        if file_path is not None:
            return FileResponse(file_path)
        return FileResponse(index)

    app.add_api_route(mount, spa_root, methods=["GET"], include_in_schema=False)
    app.add_api_route(f"{mount}/", spa_root, methods=["GET"], include_in_schema=False)
    app.add_api_route(
        f"{mount}/{{full_path:path}}",
        spa_path,
        methods=["GET"],
        include_in_schema=False,
    )
