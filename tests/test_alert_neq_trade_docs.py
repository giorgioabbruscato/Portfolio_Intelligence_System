"""§25 docs: alert ≠ trade; nessun auto-rebalance."""

from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_architecture_and_readme_state_alert_neq_trade() -> None:
    """Verifica: nota esplicita in docs/architecture.md e README.md."""
    architecture = (ROOT / "docs" / "architecture.md").read_text(encoding="utf-8")
    readme = (ROOT / "README.md").read_text(encoding="utf-8")

    for label, text in (("architecture", architecture), ("README", readme)):
        assert "Alert ≠ trade" in text or "alert ≠ trade" in text, label
        assert (
            "nessun auto-rebalance" in text.lower()
            or "no auto-rebalance" in text.lower()
            or "never" in text.lower()
            and "auto-rebalance" in text.lower()
        ), label
        assert "holdings" in text.lower(), label
