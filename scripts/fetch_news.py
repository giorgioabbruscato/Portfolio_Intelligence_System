#!/usr/bin/env python3
"""CLI entrypoint: fetch news headlines for a ticker or portfolio and store them.

Examples:
  python scripts/fetch_news.py --ticker AAPL --limit 5
  python scripts/fetch_news.py --portfolio-id default --limit 10
  python scripts/fetch_news.py --ticker SPY --dry-run
"""

from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence

from pis.agents.market.agent import MarketAgent
from pis.agents.market.news_fetcher import FakeNewsFetcher, NewsFetcher
from pis.db.session import get_session


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Fetch and store market news headlines",
    )
    target = parser.add_mutually_exclusive_group(required=True)
    target.add_argument("--ticker", help="Instrument ticker (e.g. AAPL, SPY)")
    target.add_argument(
        "--portfolio-id",
        dest="portfolio_id",
        help="Fetch headlines for every holding ticker in the portfolio",
    )
    parser.add_argument(
        "--limit",
        type=int,
        default=10,
        help="Max headlines per ticker (default: 10)",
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
    news_fetcher: NewsFetcher | None = None,
) -> int:
    args = build_parser().parse_args(argv)
    if args.limit < 1:
        print("error: --limit must be >= 1", file=sys.stderr)
        return 2

    fetcher = news_fetcher or FakeNewsFetcher()

    if args.dry_run:
        if args.ticker:
            ticker = args.ticker.strip().upper()
            headlines = fetcher.fetch_headlines(ticker, limit=args.limit)
            print(
                f"dry-run: fetched {len(headlines)} headlines for {ticker} "
                f"(limit={args.limit})"
            )
            return 0
        print(
            "dry-run: portfolio mode requires DB to resolve holdings; "
            "pass --ticker for offline dry-run",
            file=sys.stderr,
        )
        return 2

    with get_session() as session:
        agent = MarketAgent(session, news_fetcher=fetcher)
        if args.ticker:
            ticker = args.ticker.strip().upper()
            stored = agent.fetch_and_store_news(ticker, limit=args.limit)
            print(
                f"stored {len(stored)} headlines for {ticker} (limit={args.limit})"
            )
            return 0
        portfolio_id = args.portfolio_id.strip()
        stored = agent.fetch_and_store_news_for_portfolio(
            portfolio_id,
            limit=args.limit,
        )
        print(
            f"stored {len(stored)} headlines for portfolio {portfolio_id} "
            f"(limit={args.limit})"
        )
        return 0


def main() -> None:
    raise SystemExit(run())


if __name__ == "__main__":
    main()
