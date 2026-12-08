"""Purchasing API: goods receipts, landed cost, claims, write-offs."""

from collections.abc import Sequence
from datetime import date
from decimal import Decimal
from typing import Annotated

from fastapi import APIRouter, Depends, Query
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

from app.core.db import get_session
from app.modules.platform import CurrentUser, IdempotencyHeader, require_permission, run_once
from app.modules.purchasing import bills, claims, receipts, service
from app.modules.purchasing import permissions as perm
from app.modules.purchasing.constants import ClaimStatus, ReceiptStatus
from app.modules.purchasing.models import Claim, GoodsReceipt
from app.modules.purchasing.receipt_schemas import (
    ClaimOut,
    ClaimWriteOffOut,
    LandedCostOut,
    ManualShareOut,
    ReasonIn,
    ReceiptIn,
    ReceiptOut,
    ReceiptSummary,
    ReceivableTripOut,
    WriteOffIn,
    WriteOffOut,
)

router = APIRouter()

SessionDep = Annotated[Session, Depends(get_session)]
Viewer = Annotated[CurrentUser, Depends(require_permission(perm.VIEW))]
Editor = Annotated[CurrentUser, Depends(require_permission(perm.RECEIPTS_EDIT))]


def _out(session: Session, receipt: GoodsReceipt) -> ReceiptOut:
    out = ReceiptOut.model_validate(receipt)
    out.supplier_name = service.supplier_names(session, {receipt.supplier_party_id}).get(receipt.supplier_party_id, "")
    trip_line_of = {line.id: line.trip_line_id for line in receipt.lines}
    out.manual_shares = [
        ManualShareOut(trip_charge_id=s.trip_charge_id, trip_line_id=trip_line_of[s.receipt_line_id], amount=s.amount)
        for s in receipts.manual_shares(session, receipt)
    ]
    billed, out.bill_status = bills.receipt_billing(session, receipt)
    for line in out.lines:
        line.billed_quantity = billed.get(line.id, Decimal(0))
    return out


@router.get("/receipts", response_model=list[ReceiptSummary])
def list_receipts(
    user: Viewer,
    session: SessionDep,
    status: ReceiptStatus | None = None,
    supplier_party_id: int | None = None,
    trip_id: int | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
    limit: Annotated[int, Query(ge=1, le=500)] = 200,
) -> list[ReceiptSummary]:
    rows = receipts.list_receipts(session, user, status, supplier_party_id, trip_id, date_from, date_to, limit)
    names = receipts.names_for(session, rows)
    result = []
    for row in rows:
        item = ReceiptSummary.model_validate(row)
        item.supplier_name = names.get(row.supplier_party_id, "")
        result.append(item)
    return result


@router.get("/receivable-trips", response_model=list[ReceivableTripOut])
def list_receivable_trips(_: Editor, session: SessionDep) -> list[ReceivableTripOut]:
    """Trips that can get a goods receipt now: open, purchase or direct, no live receipt.

    Only users who can make a receipt see this list (it shows trip and driver data).
    """
    return [
        ReceivableTripOut(
            id=trip.id,
            number=trip.number,
            kind=trip.kind,
            vehicle_number=trip.vehicle_number,
            driver_name=trip.driver_name,
            dispatch_date=trip.dispatch_date,
            line_count=count,
        )
        for trip, count in receipts.receivable_trips(session)
    ]


@router.post("/receipts", response_model=ReceiptOut, status_code=201)
def create_receipt(
    body: ReceiptIn, user: Editor, session: SessionDep, idempotency_key: IdempotencyHeader = None
) -> ReceiptOut | JSONResponse:
    def create() -> ReceiptOut:
        return _out(session, receipts.create_receipt(session, user, body.model_dump()))

    return run_once(session, user, idempotency_key, "POST /purchasing/receipts", 201, create)  # type: ignore[return-value]


@router.get("/receipts/{receipt_id}", response_model=ReceiptOut)
def get_receipt(receipt_id: int, user: Viewer, session: SessionDep) -> ReceiptOut:
    return _out(session, receipts.get_receipt(session, receipt_id, user))


@router.put("/receipts/{receipt_id}", response_model=ReceiptOut)
def update_receipt(receipt_id: int, body: ReceiptIn, user: Editor, session: SessionDep) -> ReceiptOut:
    out = _out(session, receipts.update_receipt(session, user, receipt_id, body.model_dump()))
    session.commit()
    return out


@router.post("/receipts/{receipt_id}/submit", response_model=ReceiptOut)
def submit_receipt(receipt_id: int, user: Editor, session: SessionDep) -> ReceiptOut:
    out = _out(session, receipts.submit_receipt(session, user, receipt_id))
    session.commit()
    return out


@router.post("/receipts/{receipt_id}/cancel", response_model=ReceiptOut)
def cancel_receipt(receipt_id: int, body: ReasonIn, user: Editor, session: SessionDep) -> ReceiptOut:
    out = _out(session, receipts.cancel_receipt(session, user, receipt_id, body.reason))
    session.commit()
    return out


@router.get("/receipts/{receipt_id}/landed-cost", response_model=LandedCostOut)
def get_landed_cost(receipt_id: int, user: Viewer, session: SessionDep) -> LandedCostOut:
    return LandedCostOut.model_validate(receipts.landed_cost(session, user, receipt_id))


def _claims_out(session: Session, rows: Sequence[Claim]) -> list[ClaimOut]:
    details = claims.details_for(session, rows)
    result = []
    for claim in rows:
        out = ClaimOut.model_validate(claim)
        out.open_balance = claims.open_balance(claim)
        out.party_name = details.party_names.get(claim.party_id, "")
        out.receipt_number = details.receipt_numbers.get(claim.receipt_id, "")
        line_no, variant_name = details.line_info.get(claim.receipt_line_id, (0, ""))
        out.receipt_line_no = line_no
        out.variant_name = variant_name
        out.write_offs = [
            ClaimWriteOffOut(
                id=w.id,
                number=w.number,
                amount=w.amount,
                reason=w.reason,
                status=w.status,  # type: ignore[arg-type]
                created_at=w.created_at,
                # The write-off row changes only when it is decided.
                decided_at=None if w.status == "pending" else w.updated_at,
            )
            for w in details.write_offs.get(claim.id, [])
        ]
        result.append(out)
    return result


@router.get("/claims", response_model=list[ClaimOut])
def list_claims(
    user: Viewer,
    session: SessionDep,
    status: ClaimStatus | None = None,
    party_id: int | None = None,
    limit: Annotated[int, Query(ge=1, le=500)] = 200,
) -> list[ClaimOut]:
    return _claims_out(session, claims.list_claims(session, user, status, party_id, limit))


@router.get("/claims/{claim_id}", response_model=ClaimOut)
def get_claim(claim_id: int, user: Viewer, session: SessionDep) -> ClaimOut:
    return _claims_out(session, [claims.get_claim(session, claim_id, user)])[0]


@router.post("/claims/{claim_id}/write-offs", response_model=WriteOffOut, status_code=201)
def create_write_off(claim_id: int, body: WriteOffIn, user: Editor, session: SessionDep) -> WriteOffOut:
    out = WriteOffOut.model_validate(claims.create_write_off(session, user, claim_id, body.amount, body.reason))
    session.commit()
    return out
