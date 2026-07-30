"""§31 Verifica: end-user guide intro + HITL + disclaimer; SPA pages; no automatic trade path."""

from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
GUIDE = ROOT / "docs" / "user-guide.md"


def test_user_guide_exists_with_intro_hitl_and_disclaimer() -> None:
    """Verifica: file presente; sezioni intro + HITL + disclaimer; nessun path trade automatico."""
    assert GUIDE.is_file()
    text = GUIDE.read_text(encoding="utf-8")
    lower = text.lower()

    assert "## What is this product?" in text
    assert "Portfolio Intelligence System" in text
    assert "## HITL philosophy" in text
    assert "human-in-the-loop" in lower or "Human-in-the-loop" in text
    assert "## HITL disclaimer (proposals only)" in text
    assert "proposals only" in lower
    assert "no automatic trade" in lower

    # Must not advertise trade/order execution as a product capability
    assert "post /trade" not in lower
    assert "post /order" not in lower
    assert "execute_trade" not in lower
    assert "cta trade" not in lower


def test_user_guide_spa_page_sections() -> None:
    """Verifica: ogni route SPA ha una sezione; Holdings dry-run vs apply; Alerts senza CTA trade."""
    text = GUIDE.read_text(encoding="utf-8")
    lower = text.lower()

    assert "## SPA pages" in text
    for heading in (
        "### Overview (`/`)",
        "### Holdings (`/holdings`)",
        "### Metrics (`/metrics`)",
        "### Journal (`/journal`)",
        "### Decisions (`/decisions`)",
        "### Alerts (`/alerts`)",
    ):
        assert heading in text, f"missing SPA section: {heading}"

    holdings = text[text.index("### Holdings (`/holdings`)") : text.index("### Metrics (`/metrics`)")]
    holdings_l = holdings.lower()
    assert "dry-run" in holdings_l or "dry_run" in holdings_l
    assert "confirm apply" in holdings_l or "apply" in holdings_l
    assert "preview" in holdings_l

    alerts = text[text.index("### Alerts (`/alerts`)") :]
    alerts_section = alerts.split("\n## ", 1)[0]
    alerts_l = alerts_section.lower()
    assert "no trade cta" in alerts_l or "notify" in alerts_l
    assert "never" in alerts_l and ("auto-rebalance" in alerts_l or "place order" in alerts_l)
    assert "execute_trade" not in alerts_l
    assert "cta trade" not in lower
    assert "/trade" not in alerts_l


def test_user_guide_e2e_walkthrough_aligned_with_readme() -> None:
    """Verifica: walkthrough e2e presente; coerenza con README quick start senza contraddizioni HITL."""
    text = GUIDE.read_text(encoding="utf-8")
    lower = text.lower()
    readme = (ROOT / "README.md").read_text(encoding="utf-8")

    assert "## End-to-end user walkthrough" in text
    walk = text[text.index("## End-to-end user walkthrough") :]
    walk_section = walk.split("\n## ", 1)[0]
    walk_l = walk_section.lower()

    # Core HITL loop named in the TODO item
    for token in (
        "fetch",
        "metrics",
        "advise",
        "accept",
        "reject",
        "outcome",
    ):
        assert token in walk_l, f"walkthrough missing step token: {token}"

    # Cash / benchmark / base currency where already in UI (Overview + Metrics)
    assert "cash" in walk_l
    assert "benchmark" in walk_l
    assert "base currency" in walk_l
    assert "overview" in walk_l
    assert "metrics" in walk_l

    # Link / pointer to README quick start; no HITL contradictions
    assert "quick-start-end-to-end" in walk_section or "quick start end-to-end" in walk_l
    assert "## Quick start end-to-end" in readme
    assert "no automatic trade" in walk_l or "proposals only" in walk_l
    assert "no" in walk_l and "holdings mutation" in walk_l
    assert "execute_trade" not in walk_l
    assert "post /trade" not in walk_l
    assert "auto-rebalance" in walk_l or "never trades" in walk_l or "notify only" in walk_l

    # README itself must not advertise trade execution as a feature
    readme_l = readme.lower()
    assert "no automatic trade" in readme_l or "no trade or order execution" in readme_l
    assert "execute_trade" not in readme_l


