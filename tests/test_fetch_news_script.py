"""Tests for scripts/fetch_news.py CLI."""

import importlib.util
import sys
from datetime import UTC, datetime
from pathlib import Path

from pis.agents.market.news_fetcher import NewsHeadline

REPO_ROOT = Path(__file__).resolve().parents[1]
SCRIPT_PATH = REPO_ROOT / "scripts" / "fetch_news.py"


def _load_fetch_news():
    spec = importlib.util.spec_from_file_location("fetch_news_script", SCRIPT_PATH)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


class _FakeFetcher:
    def __init__(self) -> None:
        self.calls: list[tuple[str, int]] = []

    def fetch_headlines(self, ticker: str, limit: int = 10) -> list[NewsHeadline]:
        self.calls.append((ticker, limit))
        return [
            NewsHeadline(
                ticker=ticker,
                title=f"{ticker} dry-run headline",
                published_at=datetime(2024, 1, 2, tzinfo=UTC),
            )
        ]


def test_fetch_news_dry_run_with_mock_fetcher_exits_zero() -> None:
    mod = _load_fetch_news()
    fetcher = _FakeFetcher()
    code = mod.run(["--ticker", "SPY", "--limit", "3", "--dry-run"], news_fetcher=fetcher)
    assert code == 0
    assert fetcher.calls == [("SPY", 3)]
