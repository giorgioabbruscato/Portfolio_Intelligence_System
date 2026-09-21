"""§32.2 Verifica: .gitignore excludes secret-bearing files; .env still ignored."""

from __future__ import annotations

import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
GITIGNORE = ROOT / ".gitignore"

REQUIRED_PATTERNS = (
    ".env",
    "frontend/.env",
    "*.pem",
    "*.key",
    "credentials.json",
)

# Hypothetical paths that must match the ignore rules (files need not exist).
MUST_IGNORE = (
    ".env",
    "frontend/.env",
    "tls.pem",
    "id_rsa.key",
    "credentials.json",
    "secrets/credentials.json",
)

MUST_NOT_IGNORE = (
    ".env.example",
    "frontend/.env.example",
)


def _gitignore_lines() -> list[str]:
    return [
        line.strip()
        for line in GITIGNORE.read_text(encoding="utf-8").splitlines()
        if line.strip() and not line.strip().startswith("#")
    ]


def _check_ignore(rel: str) -> int:
    result = subprocess.run(
        ["git", "check-ignore", "-q", "--", rel],
        cwd=ROOT,
        check=False,
    )
    return result.returncode


def test_gitignore_contains_secret_patterns() -> None:
    """Verifica: pattern presenti."""
    lines = _gitignore_lines()
    missing = [pattern for pattern in REQUIRED_PATTERNS if pattern not in lines]
    assert not missing, f"root .gitignore missing patterns: {missing}"


def test_env_and_secret_paths_are_ignored() -> None:
    """Verifica: .env ancora ignorato; pem/key/credentials/frontend.env ignored."""
    failed = [path for path in MUST_IGNORE if _check_ignore(path) != 0]
    assert not failed, f"expected git to ignore: {failed}"


def test_env_example_templates_are_not_ignored() -> None:
    tracked_or_visible = [path for path in MUST_NOT_IGNORE if _check_ignore(path) == 0]
    assert not tracked_or_visible, f"templates must stay committable: {tracked_or_visible}"


def test_docs_mention_gitignore_hardening() -> None:
    """§24+ docs alignment: secret-file ignore patterns documented."""
    config = (ROOT / "docs" / "configuration.md").read_text(encoding="utf-8")
    deploy = (ROOT / "docs" / "deploy.md").read_text(encoding="utf-8")
    architecture = (ROOT / "docs" / "architecture.md").read_text(encoding="utf-8")
    contributing = (ROOT / "docs" / "contributing.md").read_text(encoding="utf-8")
    for text in (config, deploy, architecture, contributing):
        assert "*.pem" in text
        assert "*.key" in text
        assert "credentials.json" in text
        assert "frontend/.env" in text
