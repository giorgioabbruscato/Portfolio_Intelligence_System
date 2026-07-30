#!/usr/bin/env python3
"""Convert ``market_prices`` to a TimescaleDB hypertable.

Requires tables to exist (create via models / future Alembic migration).
"""

from __future__ import annotations

import sys

from pis.db.engine import create_db_engine
from pis.db.hypertables import create_market_prices_hypertable, is_hypertable
from pis.models.asset import Asset
from pis.models.base import Base
from pis.models.market_price import MarketPrice


def main() -> int:
    engine = create_db_engine()
    Base.metadata.create_all(engine, tables=[Asset.__table__, MarketPrice.__table__])
    with engine.begin() as conn:
        create_market_prices_hypertable(conn)
        ok = is_hypertable(conn)
    engine.dispose()
    if not ok:
        print("error: market_prices is not a hypertable", file=sys.stderr)
        return 1
    print("market_prices is a TimescaleDB hypertable")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
