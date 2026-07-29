"""Regression: API must not expose trade/order execution routes."""

from __future__ import annotations

import re
from pathlib import Path
from unittest.mock import MagicMock

from pis.api.main import create_app
from pis.config import get_settings

FORBIDDEN_PATH_RE = re.compile(
    r"(^|/)(trade|trades|order|orders)(/|$)|execute_trade|place_order",
    re.IGNORECASE,
)
ROUTES_DIR = Path(__file__).resolve().parents[1] / "src" / "pis" / "api"


def test_app_routes_have_no_trade_or_order_endpoints() -> None:
    app = create_app(settings=get_settings(), engine=MagicMock())
    offenders = sorted(
        {
            route.path
            for route in app.routes
            if hasattr(route, "path") and FORBIDDEN_PATH_RE.search(route.path)
        }
    )
    assert not offenders, f"forbidden execution routes registered: {offenders}"


def test_route_modules_have_no_trade_or_order_path_literals() -> None:
    hits: list[str] = []
    for path in sorted(ROUTES_DIR.glob("routes_*.py")):
        text = path.read_text(encoding="utf-8")
        for i, line in enumerate(text.splitlines(), start=1):
            if FORBIDDEN_PATH_RE.search(line):
                hits.append(f"{path.name}:{i}:{line.strip()}")
    assert not hits, "forbidden trade/order literals in routes:\n" + "\n".join(hits)
