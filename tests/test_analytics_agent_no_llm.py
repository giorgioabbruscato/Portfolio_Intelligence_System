"""Regression: AnalyticsAgent package must not import or call LLM modules."""

from __future__ import annotations

import ast
import importlib
import sys
from pathlib import Path

import pandas as pd
import pis.agents.analytics as analytics_pkg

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


def _iter_analytics_source_files() -> list[Path]:
    root = Path(analytics_pkg.__file__).resolve().parent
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


class _ForbiddenLLMImportFinder:
    """Meta path finder that raises if a forbidden LLM root is imported."""

    def find_spec(self, fullname: str, path: object = None, target: object = None):
        root = fullname.split(".", 1)[0]
        if root in FORBIDDEN_ROOTS:
            raise AssertionError(
                f"Analytics path attempted to import forbidden LLM module: {fullname}"
            )
        return None


def test_analytics_agent_source_has_no_llm_imports() -> None:
    offenders: list[str] = []
    for path in _iter_analytics_source_files():
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        bad = _imported_roots(tree) & FORBIDDEN_ROOTS
        for root in sorted(bad):
            offenders.append(f"{path.name} imports {root}")
    assert not offenders, "Forbidden LLM imports in AnalyticsAgent:\n" + "\n".join(
        offenders
    )


def test_importing_analytics_agent_does_not_load_llm_modules() -> None:
    before = set(sys.modules)
    importlib.import_module("pis.agents.analytics.metrics")
    importlib.import_module("pis.agents.analytics.agent")
    loaded = set(sys.modules) - before
    offenders = sorted(
        name for name in loaded if name.split(".", 1)[0] in FORBIDDEN_ROOTS
    )
    assert not offenders, f"LLM modules loaded while importing AnalyticsAgent: {offenders}"


def test_analytics_pure_calc_path_does_not_call_llm() -> None:
    """Exercise §13 metrics helpers under an import ban on LLM SDKs."""
    from pis.agents.analytics.metrics import (
        compute_correlation_matrix,
        compute_cumulative_returns,
        compute_equity_curve,
        compute_hhi,
        compute_returns,
        compute_rolling_sharpe,
        compute_rolling_volatility,
        compute_sharpe,
    )

    idx = pd.date_range("2024-01-01", periods=6, freq="D")
    price_levels = pd.Series([100.0, 101.0, 102.0, 101.5, 103.0, 104.0], index=idx)
    prices_frame = pd.DataFrame({"A": price_levels.values}, index=idx)
    holdings = pd.DataFrame({"ticker": ["A"], "quantity": [10.0]})
    returns = compute_returns(price_levels, method="simple")
    finder = _ForbiddenLLMImportFinder()
    sys.meta_path.insert(0, finder)
    try:
        equity = compute_equity_curve(holdings, prices_frame)
        compute_cumulative_returns(equity)
        compute_sharpe(returns)
        compute_rolling_volatility(returns, window=3)
        compute_rolling_sharpe(returns, window=3)
        compute_hhi({"A": 0.6, "B": 0.4})
        compute_correlation_matrix(
            pd.DataFrame({"A": returns, "B": returns * 0.5})
        )
        # Public agent surface must remain importable without touching LLM.
        importlib.import_module("pis.agents.analytics.agent")
    finally:
        sys.meta_path.remove(finder)
