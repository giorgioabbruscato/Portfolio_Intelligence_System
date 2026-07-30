"""Build portfolio-scoped export payloads (CSV / JSON rows). Read-only helpers.

Holdings CSV columns match the §26 import format so exports can round-trip via
``POST /holdings/import``. Metrics and journal CSV omit embeddings and nested
chart series; JSON exports include structured fields suitable for tooling.
"""

from __future__ import annotations

import csv
import io
import json
from datetime import date, datetime
from typing import Any, Mapping, Sequence

from pis.services.holdings_csv import HOLDINGS_CSV_COLUMNS

ExportFormat = str  # "json" | "csv"

HOLDINGS_EXPORT_COLUMNS: tuple[str, ...] = HOLDINGS_CSV_COLUMNS

METRICS_EXPORT_COLUMNS: tuple[str, ...] = (
    "time",
    "portfolio_id",
    "sharpe",
    "drawdown",
    "hhi",
    "beta",
    "exposures_json",
)

JOURNAL_EXPORT_COLUMNS: tuple[str, ...] = (
    "id",
    "date",
    "decision",
    "reasoning_text",
    "status",
    "portfolio_id",
    "outcome_json",
)


def holdings_export_rows(
    rows: Sequence[Mapping[str, Any]],
) -> list[dict[str, Any]]:
    """Normalize holdings rows for JSON (ticker, quantity, avg_cost, portfolio_id)."""
    out: list[dict[str, Any]] = []
    for row in rows:
        out.append(
            {
                "ticker": str(row["ticker"]),
                "quantity": float(row["quantity"]),
                "avg_cost": float(row["avg_cost"]),
                "portfolio_id": str(row["portfolio_id"]),
            }
        )
    return out


def holdings_to_csv(rows: Sequence[Mapping[str, Any]]) -> str:
    """Serialize holdings to CSV text (import-compatible header)."""
    normalized = holdings_export_rows(rows)
    return _dicts_to_csv(HOLDINGS_EXPORT_COLUMNS, normalized)


def metrics_export_rows(
    snapshots: Sequence[Mapping[str, Any]],
) -> list[dict[str, Any]]:
    """Flatten metrics snapshots for JSON export (scalars + exposures)."""
    out: list[dict[str, Any]] = []
    for snap in snapshots:
        time_val = snap["time"]
        if isinstance(time_val, datetime):
            time_str = time_val.isoformat()
        else:
            time_str = str(time_val)
        exposures = snap.get("exposures_json") or {}
        out.append(
            {
                "time": time_str,
                "portfolio_id": str(snap["portfolio_id"]),
                "sharpe": _optional_float(snap.get("sharpe")),
                "drawdown": _optional_float(snap.get("drawdown")),
                "hhi": _optional_float(snap.get("hhi")),
                "beta": _optional_float(snap.get("beta")),
                "exposures_json": exposures,
            }
        )
    return out


def metrics_to_csv(snapshots: Sequence[Mapping[str, Any]]) -> str:
    """Serialize metrics history to CSV (exposures_json as a JSON string)."""
    rows = metrics_export_rows(snapshots)
    csv_rows = [
        {
            **row,
            "exposures_json": json.dumps(row["exposures_json"], separators=(",", ":")),
            "sharpe": "" if row["sharpe"] is None else row["sharpe"],
            "drawdown": "" if row["drawdown"] is None else row["drawdown"],
            "hhi": "" if row["hhi"] is None else row["hhi"],
            "beta": "" if row["beta"] is None else row["beta"],
        }
        for row in rows
    ]
    return _dicts_to_csv(METRICS_EXPORT_COLUMNS, csv_rows)


def journal_export_rows(
    entries: Sequence[Mapping[str, Any]],
) -> list[dict[str, Any]]:
    """Flatten journal entries for JSON export (no embeddings)."""
    out: list[dict[str, Any]] = []
    for entry in entries:
        date_val = entry["date"]
        if isinstance(date_val, date):
            date_str = date_val.isoformat()
        else:
            date_str = str(date_val)
        status = entry.get("status")
        if status is not None and hasattr(status, "value"):
            status = status.value
        out.append(
            {
                "id": int(entry["id"]),
                "date": date_str,
                "decision": str(entry["decision"]),
                "reasoning_text": str(entry["reasoning_text"]),
                "status": None if status is None else str(status),
                "portfolio_id": entry.get("portfolio_id"),
                "outcome_json": entry.get("outcome_json"),
            }
        )
    return out


def journal_to_csv(entries: Sequence[Mapping[str, Any]]) -> str:
    """Serialize journal entries to CSV (outcome_json as a JSON string)."""
    rows = journal_export_rows(entries)
    csv_rows = [
        {
            **row,
            "status": "" if row["status"] is None else row["status"],
            "portfolio_id": "" if row["portfolio_id"] is None else row["portfolio_id"],
            "outcome_json": (
                ""
                if row["outcome_json"] is None
                else json.dumps(row["outcome_json"], separators=(",", ":"))
            ),
        }
        for row in rows
    ]
    return _dicts_to_csv(JOURNAL_EXPORT_COLUMNS, csv_rows)


def _optional_float(value: Any) -> float | None:
    if value is None:
        return None
    return float(value)


def _dicts_to_csv(
    fieldnames: Sequence[str],
    rows: Sequence[Mapping[str, Any]],
) -> str:
    buf = io.StringIO()
    writer = csv.DictWriter(buf, fieldnames=list(fieldnames), extrasaction="ignore")
    writer.writeheader()
    for row in rows:
        writer.writerow({k: row.get(k, "") for k in fieldnames})
    return buf.getvalue()
