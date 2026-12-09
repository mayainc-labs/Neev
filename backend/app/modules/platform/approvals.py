"""The approval workflow (scope 4.11, decision D7).

A document module registers an ApprovalHandler for its document type. The module submits a
document with `submit`. The director (or a user with approvals.decide) approves, returns, or
rejects it here. Approval validates the document and posts it through the module's handler,
in one transaction with the status change and the audit row.
"""

import logging
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, date, datetime
from decimal import Decimal
from typing import Any, Literal, Protocol

from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.core.config import business_today
from app.core.errors import BusinessRuleError, NotFoundError, PermissionDeniedError
from app.modules.platform import permissions as perm
from app.modules.platform.access import approval_limit, can_approve_amount, is_director
from app.modules.platform.audit import record
from app.modules.platform.auth import CurrentUser
from app.modules.platform.models import ApprovalRequest
from app.modules.platform.permissions import DOCUMENT_TYPES
from app.modules.platform.service import check_posting_date, needs_director_for_backdate

Decision = Literal["approved", "returned", "rejected"]
log = logging.getLogger(__name__)


@dataclass(frozen=True)
class DocumentState:
    """The values of the document now, read by the module at approval time."""

    amount: Decimal
    flag: str = ""
    director_only: bool = False


class ApprovalHandler(Protocol):
    def validate(self, session: Session, document_id: int) -> DocumentState:
        """Lock and read the document. Raise BusinessRuleError when it cannot post now (for example,
        when it is not waiting for approval). Return its current amount and flag."""

    def post(self, session: Session, document_id: int, approver: CurrentUser) -> None:
        """Post the document through the posting engine. Do not commit."""

    def on_decision(self, session: Session, document_id: int, decision: Decision, reason: str) -> None:
        """Change the status of the document. Do not commit."""


HANDLERS: dict[str, ApprovalHandler] = {}


def register_approval_handler(document_type: str, handler: ApprovalHandler) -> None:
    if document_type not in DOCUMENT_TYPES:
        raise ValueError(f"Register the document type {document_type} first")
    HANDLERS[document_type] = handler


def _handler(document_type: str) -> ApprovalHandler:
    handler = HANDLERS.get(document_type)
    if handler is None:
        raise BusinessRuleError("no_handler", f"Document type {document_type} has no approval handler")
    return handler


def _check_not_future(day: date, number: str) -> None:
    # Fail closed: no approved rule permits a document dated after today.
    if day > business_today():
        raise BusinessRuleError("future_date", f"{number} is dated {day:%d-%m-%Y}, after today")


@dataclass
class Submission:
    document_type: str
    document_id: int
    number: str
    document_date: date
    amount: Decimal
    party_id: int | None = None
    party_name: str = ""
    flag: str = ""
    location_id: int | None = None
    # Set when the document covers several locations. Then only approvers with no location limit see it.
    all_locations: bool = False
    summary: dict[str, Any] = field(default_factory=dict)


def submit(session: Session, user: CurrentUser, s: Submission) -> ApprovalRequest:
    """Put a document in the queue. The caller commits with its own document change."""
    _handler(s.document_type)
    check_posting_date(session, s.document_date)
    _check_not_future(s.document_date, s.number)
    if s.amount < 0:
        raise BusinessRuleError("amount", "The amount must not be negative")
    latest = latest_request(session, s.document_type, s.document_id)
    if latest is not None and latest.status != "returned":
        # Only a returned document comes back. Pending waits; approved and rejected are final.
        raise BusinessRuleError("submitted_already", f"{s.number} is {latest.status} already")
    request = ApprovalRequest(
        document_type=s.document_type,
        document_id=s.document_id,
        number=s.number,
        document_date=s.document_date,
        amount=s.amount,
        party_id=s.party_id,
        party_name=s.party_name,
        flag=s.flag,
        location_id=s.location_id,
        all_locations=s.all_locations,
        summary=s.summary,
        submitted_by=user.id,
    )
    session.add(request)
    session.flush()
    record(
        session,
        user,
        "approval.submit",
        s.document_type,
        s.document_id,
        after={"request_id": request.id, "number": s.number, "amount": s.amount, "flag": s.flag},
    )
    return request


