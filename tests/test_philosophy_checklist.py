"""§30 Verifica: final philosophy checklist + HITL disclaimer; no automatic trade path."""

from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ARCHITECTURE = ROOT / "docs" / "architecture.md"
GUIDE = ROOT / "docs" / "user-guide.md"
API_MD = ROOT / "docs" / "api.md"


def test_architecture_philosophy_checklist_and_flows_12_29() -> None:
    """Verifica: architecture updated with philosophy checklist + §12–29 relevant flows."""
    text = ARCHITECTURE.read_text(encoding="utf-8")
    lower = text.lower()

    assert "Philosophy checklist" in text
    for principle in (
        "Python = Math",
        "LLM = Insight",
        "Human-in-the-Loop",
        "Memory First",
    ):
        assert principle in text, principle

    # §12–§29 markers / topics (docs §24 is hub-only; UI is §17)
    for needle in (
        "§12",
        "§13",
        "§14",
        "§15",
        "§16",
        "§17",
        "§25",
        "§26",
        "§27",
        "§28",
        "§29",
        "/holdings/import",
        "/export/",
        "/market/news",
        "/brokers/sync/preview",
        "/alerts/",
    ):
        assert needle in text, f"missing flow marker: {needle}"

    assert "no automatic trade" in lower or "there is no automatic trade" in lower
    assert "execute_trade" in text  # documented as absent
    assert "no `/trade`" in text or "There is no `/trade`" in text


def test_user_guide_hitl_disclaimer_no_auto_trade_path() -> None:
    """Verifica: user-guide HITL disclaimer; no automatic trade path as a feature."""
    guide = GUIDE.read_text(encoding="utf-8")
    lower = guide.lower()

    assert "HITL disclaimer" in guide
    assert "proposals only" in lower
    assert "no automatic trade" in lower
    assert "trade-execution" in lower or "order-placement" in lower
    assert "analytics" in lower and "python" in lower

    # Must not advertise trade/order execution as a product capability
    assert "cta trade" not in lower
    assert "auto-rebalance" in lower  # only as something alerts/system do not do
    assert "never" in lower and "holdings" in lower
    assert "notify" in lower


def test_docs_and_openapi_have_no_trade_execution_routes() -> None:
    """Verifica: nessun path trade automatico in OpenAPI; docs deny trade routes."""
    from pis.api.main import create_app
    from pis.config import get_settings

    for path in (ARCHITECTURE, GUIDE, API_MD):
        text = path.read_text(encoding="utf-8").lower()
        assert "post /trade" not in text
        assert "post /order" not in text

    assert "no `/trade`" in ARCHITECTURE.read_text(encoding="utf-8") or (
        "There is no `/trade`" in ARCHITECTURE.read_text(encoding="utf-8")
    )

    app = create_app(settings=get_settings())
    paths = " ".join(sorted(app.openapi()["paths"].keys()))
    for fragment in ("/trade", "/order", "/execute"):
        assert fragment not in paths
