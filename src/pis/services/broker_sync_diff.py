"""Broker vs holdings diff + HITL apply (confirm path only).

Preview (``diff_*``) never writes. ``apply_broker_sync`` / ``apply_broker_sync_report``
mutate holdings only when called from an explicit user confirm — never place orders.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from pis.agents.market.broker_reader import BrokerPosition, BrokerPositionReader
from pis.models.asset import Asset
from pis.models.enums import AssetType
from pis.models.holding import Holding
from pis.models.portfolio import DEFAULT_PORTFOLIO_ID


def _norm_ticker(ticker: str) -> str:
    return ticker.strip().upper()


def _as_float(value: Decimal | float | int) -> float:
    return float(value)


def _qty_cost_equal(
    left_qty: float,
    left_cost: float,
    right_qty: float,
    right_cost: float,
    *,
    tol: float = 1e-9,
) -> bool:
    return abs(left_qty - right_qty) <= tol and abs(left_cost - right_cost) <= tol


@dataclass(frozen=True, slots=True)
class BrokerSyncDiffItem:
    """One proposed change (or unchanged row) in a broker sync preview."""

    action: str  # would_create | would_update | would_delete | unchanged
    ticker: str
    portfolio_id: str
    holding_id: int | None = None
    broker_quantity: float | None = None
    broker_avg_cost: float | None = None
    db_quantity: float | None = None
    db_avg_cost: float | None = None
    external_id: str | None = None
    message: str | None = None


@dataclass(slots=True)
class BrokerSyncDiffReport:
    """Aggregate preview of broker positions vs DB holdings (read-only)."""

    portfolio_id: str
    account_id: str | None = None
    items: list[BrokerSyncDiffItem] = field(default_factory=list)

    @property
    def would_create_count(self) -> int:
        return sum(1 for i in self.items if i.action == "would_create")

    @property
    def would_update_count(self) -> int:
        return sum(1 for i in self.items if i.action == "would_update")

    @property
    def would_delete_count(self) -> int:
        return sum(1 for i in self.items if i.action == "would_delete")

    @property
    def unchanged_count(self) -> int:
        return sum(1 for i in self.items if i.action == "unchanged")

    @property
    def proposed_change_count(self) -> int:
        return (
            self.would_create_count
            + self.would_update_count
            + self.would_delete_count
        )


def diff_broker_positions_vs_holdings(
    session: Session,
    reader: BrokerPositionReader,
    *,
    portfolio_id: str = DEFAULT_PORTFOLIO_ID,
    account_id: str | None = None,
) -> BrokerSyncDiffReport:
    """Diff broker positions against holdings for ``portfolio_id`` (no writes).

    Matching key is normalized ticker (case-insensitive). Duplicate broker
    tickers: last position wins. Holdings present in DB but absent from the
    broker list are proposed as ``would_delete``.
    """
    positions = reader.list_positions(account_id)
    return diff_positions_vs_holdings(
        session,
        positions,
        portfolio_id=portfolio_id,
        account_id=account_id,
    )


def diff_positions_vs_holdings(
    session: Session,
    positions: list[BrokerPosition],
    *,
    portfolio_id: str = DEFAULT_PORTFOLIO_ID,
    account_id: str | None = None,
) -> BrokerSyncDiffReport:
    """Pure-ish compare of already-fetched positions vs DB (still read-only)."""
    report = BrokerSyncDiffReport(portfolio_id=portfolio_id, account_id=account_id)

    broker_by_ticker: dict[str, BrokerPosition] = {}
    for pos in positions:
        broker_by_ticker[_norm_ticker(pos.ticker)] = pos

    holdings = session.scalars(
        select(Holding)
        .where(Holding.portfolio_id == portfolio_id)
        .options(joinedload(Holding.asset))
    ).unique().all()

    db_by_ticker: dict[str, Holding] = {}
    for holding in holdings:
        ticker = _norm_ticker(holding.asset.ticker)
        db_by_ticker[ticker] = holding

    for ticker, pos in sorted(broker_by_ticker.items()):
        b_qty = _as_float(pos.quantity)
        b_cost = _as_float(pos.avg_cost)
        holding = db_by_ticker.get(ticker)
        if holding is None:
            report.items.append(
                BrokerSyncDiffItem(
                    action="would_create",
                    ticker=ticker,
                    portfolio_id=portfolio_id,
                    broker_quantity=b_qty,
                    broker_avg_cost=b_cost,
                    external_id=pos.external_id,
                    message="broker position not in holdings",
                )
            )
            continue

        db_qty = float(holding.quantity)
        db_cost = float(holding.avg_cost)
        if _qty_cost_equal(b_qty, b_cost, db_qty, db_cost):
            report.items.append(
                BrokerSyncDiffItem(
                    action="unchanged",
                    ticker=ticker,
                    portfolio_id=portfolio_id,
                    holding_id=holding.id,
                    broker_quantity=b_qty,
                    broker_avg_cost=b_cost,
                    db_quantity=db_qty,
                    db_avg_cost=db_cost,
                    external_id=pos.external_id,
                )
            )
        else:
            report.items.append(
                BrokerSyncDiffItem(
                    action="would_update",
                    ticker=ticker,
                    portfolio_id=portfolio_id,
                    holding_id=holding.id,
                    broker_quantity=b_qty,
                    broker_avg_cost=b_cost,
                    db_quantity=db_qty,
                    db_avg_cost=db_cost,
                    external_id=pos.external_id,
                    message="quantity and/or avg_cost mismatch",
                )
            )

    for ticker, holding in sorted(db_by_ticker.items()):
        if ticker in broker_by_ticker:
            continue
        report.items.append(
            BrokerSyncDiffItem(
                action="would_delete",
                ticker=ticker,
                portfolio_id=portfolio_id,
                holding_id=holding.id,
                db_quantity=float(holding.quantity),
                db_avg_cost=float(holding.avg_cost),
                message="holding not present at broker",
            )
        )

    return report


@dataclass(frozen=True, slots=True)
class BrokerSyncApplyItem:
    """One applied (or unchanged) row after HITL confirm."""

    action: str  # created | updated | deleted | unchanged
    ticker: str
    portfolio_id: str
    holding_id: int | None = None
    quantity: float | None = None
    avg_cost: float | None = None
    external_id: str | None = None
    message: str | None = None


@dataclass(slots=True)
class BrokerSyncApplyReport:
    """Outcome of applying a broker sync plan (confirm path only)."""

    portfolio_id: str
    account_id: str | None = None
    items: list[BrokerSyncApplyItem] = field(default_factory=list)

    @property
    def created_count(self) -> int:
        return sum(1 for i in self.items if i.action == "created")

    @property
    def updated_count(self) -> int:
        return sum(1 for i in self.items if i.action == "updated")

    @property
    def deleted_count(self) -> int:
        return sum(1 for i in self.items if i.action == "deleted")

    @property
    def unchanged_count(self) -> int:
        return sum(1 for i in self.items if i.action == "unchanged")

    @property
    def applied_count(self) -> int:
        return self.created_count + self.updated_count + self.deleted_count


def apply_broker_sync(
    session: Session,
    reader: BrokerPositionReader,
    *,
    portfolio_id: str = DEFAULT_PORTFOLIO_ID,
    account_id: str | None = None,
    default_asset_type: AssetType = AssetType.STOCK,
    default_currency: str = "USD",
    commit: bool = True,
) -> BrokerSyncApplyReport:
    """Re-diff broker positions vs holdings, then upsert/delete holdings.

    Call only from an explicit HITL confirm path. Never places broker orders.
    """
    preview = diff_broker_positions_vs_holdings(
        session,
        reader,
        portfolio_id=portfolio_id,
        account_id=account_id,
    )
    return apply_broker_sync_report(
        session,
        preview,
        default_asset_type=default_asset_type,
        default_currency=default_currency,
        commit=commit,
    )


def apply_broker_sync_report(
    session: Session,
    report: BrokerSyncDiffReport,
    *,
    default_asset_type: AssetType = AssetType.STOCK,
    default_currency: str = "USD",
    commit: bool = True,
) -> BrokerSyncApplyReport:
    """Apply a preview report: create / update / delete holdings (no orders)."""
    outcome = BrokerSyncApplyReport(
        portfolio_id=report.portfolio_id,
        account_id=report.account_id,
    )

    for item in report.items:
        if item.action == "unchanged":
            outcome.items.append(
                BrokerSyncApplyItem(
                    action="unchanged",
                    ticker=item.ticker,
                    portfolio_id=item.portfolio_id,
                    holding_id=item.holding_id,
                    quantity=item.db_quantity,
                    avg_cost=item.db_avg_cost,
                    external_id=item.external_id,
                )
            )
            continue

        if item.action == "would_create":
            assert item.broker_quantity is not None
            assert item.broker_avg_cost is not None
            currency = default_currency
            asset = session.scalar(
                select(Asset).where(Asset.ticker == item.ticker)
            )
            if asset is None:
                asset = Asset(
                    ticker=item.ticker,
                    type=default_asset_type,
                    currency=currency,
                    sector=None,
                )
                session.add(asset)
                session.flush()
            holding = Holding(
                portfolio_id=item.portfolio_id,
                asset_id=asset.id,
                quantity=item.broker_quantity,
                avg_cost=item.broker_avg_cost,
            )
            session.add(holding)
            session.flush()
            outcome.items.append(
                BrokerSyncApplyItem(
                    action="created",
                    ticker=item.ticker,
                    portfolio_id=item.portfolio_id,
                    holding_id=holding.id,
                    quantity=item.broker_quantity,
                    avg_cost=item.broker_avg_cost,
                    external_id=item.external_id,
                )
            )
            continue

        if item.action == "would_update":
            assert item.holding_id is not None
            assert item.broker_quantity is not None
            assert item.broker_avg_cost is not None
            holding = session.get(Holding, item.holding_id)
            if holding is None:
                outcome.items.append(
                    BrokerSyncApplyItem(
                        action="unchanged",
                        ticker=item.ticker,
                        portfolio_id=item.portfolio_id,
                        holding_id=item.holding_id,
                        message="holding missing at apply time; skipped",
                    )
                )
                continue
            holding.quantity = item.broker_quantity
            holding.avg_cost = item.broker_avg_cost
            session.flush()
            outcome.items.append(
                BrokerSyncApplyItem(
                    action="updated",
                    ticker=item.ticker,
                    portfolio_id=item.portfolio_id,
                    holding_id=holding.id,
                    quantity=item.broker_quantity,
                    avg_cost=item.broker_avg_cost,
                    external_id=item.external_id,
                )
            )
            continue

        if item.action == "would_delete":
            assert item.holding_id is not None
            holding = session.get(Holding, item.holding_id)
            if holding is None:
                outcome.items.append(
                    BrokerSyncApplyItem(
                        action="unchanged",
                        ticker=item.ticker,
                        portfolio_id=item.portfolio_id,
                        holding_id=item.holding_id,
                        message="holding already absent; skipped",
                    )
                )
                continue
            session.delete(holding)
            session.flush()
            outcome.items.append(
                BrokerSyncApplyItem(
                    action="deleted",
                    ticker=item.ticker,
                    portfolio_id=item.portfolio_id,
                    holding_id=item.holding_id,
                    quantity=item.db_quantity,
                    avg_cost=item.db_avg_cost,
                )
            )

    if commit:
        session.commit()

    return outcome
