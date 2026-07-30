"""Verify architecture API flow has no trade-execution routes."""

from pis.api.main import create_app
from pis.config import get_settings


FORBIDDEN_PATH_FRAGMENTS = ("/trade", "/order", "/execute")


def test_api_routes_have_no_trade_execution_endpoints() -> None:
    app = create_app(settings=get_settings())
    paths = set(app.openapi()["paths"].keys())

    joined = " ".join(sorted(paths))
    for fragment in FORBIDDEN_PATH_FRAGMENTS:
        assert fragment not in joined

    # HITL + data flow endpoints from docs/architecture.md are present.
    required = {
        "/market/fetch",
        "/analytics/metrics/{portfolio_id}",
        "/analytics/metrics/{portfolio_id}/compute",
        "/advisor/advise",
        "/decisions",
        "/decisions/confirm",
        "/journal/search",
        "/dashboard",
    }
    assert required.issubset(paths)
