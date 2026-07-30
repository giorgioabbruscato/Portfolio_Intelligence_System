"""Verifica §24: docs/agents.md covers four agents, protocols, paths, HITL."""

from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
AGENTS_DOC = ROOT / "docs" / "agents.md"
HUB = ROOT / "docs" / "README.md"


def test_agents_docs_four_sections_protocols_paths_and_hitl() -> None:
    text = AGENTS_DOC.read_text(encoding="utf-8")

    for heading in ("## Market", "## Analytics", "## Advisor", "## Journal"):
        assert heading in text, f"missing agent section {heading!r}"

    for protocol in ("PriceFetcher", "FxFetcher", "EmbeddingProvider"):
        assert protocol in text, f"missing protocol {protocol!r}"

    for path in (
        "src/pis/agents/market/",
        "src/pis/agents/analytics/",
        "src/pis/agents/advisor/",
        "src/pis/agents/journal/",
        "fetcher.py",
        "fx_fetcher.py",
        "embeddings.py",
    ):
        assert path in text, f"missing path citation {path!r}"

    assert "must not mutate holdings" in text.lower()
    assert "HITL" in text
    assert "Advisor" in text and "Journal" in text
    # Isolation called out for Market/Analytics (no LLM).
    assert "no LLM" in text or "No LLM" in text
    assert "LangChain" in text or "langchain" in text.lower()


def test_docs_hub_links_agents_md() -> None:
    hub = HUB.read_text(encoding="utf-8")
    assert "[agents.md](agents.md)" in hub
    planned = hub.split("## Planned docs")[-1]
    assert "`docs/agents.md`" not in planned
