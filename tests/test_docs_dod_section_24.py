"""Verifica DoD §24: hub + core docs present; no automatic trade as a feature."""

from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / "docs"
HUB = DOCS / "README.md"
README = ROOT / "README.md"

REQUIRED_DOCS = (
    "README.md",
    "architecture.md",
    "schema.md",
    "configuration.md",
    "agents.md",
    "api.md",
    "contributing.md",
)

# Phrases that would present automatic trading as a product feature (not negations).
FEATURE_CLAIM = re.compile(
    r"(?i)(?<!no )(?<!without )(?<!never )(?<!not )"
    r"(automatic(?:ally)?\s+trade|auto[- ]?trade|auto[- ]?rebalance|"
    r"execute(?:s|d)?\s+trades?\s+automatically|"
    r"places?\s+orders?\s+automatically)"
)


def test_dod24_required_docs_exist_and_hub_links() -> None:
    hub = HUB.read_text(encoding="utf-8")
    assert HUB.is_file()
    assert "## System at a glance" in hub
    for name in (
        "What it does",
        "How it is structured",
        "Approach",
        "Where to change parameters",
    ):
        assert name in hub, f"hub glance missing {name!r}"

    for name in REQUIRED_DOCS:
        path = DOCS / name
        assert path.is_file(), f"missing docs/{name}"
        if name == "README.md":
            continue
        assert f"[{name}]({name})" in hub, f"hub does not link {name}"

    readme = README.read_text(encoding="utf-8")
    assert "docs/README.md" in readme
    for needle in (
        "docs/architecture.md",
        "docs/schema.md",
        "docs/configuration.md",
        "docs/api.md",
        "docs/agents.md",
        "docs/contributing.md",
    ):
        assert needle in readme, f"README missing link to {needle}"


def test_dod24_docs_have_no_automatic_trade_as_feature() -> None:
    offenders: list[str] = []
    for path in sorted(DOCS.glob("*.md")):
        text = path.read_text(encoding="utf-8")
        for i, line in enumerate(text.splitlines(), start=1):
            lower = line.lower()
            # Allow explicit negations / boundaries.
            if any(
                token in lower
                for token in (
                    "no automatic trade",
                    "without automatic trade",
                    "never",
                    "must not",
                    "does not",
                    "do not",
                    "don't",
                    "no /trade",
                    "no trade",
                    "not mutate",
                    "proposals only",
                    "notify, don't trade",
                    "notify, don’t trade",
                )
            ):
                continue
            if FEATURE_CLAIM.search(line) or re.search(
                r"(?i)\b(execute_trade|place_order)\b", line
            ):
                # execute_trade / place_order are OK when stating absence.
                if "no" in lower or "not" in lower or "never" in lower:
                    continue
                offenders.append(f"{path.relative_to(ROOT)}:{i}:{line.strip()}")
    assert not offenders, "docs present automatic trade as a feature:\n" + "\n".join(
        offenders
    )
