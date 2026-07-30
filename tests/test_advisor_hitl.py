"""Human-in-the-Loop checks for AdvisorAgent public API."""

import inspect

import pytest
from sqlalchemy import func, select, text

from pis.agents.advisor.agent import AdvisorAgent, static_json_llm
from pis.agents.advisor.context import AdvisorContext
from pis.db.engine import create_db_engine, create_session_factory
from pis.models.asset import Asset
from pis.models.base import Base
from pis.models.enums import AssetType
from pis.models.holding import Holding

FORBIDDEN_METHOD_NAMES = frozenset(
    {
        "execute_trade",
        "execute_order",
        "place_order",
        "buy",
        "sell",
        "rebalance",
        "update_holding",
        "mutate_holdings",
    }
)


class _StubContextBuilder:
    def build(self, portfolio_id: str, *, query_text: str, journal_top_k: int = 3):
        return AdvisorContext(
            portfolio_id=portfolio_id,
            holdings=[{"ticker": "AAPL", "quantity": 5.0}],
            metrics={"sharpe": 0.9, "drawdown": -0.02, "exposures_json": {}},
            similar_journal_entries=[],
        )


def test_advisor_public_api_has_no_trade_execution_methods() -> None:
    public = {
        name
        for name, _ in inspect.getmembers(AdvisorAgent, predicate=inspect.isfunction)
        if not name.startswith("_")
    }
    # Also include unbound methods from the class dict.
    public |= {
        name
        for name, value in vars(AdvisorAgent).items()
        if callable(value) and not name.startswith("_")
    }
    offenders = sorted(public & FORBIDDEN_METHOD_NAMES)
    assert not offenders, f"AdvisorAgent exposes trade methods: {offenders}"
    assert "advise" in public


@pytest.mark.integration
def test_advise_does_not_mutate_holdings() -> None:
    engine = create_db_engine()
    tables = [Asset.__table__, Holding.__table__]
    with engine.begin() as conn:
        for table in reversed(tables):
            conn.execute(text(f"DROP TABLE IF EXISTS {table.name} CASCADE"))
    Base.metadata.create_all(engine, tables=tables)
    factory = create_session_factory(engine)
    session = factory()
    try:
        asset = Asset(ticker="AAPL", type=AssetType.STOCK, currency="USD", sector="Tech")
        session.add(asset)
        session.flush()
        session.add(Holding(asset_id=asset.id, quantity=5.0, avg_cost=150.0))
        session.commit()

        before_qty = session.scalar(select(Holding.quantity).where(Holding.asset_id == asset.id))
        before_count = session.scalar(select(func.count()).select_from(Holding))

        payload = {
            "proposal": "Do nothing",
            "rationale": "HITL only",
            "metric_references": [],
            "confidence": 0.5,
        }
        agent = AdvisorAgent(
            session,
            llm=static_json_llm(payload),
            context_builder=_StubContextBuilder(),
        )
        agent.advise("default", "Any trades?")

        after_qty = session.scalar(select(Holding.quantity).where(Holding.asset_id == asset.id))
        after_count = session.scalar(select(func.count()).select_from(Holding))
        assert after_qty == before_qty == 5.0
        assert after_count == before_count == 1
    finally:
        session.close()
        with engine.begin() as conn:
            for table in reversed(tables):
                conn.execute(text(f"DROP TABLE IF EXISTS {table.name} CASCADE"))
        engine.dispose()
