"""Structured Advisor proposal schema (text only; numbers come from Analytics)."""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field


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
