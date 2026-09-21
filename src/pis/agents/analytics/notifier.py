"""Optional alert notifiers (webhook / email) behind a protocol.

Default is stub/log: persist ``alert_events`` only; no external I/O.
Notify, don't trade — never mutates holdings or places orders.
"""

from __future__ import annotations

import ipaddress
import json
import logging
import smtplib
import socket
import urllib.error
import urllib.request
from collections.abc import Callable, Sequence
from email.message import EmailMessage
from functools import partial
from typing import Any, Protocol, runtime_checkable
from urllib.parse import urlparse

from pis.models.alert_event import AlertEvent

logger = logging.getLogger(__name__)

WebhookPostJson = Callable[[str, dict[str, str], dict[str, Any]], None]
SmtpSend = Callable[[str, int, str | None, str | None, EmailMessage], None]
IpAddress = ipaddress.IPv4Address | ipaddress.IPv6Address
HostResolver = Callable[[str], Sequence[IpAddress]]

_BLOCKED_WEBHOOK_HOSTNAMES = frozenset(
    {
        "localhost",
        "localhost.localdomain",
        "ip6-localhost",
        "ip6-loopback",
    }
)
_CGNAT_NETWORK = ipaddress.ip_network("100.64.0.0/10")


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


def _try_ip_literal(host: str) -> IpAddress | None:
    try:
        return ipaddress.ip_address(host)
    except ValueError:
        return None


def _ip_is_blocked(ip: IpAddress) -> bool:
    """True for loopback, private, link-local, CGNAT, and other non-global IPs."""
    if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped is not None:
        ip = ip.ipv4_mapped
    if isinstance(ip, ipaddress.IPv4Address) and ip in _CGNAT_NETWORK:
        return True
    return bool(
        ip.is_private
        or ip.is_loopback
        or ip.is_link_local
        or ip.is_reserved
        or ip.is_multicast
        or ip.is_unspecified
    )


def _hostname_is_blocked(host: str) -> bool:
    normalized = host.rstrip(".").lower()
    return (
        normalized in _BLOCKED_WEBHOOK_HOSTNAMES
        or normalized.endswith(".localhost")
        or normalized.endswith(".local")
    )


def _default_resolve_host(hostname: str) -> Sequence[IpAddress]:
    try:
        infos = socket.getaddrinfo(hostname, None)
    except OSError as exc:
        raise AlertNotifierConfigError(
            f"ALERT_WEBHOOK_URL host {hostname!r} could not be resolved"
        ) from exc
    ips: list[IpAddress] = []
    seen: set[str] = set()
    for info in infos:
        raw = info[4][0]
        if "%" in raw:
            raw = raw.split("%", 1)[0]
        ip = ipaddress.ip_address(raw)
        key = str(ip)
        if key in seen:
            continue
        seen.add(key)
        ips.append(ip)
    if not ips:
        raise AlertNotifierConfigError(
            f"ALERT_WEBHOOK_URL host {hostname!r} resolved to no addresses"
        )
    return ips


def validate_webhook_url(
    url: str,
    *,
    resolve_host: HostResolver | None = None,
) -> str:
    """Require ``https`` and refuse private / link-local / loopback targets.

    Hostnames are resolved (inject ``resolve_host`` in tests) so a public
    name that points at RFC1918 / link-local is also refused.
    """
    stripped = url.strip()
    if not stripped:
        raise AlertNotifierConfigError(
            "ALERT_WEBHOOK_URL is required for WebhookAlertNotifier"
        )
    parsed = urlparse(stripped)
    if parsed.scheme.lower() != "https":
        raise AlertNotifierConfigError(
            "ALERT_WEBHOOK_URL must use https "
            "(http and other schemes are refused)"
        )
    host = parsed.hostname
    if not host:
        raise AlertNotifierConfigError(
            "ALERT_WEBHOOK_URL must include a hostname"
        )
    if _hostname_is_blocked(host):
        raise AlertNotifierConfigError(
            "ALERT_WEBHOOK_URL must not target localhost or link-local names"
        )
    literal = _try_ip_literal(host)
    if literal is not None:
        if _ip_is_blocked(literal):
            raise AlertNotifierConfigError(
                "ALERT_WEBHOOK_URL must not target a private or link-local "
                "address"
            )
        return stripped
    resolver = resolve_host or _default_resolve_host
    for ip in resolver(host):
        if _ip_is_blocked(ip):
            raise AlertNotifierConfigError(
                "ALERT_WEBHOOK_URL resolved to a private or link-local address"
            )
    return stripped


class _NoRedirectHandler(urllib.request.HTTPRedirectHandler):
    """Refuse redirects so an allowed https URL cannot bounce to private http."""

    def redirect_request(self, *args: Any, **kwargs: Any) -> None:
        raise AlertNotifierConfigError(
            "alert webhook refused HTTP redirect"
        )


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
    opener = urllib.request.build_opener(_NoRedirectHandler)
    try:
        with opener.open(request, timeout=30) as response:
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
        resolve_host: HostResolver | None = None,
    ) -> None:
        self._resolve_host = resolve_host or _default_resolve_host
        self._url = validate_webhook_url(
            webhook_url, resolve_host=self._resolve_host
        )
        self._post_json = post_json or _default_webhook_post_json

    def notify(self, event: AlertEvent) -> None:
        # Re-check at send time (DNS rebinding / mutated URL).
        validate_webhook_url(self._url, resolve_host=self._resolve_host)
        headers = {"Content-Type": "application/json"}
        self._post_json(self._url, headers, _event_payload(event))


def _default_smtp_send(
    host: str,
    port: int,
    user: str | None,
    password: str | None,
    message: EmailMessage,
    *,
    allow_insecure: bool = False,
) -> None:
    """Send ``message`` after STARTTLS.

    Fail closed: if STARTTLS fails, do not login or send in cleartext unless
    ``allow_insecure`` is explicitly true (``ALERT_SMTP_ALLOW_INSECURE``).
    """
    with smtplib.SMTP(host, port, timeout=30) as smtp:
        smtp.ehlo()
        try:
            smtp.starttls()
            smtp.ehlo()
        except (smtplib.SMTPException, OSError) as exc:
            if not allow_insecure:
                raise AlertNotifierConfigError(
                    "SMTP STARTTLS failed; refusing cleartext send "
                    "(set ALERT_SMTP_ALLOW_INSECURE=true to override)"
                ) from exc
            logger.warning(
                "SMTP STARTTLS failed; sending in cleartext because "
                "ALERT_SMTP_ALLOW_INSECURE=true"
            )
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
        allow_insecure: bool = False,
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
        self._allow_insecure = bool(allow_insecure)
        self._send = send or partial(
            _default_smtp_send, allow_insecure=self._allow_insecure
        )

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
        try:
            return WebhookAlertNotifier(url)
        except AlertNotifierConfigError:
            logger.warning(
                "ALERT_NOTIFIER=webhook but ALERT_WEBHOOK_URL is not an "
                "allowed https public URL; using stub (persist events only)"
            )
            return StubAlertNotifier()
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
            allow_insecure=settings.alert_smtp_allow_insecure,
        )
    raise ValueError(f"unsupported alert notifier: {name!r}")
