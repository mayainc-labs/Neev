"""Read the audit trail (work package 3)."""

from datetime import date, datetime, time, timedelta
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, ConfigDict
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.db import get_session
from app.modules.platform import permissions as perm
from app.modules.platform.auth import CurrentUser
from app.modules.platform.models import AuditLog
from app.modules.platform.permissions import require_permission

router = APIRouter()


class AuditOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    at: datetime
    actor_id: int | None
    actor_label: str
    action: str
    entity_type: str
    entity_id: str
    before: dict[str, Any] | None
    after: dict[str, Any] | None
    reason: str
    request_id: str


@router.get("/audit", response_model=list[AuditOut])
def list_audit(
    _: Annotated[CurrentUser, Depends(require_permission(perm.AUDIT_VIEW))],
    session: Annotated[Session, Depends(get_session)],
    entity_type: str | None = None,
    entity_id: str | None = None,
    actor_id: int | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
    before_id: Annotated[int | None, Query(description="For the next page: the smallest id of this page")] = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
) -> list[AuditOut]:
    """Newest first. Filter by entity, user, and dates (IST days are close enough to UTC for a filter)."""
    q = select(AuditLog).order_by(AuditLog.id.desc()).limit(limit)
    if entity_type:
        q = q.where(AuditLog.entity_type == entity_type)
    if entity_id:
        q = q.where(AuditLog.entity_id == entity_id)
    if actor_id:
        q = q.where(AuditLog.actor_id == actor_id)
    if date_from:
        q = q.where(AuditLog.at >= datetime.combine(date_from, time.min))
    if date_to:
        q = q.where(AuditLog.at < datetime.combine(date_to + timedelta(days=1), time.min))
    if before_id:
        q = q.where(AuditLog.id < before_id)
    return [AuditOut.model_validate(r) for r in session.scalars(q)]
