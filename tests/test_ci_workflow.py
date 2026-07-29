"""Verifica §11: GitHub Actions workflow present; push/PR triggers documented."""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WORKFLOW = ROOT / ".github" / "workflows" / "ci.yml"
README = ROOT / "README.md"


def test_ci_workflow_present_with_push_and_pr_triggers() -> None:
    assert WORKFLOW.is_file(), f"missing workflow file: {WORKFLOW}"
    text = WORKFLOW.read_text(encoding="utf-8")

    assert text.lstrip().startswith("#") or "name:" in text
    assert "\non:" in text or text.startswith("on:")
    assert "push:" in text
    assert "pull_request:" in text
    assert "unit:" in text
    assert "pytest -q" in text


def test_readme_documents_ci_push_pr_triggers() -> None:
    text = README.read_text(encoding="utf-8")
    assert ".github/workflows/ci.yml" in text
    assert "push" in text.lower()
    assert "pull_request" in text.lower()
    assert "pytest -q" in text
