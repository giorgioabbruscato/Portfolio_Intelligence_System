"""Tests for scripts/fetch_prices.py CLI."""

import importlib.util
import sys
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path

from pis.agents.market.fetcher import OhlcvBar

SCRIPT_PATH = Path(__file__).resolve().parents[1] / "scripts" / "fetch_prices.py"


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
