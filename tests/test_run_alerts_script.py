"""Tests for scripts/run_alerts.py CLI (§25 scheduled job)."""

from __future__ import annotations

import importlib.util
import sys
from contextlib import contextmanager
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock

REPO_ROOT = Path(__file__).resolve().parents[1]
SCRIPT_PATH = REPO_ROOT / "scripts" / "run_alerts.py"
CRONTAB_EXAMPLE = REPO_ROOT / "scripts" / "crontab.example"
COMPOSE_FILE = REPO_ROOT / "docker-compose.yml"
README = REPO_ROOT / "README.md"
CONFIGURATION = REPO_ROOT / "docs" / "configuration.md"
ENV_EXAMPLE = REPO_ROOT / ".env.example"


def _load_run_alerts():
    spec = importlib.util.spec_from_file_location("run_alerts_script", SCRIPT_PATH)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def test_run_alerts_dry_run_exits_zero() -> None:
    mod = _load_run_alerts()
    code = mod.run(["--dry-run"])
    assert code == 0
    code_scoped = mod.run(["--portfolio-id", "default", "--dry-run"])
    assert code_scoped == 0


def test_run_alerts_process_portfolio_does_not_mutate_holdings() -> None:
    """Verifica: compute + evaluate path leaves holdings fingerprint unchanged."""
    mod = _load_run_alerts()
    session = MagicMock()
    analytics = MagicMock()
    evaluator = MagicMock()

    snapshot = SimpleNamespace(time=None)
    analytics.compute_and_persist.return_value = snapshot
    evaluator.evaluate.return_value = []

    # Same fingerprint before and after (id, qty, avg_cost).
    fingerprint = ((1, 10.0, 100.0),)
    mod._holdings_fingerprint = MagicMock(return_value=fingerprint)  # type: ignore[attr-defined]

    summary = mod.process_portfolio(
        session,
        "default",
        analytics_agent=analytics,
        alert_evaluator=evaluator,
    )
    assert summary["portfolio_id"] == "default"
    assert summary["events_created"] == 0
    analytics.compute_and_persist.assert_called_once_with("default")
    evaluator.evaluate.assert_called_once_with("default", snapshot=snapshot)


def test_run_alerts_process_portfolio_raises_if_holdings_change() -> None:
    mod = _load_run_alerts()
    session = MagicMock()
    analytics = MagicMock()
    evaluator = MagicMock()
    analytics.compute_and_persist.return_value = SimpleNamespace(time=None)
    evaluator.evaluate.return_value = []

    fingerprints = iter([((1, 10.0, 100.0),), ((1, 99.0, 100.0),)])
    mod._holdings_fingerprint = MagicMock(  # type: ignore[attr-defined]
        side_effect=lambda *_a, **_k: next(fingerprints)
    )

    try:
        mod.process_portfolio(
            session,
            "default",
            analytics_agent=analytics,
            alert_evaluator=evaluator,
        )
        raise AssertionError("expected RuntimeError for holdings mutation")
    except RuntimeError as exc:
        assert "must not mutate holdings" in str(exc)


def test_run_alerts_all_portfolios_with_injected_session() -> None:
    mod = _load_run_alerts()
    session = MagicMock()
    session.scalars.return_value.all.return_value = ["default", "alpha"]
    session.get.return_value = SimpleNamespace(id="default")

    calls: list[str] = []

    def fake_process(sess, portfolio_id, **_kwargs):
        calls.append(portfolio_id)
        return {
            "portfolio_id": portfolio_id,
            "snapshot_time": None,
            "events_created": 0,
        }

    mod.process_portfolio = fake_process  # type: ignore[assignment]

    @contextmanager
    def factory():
        yield session

    code = mod.run([], session_factory=factory)
    assert code == 0
    assert calls == ["default", "alpha"]


def test_scheduled_alerts_docs_and_compose_profile_present() -> None:
    """Verifica: cron + compose profile + docs commands; no trade side-effects claimed."""
    crontab = CRONTAB_EXAMPLE.read_text(encoding="utf-8")
    assert "scripts/run_alerts.py" in crontab
    assert "--dry-run" in crontab
    assert "holdings" in crontab.lower() or "notify" in crontab.lower()

    compose = COMPOSE_FILE.read_text(encoding="utf-8")
    assert "run-alerts:" in compose
    assert 'profiles: ["alerts"]' in compose
    assert "scripts/run_alerts.py" in compose

    readme = README.read_text(encoding="utf-8")
    assert "scripts/run_alerts.py" in readme
    assert "--profile alerts" in readme
    assert "never" in readme.lower() and "holdings" in readme.lower()

    config = CONFIGURATION.read_text(encoding="utf-8")
    assert "ALERTS_DRY_RUN" in config
    assert "run_alerts.py" in config
    assert "don’t trade" in config or "don't trade" in config or "Notify" in config

    env = ENV_EXAMPLE.read_text(encoding="utf-8")
    assert "ALERTS_PORTFOLIO_ID" in env
    assert "ALERTS_DRY_RUN" in env
