"""Pure-Python alert rule evaluation (notify only — never mutate holdings)."""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from pis.agents.analytics.metrics import CASH_SECTOR, CASH_TICKER
from pis.agents.analytics.notifier import AlertNotifier, StubAlertNotifier
from pis.models.alert_event import AlertEvent
from pis.models.alert_rule import AlertRule
from pis.models.enums import AlertMetric, AlertOperator
from pis.models.holding import Holding
from pis.models.metrics_snapshot import MetricsSnapshot
from pis.models.portfolio import Portfolio

logger = logging.getLogger(__name__)

# Float equality tolerance for ``AlertOperator.EQ``.
_EQ_TOLERANCE = 1e-12


@dataclass(frozen=True, slots=True)
class MetricObservation:
    """Resolved metric value plus optional context for ``AlertEvent.details_json``."""

    value: float
    details: dict[str, Any]


def compare_threshold(
    operator: AlertOperator,
    metric_value: float,
    threshold: float,
    *,
    eq_tolerance: float = _EQ_TOLERANCE,
) -> bool:
    """Return True when ``metric_value`` breaches ``threshold`` under ``operator``."""
    if operator is AlertOperator.LT:
        return metric_value < threshold
    if operator is AlertOperator.LTE:
        return metric_value <= threshold
    if operator is AlertOperator.GT:
        return metric_value > threshold
    if operator is AlertOperator.GTE:
        return metric_value >= threshold
    if operator is AlertOperator.EQ:
        return abs(metric_value - threshold) <= eq_tolerance
    raise ValueError(f"unsupported alert operator: {operator!r}")


def resolve_metric_observation(
    metric: AlertMetric,
    snapshot: MetricsSnapshot,
    *,
    cash_balance: float,
) -> MetricObservation | None:
    """Derive the comparable value for ``metric`` from a snapshot (+ cash).

    Returns ``None`` when the metric cannot be evaluated (e.g. missing drawdown).
    """
    if metric is AlertMetric.DRAWDOWN:
        if snapshot.drawdown is None:
            return None
        return MetricObservation(
            value=float(snapshot.drawdown),
            details={"snapshot_time": _snapshot_time_iso(snapshot)},
        )

    if metric is AlertMetric.SHARPE:
        if snapshot.sharpe is None:
            return None
        return MetricObservation(
            value=float(snapshot.sharpe),
            details={"snapshot_time": _snapshot_time_iso(snapshot)},
        )

    if metric is AlertMetric.SECTOR_WEIGHT_MAX:
        exposures = snapshot.exposures_json or {}
        by_sector = exposures.get("by_sector") or {}
        if not by_sector:
            return None
        sector, weight = max(
            ((str(name), float(w)) for name, w in by_sector.items()),
            key=lambda item: item[1],
        )
        return MetricObservation(
            value=weight,
            details={
                "sector": sector,
                "by_sector": {str(k): float(v) for k, v in by_sector.items()},
                "snapshot_time": _snapshot_time_iso(snapshot),
            },
        )

    if metric is AlertMetric.CASH_MIN:
        exposures = snapshot.exposures_json or {}
        by_asset = exposures.get("by_asset") or {}
        by_sector = exposures.get("by_sector") or {}
        cash_weight = float(by_asset.get(CASH_TICKER, 0.0))
        return MetricObservation(
            value=float(cash_balance),
            details={
                "cash_balance": float(cash_balance),
                "cash_weight": cash_weight,
                "cash_sector_weight": float(by_sector.get(CASH_SECTOR, cash_weight)),
                "snapshot_time": _snapshot_time_iso(snapshot),
            },
        )

    raise ValueError(f"unsupported alert metric: {metric!r}")


def _snapshot_time_iso(snapshot: MetricsSnapshot) -> str | None:
    time = snapshot.time
    if time is None:
        return None
    if time.tzinfo is None:
        time = time.replace(tzinfo=UTC)
    return time.isoformat()


