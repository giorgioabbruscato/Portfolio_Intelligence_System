"""Tests for BrokerPositionReader protocol with an injected fake.

§29 Verifica: public reader API has no place_order / execute; dir()/inspect;
docs isolation in agents.md + user-guide.md.
"""

from __future__ import annotations

import ast
import inspect
import re
from decimal import Decimal
from pathlib import Path

from pis.agents.market.broker_reader import (
    BrokerPosition,
    BrokerPositionReader,
    FakeBrokerPositionReader,
)

ROOT = Path(__file__).resolve().parents[1]
BROKER_READER_SRC = ROOT / "src" / "pis" / "agents" / "market" / "broker_reader.py"

_FORBIDDEN_TRADE_ATTRS = frozenset(
    {
        "place_order",
        "execute_trade",
        "execute_order",
        "execute",
        "submit_order",
        "buy",
        "sell",
        "rebalance",
    }
)


def _public_callable_names(obj: object) -> set[str]:
    names = {
        name
        for name, _ in inspect.getmembers(obj, predicate=callable)
        if not name.startswith("_")
    }
    if isinstance(obj, type):
        names |= {
            name
            for name, value in vars(obj).items()
            if callable(value) and not name.startswith("_")
        }
    return names


def test_fake_reader_satisfies_protocol() -> None:
    reader: BrokerPositionReader = FakeBrokerPositionReader()
    assert isinstance(reader, BrokerPositionReader)


def test_fake_reader_returns_fixture_positions() -> None:
    pos = BrokerPosition(
        ticker="VWCE",
        quantity=Decimal("10"),
        avg_cost=Decimal("95.50"),
        currency="EUR",
        external_id="brk-1",
    )
    reader = FakeBrokerPositionReader(positions=[pos])

    result = reader.list_positions(account_id="acct-a")

    assert reader.calls == ["acct-a"]
    assert result == [pos]
    assert result[0].ticker == "VWCE"
    assert result[0].quantity == Decimal("10")
    assert result[0].avg_cost == Decimal("95.50")


def test_reader_public_api_has_no_trade_methods() -> None:
    """HITL isolation: reader surface must not expose order/execution methods."""
    reader = FakeBrokerPositionReader()
    names = set(dir(reader)) | set(dir(BrokerPositionReader))
    names |= _public_callable_names(FakeBrokerPositionReader)
    names |= _public_callable_names(reader)
    offenders = sorted(names & _FORBIDDEN_TRADE_ATTRS)
    assert not offenders, f"BrokerPositionReader exposes trade methods: {offenders}"
    assert "list_positions" in dir(reader)
    assert "list_positions" in _public_callable_names(FakeBrokerPositionReader)


def test_broker_reader_source_defines_no_trade_methods() -> None:
    """Static isolation: broker_reader.py must not define trading methods."""
    tree = ast.parse(BROKER_READER_SRC.read_text(encoding="utf-8"))
    defined: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            defined.add(node.name)
    offenders = sorted(defined & _FORBIDDEN_TRADE_ATTRS)
    assert not offenders, f"broker_reader.py defines trade methods: {offenders}"
    assert "list_positions" in defined


def test_agents_and_user_guide_document_broker_reader_no_orders() -> None:
    agents = (ROOT / "docs" / "agents.md").read_text(encoding="utf-8")
    guide = (ROOT / "docs" / "user-guide.md").read_text(encoding="utf-8")
    api = (ROOT / "docs" / "api.md").read_text(encoding="utf-8")

    assert "BrokerPositionReader" in agents
    assert "broker_reader.py" in agents
    assert "FakeBrokerPositionReader" in agents
    assert "isolation" in agents.lower()
    assert re.search(r"(?i)no.?order|read-?only|trading method", agents)
    assert "test_broker_position_reader" in agents

    # Broker §29 subsection must document no-trading-methods isolation.
    broker_section = agents.split("### Broker sync reader", 1)[-1].split("### Extended", 1)[0]
    assert "isolation" in broker_section.lower()
    assert "list_positions" in broker_section
    assert "place_order" not in broker_section.lower()
    assert "execute_trade" not in broker_section.lower()

    assert "isolation" in guide.lower() or "read-only" in guide.lower()
    assert "broker" in guide.lower()
    assert re.search(r"(?i)(no|never).{0,40}(order|trade)", guide)
    assert "Adapter isolation" in guide or "adapter isolation" in guide.lower()

    # User-facing / API docs must not advertise a trading API surface.
    assert "place_order" not in agents.lower()
    assert "place_order" not in guide.lower()
    assert "place_order" not in api.lower()
    assert "execute_trade" not in guide.lower()
    assert "execute_trade" not in api.lower()
