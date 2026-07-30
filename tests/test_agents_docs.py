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


def test_agents_docs_yfinance_limits_and_extended_types() -> None:
    """§27 Verifica: adapter limits + BOND/CRYPTO upsert path documented."""
    text = AGENTS_DOC.read_text(encoding="utf-8")

    assert "yfinance adapter limits" in text
    assert "YFinancePriceFetcher" in text
    assert "BTC-USD" in text
    assert "BOND" in text and "CRYPTO" in text
    assert "CASH" in text
    assert "rate limits" in text.lower()
    assert "upsert_asset" in text
    assert "PriceFetcher" in text


def test_user_guide_mentions_bond_and_crypto_types() -> None:
    """§27 Verifica: user-guide mentions extended asset types."""
    guide = (ROOT / "docs" / "user-guide.md").read_text(encoding="utf-8")
    assert "BOND" in guide
    assert "CRYPTO" in guide
    assert "BTC-USD" in guide
    assert "no automatic trade" in guide.lower() or "proposals only" in guide.lower()
    hub = HUB.read_text(encoding="utf-8")
    assert "[user-guide.md](user-guide.md)" in hub


def test_docs_hub_links_agents_md() -> None:
    hub = HUB.read_text(encoding="utf-8")
    assert "[agents.md](agents.md)" in hub
    planned = hub.split("## Planned docs")[-1]
    assert "`docs/agents.md`" not in planned
