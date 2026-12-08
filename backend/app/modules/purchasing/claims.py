"""Claims for abnormal loss, and the write-off document (work package 13).

A claim is made when a goods receipt is approved. A write-off needs approval. Without a limit
set for the type `claim_write_off`, only the director approves it (limits fail closed).
Settlement of a claim (debit note, deduction) is Phase 4. Nothing posts here.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from decimal import Decimal
from typing import Any

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.core.config import business_today
from app.core.errors import BusinessRuleError, NotFoundError
from app.modules.catalog import Variant
from app.modules.inventory import Location, user_location_ids
from app.modules.parties import Party
from app.modules.platform import (
    CurrentUser,
    Decision,
    DocumentState,
    DocumentType,
    Submission,
    next_number,
    record_audit,
    register_approval_handler,
    register_document_types,
    snapshot,
    submit_for_approval,
)
from app.modules.purchasing.models import Claim, ClaimWriteOff, GoodsReceipt, GoodsReceiptLine
from app.modules.purchasing.posting import claim_write_off_batch
from app.modules.purchasing.receipts import _in_scope, _scope_location
from app.posting import post

TYPE = "claim_write_off"
ENTITY = "claim_write_off"
FLAG = "write_off"
MIN_REASON = 5

register_document_types({TYPE: DocumentType("Claim write-offs", "CWO")})


def open_balance(claim: Claim) -> Decimal:
    return claim.amount - claim.written_off_amount


@dataclass
class ClaimDetails:
    """Names and write-offs of claims, read in few queries."""

    party_names: dict[int, str]
    receipt_numbers: dict[int, str]
    line_info: dict[int, tuple[int, str]]  # receipt line id -> (line number, item name)
    write_offs: dict[int, list[ClaimWriteOff]]


def details_for(session: Session, claims: Sequence[Claim]) -> ClaimDetails:
    party_ids = {c.party_id for c in claims}
    receipt_ids = {c.receipt_id for c in claims}
    line_ids = {c.receipt_line_id for c in claims}
    parties = session.execute(select(Party.id, Party.legal_name).where(Party.id.in_(party_ids)))
    receipts = session.execute(select(GoodsReceipt.id, GoodsReceipt.number).where(GoodsReceipt.id.in_(receipt_ids)))
    lines = session.execute(
        select(GoodsReceiptLine.id, GoodsReceiptLine.line_no, Variant.name)
        .join(Variant, Variant.id == GoodsReceiptLine.variant_id)
        .where(GoodsReceiptLine.id.in_(line_ids))
    )
    write_offs: dict[int, list[ClaimWriteOff]] = {}
    rows = session.scalars(
        select(ClaimWriteOff).where(ClaimWriteOff.claim_id.in_([c.id for c in claims])).order_by(ClaimWriteOff.id)
    )
    for row in rows:
        write_offs.setdefault(row.claim_id, []).append(row)
    return ClaimDetails(
        party_names={pid: name for pid, name in parties},
        receipt_numbers={rid: number for rid, number in receipts},
        line_info={lid: (no, name) for lid, no, name in lines},
        write_offs=write_offs,
    )


def _receipt_location(session: Session, claim: Claim) -> int:
    location_id = session.scalar(select(GoodsReceipt.location_id).where(GoodsReceipt.id == claim.receipt_id))
    assert location_id is not None
    return location_id


def get_claim(session: Session, claim_id: int, user: CurrentUser | None = None, *, lock: bool = False) -> Claim:
    claim = session.get(Claim, claim_id, with_for_update=lock, populate_existing=lock)
    if claim is None or (user is not None and not _in_scope(session, user, _receipt_location(session, claim))):
        raise NotFoundError("Claim", claim_id)
    return claim


def list_claims(
    session: Session, user: CurrentUser, status: str | None, party_id: int | None, limit: int
) -> Sequence[Claim]:
    stmt = select(Claim)
    scope = user_location_ids(session, user.id)
    if scope is not None:
        in_transit = select(Location.id).where(Location.kind == "in_transit")
        receipts = select(GoodsReceipt.id).where(
            or_(GoodsReceipt.location_id.in_(scope), GoodsReceipt.location_id.in_(in_transit))
        )
        stmt = stmt.where(Claim.receipt_id.in_(receipts))
    if status:
        stmt = stmt.where(Claim.status == status)
    if party_id is not None:
        stmt = stmt.where(Claim.party_id == party_id)
    return session.scalars(stmt.order_by(Claim.id.desc()).limit(limit)).all()


def _pending_total(session: Session, claim_id: int) -> Decimal:
    total = session.scalar(
        select(func.coalesce(func.sum(ClaimWriteOff.amount), 0)).where(
            ClaimWriteOff.claim_id == claim_id, ClaimWriteOff.status == "pending"
        )
    )
    return Decimal(total or 0)


def get_write_off(session: Session, write_off_id: int, *, lock: bool = False) -> ClaimWriteOff:
    row = session.get(ClaimWriteOff, write_off_id, with_for_update=lock, populate_existing=lock)
    if row is None:
        raise NotFoundError("Write-off", write_off_id)
    return row


def create_write_off(session: Session, user: CurrentUser, claim_id: int, amount: Decimal, reason: str) -> ClaimWriteOff:
    """Create a write-off and put it in the approval queue."""
    claim = get_claim(session, claim_id, user, lock=True)
    reason = reason.strip()
    if len(reason) < MIN_REASON:
        raise BusinessRuleError("reason_required", f"Give a reason of at least {MIN_REASON} characters")
    if claim.status not in ("open", "partly_written_off"):
        raise BusinessRuleError("claim_closed", f"The claim is {claim.status}. It cannot be written off")
    available = open_balance(claim) - _pending_total(session, claim.id)
    if amount > available:
        raise BusinessRuleError(
            "over_balance", f"The amount is above the open balance of the claim ({available}, after pending write-offs)"
        )
    today = business_today()
    write_off = ClaimWriteOff(
        number=next_number(session, TYPE, today),
        claim_id=claim.id,
        write_off_date=today,
        amount=amount,
        reason=reason,
        status="pending",
        created_by=user.id,
    )
    session.add(write_off)
    session.flush()
    party = session.get(Party, claim.party_id)
    assert party is not None
    submit_for_approval(
        session,
        user,
        Submission(
            TYPE,
            write_off.id,
            write_off.number,
            today,
            amount,
            party_id=party.id,
            party_name=party.legal_name,
            flag=FLAG,
            location_id=_scope_location(session, _receipt_location(session, claim)),
            summary={
                "type_note": "Claim write-off",
                "facts": [
                    {"label": "Claim amount", "value": str(claim.amount)},
                    {"label": "Open balance", "value": str(open_balance(claim))},
                    {"label": "Reason", "value": reason},
                ],
                "lines": [],
            },
        ),
    )
    record_audit(session, user, f"{ENTITY}.create", ENTITY, write_off.id, after=snapshot(write_off), reason=reason)
    session.expire(write_off)
    return write_off


def _set_status(
    session: Session, actor: CurrentUser | str, row: ClaimWriteOff, status: str, action: str, reason: str
) -> None:
    before = {"status": row.status}
    row.status = status
    session.flush()
    record_audit(
        session, actor, f"{ENTITY}.{action}", ENTITY, row.id, before=before, after={"status": status}, reason=reason
    )


class WriteOffApprovalHandler:
    def validate(self, session: Session, document_id: int) -> DocumentState:
        row = get_write_off(session, document_id, lock=True)
        if row.status != "pending":
            raise BusinessRuleError("not_pending", f"{row.number} is {row.status}, not waiting for approval")
        claim = get_claim(session, row.claim_id, lock=True)
        if row.amount > open_balance(claim):
            raise BusinessRuleError("over_balance", f"{row.number} is above the open balance of the claim")
        return DocumentState(row.amount, FLAG)

    def post(self, session: Session, document_id: int, approver: CurrentUser) -> None:
        """Raise the written-off amount and post the loss in one transaction."""
        row = get_write_off(session, document_id, lock=True)
        claim = get_claim(session, row.claim_id, lock=True)
        post(
            session,
            claim_write_off_batch(row, claim),
            posting_date=row.write_off_date,
            posted_by=approver.id,
            memo=row.number,
        )
        before: dict[str, Any] = snapshot(claim)
        claim.written_off_amount += row.amount
        claim.status = "written_off" if open_balance(claim) == 0 else "partly_written_off"
        session.flush()
        record_audit(session, approver, "claim.write_off", "claim", claim.id, before=before, after=snapshot(claim))
        _set_status(session, approver, row, "approved", "approve", "")

    def on_decision(self, session: Session, document_id: int, decision: Decision, reason: str) -> None:
        if decision == "approved":
            return  # post() did it
        row = get_write_off(session, document_id, lock=True)
        row.return_reason = reason
        _set_status(session, "approval", row, decision, decision.removesuffix("ed"), reason)


register_approval_handler(TYPE, WriteOffApprovalHandler())
