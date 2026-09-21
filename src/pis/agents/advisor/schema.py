"""Structured Advisor proposal schema (text only; numbers come from Analytics)."""

from __future__ import annotations

import math
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

_SKIP_CATALOG_KEYS = frozenset({"time", "portfolio_id"})
_NESTED_METRIC_BAGS = frozenset({"exposures_json", "extended_json"})
_NAME_ALIASES = {"exposures": "exposures_json"}
_FLOAT_REL_TOL = 1e-6
_FLOAT_ABS_TOL = 1e-9


class MetricReference(BaseModel):
    """Reference to a metric already computed in Python (not by the LLM)."""

    model_config = ConfigDict(extra="forbid")

    name: str = Field(..., description="Metric key, e.g. sharpe, drawdown")
    value: float | int | str | dict | list | None = Field(
        ...,
        description="Value supplied in the prompt context from Analytics/DB",
    )


class AdvisorProposal(BaseModel):
    """Human-in-the-loop recommendation: proposal text only, no trade execution."""

    model_config = ConfigDict(extra="forbid")

    proposal: str = Field(..., min_length=1, description="Actionable textual recommendation")
    rationale: str = Field(..., min_length=1, description="Why the proposal follows from context")
    metric_references: list[MetricReference] = Field(
        default_factory=list,
        description="Metrics cited from Analytics input (LLM must not invent numbers)",
    )
    confidence: float | None = Field(
        default=None,
        ge=0.0,
        le=1.0,
        description="Optional model confidence in [0, 1]",
    )


def analytics_metric_catalog(metrics: dict[str, Any] | None) -> dict[str, Any]:
    """Flatten Analytics context metrics into a name → value catalog.

    Top-level snapshot keys (except ``time`` / ``portfolio_id``) are included,
    plus one level of ``exposures_json`` / ``extended_json``. Alias ``exposures``
    maps to ``exposures_json``. Nested keys never overwrite a top-level name.
    """
    if not metrics:
        return {}
    catalog: dict[str, Any] = {}
    for key, value in metrics.items():
        if key in _SKIP_CATALOG_KEYS:
            continue
        catalog[key] = value
    for bag_key in _NESTED_METRIC_BAGS:
        bag = metrics.get(bag_key)
        if isinstance(bag, dict):
            for nested_key, nested_val in bag.items():
                catalog.setdefault(nested_key, nested_val)
    for alias, canonical in _NAME_ALIASES.items():
        if canonical in catalog:
            catalog.setdefault(alias, catalog[canonical])
    return catalog


def _as_number(value: Any) -> float | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return float(value)
    if isinstance(value, float):
        return value if math.isfinite(value) else None
    if isinstance(value, str):
        try:
            parsed = float(value.strip())
        except ValueError:
            return None
        return parsed if math.isfinite(parsed) else None
    return None


def metric_values_equal(expected: Any, actual: Any) -> bool:
    """Compare a cited value to an Analytics catalog value (numeric-tolerant)."""
    if expected is None and actual is None:
        return True
    if expected is None or actual is None:
        return False
    exp_num = _as_number(expected)
    act_num = _as_number(actual)
    if exp_num is not None and act_num is not None:
        return math.isclose(exp_num, act_num, rel_tol=_FLOAT_REL_TOL, abs_tol=_FLOAT_ABS_TOL)
    if isinstance(expected, dict) and isinstance(actual, dict):
        if expected.keys() != actual.keys():
            return False
        return all(metric_values_equal(expected[key], actual[key]) for key in expected)
    if isinstance(expected, list) and isinstance(actual, list):
        if len(expected) != len(actual):
            return False
        return all(metric_values_equal(left, right) for left, right in zip(expected, actual))
    return expected == actual


def _catalog_lookup(catalog: dict[str, Any], name: str) -> tuple[bool, Any]:
    if name in catalog:
        return True, catalog[name]
    lowered = name.casefold()
    matches = [value for key, value in catalog.items() if key.casefold() == lowered]
    if len(matches) == 1:
        return True, matches[0]
    return False, None


def filter_metric_references(
    refs: list[MetricReference],
    metrics: dict[str, Any] | None,
) -> tuple[list[MetricReference], list[MetricReference]]:
    """Split citations into (kept, dropped) against Analytics context metrics.

    A reference is kept only when its name exists in the catalog and its value
    matches the Analytics number. Invented names and mismatched values are
    dropped so the LLM cannot present fabricated metrics as facts.
    """
    catalog = analytics_metric_catalog(metrics)
    kept: list[MetricReference] = []
    dropped: list[MetricReference] = []
    for ref in refs:
        found, expected = _catalog_lookup(catalog, ref.name)
        if found and metric_values_equal(expected, ref.value):
            kept.append(ref)
        else:
            dropped.append(ref)
    return kept, dropped
