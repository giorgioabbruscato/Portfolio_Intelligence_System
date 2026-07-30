"""BrokerPositionReader protocol — read-only broker positions (HITL; no orders)."""

from decimal import Decimal
from typing import Protocol, runtime_checkable

from pydantic import BaseModel, ConfigDict, Field


class BrokerPosition(BaseModel):
    """Normalized open position from a broker (maps toward holdings fields)."""

    model_config = ConfigDict(frozen=True)

    ticker: str
    quantity: Decimal
    avg_cost: Decimal = Field(default=Decimal("0"))
    currency: str | None = None
    external_id: str | None = None


@runtime_checkable
class BrokerPositionReader(Protocol):
    """Abstract read-only broker source for position sync preview (HITL).

    Implementations **must not** place orders or mutate broker state. Sync apply
    happens only via a later user-confirm path against PIS holdings — never here.
    """

    def list_positions(self, account_id: str | None = None) -> list[BrokerPosition]:
        """Return normalized open positions (optionally scoped by ``account_id``)."""
        ...


class FakeBrokerPositionReader:
    """In-memory ``BrokerPositionReader`` for tests (fixture positions; no I/O)."""

    def __init__(self, positions: list[BrokerPosition] | None = None) -> None:
        self.positions = list(positions) if positions is not None else []
        self.calls: list[str | None] = []

    def list_positions(self, account_id: str | None = None) -> list[BrokerPosition]:
        self.calls.append(account_id)
        return list(self.positions)