def _breach_message(rule: AlertRule, observation: MetricObservation) -> str:
    return (
        f"{rule.metric.value} {rule.operator.value} {rule.threshold}: "
        f"observed {observation.value}"
    )


class AlertEvaluator:
    """Evaluate active ``AlertRule`` rows against a metrics snapshot.

    Persist ``AlertEvent`` on breach only, then optionally invoke an
    ``AlertNotifier`` (stub/log/webhook/email). Never mutates ``holdings`` or
    places orders (notify, don't trade).
    """

    def __init__(
        self,
        session: Session,
        *,
        notifier: AlertNotifier | None = None,
    ) -> None:
        self._session = session
        # Default stub: persist events only (no external I/O).
        self._notifier: AlertNotifier = (
            notifier if notifier is not None else StubAlertNotifier()
        )

    def evaluate(
        self,
        portfolio_id: str,
        *,
        snapshot: MetricsSnapshot | None = None,
    ) -> list[AlertEvent]:
        """Evaluate active rules for ``portfolio_id``; return newly created events.

        Uses ``snapshot`` when provided; otherwise the latest ``metrics_snapshot``
        for the portfolio. Inactive rules are skipped. Missing metric values do
        not create events. After commit, each new event is passed to the
        configured notifier (best-effort; failures are logged).
        """
        snap = snapshot if snapshot is not None else self._latest_snapshot(portfolio_id)
        if snap is None:
            return []

        cash_balance = self._load_cash_balance(portfolio_id)
        holdings_before = self._holdings_fingerprint(portfolio_id)

        rules = list(
            self._session.scalars(
                select(AlertRule).where(
                    AlertRule.portfolio_id == portfolio_id,
                    AlertRule.active.is_(True),
                )
            ).all()
        )

        created: list[AlertEvent] = []
        for rule in rules:
            observation = resolve_metric_observation(
                rule.metric,
                snap,
                cash_balance=cash_balance,
            )
            if observation is None:
                continue
            if not compare_threshold(rule.operator, observation.value, rule.threshold):
                continue
            event = AlertEvent(
                rule_id=rule.id,
                portfolio_id=portfolio_id,
                triggered_at=datetime.now(tz=UTC),
                metric_value=observation.value,
                message=_breach_message(rule, observation),
                details_json=observation.details,
            )
            self._session.add(event)
            created.append(event)

        if created:
            self._session.commit()
            for event in created:
                self._session.refresh(event)
                try:
                    self._notifier.notify(event)
                except Exception:  # noqa: BLE001 — notify is best-effort
                    logger.exception(
                        "alert notifier failed for event_id=%s portfolio_id=%s",
                        event.id,
                        portfolio_id,
                    )

        holdings_after = self._holdings_fingerprint(portfolio_id)
        if holdings_before != holdings_after:
            raise RuntimeError(
                "AlertEvaluator must not mutate holdings "
                f"(portfolio_id={portfolio_id!r})"
            )
        return created

    def _latest_snapshot(self, portfolio_id: str) -> MetricsSnapshot | None:
        return self._session.scalar(
            select(MetricsSnapshot)
            .where(MetricsSnapshot.portfolio_id == portfolio_id)
            .order_by(desc(MetricsSnapshot.time))
            .limit(1)
        )

    def _load_cash_balance(self, portfolio_id: str) -> float:
        portfolio = self._session.get(Portfolio, portfolio_id)
        if portfolio is None or portfolio.cash_balance is None:
            return 0.0
        return float(portfolio.cash_balance)

    def _holdings_fingerprint(
        self, portfolio_id: str
    ) -> tuple[tuple[int, float, float], ...]:
        rows = self._session.execute(
            select(Holding.id, Holding.quantity, Holding.avg_cost)
            .where(Holding.portfolio_id == portfolio_id)
            .order_by(Holding.id)
        ).all()
        return tuple(
            (int(row.id), float(row.quantity), float(row.avg_cost)) for row in rows
        )
