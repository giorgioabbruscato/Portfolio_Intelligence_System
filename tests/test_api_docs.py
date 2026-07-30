"""Verifica §24: docs/api.md lists every public router path; health public; no trade/order."""

from __future__ import annotations

import re
from pathlib import Path

from fastapi.routing import APIRoute

from pis.api.main import create_app
from pis.config import get_settings

ROOT = Path(__file__).resolve().parents[1]
API_DOC = ROOT / "docs" / "api.md"
HUB = ROOT / "docs" / "README.md"

FORBIDDEN = re.compile(
    r"(^|/)(trade|trades|order|orders)(/|$)|execute_trade|place_order",
    re.IGNORECASE,
)


def _doc_paths(text: str) -> set[str]:
    """Collect path column values from the markdown route matrix."""
    paths: set[str] = set()
    for line in text.splitlines():
        if not line.startswith("| `"):
            continue
        parts = [p.strip() for p in line.strip("|").split("|")]
        if len(parts) < 2:
            continue
        path_cell = parts[1]
        m = re.fullmatch(r"`([^`]+)`", path_cell)
        if m:
            paths.add(m.group(1))
    return paths


def _business_api_paths(app) -> set[str]:
    """Business JSON routes from main + routes_*.py (skip OpenAPI UI and SPA mount)."""
    paths: set[str] = set()
    for route in app.routes:
        if not isinstance(route, APIRoute):
            continue
        path = route.path
        if (
            path.startswith("/docs")
            or path.startswith("/redoc")
            or path.startswith("/openapi")
            or path.startswith("/app")
        ):
            continue
        paths.add(path)
    return paths


def test_api_docs_every_public_router_row_health_public_no_trade() -> None:
    text = API_DOC.read_text(encoding="utf-8")
    assert API_DOC.is_file()

    app = create_app(settings=get_settings())
    api_paths = _business_api_paths(app)
    doc_paths = _doc_paths(text)
    missing = sorted(api_paths - doc_paths)
    assert not missing, f"docs/api.md missing rows for routes: {missing}"

    health_line = next((ln for ln in text.splitlines() if "| `/health`" in ln), "")
    assert health_line, "missing /health matrix row"
    assert "| no |" in health_line

    for path in doc_paths | api_paths:
        assert FORBIDDEN.search(path) is None, f"forbidden trade/order path: {path}"
    assert "no automatic trade" in text.lower() or "no trade" in text.lower()

    assert "X-API-Key" in text
    assert "PIS_API_KEY" in text
    assert "must not** mutate holdings" in text or "does not** mutate holdings" in text
    lower = text.lower()
    assert "advise" in lower and "confirm" in lower and "reject" in lower


def test_docs_hub_links_api_md() -> None:
    hub = HUB.read_text(encoding="utf-8")
    assert "[api.md](api.md)" in hub
    planned = hub.split("## Planned docs")[-1] if "## Planned docs" in hub else ""
    assert "`docs/api.md`" not in planned
