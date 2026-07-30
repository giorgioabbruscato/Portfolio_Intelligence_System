"""Regression: MarketAgent package must not import or call LLM modules."""

from __future__ import annotations

import ast
import importlib
import sys
from pathlib import Path

import pis.agents.market as market_pkg

FORBIDDEN_ROOTS = frozenset(
    {
        "langchain",
        "langchain_core",
        "langchain_community",
        "langchain_openai",
        "openai",
        "anthropic",
        "litellm",
    }
)

# Explicit §16 (+ FX) surface: news/fundamentals must stay LLM-free with Market.
MARKET_MODULES = (
    "pis.agents.market.agent",
    "pis.agents.market.fetcher",
    "pis.agents.market.yfinance_fetcher",
    "pis.agents.market.news_fetcher",
    "pis.agents.market.fundamentals_fetcher",
    "pis.agents.market.fx_fetcher",
    "pis.agents.market.yfinance_fx_fetcher",
)


def _iter_market_source_files() -> list[Path]:
    root = Path(market_pkg.__file__).resolve().parent
    return sorted(root.rglob("*.py"))


def _imported_roots(tree: ast.AST) -> set[str]:
    roots: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                roots.add(alias.name.split(".", 1)[0])
        elif isinstance(node, ast.ImportFrom) and node.module:
            roots.add(node.module.split(".", 1)[0])
    return roots


def test_market_agent_source_has_no_llm_imports() -> None:
    offenders: list[str] = []
    for path in _iter_market_source_files():
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        bad = _imported_roots(tree) & FORBIDDEN_ROOTS
        for root in sorted(bad):
            offenders.append(f"{path.name} imports {root}")
    assert not offenders, "Forbidden LLM imports in MarketAgent:\n" + "\n".join(offenders)


def test_importing_market_agent_does_not_load_llm_modules() -> None:
    before = set(sys.modules)
    for module_name in MARKET_MODULES:
        importlib.import_module(module_name)
    loaded = set(sys.modules) - before
    offenders = sorted(
        name for name in loaded if name.split(".", 1)[0] in FORBIDDEN_ROOTS
    )
    assert not offenders, f"LLM modules loaded while importing MarketAgent: {offenders}"
