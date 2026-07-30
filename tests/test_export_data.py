"""Unit tests for portfolio-scoped export CSV/JSON helpers (§26)."""

from __future__ import annotations

from datetime import UTC, date, datetime

from pis.services.export_data import (
    holdings_export_rows,
    holdings_to_csv,
    journal_export_rows,
    journal_to_csv,
    metrics_export_rows,
    metrics_to_csv,
)


def test_holdings_csv_matches_import_header() -> None:
    csv_text = holdings_to_csv(
        [
            {
                "ticker": "VWCE",
                "quantity": 10.5,
                "avg_cost": 80.25,
                "portfolio_id": "default",
            }
        ]
    )
    lines = csv_text.strip().splitlines()
    assert lines[0] == "ticker,quantity,avg_cost,portfolio_id"
    assert "VWCE,10.5,80.25,default" in lines[1]


def test_metrics_and_journal_export_rows() -> None:
    snaps = metrics_export_rows(
        [
            {
                "time": datetime(2024, 1, 1, tzinfo=UTC),
                "portfolio_id": "alpha",
                "sharpe": 1.2,
                "drawdown": -0.05,
                "hhi": 0.4,
                "beta": None,
                "exposures_json": {"by_asset": {"AAPL": 1.0}},
            }
        ]
    )
    assert snaps[0]["portfolio_id"] == "alpha"
    assert snaps[0]["time"].startswith("2024-01-01")
    assert snaps[0]["beta"] is None
    csv_m = metrics_to_csv(
        [
            {
                "time": datetime(2024, 1, 1, tzinfo=UTC),
                "portfolio_id": "alpha",
                "sharpe": 1.2,
                "drawdown": -0.05,
                "hhi": 0.4,
                "beta": None,
                "exposures_json": {"by_asset": {"AAPL": 1.0}},
            }
        ]
    )
    assert "sharpe" in csv_m.splitlines()[0]
    assert "alpha" in csv_m

    entries = journal_export_rows(
        [
            {
                "id": 7,
                "date": date(2024, 6, 1),
                "decision": "Hold",
                "reasoning_text": "Stay",
                "status": "accepted",
                "portfolio_id": "alpha",
                "outcome_json": {"ok": True},
            }
        ]
    )
    assert entries[0]["id"] == 7
    assert holdings_export_rows([]) == []
    csv_j = journal_to_csv(
        [
            {
                "id": 7,
                "date": date(2024, 6, 1),
                "decision": "Hold",
                "reasoning_text": "Stay",
                "status": "accepted",
                "portfolio_id": "alpha",
                "outcome_json": {"ok": True},
            }
        ]
    )
    assert "Hold" in csv_j
    assert "ok" in csv_j and "true" in csv_j
