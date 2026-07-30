"""Verifica §9.7: README documents manual end-to-end flow."""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
README = ROOT / "README.md"


def test_readme_has_quick_start_end_to_end_section() -> None:
    text = README.read_text(encoding="utf-8")
    assert "## Quick start end-to-end" in text
    # Manual flow steps (stub or optional key) must be documented.
    for needle in (
        "EMBEDDING_PROVIDER=fake",
        "LLM_PROVIDER=stub",
        "/holdings/upsert",
        "/market/fetch",
        "/analytics/metrics/default",
        "/advisor/advise",
        "/decisions/confirm",
        "/journal/search",
    ):
        assert needle in text, f"missing documented step/path: {needle}"
