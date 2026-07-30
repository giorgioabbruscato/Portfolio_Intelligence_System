"""DoD: numeric math stays in Python; embeddings are journal-only."""

import ast
from pathlib import Path

import pis.agents.analytics as analytics_pkg
import pis.agents.market as market_pkg
import pis.agents.journal as journal_pkg
import pis.agents.advisor as advisor_pkg

FORBIDDEN_LLM_ROOTS = frozenset(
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


def _package_py_files(pkg) -> list[Path]:
    root = Path(pkg.__file__).resolve().parent
    return sorted(root.glob("*.py"))


def test_market_and_analytics_have_no_llm_imports() -> None:
    offenders: list[str] = []
    for pkg in (market_pkg, analytics_pkg):
        for path in _package_py_files(pkg):
            bad = _imported_roots(path) & FORBIDDEN_LLM_ROOTS
            for root in sorted(bad):
                offenders.append(f"{path} imports {root}")
    assert not offenders


def test_journal_owns_embeddings_advisor_does_not_import_pgvector() -> None:
    journal_files = _package_py_files(journal_pkg)
    assert any("embeddings" in p.name for p in journal_files)

    advisor_offenders: list[str] = []
    for path in _package_py_files(advisor_pkg):
        roots = _imported_roots(path)
        if "pgvector" in roots:
            advisor_offenders.append(str(path))
    assert not advisor_offenders

    # Analytics metrics module must expose pure numeric helpers (source of truth for math).
    metrics_path = Path(analytics_pkg.__file__).resolve().parent / "metrics.py"
    source = metrics_path.read_text(encoding="utf-8")
    for name in (
        "compute_returns",
        "compute_volatility",
        "compute_sharpe",
        "compute_rolling_volatility",
        "compute_rolling_sharpe",
        "compute_max_drawdown",
        "compute_exposures",
        "compute_equity_curve",
        "compute_cumulative_returns",
    ):
        assert f"def {name}" in source
