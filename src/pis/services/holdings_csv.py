"""Parse holdings CSV into structured rows with per-row errors (no DB I/O).

Expected columns (header, case-insensitive):
  - ``ticker`` (required)
  - ``quantity`` (required, >= 0)
  - ``avg_cost`` (required, >= 0)
  - ``portfolio`` or ``portfolio_id`` (optional; omitted → caller default)

This module only parses. Apply / dry-run import is a separate HITL path.
"""

from __future__ import annotations

import csv
import io
from dataclasses import dataclass, field
from typing import Any, Mapping, Sequence

# Canonical required + optional column names (documentation / header aliases).
HOLDINGS_CSV_COLUMNS: tuple[str, ...] = (
    "ticker",
    "quantity",
    "avg_cost",
    "portfolio_id",  # optional; alias ``portfolio`` also accepted
)

_REQUIRED = frozenset({"ticker", "quantity", "avg_cost"})
_PORTFOLIO_ALIASES = frozenset({"portfolio", "portfolio_id"})
_MAX_TICKER_LEN = 32
_MAX_PORTFOLIO_LEN = 64


@dataclass(frozen=True, slots=True)
class HoldingCsvRow:
    """One successfully parsed holdings CSV data row (1-based ``line_number``)."""

    line_number: int
    ticker: str
    quantity: float
    avg_cost: float
    portfolio_id: str | None = None


@dataclass(frozen=True, slots=True)
class HoldingCsvRowError:
    """Parse/validation failure for a single CSV row."""

    line_number: int
    message: str
    raw: Mapping[str, str] | None = None


@dataclass(slots=True)
class HoldingCsvParseResult:
    """Aggregate parse outcome: valid rows plus per-row errors."""

    rows: list[HoldingCsvRow] = field(default_factory=list)
    errors: list[HoldingCsvRowError] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.errors


def parse_holdings_csv(
    source: str | bytes | Sequence[str],
    *,
    default_portfolio_id: str | None = None,
) -> HoldingCsvParseResult:
    """Parse holdings CSV text into rows; collect per-row errors without aborting.

    Parameters
    ----------
    source:
        CSV text, UTF-8 bytes, or already-split lines (including header).
    default_portfolio_id:
        If set, applied when a data row omits portfolio / portfolio_id.
        If ``None``, omitted portfolio stays ``None`` on the row.
    """
    text = _coerce_text(source)
    result = HoldingCsvParseResult()
    if not text.strip():
        result.errors.append(
            HoldingCsvRowError(line_number=0, message="CSV is empty", raw=None)
        )
        return result

    reader = csv.DictReader(io.StringIO(text))
    if reader.fieldnames is None:
        result.errors.append(
            HoldingCsvRowError(
                line_number=1,
                message="CSV header row is missing",
                raw=None,
            )
        )
        return result

    field_map = _normalize_header(reader.fieldnames)
    missing = _REQUIRED - set(field_map)
    if missing:
        result.errors.append(
            HoldingCsvRowError(
                line_number=1,
                message=(
                    "Missing required column(s): "
                    + ", ".join(sorted(missing))
                    + f" (expected: {', '.join(HOLDINGS_CSV_COLUMNS)})"
                ),
                raw={str(k): str(k) for k in reader.fieldnames if k is not None},
            )
        )
        return result

    # DictReader yields data rows; first file line is header → data starts at 2.
    for offset, raw_row in enumerate(reader):
        line_number = offset + 2
        if _row_blank(raw_row):
            continue
        normalized = {
            canon: (raw_row.get(original) or "").strip()
            for canon, original in field_map.items()
        }
        parsed, err = _parse_data_row(
            line_number=line_number,
            cells=normalized,
            raw=dict(raw_row),
            default_portfolio_id=default_portfolio_id,
        )
        if err is not None:
            result.errors.append(err)
        if parsed is not None:
            result.rows.append(parsed)

    return result


def _coerce_text(source: str | bytes | Sequence[str]) -> str:
    if isinstance(source, bytes):
        return source.decode("utf-8-sig")
    if isinstance(source, str):
        # Strip BOM if present.
        return source.lstrip("\ufeff")
    return "\n".join(source)


def _normalize_header(fieldnames: Sequence[str | None]) -> dict[str, str]:
    """Map canonical field name → original CSV header key."""
    mapping: dict[str, str] = {}
    for name in fieldnames:
        if name is None:
            continue
        key = name.strip().lower()
        if not key:
            continue
        if key in _PORTFOLIO_ALIASES:
            mapping.setdefault("portfolio_id", name)
            continue
        if key in _REQUIRED or key == "portfolio_id":
            mapping.setdefault(key, name)
    return mapping


def _row_blank(raw_row: Mapping[str, Any]) -> bool:
    return all(not str(v or "").strip() for v in raw_row.values())


def _parse_data_row(
    *,
    line_number: int,
    cells: Mapping[str, str],
    raw: Mapping[str, str],
    default_portfolio_id: str | None,
) -> tuple[HoldingCsvRow | None, HoldingCsvRowError | None]:
    problems: list[str] = []

    ticker_raw = cells.get("ticker", "")
    ticker = ticker_raw.strip().upper()
    if not ticker:
        problems.append("ticker is required")
    elif len(ticker) > _MAX_TICKER_LEN:
        problems.append(f"ticker exceeds {_MAX_TICKER_LEN} characters")

    quantity, q_err = _parse_non_negative_float(cells.get("quantity", ""), "quantity")
    if q_err:
        problems.append(q_err)

    avg_cost, c_err = _parse_non_negative_float(cells.get("avg_cost", ""), "avg_cost")
    if c_err:
        problems.append(c_err)

    portfolio_raw = cells.get("portfolio_id", "").strip()
    portfolio_id: str | None
    if portfolio_raw:
        portfolio_id = portfolio_raw
        if len(portfolio_id) > _MAX_PORTFOLIO_LEN:
            problems.append(f"portfolio_id exceeds {_MAX_PORTFOLIO_LEN} characters")
    else:
        portfolio_id = default_portfolio_id

    if problems:
        return None, HoldingCsvRowError(
            line_number=line_number,
            message="; ".join(problems),
            raw=dict(raw),
        )

    assert quantity is not None and avg_cost is not None  # for type checkers
    return (
        HoldingCsvRow(
            line_number=line_number,
            ticker=ticker,
            quantity=quantity,
            avg_cost=avg_cost,
            portfolio_id=portfolio_id,
        ),
        None,
    )


def _parse_non_negative_float(
    value: str, field_name: str
) -> tuple[float | None, str | None]:
    if value == "":
        return None, f"{field_name} is required"
    try:
        number = float(value.replace(",", ""))
    except ValueError:
        return None, f"{field_name} must be a number (got {value!r})"
    if number < 0:
        return None, f"{field_name} must be >= 0 (got {number})"
    if number != number:  # NaN
        return None, f"{field_name} must be a finite number"
    return number, None
