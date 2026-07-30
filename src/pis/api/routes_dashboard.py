"""Legacy ``/dashboard`` path — redirects to the React SPA mount."""

from __future__ import annotations

from fastapi import APIRouter
from fastapi.responses import RedirectResponse

from pis.api.spa import SPA_MOUNT_PATH

router = APIRouter(tags=["dashboard"])


@router.get("/dashboard", include_in_schema=True)
def dashboard() -> RedirectResponse:
    """Deprecated Jinja MVP entrypoint; send clients to the SPA at ``/app/``."""
    return RedirectResponse(url=f"{SPA_MOUNT_PATH}/", status_code=302)