def _pending(session: Session, request_id: int) -> ApprovalRequest:
    # populate_existing: read the locked row again, also when the session holds an older copy.
    request = session.get(ApprovalRequest, request_id, with_for_update=True, populate_existing=True)
    if request is None:
        raise NotFoundError("Approval request", request_id)
    if request.status != "pending":
        raise BusinessRuleError("decided_already", f"{request.number} is {request.status} already")
    return request


def _decide(
    session: Session,
    user: CurrentUser,
    request: ApprovalRequest,
    decision: Decision,
    reason: str,
    details: dict[str, Any],
    override: str = "",
) -> None:
    request.status = decision
    request.decided_by = user.id
    request.decided_at = datetime.now(UTC)
    request.reason = reason
    request.override_reason = override
    session.flush()
    action = {"approved": "approve", "returned": "return", "rejected": "reject"}[decision]
    record(
        session,
        user,
        f"approval.{action}",
        request.document_type,
        request.document_id,
        before={"status": "pending"},
        after={"status": decision, "request_id": request.id, "override_reason": override or None, **details},
        reason=reason or override,
    )


def _not_own(session: Session, user: CurrentUser, request: ApprovalRequest, director: bool, verb: str) -> None:
    if request.submitted_by == user.id and not director:
        raise PermissionDeniedError(f"You cannot {verb} a document that you submitted")


def approve(
    session: Session,
    user: CurrentUser,
    request_id: int,
    *,
    override_reason: str = "",
    has_permission: Callable[[str], bool],
    today: date | None = None,
) -> ApprovalRequest:
    """Check, post, and mark one document approved. The caller commits, or rolls back on an error."""
    request = _pending(session, request_id)
    _check_location(session, user, request)
    director = is_director(session, user.id)
    _not_own(session, user, request, director, "approve")
    handler = _handler(request.document_type)
    # The checks use the document as it is now, not as it was at submit.
    state = handler.validate(session, request.document_id)
    if state.director_only and not director:
        raise PermissionDeniedError(f"{request.number} needs a director because its stock value is not known yet")
    if state.amount != request.amount or state.flag != request.flag:
        raise BusinessRuleError("changed", f"{request.number} changed after it was submitted. Submit it again")
    if not can_approve_amount(session, user.id, request.document_type, state.amount):
        limit = approval_limit(session, user.id, request.document_type)
        raise PermissionDeniedError(f"{request.number} is over your approval limit of {limit}")
    override = ""
    if state.flag:
        if not has_permission(perm.APPROVALS_OVERRIDE):
            raise PermissionDeniedError(f"{request.number} has a warning ({state.flag}). You cannot override it")
        if len(override_reason.strip()) < 5:
            raise BusinessRuleError("override_reason", f"{request.number} has a warning ({state.flag}). Give a reason")
        override = override_reason.strip()
    _check_not_future(request.document_date, request.number)
    backdated = needs_director_for_backdate(session, request.document_date, today or business_today())
    if backdated and not director:
        raise PermissionDeniedError(f"{request.number} is back-dated past the limit. Only a director can approve it")
    check_posting_date(session, request.document_date)
    handler.post(session, request.document_id, user)
    handler.on_decision(session, request.document_id, "approved", "")
    details = {
        "amount": state.amount,
        "limit": approval_limit(session, user.id, request.document_type),
        "flag": state.flag or None,
        "backdated": backdated,
        "self_approved": request.submitted_by == user.id,
    }
    _decide(session, user, request, "approved", "", details, override)
    return request


