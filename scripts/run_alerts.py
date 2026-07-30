#!/usr/bin/env python3
"""CLI: recompute metrics snapshots and evaluate notify-only alert rules.

Runs ``AnalyticsAgent.compute_and_persist`` then ``AlertEvaluator.evaluate`` per
portfolio (optional ``AlertNotifier`` from Settings after persist). Never mutates
holdings and never places orders (notify, don't trade).

Examples:
  python scripts/run_alerts.py
  python scripts/run_alerts.py --portfolio-id default
  python scripts/run_alerts.py --dry-run
"""

from __future__ import annotations

import argparse
import sys
from collections.abc import Callable, Sequence
from contextlib import AbstractContextManager
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from pis.agents.analytics.agent import AnalyticsAgent
from pis.agents.analytics.alerts import AlertEvaluator
from pis.agents.analytics.notifier import AlertNotifier, get_alert_notifier
from pis.db.session import get_session
from pis.models.holding import Holding
from pis.models.portfolio import Portfolio

SessionFactory = Callable[[], AbstractContextManager[Session]]


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=(
            "Compute metrics snapshots and evaluate alert rules "
            "(notify only — no holdings mutation, no trades)"
        )
    )
    parser.add_argument(
        "--portfolio-id",
        default=None,
        help="Portfolio id to process (default: all portfolios)",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Print plan only; do not open DB or write snapshots/events",
    )
    return parser


def _holdings_fingerprint(
    session: Session, portfolio_id: str
) -> tuple[tuple[int, float, float], ...]:
    rows = session.execute(
        select(Holding.id, Holding.quantity, Holding.avg_cost)
        .where(Holding.portfolio_id == portfolio_id)
        .order_by(Holding.id)
    ).all()
    return tuple(
        (int(row.id), float(row.quantity), float(row.avg_cost)) for row in rows
    )


def process_portfolio(
    session: Session,
    portfolio_id: str,
    *,
    analytics_agent: AnalyticsAgent | None = None,
    alert_evaluator: AlertEvaluator | None = None,
    notifier: AlertNotifier | None = None,
) -> dict[str, Any]:
    """Compute snapshot + evaluate alerts for one portfolio.

    Returns a summary dict. Raises if holdings are mutated.
    Optional ``notifier`` (default from ``get_alert_notifier`` / Settings) runs
    after events are persisted; stub = persist only.
    """
    analytics = analytics_agent or AnalyticsAgent(session)
    alert_notifier = notifier if notifier is not None else get_alert_notifier()
    evaluator = alert_evaluator or AlertEvaluator(
        session, notifier=alert_notifier
    )
    before = _holdings_fingerprint(session, portfolio_id)

    snapshot = analytics.compute_and_persist(portfolio_id)
    events = evaluator.evaluate(portfolio_id, snapshot=snapshot)

    after = _holdings_fingerprint(session, portfolio_id)
    if before != after:
        raise RuntimeError(
            "run_alerts must not mutate holdings "
            f"(portfolio_id={portfolio_id!r})"
        )

    return {
        "portfolio_id": portfolio_id,
        "snapshot_time": snapshot.time.isoformat() if snapshot.time else None,
        "events_created": len(events),
    }


def _resolve_portfolio_ids(session: Session, portfolio_id: str | None) -> list[str]:
    if portfolio_id is not None:
        pid = portfolio_id.strip()
        if not pid:
            raise ValueError("portfolio-id must be non-empty")
        row = session.get(Portfolio, pid)
        if row is None:
            raise ValueError(f"unknown portfolio_id={pid!r}")
        return [pid]
    return list(session.scalars(select(Portfolio.id).order_by(Portfolio.id)).all())


def run(
    argv: Sequence[str] | None = None,
    *,
    session_factory: SessionFactory | None = None,
) -> int:
    args = build_parser().parse_args(argv)

    if args.dry_run:
        target = (
            f"portfolio_id={args.portfolio_id.strip()!r}"
            if args.portfolio_id
            else "all portfolios"
        )
        print(
            f"dry-run: would compute_and_persist + evaluate alerts for {target} "
            "(no DB writes; holdings unchanged)"
        )
        return 0

    factory = session_factory or get_session
    failures: list[str] = []

    with factory() as session:
        try:
            portfolio_ids = _resolve_portfolio_ids(session, args.portfolio_id)
        except ValueError as exc:
            print(f"error: {exc}", file=sys.stderr)
            return 1

        if not portfolio_ids:
            print("no portfolios found; nothing to do")
            return 0

        for portfolio_id in portfolio_ids:
            try:
                summary = process_portfolio(session, portfolio_id)
            except Exception as exc:  # noqa: BLE001 — per-portfolio job isolation
                failures.append(portfolio_id)
                print(
                    f"error: portfolio_id={portfolio_id!r}: {exc}",
                    file=sys.stderr,
                )
                continue
            print(
                f"ok: portfolio_id={summary['portfolio_id']} "
                f"snapshot={summary['snapshot_time']} "
                f"events_created={summary['events_created']}"
            )

    if failures:
        print(
            f"failed for {len(failures)} portfolio(s): {', '.join(failures)}",
            file=sys.stderr,
        )
        return 1
    return 0


def main() -> None:
    raise SystemExit(run())


if __name__ == "__main__":
    main()
