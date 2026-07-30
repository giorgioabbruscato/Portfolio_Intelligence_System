"""Unit tests for FX conversion to portfolio base_currency."""

from __future__ import annotations

import pandas as pd
import pytest

from pis.agents.analytics.metrics import (
    MissingFxRateError,
    convert_price_frame_to_base,
    convert_prices_to_base,
    resolve_fx_rate,
)


def test_resolve_fx_rate_identity() -> None:
    assert resolve_fx_rate("EUR", "eur", {}) == 1.0


def test_resolve_fx_rate_direct_and_inverse() -> None:
    rates = {("USD", "EUR"): 0.90}
    assert resolve_fx_rate("USD", "EUR", rates) == pytest.approx(0.90)
    assert resolve_fx_rate("EUR", "USD", rates) == pytest.approx(1.0 / 0.90)


def test_resolve_fx_rate_missing_raises_typed_error() -> None:
    with pytest.raises(MissingFxRateError, match="USD→EUR"):
        resolve_fx_rate("USD", "EUR", {})


def test_convert_prices_to_base_golden() -> None:
    """Holding in USD with EUR base → mark value converted by FX golden."""
    marks = pd.Series({"AAPL": 100.0, "VWCE": 50.0})
    currencies = {"AAPL": "USD", "VWCE": "EUR"}
    rates = {("USD", "EUR"): 0.90}
    converted = convert_prices_to_base(marks, currencies, "EUR", rates)

    assert converted["AAPL"] == pytest.approx(90.0, rel=1e-12)
    assert converted["VWCE"] == pytest.approx(50.0, rel=1e-12)
    # Market values at qty 10 / 20: 900 + 1000 = 1900.
    mv_aapl = 10.0 * float(converted["AAPL"])
    mv_vwce = 20.0 * float(converted["VWCE"])
    assert mv_aapl == pytest.approx(900.0, rel=1e-12)
    assert mv_vwce == pytest.approx(1000.0, rel=1e-12)
    assert mv_aapl / (mv_aapl + mv_vwce) == pytest.approx(900 / 1900, rel=1e-12)


def test_convert_prices_to_base_missing_fx_raises() -> None:
    marks = pd.Series({"AAPL": 100.0})
    with pytest.raises(MissingFxRateError, match="USD→EUR"):
        convert_prices_to_base(marks, {"AAPL": "USD"}, "EUR", {})


def test_convert_price_frame_to_base_scales_columns() -> None:
    frame = pd.DataFrame(
        {"AAPL": [100.0, 110.0], "VWCE": [50.0, 55.0]},
        index=pd.RangeIndex(2),
    )
    out = convert_price_frame_to_base(
        frame,
        {"AAPL": "USD", "VWCE": "EUR"},
        "EUR",
        {("USD", "EUR"): 0.5},
    )
    assert list(out["AAPL"]) == pytest.approx([50.0, 55.0])
    assert list(out["VWCE"]) == pytest.approx([50.0, 55.0])
