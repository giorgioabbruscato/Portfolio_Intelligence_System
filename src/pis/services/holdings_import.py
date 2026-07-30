"""HITL holdings CSV import: dry-run report or explicit apply (upsert).

Parse stays in ``holdings_csv`` (no DB). This module plans/applies upserts.
Apply mutates holdings only when ``dry_run=False`` (user confirm).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Sequence

from sqlalchemy import select
from sqlalchemy.orm import Session

from pis.models.asset import Asset
from pis.models.enums import AssetType
from pis.models.holding import DEFAULT_PORTFOLIO_ID, Holding
from pis.models.portfolio import Portfolio
from pis.models.user import User
from pis.services.holdings_csv import (
    HoldingCsvParseResult,
    HoldingCsvRow,
    HoldingCsvRowError,
    parse_holdings_csv,
)


@dataclass(frozen=True, slots=True)
class HoldingImportRowResult:
    """One planned or applied row in an import report."""

    line_number: int
    status: str  # would_create | would_update | created | updated | error
    ticker: str | None = None
    portfolio_id: str | None = None
    quantity: float | None = None
    avg_cost: float | None = None
    holding_id: int | None = None
    message: str | None = None


@dataclass(slots=True)
class HoldingImportResult:
    """Aggregate dry-run / apply outcome for a holdings CSV import."""

    dry_run: bool
    rows: list[HoldingImportRowResult] = field(default_factory=list)
    parse_errors: list[HoldingCsvRowError] = field(default_factory=list)

    @property
    def applied_count(self) -> int:
        return sum(1 for r in self.rows if r.status in ("created", "updated"))

    @property
    def planned_count(self) -> int:
        return sum(1 for r in self.rows if r.status in ("would_create", "would_update"))

    @property
    def error_count(self) -> int:
        # Parse failures are also mirrored as status="error" rows.
        return sum(1 for r in self.rows if r.status == "error")


def _portfolio_accessible(portfolio: Portfolio, owner: User | None) -> bool:
    """Match ``require_portfolio`` visibility: owned rows scoped to ``owner``."""
    if owner is None or portfolio.owner_user_id is None:
        return True
    return portfolio.owner_user_id == owner.id


def import_holdings_csv(
    session: Session,
    source: str | bytes | Sequence[str],
    *,
    dry_run: bool = True,
    default_portfolio_id: str = DEFAULT_PORTFOLIO_ID,
    default_asset_type: AssetType = AssetType.STOCK,
    default_currency: str = "USD",
    owner: User | None = None,
) -> HoldingImportResult:
    """Parse CSV and either report planned upserts (dry-run) or apply them.

    Parameters
    ----------
    dry_run:
        When ``True`` (default), inspect DB and return would_create/would_update
        without writing. When ``False``, upsert assets/holdings and commit.
    default_portfolio_id:
        Used when a CSV row omits portfolio / portfolio_id.
    owner:
        When set (multi-user), every row's ``portfolio_id`` must be visible to
        this user (same rules as ``require_portfolio``). Unauthorized or missing
        portfolios become row errors and are skipped — no writes for those rows.
    """
    parsed: HoldingCsvParseResult = parse_holdings_csv(
        source,
        default_portfolio_id=default_portfolio_id,
    )
    result = HoldingImportResult(dry_run=dry_run, parse_errors=list(parsed.errors))

    for err in parsed.errors:
        result.rows.append(
            HoldingImportRowResult(
                line_number=err.line_number,
                status="error",
                message=err.message,
            )
        )

    for row in parsed.rows:
        result.rows.append(
            _process_row(
                session,
                row,
                dry_run=dry_run,
                default_asset_type=default_asset_type,
                default_currency=default_currency,
                owner=owner,
            )
        )

    if not dry_run:
        session.commit()

    return result


def _process_row(
    session: Session,
    row: HoldingCsvRow,
    *,
    dry_run: bool,
    default_asset_type: AssetType,
    default_currency: str,
    owner: User | None = None,
) -> HoldingImportRowResult:
    portfolio_id = row.portfolio_id
    if not portfolio_id:
        return HoldingImportRowResult(
            line_number=row.line_number,
            status="error",
            ticker=row.ticker,
            quantity=row.quantity,
            avg_cost=row.avg_cost,
            message="portfolio_id is required",
        )

    portfolio = session.get(Portfolio, portfolio_id)
    if portfolio is None or not _portfolio_accessible(portfolio, owner):
        return HoldingImportRowResult(
            line_number=row.line_number,
            status="error",
            ticker=row.ticker,
            portfolio_id=portfolio_id,
            quantity=row.quantity,
            avg_cost=row.avg_cost,
            message=f"portfolio not found: {portfolio_id}",
        )

    asset = session.scalar(select(Asset).where(Asset.ticker == row.ticker))
    holding: Holding | None = None
    if asset is not None:
        holding = session.scalar(
            select(Holding).where(
                Holding.portfolio_id == portfolio_id,
                Holding.asset_id == asset.id,
            )
        )

    if dry_run:
        status = "would_update" if holding is not None else "would_create"
        return HoldingImportRowResult(
            line_number=row.line_number,
            status=status,
            ticker=row.ticker,
            portfolio_id=portfolio_id,
            quantity=row.quantity,
            avg_cost=row.avg_cost,
            holding_id=holding.id if holding is not None else None,
            message=None,
        )

    if asset is None:
        asset = Asset(
            ticker=row.ticker,
            type=default_asset_type,
            currency=default_currency,
            sector=None,
        )
        session.add(asset)
        session.flush()

    if holding is None:
        holding = Holding(
            portfolio_id=portfolio_id,
            asset_id=asset.id,
            quantity=row.quantity,
            avg_cost=row.avg_cost,
        )
        session.add(holding)
        session.flush()
        status = "created"
    else:
        holding.quantity = row.quantity
        holding.avg_cost = row.avg_cost
        session.flush()
        status = "updated"

    return HoldingImportRowResult(
        line_number=row.line_number,
        status=status,
        ticker=row.ticker,
        portfolio_id=portfolio_id,
        quantity=row.quantity,
        avg_cost=row.avg_cost,
        holding_id=holding.id,
        message=None,
    )
