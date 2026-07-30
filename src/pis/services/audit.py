"""Append-only audit recording for HITL-sensitive API actions."""

from __future__ import annotations

from typing import Any

from sqlalchemy.orm import Session

from pis.models.audit_log import AuditLog
from pis.models.user import User

ACTION_ADVISE = "advise"
ACTION_CONFIRM = "confirm"
ACTION_REJECT = "reject"
ACTION_HOLDINGS_CREATE = "holdings.create"
ACTION_HOLDINGS_UPDATE = "holdings.update"
ACTION_HOLDINGS_DELETE = "holdings.delete"
ACTION_HOLDINGS_UPSERT = "holdings.upsert"
ACTION_HOLDINGS_IMPORT = "holdings.import"
ACTION_BROKER_SYNC_CONFIRM = "brokers.sync.confirm"


def record_audit(
    session: Session,
    *,
    action: str,
    user: User | None = None,
    resource_type: str | None = None,
    resource_id: str | None = None,
    details: dict[str, Any] | None = None,
    commit: bool = True,
) -> AuditLog:
    """Persist an audit row (who / action / when). ``user_id`` is null if anonymous."""
    row = AuditLog(
        user_id=user.id if user is not None else None,
        action=action,
        resource_type=resource_type,
        resource_id=resource_id,
        details_json=details,
    )
    session.add(row)
    if commit:
        session.commit()
        session.refresh(row)
    else:
        session.flush()
    return row