def return_or_reject(
    session: Session, user: CurrentUser, request_id: int, decision: Literal["returned", "rejected"], reason: str
) -> ApprovalRequest:
    if len(reason.strip()) < 5:
        raise BusinessRuleError("reason", "Give a reason of at least 5 characters")
    request = _pending(session, request_id)
    _check_location(session, user, request)
    director = is_director(session, user.id)
    _not_own(session, user, request, director, "return or reject")
    # A rejection is final, so it needs the same limit as an approval.
    if decision == "rejected" and not can_approve_amount(session, user.id, request.document_type, request.amount):
        raise PermissionDeniedError(f"{request.number} is over your approval limit. You cannot reject it")
    _handler(request.document_type).on_decision(session, request.document_id, decision, reason.strip())
    _decide(session, user, request, decision, reason.strip(), {"amount": request.amount})
    return request


@dataclass
class BulkResult:
    request_id: int
    number: str
    result: Literal["posted", "failed"]
    message: str = ""


def bulk_approve(
    session: Session,
    user: CurrentUser,
    request_ids: list[int],
    *,
    has_permission: Callable[[str], bool],
    today: date | None = None,
) -> list[BulkResult]:
    """Approve each document in its own transaction. One failure does not stop the others (D7)."""
    results: list[BulkResult] = []
    for request_id in dict.fromkeys(request_ids):  # keep the order, drop repeats
        number = session.scalar(select(ApprovalRequest.number).where(ApprovalRequest.id == request_id))
        label = number or str(request_id)
        try:
            approve(session, user, request_id, has_permission=has_permission, today=today)
            session.commit()
            results.append(BulkResult(request_id, label, "posted"))
        except (BusinessRuleError, PermissionDeniedError) as exc:
            session.rollback()
            message = exc.message if isinstance(exc, BusinessRuleError) else str(exc)
            results.append(BulkResult(request_id, label, "failed", message))
        except Exception:
            session.rollback()
            log.exception("Bulk approval of request %s failed", request_id)
            results.append(BulkResult(request_id, label, "failed", "An internal error stopped this document"))
    return results


def _user_locations(session: Session, user_id: int) -> set[int] | None:
    """The location scope of the user (inventory owns it; read by SQL, no import). None = all."""
    ids = set(session.scalars(text("SELECT location_id FROM inv_user_locations WHERE user_id = :u"), {"u": user_id}))
    return ids or None


def _check_location(session: Session, user: CurrentUser, request: ApprovalRequest) -> None:
    scope = _user_locations(session, user.id)
    if scope is None:
        return
    if request.all_locations or (request.location_id is not None and request.location_id not in scope):
        raise NotFoundError("Approval request", request.id)


def visible_request(session: Session, user: CurrentUser, request_id: int) -> ApprovalRequest:
    request = session.get(ApprovalRequest, request_id)
    if request is None:
        raise NotFoundError("Approval request", request_id)
    _check_location(session, user, request)
    return request


def list_requests(
    session: Session,
    user: CurrentUser,
    status: str,
    document_type: str | None,
    sort: Literal["waiting", "amount"],
    limit: int,
) -> list[ApprovalRequest]:
    stmt = select(ApprovalRequest).where(ApprovalRequest.status == status)
    scope = _user_locations(session, user.id)
    if scope is not None:  # documents of the user's locations, and documents with no location
        stmt = stmt.where(
            ApprovalRequest.location_id.in_(scope)
            | (ApprovalRequest.location_id.is_(None) & ApprovalRequest.all_locations.is_(False))
        )
    if document_type:
        stmt = stmt.where(ApprovalRequest.document_type == document_type)
    if sort == "amount":
        stmt = stmt.order_by(ApprovalRequest.amount.desc(), ApprovalRequest.id)
    else:
        stmt = stmt.order_by(ApprovalRequest.submitted_at, ApprovalRequest.id)
    return list(session.scalars(stmt.limit(limit)))


def latest_request(session: Session, document_type: str, document_id: int) -> ApprovalRequest | None:
    return session.scalar(
        select(ApprovalRequest)
        .where(ApprovalRequest.document_type == document_type, ApprovalRequest.document_id == document_id)
        .order_by(ApprovalRequest.id.desc())
        .limit(1)
    )
