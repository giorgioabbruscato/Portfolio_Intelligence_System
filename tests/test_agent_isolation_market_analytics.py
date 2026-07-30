"""§16 Verifica: Market + Analytics stay free of LangChain/LLM (agent-isolation-check)."""

from __future__ import annotations

import ast
import importlib
import sys
from pathlib import Path

import pis.agents.analytics as analytics_pkg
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

# Full public surface after §16 (news/fundamentals) + FX — must stay LLM-free.
MARKET_MODULES = (
    "pis.agents.market",
    "pis.agents.market.agent",
    "pis.agents.market.fetcher",
    "pis.agents.market.yfinance_fetcher",
    "pis.agents.market.news_fetcher",
    "pis.agents.market.fundamentals_fetcher",
    "pis.agents.market.fx_fetcher",
    "pis.agents.market.yfinance_fx_fetcher",
)

ANALYTICS_MODULES = (
    "pis.agents.analytics",
    "pis.agents.analytics.agent",
    "pis.agents.analytics.metrics",
    "pis.agents.analytics.alerts",
    "pis.agents.analytics.notifier",
)


def _package_py_files(pkg) -> list[Path]:
    root = Path(pkg.__file__).resolve().parent
    return sorted(root.rglob("*.py"))


def _imported_roots(path: Path) -> set[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    roots: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                roots.add(alias.name.split(".", 1)[0])
        elif isinstance(node, ast.ImportFrom) and node.module:
            roots.add(node.module.split(".", 1)[0])
    return roots


class _ForbiddenLLMImportFinder:
    """Meta path finder that raises if a forbidden LLM root is imported."""

    def find_spec(self, fullname: str, path: object = None, target: object = None):
        root = fullname.split(".", 1)[0]
        if root in FORBIDDEN_ROOTS:
            raise AssertionError(
                f"Market/Analytics path attempted to import forbidden LLM module: {fullname}"
            )
        return None


def test_market_and_analytics_isolation_no_langchain_llm_imports() -> None:
    """agent-isolation-check: AST scan both agent trees for forbidden LLM SDKs."""
    offenders: list[str] = []
    for pkg in (market_pkg, analytics_pkg):
        pkg_root = Path(pkg.__file__).resolve().parent
        for path in _package_py_files(pkg):
            bad = _imported_roots(path) & FORBIDDEN_ROOTS
            for root in sorted(bad):
                offenders.append(f"{path.relative_to(pkg_root.parent)} imports {root}")
    assert not offenders, "Isolation FAILED — forbidden imports:\n" + "\n".join(offenders)


def test_importing_market_and_analytics_does_not_load_llm_modules() -> None:
    """Import-graph: loading Market (§16 surface) + Analytics must not pull LLM SDKs."""
    before = set(sys.modules)
    for module_name in (*MARKET_MODULES, *ANALYTICS_MODULES):
        importlib.import_module(module_name)
    loaded = set(sys.modules) - before
    offenders = sorted(
        name for name in loaded if name.split(".", 1)[0] in FORBIDDEN_ROOTS
    )
    assert not offenders, f"LLM modules loaded while importing Market/Analytics: {offenders}"


def test_market_analytics_runtime_blocked_from_llm_imports() -> None:
    """Meta-path ban: re-importing Market/Analytics must not attempt LLM imports."""
    finder = _ForbiddenLLMImportFinder()
    sys.meta_path.insert(0, finder)
    try:
        for module_name in (*MARKET_MODULES, *ANALYTICS_MODULES):
            mod = sys.modules.pop(module_name, None)
            try:
                importlib.import_module(module_name)
            finally:
                if mod is not None:
                    sys.modules[module_name] = mod
    finally:
        sys.meta_path.remove(finder)
