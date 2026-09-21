"""AlertNotifier protocol: stub default + fake called on breach (§25)."""

from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal
from email.message import EmailMessage
import ipaddress
import smtplib
from pathlib import Path
from typing import Any

import pytest
from sqlalchemy import select, text

from pis.agents.analytics.alerts import AlertEvaluator
from pis.agents.analytics.notifier import (
    AlertNotifierConfigError,
    EmailAlertNotifier,
    RecordingAlertNotifier,
    StubAlertNotifier,
    WebhookAlertNotifier,
    _default_smtp_send,
    get_alert_notifier,
    validate_webhook_url,
)
from pis.config import Settings
from pis.db.engine import create_db_engine, create_session_factory
from pis.models.alert_event import AlertEvent
from pis.models.alert_rule import AlertRule
from pis.models.asset import Asset
from pis.models.base import Base
from pis.models.enums import AlertMetric, AlertOperator, AssetType
from pis.models.holding import Holding
from pis.models.metrics_snapshot import MetricsSnapshot
from pis.models.portfolio import DEFAULT_PORTFOLIO_ID, Portfolio
from pis.models.user import User

ROOT = Path(__file__).resolve().parents[1]


def _snapshot(*, drawdown: float = -0.20) -> MetricsSnapshot:
    return MetricsSnapshot(
        time=datetime(2024, 6, 1, tzinfo=UTC),
        portfolio_id=DEFAULT_PORTFOLIO_ID,
        sharpe=1.0,
        drawdown=drawdown,
        exposures_json={
            "by_asset": {"AAPL": 0.9, "CASH": 0.1},
            "by_sector": {"Technology": 0.9, "Cash": 0.1},
        },
        hhi=0.8,
        beta=None,
        extended_json={},
    )


@pytest.fixture
def notifier_session():
    engine = create_db_engine()
    tables = [
        User.__table__,
        Portfolio.__table__,
        Asset.__table__,
        Holding.__table__,
        MetricsSnapshot.__table__,
        AlertRule.__table__,
        AlertEvent.__table__,
    ]
    with engine.begin() as conn:
        for table in reversed(tables):
            conn.execute(text(f"DROP TABLE IF EXISTS {table.name} CASCADE"))
    Base.metadata.create_all(engine, tables=tables)
    factory = create_session_factory(engine)
    session = factory()
    session.add(
        Portfolio(
            id=DEFAULT_PORTFOLIO_ID,
            name="Default",
            base_currency="EUR",
            cash_balance=Decimal("100"),
        )
    )
    asset = Asset(
        ticker="AAPL",
        type=AssetType.STOCK,
        currency="USD",
        sector="Technology",
    )
    session.add(asset)
    session.flush()
    session.add(
        Holding(
            portfolio_id=DEFAULT_PORTFOLIO_ID,
            asset_id=asset.id,
            quantity=10.0,
            avg_cost=100.0,
        )
    )
    session.commit()
    try:
        yield session
        session.rollback()
    finally:
        session.close()
        with engine.begin() as conn:
            for table in reversed(tables):
                conn.execute(text(f"DROP TABLE IF EXISTS {table.name} CASCADE"))
        engine.dispose()


@pytest.mark.integration
def test_fake_notifier_called_on_breach(notifier_session) -> None:
    """Verifica: fake notifier chiamato su breach."""
    snap = _snapshot(drawdown=-0.20)
    notifier_session.add(snap)
    notifier_session.add(
        AlertRule(
            portfolio_id=DEFAULT_PORTFOLIO_ID,
            metric=AlertMetric.DRAWDOWN,
            operator=AlertOperator.LT,
            threshold=-0.15,
            active=True,
        )
    )
    notifier_session.commit()

    fake = RecordingAlertNotifier()
    events = AlertEvaluator(notifier_session, notifier=fake).evaluate(
        DEFAULT_PORTFOLIO_ID, snapshot=snap
    )

    assert len(events) == 1
    assert len(fake.calls) == 1
    assert fake.calls[0].id == events[0].id
    assert fake.calls[0].metric_value == pytest.approx(-0.20)
    stored = list(notifier_session.scalars(select(AlertEvent)).all())
    assert len(stored) == 1


