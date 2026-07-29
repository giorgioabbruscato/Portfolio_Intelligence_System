#!/usr/bin/env python3
"""CLI entrypoint: fetch OHLCV for a ticker and store in the database.

Examples:
  python scripts/fetch_prices.py SPY --period 1mo
  python scripts/fetch_prices.py AAPL --period 5d --dry-run
"""

from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence

from pis.agents.market.agent import MarketAgent
from pis.agents.market.fetcher import PriceFetcher
from pis.agents.market.yfinance_fetcher import YFinancePriceFetcher
from pis.db.session import get_session
from pis.models.enums import AssetType


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Fetch and store market prices")
    parser.add_argument("ticker", help="Instrument ticker (e.g. SPY, AAPL)")
    parser.add_argument(
        "--period",
        default="1mo",
        help="yfinance period string (default: 1mo)",
    )
    parser.add_argument(
        "--type",
        dest="asset_type",
        choices=[t.value for t in AssetType],
        default=AssetType.STOCK.value,
        help="Asset type (default: STOCK)",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Fetch only; do not write to the database",
    )
    return parser


def run(
    argv: Sequence[str] | None = None,
    *,
    price_fetcher: PriceFetcher | None = None,
) -> int:
    args = build_parser().parse_args(argv)
    fetcher = price_fetcher or YFinancePriceFetcher()
    asset_type = AssetType(args.asset_type)

    if args.dry_run:
        bars = fetcher.fetch_ohlcv(args.ticker.strip().upper(), args.period)
        print(f"dry-run: fetched {len(bars)} bars for {args.ticker.upper()} ({args.period})")
        return 0

    with get_session() as session:
        agent = MarketAgent(session, price_fetcher=fetcher)
        stored = agent.fetch_and_store(
            args.ticker,
            args.period,
            asset_type=asset_type,
        )
    print(f"stored {len(stored)} bars for {args.ticker.upper()} ({args.period})")
    return 0


def main() -> None:
    raise SystemExit(run())


if __name__ == "__main__":
    main()
