"""Optional alert notifiers (webhook / email) behind a protocol.

Default is stub/log: persist ``alert_events`` only; no external I/O.
Notify, don't trade — never mutates holdings or places orders.
"""

from __future__ import annotations

import json
import logging
import smtplib
import urllib.error
import urllib.request
from collections.abc import Callable
from email.message import EmailMessage
from typing import Any, Protocol, runtime_checkable

from pis.models.alert_event import AlertEvent

logger = logging.getLogger(__name__)

WebhookPostJson = Callable[[str, dict[str, str], dict[str, Any]], None]
SmtpSend = Callable[[str, int, str | None, str | None, EmailMessage], None]


class AlertNotifierConfigError(ValueError):
    """Raised when notifier settings are missing or invalid."""


@runtime_checkable
class AlertNotifier(Protocol):
    """Delivers a persisted breach event to an optional external channel."""

    def notify(self, event: AlertEvent) -> None:
        """Send ``event`` (already committed). Must not mutate holdings."""
        ...


class StubAlertNotifier:
    """No-op default: events stay in DB only (senza config esterna)."""

    def notify(self, event: AlertEvent) -> None:
        return None


class LoggingAlertNotifier:
    """Stdlib logging channel — useful locally without webhook/email."""

    def __init__(self, *, log: logging.Logger | None = None) -> None:
        self._log = log or logger

    def notify(self, event: AlertEvent) -> None:
        self._log.info(
            "alert breach portfolio_id=%s rule_id=%s event_id=%s message=%s",
            event.portfolio_id,
            event.rule_id,
            event.id,
            event.message,
        )


def _event_payload(event: AlertEvent) -> dict[str, Any]:
    triggered = event.triggered_at
    triggered_iso = triggered.isoformat() if triggered is not None else None
    return {
        "event_id": event.id,
        "rule_id": event.rule_id,
        "portfolio_id": event.portfolio_id,
        "metric_value": event.metric_value,
        "message": event.message,
        "triggered_at": triggered_iso,
        "details": event.details_json,
    }


def _default_webhook_post_json(
    url: str,
    headers: dict[str, str],
    payload: dict[str, Any],
) -> None:
    request = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers=headers,
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            response.read()
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")
        raise AlertNotifierConfigError(
            f"alert webhook HTTP {exc.code}: {detail}"
        ) from exc
    except urllib.error.URLError as exc:
        raise AlertNotifierConfigError(
            f"alert webhook request failed: {exc.reason}"
        ) from exc


class WebhookAlertNotifier:
    """POST JSON breach payload to ``ALERT_WEBHOOK_URL``."""

    def __init__(
        self,
        webhook_url: str,
        *,
        post_json: WebhookPostJson | None = None,
    ) -> None:
        url = webhook_url.strip()
        if not url:
            raise AlertNotifierConfigError(
                "ALERT_WEBHOOK_URL is required for WebhookAlertNotifier"
            )
        self._url = url
        self._post_json = post_json or _default_webhook_post_json

    def notify(self, event: AlertEvent) -> None:
        headers = {"Content-Type": "application/json"}
        self._post_json(self._url, headers, _event_payload(event))


def _default_smtp_send(
    host: str,
    port: int,
    user: str | None,
    password: str | None,
    message: EmailMessage,
) -> None:
    with smtplib.SMTP(host, port, timeout=30) as smtp:
        smtp.ehlo()
        try:
            smtp.starttls()
            smtp.ehlo()
        except smtplib.SMTPException:
            pass
        if user and password:
            smtp.login(user, password)
        smtp.send_message(message)


class EmailAlertNotifier:
    """Send a plain-text breach email via SMTP (optional channel)."""

    def __init__(
        self,
        *,
        to_addr: str,
        from_addr: str,
        smtp_host: str,
        smtp_port: int = 587,
        smtp_user: str | None = None,
        smtp_password: str | None = None,
        send: SmtpSend | None = None,
    ) -> None:
        if not to_addr.strip():
            raise AlertNotifierConfigError(
                "ALERT_EMAIL_TO is required for EmailAlertNotifier"
            )
        if not from_addr.strip():
            raise AlertNotifierConfigError(
                "ALERT_EMAIL_FROM is required for EmailAlertNotifier"
            )
        if not smtp_host.strip():
            raise AlertNotifierConfigError(
                "ALERT_SMTP_HOST is required for EmailAlertNotifier"
            )
        self._to = to_addr.strip()
        self._from = from_addr.strip()
        self._host = smtp_host.strip()
        self._port = smtp_port
        self._user = (smtp_user or "").strip() or None
        self._password = smtp_password
        self._send = send or _default_smtp_send

    def notify(self, event: AlertEvent) -> None:
        payload = _event_payload(event)
        message = EmailMessage()
        message["Subject"] = (
            f"[PIS alert] portfolio={payload['portfolio_id']} "
            f"rule={payload['rule_id']}"
        )
        message["From"] = self._from
        message["To"] = self._to
        message.set_content(
            "Portfolio Intelligence System alert (notify only — no trade).\n\n"
            f"{json.dumps(payload, indent=2, default=str)}\n"
        )
        self._send(
            self._host,
            self._port,
            self._user,
            self._password,
            message,
        )


class RecordingAlertNotifier:
    """Test double: records ``notify`` calls without external I/O."""

    def __init__(self) -> None:
        self.calls: list[AlertEvent] = []

    def notify(self, event: AlertEvent) -> None:
        self.calls.append(event)


def get_alert_notifier(provider: str | None = None) -> AlertNotifier:
    """Build a notifier from ``provider`` or ``ALERT_NOTIFIER`` settings.

    Supported: ``stub`` (default, no external I/O), ``log``, ``webhook``,
    ``email``. Missing webhook/email knobs fall back to stub (persist only).
    """
    from pis.config import get_settings

    settings = get_settings()
    name = (provider or settings.alert_notifier or "stub").lower().strip()
    if name in ("stub", "none", ""):
        return StubAlertNotifier()
    if name == "log":
        return LoggingAlertNotifier()
    if name == "webhook":
        url = (settings.alert_webhook_url or "").strip()
        if not url:
            logger.warning(
                "ALERT_NOTIFIER=webhook but ALERT_WEBHOOK_URL empty; "
                "using stub (persist events only)"
            )
            return StubAlertNotifier()
        return WebhookAlertNotifier(url)
    if name == "email":
        to_addr = (settings.alert_email_to or "").strip()
        from_addr = (settings.alert_email_from or "").strip()
        host = (settings.alert_smtp_host or "").strip()
        if not (to_addr and from_addr and host):
            logger.warning(
                "ALERT_NOTIFIER=email but email/SMTP knobs incomplete; "
                "using stub (persist events only)"
            )
            return StubAlertNotifier()
        return EmailAlertNotifier(
            to_addr=to_addr,
            from_addr=from_addr,
            smtp_host=host,
            smtp_port=settings.alert_smtp_port,
            smtp_user=settings.alert_smtp_user,
            smtp_password=settings.alert_smtp_password,
        )
    raise ValueError(f"unsupported alert notifier: {name!r}")
