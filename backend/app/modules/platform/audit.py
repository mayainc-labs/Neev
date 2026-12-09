"""The audit trail (scope 4.11): who changed what, when, from which value to which value, and why.

Call `record` in the same transaction as the change. The row is written with the change or not at
all. A database trigger makes plat_audit_log insert only.
"""

from datetime import date, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import inspect
from sqlalchemy.orm import Session

from app.core.request_context import request_id
from app.modules.platform.auth import SignedInUser
from app.modules.platform.models import AuditLog

Actor = SignedInUser | str  # a signed-in user, or a system label such as "cli" or "clerk_webhook"


def _json(value: Any) -> Any:
    if isinstance(value, Decimal):
        return str(value)
    if isinstance(value, date | datetime):
        return value.isoformat()
    if isinstance(value, list | tuple | set):
        return [_json(v) for v in value]
    if isinstance(value, dict):
        return {k: _json(v) for k, v in value.items()}
    return value


def snapshot(obj: object, *exclude: str) -> dict[str, Any]:
    """The column values of a model row, ready for JSON. Timestamps are left out."""
    skip = {"created_at", "updated_at", *exclude}
    mapper = inspect(obj).mapper
    return {c.key: _json(getattr(obj, c.key)) for c in mapper.column_attrs if c.key not in skip}


def record(
    session: Session,
    actor: Actor,
    action: str,
    entity_type: str,
    entity_id: object,
    *,
    before: dict[str, Any] | None = None,
    after: dict[str, Any] | None = None,
    reason: str = "",
) -> AuditLog:
    row = AuditLog(
        actor_id=actor.id if isinstance(actor, SignedInUser) else None,
        actor_label=actor.email if isinstance(actor, SignedInUser) else actor,
        action=action,
        entity_type=entity_type,
        entity_id=str(entity_id),
        before=_json(before) if before is not None else None,
        after=_json(after) if after is not None else None,
        reason=reason,
        request_id=request_id.get(),
    )
    session.add(row)
    session.flush()
    return row
