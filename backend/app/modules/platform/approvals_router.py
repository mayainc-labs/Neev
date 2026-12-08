"""The approval queue API. Paths: /api/v1/approvals."""

from datetime import UTC, date, datetime
from decimal import Decimal
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.db import get_session
from app.modules.platform import approvals
from app.modules.platform import permissions as perm
from app.modules.platform.auth import CurrentUser
from app.modules.platform.models import ApprovalRequest, User
from app.modules.platform.permissions import (
    DOCUMENT_TYPES,
    PermissionChecker,
    get_permission_checker,
    require_permission,
)

router = APIRouter(prefix="/approvals", tags=["approvals"])

SessionDep = Annotated[Session, Depends(get_session)]
Viewer = Annotated[CurrentUser, Depends(require_permission(perm.APPROVALS_VIEW))]
Decider = Annotated[CurrentUser, Depends(require_permission(perm.APPROVALS_DECIDE))]
Checker = Annotated[PermissionChecker, Depends(get_permission_checker)]
Status = Literal["pending", "approved", "returned", "rejected"]


class ApprovalOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    document_type: str
    document_type_label: str = ""
    document_id: int
    number: str
    document_date: date
    location_id: int | None
    amount: Decimal
    party_id: int | None
    party_name: str
    flag: str
    summary: dict[str, Any]
    status: Status
    submitted_by: int
    submitted_by_name: str = ""
    submitted_at: datetime
    waiting_hours: int = 0
    decided_by: int | None
    decided_at: datetime | None
    reason: str
    override_reason: str


class ApproveIn(BaseModel):
    override_reason: str = Field(default="", max_length=500, description="Needed when the document has a flag")


class ReasonIn(BaseModel):
    reason: str = Field(min_length=5, max_length=500)


class BulkIn(BaseModel):
    request_ids: list[int] = Field(min_length=1, max_length=200)


class BulkResultOut(BaseModel):
    request_id: int
    number: str
    result: Literal["posted", "failed"]
    message: str


def _out(session: Session, rows: list[ApprovalRequest]) -> list[ApprovalOut]:
    ids = {r.submitted_by for r in rows}
    names = {r.id: r.full_name for r in session.execute(select(User.id, User.full_name).where(User.id.in_(ids)))}
    now = datetime.now(UTC)
    result = []
    for r in rows:
        out = ApprovalOut.model_validate(r)
        doc_type = DOCUMENT_TYPES.get(r.document_type)
        out.document_type_label = doc_type.label if doc_type else r.document_type
        out.submitted_by_name = names.get(r.submitted_by, "")
        end = r.decided_at or now
        out.waiting_hours = int((end - r.submitted_at).total_seconds() // 3600)
        result.append(out)
    return result


@router.get("", response_model=list[ApprovalOut])
def list_approvals(
    user: Viewer,
    session: SessionDep,
    status: Status = "pending",
    document_type: str | None = None,
    sort: Literal["waiting", "amount"] = "waiting",
    limit: Annotated[int, Query(ge=1, le=500)] = 200,
) -> list[ApprovalOut]:
    return _out(session, approvals.list_requests(session, user, status, document_type, sort, limit))


@router.get("/{request_id}", response_model=ApprovalOut)
def get_approval(request_id: int, user: Viewer, session: SessionDep) -> ApprovalOut:
    return _out(session, [approvals.visible_request(session, user, request_id)])[0]


@router.post("/bulk-approve", response_model=list[BulkResultOut])
def bulk_approve(body: BulkIn, user: Decider, session: SessionDep, checker: Checker) -> list[BulkResultOut]:
    results = approvals.bulk_approve(session, user, body.request_ids, has_permission=lambda c: checker(user, c))
    return [BulkResultOut(**r.__dict__) for r in results]


@router.post("/{request_id}/approve", response_model=ApprovalOut)
def approve(request_id: int, body: ApproveIn, user: Decider, session: SessionDep, checker: Checker) -> ApprovalOut:
    row = approvals.approve(
        session, user, request_id, override_reason=body.override_reason, has_permission=lambda c: checker(user, c)
    )
    session.commit()
    return _out(session, [row])[0]


@router.post("/{request_id}/return", response_model=ApprovalOut)
def return_document(request_id: int, body: ReasonIn, user: Decider, session: SessionDep) -> ApprovalOut:
    row = approvals.return_or_reject(session, user, request_id, "returned", body.reason)
    session.commit()
    return _out(session, [row])[0]


@router.post("/{request_id}/reject", response_model=ApprovalOut)
def reject(request_id: int, body: ReasonIn, user: Decider, session: SessionDep) -> ApprovalOut:
    row = approvals.return_or_reject(session, user, request_id, "rejected", body.reason)
    session.commit()
    return _out(session, [row])[0]
