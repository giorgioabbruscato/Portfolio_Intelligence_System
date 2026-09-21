"""Broker sync HITL endpoints — preview (read-only) and confirm (apply holdings).

Never place orders / execute trades. Confirm mutates PIS holdings only.
"""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from pis.agents.market.broker_reader import (
    BrokerPositionReader,
    FakeBrokerPositionReader,
)
from pis.api.deps import get_current_user, get_db_session, require_api_key, require_portfolio
from pis.config import Settings, get_settings
from pis.models.enums import AssetType
from pis.models.portfolio import DEFAULT_PORTFOLIO_ID
from pis.models.user import User
from pis.services.audit import ACTION_BROKER_SYNC_CONFIRM, record_audit
from pis.services.broker_sync_diff import (
    apply_broker_sync,
    diff_broker_positions_vs_holdings,
)

router = APIRouter(prefix="/brokers", tags=["brokers"])


class BrokerSyncRequest(BaseModel):
    """Shared body for preview and confirm (portfolio + optional broker account)."""

    portfolio_id: str = Field(default=DEFAULT_PORTFOLIO_ID, min_length=1, max_length=64)
    account_id: str | None = Field(default=None, max_length=128)
    default_asset_type: AssetType = AssetType.STOCK
    default_currency: str = Field(default="USD", min_length=1, max_length=8)


class BrokerSyncDiffItemOut(BaseModel):
    action: str
    ticker: str
    portfolio_id: str
    holding_id: int | None = None
    broker_quantity: float | None = None
    broker_avg_cost: float | None = None
    db_quantity: float | None = None
    db_avg_cost: float | None = None
    external_id: str | None = None
    message: str | None = None


class BrokerSyncPreviewOut(BaseModel):
    portfolio_id: str
    account_id: str | None = None
    would_create_count: int
    would_update_count: int
    would_delete_count: int
    unchanged_count: int
    proposed_change_count: int
    items: list[BrokerSyncDiffItemOut]


class BrokerSyncApplyItemOut(BaseModel):
    action: str
    ticker: str
    portfolio_id: str
    holding_id: int | None = None
    quantity: float | None = None
    avg_cost: float | None = None
    external_id: str | None = None
    message: str | None = None


class BrokerSyncConfirmOut(BaseModel):
    portfolio_id: str
    account_id: str | None = None
    applied_count: int
    created_count: int
    updated_count: int
    deleted_count: int
    unchanged_count: int
    items: list[BrokerSyncApplyItemOut]


# Shipped adapters only. Unknown ``BROKER_PROVIDER`` must not fall through to
# an empty fake (that looked like “no positions”). Live names go here when added.
SUPPORTED_BROKER_PROVIDERS = frozenset({"fake"})


def _broker_settings(request: Request) -> Settings:
    """Prefer lifespan-injected settings; fall back to env."""
    settings = getattr(request.app.state, "settings", None)
    if isinstance(settings, Settings):
        return settings
    return get_settings()


def get_broker_position_reader(request: Request) -> BrokerPositionReader:
    """Default reader from ``Settings`` (``BROKER_*``).

    Only ``fake`` is shipped (empty in-memory reader). An unknown
    ``broker_provider`` raises HTTP 400 with an explicit message — never a
    silent empty fake. Credentials for future live readers come only from
    env / ``Settings`` (``broker_api_key``, ``broker_api_secret``,
    ``broker_base_url``, ``broker_account_id``) — never hardcoded. Override
    in tests with ``FakeBrokerPositionReader`` (or another reader).
    Read-only: no orders.
    """
    settings = _broker_settings(request)
    provider = (settings.broker_provider or "fake").lower().strip() or "fake"
    if provider not in SUPPORTED_BROKER_PROVIDERS:
        supported = ", ".join(sorted(SUPPORTED_BROKER_PROVIDERS))
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=(
                f"unsupported broker_provider: {provider!r} "
                f"(supported: {supported})"
            ),
        )
    return FakeBrokerPositionReader(positions=[])


@router.post(
    "/sync/preview",
    response_model=BrokerSyncPreviewOut,
    dependencies=[Depends(require_api_key)],
)
def preview_broker_sync(
    body: BrokerSyncRequest,
    reader: Annotated[BrokerPositionReader, Depends(get_broker_position_reader)],
    session: Session = Depends(get_db_session),
    user: User | None = Depends(get_current_user),
) -> BrokerSyncPreviewOut:
    """Diff broker positions vs holdings — **does not** mutate the DB."""
    require_portfolio(session, body.portfolio_id, owner=user)
    report = diff_broker_positions_vs_holdings(
        session,
        reader,
        portfolio_id=body.portfolio_id,
        account_id=body.account_id,
    )
    return BrokerSyncPreviewOut(
        portfolio_id=report.portfolio_id,
        account_id=report.account_id,
        would_create_count=report.would_create_count,
        would_update_count=report.would_update_count,
        would_delete_count=report.would_delete_count,
        unchanged_count=report.unchanged_count,
        proposed_change_count=report.proposed_change_count,
        items=[
            BrokerSyncDiffItemOut(
                action=i.action,
                ticker=i.ticker,
                portfolio_id=i.portfolio_id,
                holding_id=i.holding_id,
                broker_quantity=i.broker_quantity,
                broker_avg_cost=i.broker_avg_cost,
                db_quantity=i.db_quantity,
                db_avg_cost=i.db_avg_cost,
                external_id=i.external_id,
                message=i.message,
            )
            for i in report.items
        ],
    )


@router.post(
    "/sync/confirm",
    response_model=BrokerSyncConfirmOut,
    dependencies=[Depends(require_api_key)],
)
def confirm_broker_sync(
    body: BrokerSyncRequest,
    reader: Annotated[BrokerPositionReader, Depends(get_broker_position_reader)],
    session: Session = Depends(get_db_session),
    user: User | None = Depends(get_current_user),
) -> BrokerSyncConfirmOut:
    """Apply broker↔holdings plan (upsert/delete). Explicit HITL only; no orders."""
    require_portfolio(session, body.portfolio_id, owner=user)
    outcome = apply_broker_sync(
        session,
        reader,
        portfolio_id=body.portfolio_id,
        account_id=body.account_id,
        default_asset_type=body.default_asset_type,
        default_currency=body.default_currency.strip().upper(),
        commit=False,
    )
    record_audit(
        session,
        action=ACTION_BROKER_SYNC_CONFIRM,
        user=user,
        resource_type="portfolio",
        resource_id=body.portfolio_id,
        details={
            "account_id": body.account_id,
            "applied_count": outcome.applied_count,
            "created_count": outcome.created_count,
            "updated_count": outcome.updated_count,
            "deleted_count": outcome.deleted_count,
        },
        commit=True,
    )
    return BrokerSyncConfirmOut(
        portfolio_id=outcome.portfolio_id,
        account_id=outcome.account_id,
        applied_count=outcome.applied_count,
        created_count=outcome.created_count,
        updated_count=outcome.updated_count,
        deleted_count=outcome.deleted_count,
        unchanged_count=outcome.unchanged_count,
        items=[
            BrokerSyncApplyItemOut(
                action=i.action,
                ticker=i.ticker,
                portfolio_id=i.portfolio_id,
                holding_id=i.holding_id,
                quantity=i.quantity,
                avg_cost=i.avg_cost,
                external_id=i.external_id,
                message=i.message,
            )
            for i in outcome.items
        ],
    )
