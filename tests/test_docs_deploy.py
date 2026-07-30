"""§30 Verifica: deploy checklist docs (DB, migrations, API key, providers, no trade)."""

from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEPLOY = ROOT / "docs" / "deploy.md"
HUB = ROOT / "docs" / "README.md"
GUIDE = ROOT / "docs" / "user-guide.md"
README = ROOT / "README.md"


def test_deploy_checklist_doc_covers_required_topics() -> None:
    assert DEPLOY.is_file(), "docs/deploy.md missing"
    text = DEPLOY.read_text(encoding="utf-8")
    lower = text.lower()

    assert "pre-flight checklist" in lower or "## pre-flight checklist" in lower
    # Verifica: DB, migrations, PIS_API_KEY, LLM/embeddings providers, no trade
    assert "DB" in text or "Postgres" in text or "database" in lower
    assert "alembic" in lower or "migration" in lower
    assert "PIS_API_KEY" in text
    assert "EMBEDDING_PROVIDER" in text or "embedding" in lower
    assert "LLM_PROVIDER" in text or "llm" in lower
    assert "no automatic trade" in lower or "no trade" in lower
    assert "reverse proxy" in lower or "nginx" in lower
    assert "compose" in lower


def test_deploy_linked_from_hub_and_user_guide() -> None:
    hub = HUB.read_text(encoding="utf-8")
    assert "[deploy.md](deploy.md)" in hub
    assert "deploy.md" in hub

    guide = GUIDE.read_text(encoding="utf-8")
    assert "deploy.md" in guide
    assert "Deploy & beyond-laptop" in guide or "beyond-laptop" in guide.lower()
    assert "PIS_API_KEY" in guide
    assert "no automatic trade" in guide.lower()

    readme = README.read_text(encoding="utf-8")
    assert "docs/deploy.md" in readme