def test_user_guide_auth_pratica_fe_key_and_public_health() -> None:
    """Verifica: sezione auth spiega chiave FE e health pubblico; nessun secret reale."""
    text = GUIDE.read_text(encoding="utf-8")
    lower = text.lower()

    assert "## Auth (`X-API-Key`)" in text
    auth = text[text.index("## Auth (`X-API-Key`)") :]
    auth_section = auth.split("\n## ", 1)[0]
    auth_l = auth_section.lower()

    # When the key is needed / FE how-to
    assert "when you need a key" in auth_l or "pis_api_key" in auth_l
    assert "x-api-key" in auth_l
    assert "vite_pis_api_key" in auth_l
    assert "local" in auth_l and ("ui" in auth_l or "localstorage" in auth_l or "overview" in auth_l)
    assert "frontend/.env" in auth_section or "vite env" in auth_l

    # /health always public
    assert "/health" in auth_section
    assert "public" in auth_l
    assert "always public" in auth_l or "no `x-api-key`" in auth_l or "no x-api-key" in auth_l

    # No real secrets in the guide (placeholders / empty only)
    assert "sk-" not in lower
    assert "never commit" in auth_l or "placeholders only" in auth_l
    # Empty assignment style is fine; reject long literal key-looking values
    for line in auth_section.splitlines():
        stripped = line.strip()
        if "VITE_PIS_API_KEY=" in stripped or "PIS_API_KEY=" in stripped:
            # allow empty or comment-only; reject non-empty assigned secrets
            after = stripped.split("=", 1)[-1].strip().strip("`").strip('"').strip("'")
            assert after == "" or after.startswith("#"), f"non-placeholder key in docs: {stripped}"

    assert "execute_trade" not in auth_l
    assert "post /trade" not in auth_l

def test_user_guide_current_product_limits_and_operator_docs() -> None:
    """Verifica: limiti espliciti; link a docs/README.md / configuration / architecture."""
    text = GUIDE.read_text(encoding="utf-8")
    assert "## Current product limits" in text
    section = text[text.index("## Current product limits") :]
    section = section.split("\n## ", 1)[0]
    lower = section.lower()

    # Explicit limits: asset types, no trade, stub LLM
    for token in ("ETF", "STOCK", "BOND", "CRYPTO", "CASH"):
        assert token in section, f"missing asset type: {token}"
    assert "out of scope" in lower or "derivatives" in lower
    assert ("no trade" in lower) or ("never" in lower and ("order" in lower or "trade" in lower))
    assert "stub" in lower and ("llm" in lower or "llm_provider" in lower)
    assert "embedding" in lower and "fake" in lower
    assert "openai" in lower  # optional live path vs stub default
    assert "execute_trade" not in lower  # must not advertise execution as a feature

    # Operator system-doc links (hub / configuration / architecture)
    assert "](README.md)" in section or "docs/README.md" in section
    assert "configuration.md" in section
    assert "architecture.md" in section
    assert "operator" in lower

    assert "post /trade" not in lower


def test_user_guide_linked_from_hub_and_readme() -> None:
    """Verifica: hub e README linkano docs/user-guide.md; nessun orphan."""
    hub = (ROOT / "docs" / "README.md").read_text(encoding="utf-8")
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    guide = GUIDE.read_text(encoding="utf-8")

    # Catalog entry
    assert "[user-guide.md](user-guide.md)" in hub
    # Reading order "End user"
    assert "### End user" in hub
    end_user = hub[hub.index("### End user") :]
    end_user_section = end_user.split("\n### ", 1)[0]
    assert "[user-guide.md](user-guide.md)" in end_user_section
    assert (
        "proposals only" in end_user_section.lower()
        or "no automatic trade" in end_user_section.lower()
    )

    # Brief README links (hub + guide path)
    assert "docs/user-guide.md" in readme
    assert (
        "[`docs/user-guide.md`](docs/user-guide.md)" in readme
        or "[docs/user-guide.md](docs/user-guide.md)" in readme
    )

    # Not orphaned: guide points back to hub
    assert "](README.md)" in guide or "docs/README.md" in guide
    assert GUIDE.is_file()