@pytest.mark.integration
def test_stub_notifier_persists_event_only(notifier_session) -> None:
    """Verifica: senza config → solo persist event (stub default)."""
    snap = _snapshot(drawdown=-0.25)
    notifier_session.add(snap)
    notifier_session.add(
        AlertRule(
            portfolio_id=DEFAULT_PORTFOLIO_ID,
            metric=AlertMetric.DRAWDOWN,
            operator=AlertOperator.LT,
            threshold=-0.10,
            active=True,
        )
    )
    notifier_session.commit()

    events = AlertEvaluator(
        notifier_session, notifier=StubAlertNotifier()
    ).evaluate(DEFAULT_PORTFOLIO_ID, snapshot=snap)

    assert len(events) == 1
    assert notifier_session.scalars(select(AlertEvent)).first() is not None


def test_get_alert_notifier_default_is_stub(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DATABASE_URL", "postgresql+psycopg2://pis:x@localhost:5433/pis")
    monkeypatch.delenv("ALERT_NOTIFIER", raising=False)
    monkeypatch.delenv("ALERT_WEBHOOK_URL", raising=False)
    settings = Settings()
    assert settings.alert_notifier == "stub"
    assert isinstance(get_alert_notifier("stub"), StubAlertNotifier)


def test_get_alert_notifier_webhook_without_url_falls_back_to_stub(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("DATABASE_URL", "postgresql+psycopg2://pis:x@localhost:5433/pis")
    monkeypatch.setenv("ALERT_NOTIFIER", "webhook")
    monkeypatch.delenv("ALERT_WEBHOOK_URL", raising=False)
    assert isinstance(get_alert_notifier(), StubAlertNotifier)


def _public_resolve(_host: str) -> list[ipaddress.IPv4Address]:
    """Test double: hostname looks public (no DNS)."""
    return [ipaddress.IPv4Address("8.8.8.8")]


def test_webhook_notifier_posts_payload() -> None:
    posted: list[tuple[str, dict[str, Any]]] = []

    def fake_post(url: str, headers: dict[str, str], payload: dict[str, Any]) -> None:
        posted.append((url, payload))

    notifier = WebhookAlertNotifier(
        "https://hooks.example.test/pis",
        post_json=fake_post,
        resolve_host=_public_resolve,
    )
    event = AlertEvent(
        id=7,
        rule_id=3,
        portfolio_id=DEFAULT_PORTFOLIO_ID,
        triggered_at=datetime(2024, 6, 1, tzinfo=UTC),
        metric_value=-0.2,
        message="drawdown lt -0.15: observed -0.2",
        details_json={"snapshot_time": "2024-06-01T00:00:00+00:00"},
    )
    notifier.notify(event)
    assert len(posted) == 1
    assert posted[0][0] == "https://hooks.example.test/pis"
    assert posted[0][1]["event_id"] == 7
    assert posted[0][1]["portfolio_id"] == DEFAULT_PORTFOLIO_ID


@pytest.mark.parametrize(
    "url",
    [
        "http://hooks.example.test/pis",
        "ftp://hooks.example.test/pis",
        "https://127.0.0.1/hook",
        "https://10.0.0.8/hook",
        "https://192.168.1.10/hook",
        "https://172.16.0.1/hook",
        "https://169.254.169.254/latest",
        "https://[::1]/hook",
        "https://[fe80::1]/hook",
        "https://localhost/hook",
        "https://0.0.0.0/hook",
    ],
)
def test_webhook_url_allowlist_rejects_http_and_private(url: str) -> None:
    """Verifica: http / IP privato rifiutati."""
    posted: list[object] = []

    def fake_post(*_args: object, **_kwargs: object) -> None:
        posted.append(1)

    with pytest.raises(AlertNotifierConfigError):
        WebhookAlertNotifier(
            url,
            post_json=fake_post,
            resolve_host=_public_resolve,
        )
    assert posted == []


def test_webhook_hostname_resolving_to_private_rejected() -> None:
    posted: list[object] = []

    def fake_post(*_args: object, **_kwargs: object) -> None:
        posted.append(1)

    with pytest.raises(AlertNotifierConfigError, match="private or link-local"):
        WebhookAlertNotifier(
            "https://internal.example.test/hook",
            post_json=fake_post,
            resolve_host=lambda _host: [ipaddress.IPv4Address("10.0.0.5")],
        )
    assert posted == []


def test_validate_webhook_url_https_public_ok() -> None:
    assert (
        validate_webhook_url(
            "https://hooks.example.test/pis",
            resolve_host=_public_resolve,
        )
        == "https://hooks.example.test/pis"
    )


def test_get_alert_notifier_webhook_http_falls_back_to_stub(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("DATABASE_URL", "postgresql+psycopg2://pis:x@localhost:5433/pis")
    monkeypatch.setenv("ALERT_NOTIFIER", "webhook")
    monkeypatch.setenv("ALERT_WEBHOOK_URL", "http://hooks.example.test/pis")
    assert isinstance(get_alert_notifier(), StubAlertNotifier)


def test_get_alert_notifier_webhook_private_ip_falls_back_to_stub(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("DATABASE_URL", "postgresql+psycopg2://pis:x@localhost:5433/pis")
    monkeypatch.setenv("ALERT_NOTIFIER", "webhook")
    monkeypatch.setenv("ALERT_WEBHOOK_URL", "https://192.168.0.10/hook")
    assert isinstance(get_alert_notifier(), StubAlertNotifier)


class _FakeSMTP:
    """In-memory SMTP for STARTTLS fail-closed tests (no network)."""

    instances: list[_FakeSMTP] = []

    def __init__(self, host: str, port: int, timeout: float | None = None) -> None:
        self.host = host
        self.port = port
        self.timeout = timeout
        self.starttls_calls = 0
        self.login_calls: list[tuple[str, str]] = []
        self.sent: list[EmailMessage] = []
        self._starttls_error: BaseException | None = None
        self.__class__.instances.append(self)

    def __enter__(self) -> _FakeSMTP:
        return self

    def __exit__(self, *args: object) -> bool:
        return False

    def ehlo(self) -> None:
        return None

    def starttls(self) -> None:
        self.starttls_calls += 1
        if self._starttls_error is not None:
            raise self._starttls_error

    def login(self, user: str, password: str) -> None:
        self.login_calls.append((user, password))

    def send_message(self, message: EmailMessage) -> None:
        self.sent.append(message)


def _patch_smtp(
    monkeypatch: pytest.MonkeyPatch,
    *,
    starttls_error: BaseException,
) -> type[_FakeSMTP]:
    _FakeSMTP.instances = []

    class FailingSMTP(_FakeSMTP):
        def __init__(self, host: str, port: int, timeout: float | None = None) -> None:
            super().__init__(host, port, timeout)
            self._starttls_error = starttls_error

    monkeypatch.setattr(smtplib, "SMTP", FailingSMTP)
    return FailingSMTP


def test_smtp_starttls_failure_does_not_send_cleartext(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verifica: mock STARTTLS fail → nessun send cleartext."""
    _patch_smtp(monkeypatch, starttls_error=smtplib.SMTPException("TLS handshake failed"))
    message = EmailMessage()
    message["From"] = "pis@example.test"
    message["To"] = "ops@example.test"
    message.set_content("alert")

    with pytest.raises(AlertNotifierConfigError, match="STARTTLS"):
        _default_smtp_send(
            "smtp.example.test",
            587,
            "user",
            "secret",
            message,
        )

    assert _FakeSMTP.instances, "SMTP client should have been constructed"
    smtp = _FakeSMTP.instances[-1]
    assert smtp.starttls_calls == 1
    assert smtp.login_calls == []
    assert smtp.sent == []


def test_smtp_starttls_failure_sends_only_when_allow_insecure(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Explicit ALERT_SMTP_ALLOW_INSECURE override may send after STARTTLS fail."""
    _patch_smtp(monkeypatch, starttls_error=smtplib.SMTPNotSupportedError("no TLS"))
    message = EmailMessage()
    message["From"] = "pis@example.test"
    message["To"] = "ops@example.test"
    message.set_content("alert")

    _default_smtp_send(
        "smtp.example.test",
        587,
        "user",
        "secret",
        message,
        allow_insecure=True,
    )

    smtp = _FakeSMTP.instances[-1]
    assert smtp.starttls_calls == 1
    assert smtp.login_calls == [("user", "secret")]
    assert len(smtp.sent) == 1


def test_email_notifier_starttls_fail_closed_via_notify(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _patch_smtp(monkeypatch, starttls_error=smtplib.SMTPException("STARTTLS refused"))
    notifier = EmailAlertNotifier(
        to_addr="ops@example.test",
        from_addr="pis@example.test",
        smtp_host="smtp.example.test",
        smtp_user="user",
        smtp_password="secret",
    )
    event = AlertEvent(
        id=1,
        rule_id=2,
        portfolio_id=DEFAULT_PORTFOLIO_ID,
        triggered_at=datetime(2024, 6, 1, tzinfo=UTC),
        metric_value=-0.2,
        message="breach",
        details_json={},
    )
    with pytest.raises(AlertNotifierConfigError, match="STARTTLS"):
        notifier.notify(event)
    smtp = _FakeSMTP.instances[-1]
    assert smtp.sent == []
    assert smtp.login_calls == []


def test_get_alert_notifier_email_passes_allow_insecure(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("DATABASE_URL", "postgresql+psycopg2://pis:x@localhost:5433/pis")
    monkeypatch.setenv("ALERT_NOTIFIER", "email")
    monkeypatch.setenv("ALERT_EMAIL_TO", "ops@example.test")
    monkeypatch.setenv("ALERT_EMAIL_FROM", "pis@example.test")
    monkeypatch.setenv("ALERT_SMTP_HOST", "smtp.example.test")
    monkeypatch.setenv("ALERT_SMTP_ALLOW_INSECURE", "true")
    notifier = get_alert_notifier()
    assert isinstance(notifier, EmailAlertNotifier)
    assert notifier._allow_insecure is True


def test_email_notifier_sends_message() -> None:
    sent: list[EmailMessage] = []

    def fake_send(
        host: str,
        port: int,
        user: str | None,
        password: str | None,
        message: EmailMessage,
    ) -> None:
        assert host == "smtp.example.test"
        assert port == 587
        sent.append(message)

    notifier = EmailAlertNotifier(
        to_addr="ops@example.test",
        from_addr="pis@example.test",
        smtp_host="smtp.example.test",
        send=fake_send,
    )
    event = AlertEvent(
        id=1,
        rule_id=2,
        portfolio_id=DEFAULT_PORTFOLIO_ID,
        triggered_at=datetime(2024, 6, 1, tzinfo=UTC),
        metric_value=-0.2,
        message="breach",
        details_json={},
    )
    notifier.notify(event)
    assert len(sent) == 1
    assert sent[0]["To"] == "ops@example.test"
    assert "notify only" in sent[0].get_content().lower()


def test_docs_and_env_describe_alert_notifier() -> None:
    """Verifica: docs/env allineati."""
    env = (ROOT / ".env.example").read_text(encoding="utf-8")
    config = (ROOT / "docs" / "configuration.md").read_text(encoding="utf-8")
    agents = (ROOT / "docs" / "agents.md").read_text(encoding="utf-8")
    architecture = (ROOT / "docs" / "architecture.md").read_text(encoding="utf-8")
    schema = (ROOT / "docs" / "schema.md").read_text(encoding="utf-8")
    deploy = (ROOT / "docs" / "deploy.md").read_text(encoding="utf-8")
    user_guide = (ROOT / "docs" / "user-guide.md").read_text(encoding="utf-8")

    assert "ALERT_NOTIFIER" in env
    assert "ALERT_WEBHOOK_URL" in env
    assert "https" in env.lower()
    assert "ALERT_EMAIL_TO" in env
    assert "ALERT_SMTP_ALLOW_INSECURE=false" in env
    assert "ALERT_NOTIFIER" in config
    assert "alert_notifier" in config
    assert "ALERT_SMTP_ALLOW_INSECURE" in config
    assert "alert_smtp_allow_insecure" in config
    assert "STARTTLS" in config
    assert "STARTTLS" in architecture
    assert "ALERT_SMTP_ALLOW_INSECURE" in architecture
    assert "ALERT_SMTP_ALLOW_INSECURE" in deploy
    assert "STARTTLS" in user_guide
    assert "STARTTLS" in agents
    assert "ALERT_SMTP_ALLOW_INSECURE" in schema
    assert "link-local" in config.lower()
    assert "https" in config.lower()
    assert "ALERT_WEBHOOK_URL" in architecture
    assert "link-local" in architecture.lower() or "private" in architecture.lower()
    assert "https" in agents.lower()
    assert "link-local" in schema.lower() or "private" in schema.lower()
    assert "https" in user_guide.lower()
    assert "AlertNotifier" in agents or "notifier.py" in agents
    assert "stub" in config.lower()
    assert "webhook" in config.lower()
    assert "notifier" in architecture.lower() or "AlertNotifier" in architecture
    assert "notifier" in schema.lower()
