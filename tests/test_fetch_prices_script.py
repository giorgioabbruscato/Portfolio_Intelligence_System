"""Tests for scripts/fetch_prices.py CLI."""

import importlib.util
import sys
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path

from pis.agents.market.fetcher import OhlcvBar

REPO_ROOT = Path(__file__).resolve().parents[1]
SCRIPT_PATH = REPO_ROOT / "scripts" / "fetch_prices.py"
CRONTAB_EXAMPLE = REPO_ROOT / "scripts" / "crontab.example"
COMPOSE_FILE = REPO_ROOT / "docker-compose.yml"
README = REPO_ROOT / "README.md"


def _load_fetch_prices():
    spec = importlib.util.spec_from_file_location("fetch_prices_script", SCRIPT_PATH)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


class _FakeFetcher:
    def __init__(self) -> None:
        self.calls: list[tuple[str, str]] = []

    def fetch_ohlcv(self, ticker: str, period: str) -> list[OhlcvBar]:
        self.calls.append((ticker, period))
        return [
            OhlcvBar(
                time=datetime(2024, 1, 2, tzinfo=UTC),
                open=Decimal("1"),
                high=Decimal("2"),
                low=Decimal("0.5"),
                close=Decimal("1.5"),
                volume=Decimal("10"),
            )
        ]


def test_fetch_prices_dry_run_with_mock_fetcher_exits_zero() -> None:
    mod = _load_fetch_prices()
    fetcher = _FakeFetcher()
    code = mod.run(["SPY", "--period", "5d", "--dry-run"], price_fetcher=fetcher)
    assert code == 0
    assert fetcher.calls == [("SPY", "5d")]


def test_scheduled_fetch_docs_and_compose_profile_present() -> None:
    """Verifica: cron example + compose profile documented; dry-run path unchanged."""
    crontab = CRONTAB_EXAMPLE.read_text(encoding="utf-8")
    assert "scripts/fetch_prices.py" in crontab
    assert "--dry-run" in crontab

    compose = COMPOSE_FILE.read_text(encoding="utf-8")
    assert "fetch-prices:" in compose
    assert 'profiles: ["fetch"]' in compose
    assert "scripts/fetch_prices.py" in compose

    readme = README.read_text(encoding="utf-8")
    assert "Scheduled jobs" in readme or "Scheduled price fetch" in readme
    assert "scripts/fetch_prices.py" in readme
    assert "crontab.example" in readme
    assert "--profile fetch" in readme
