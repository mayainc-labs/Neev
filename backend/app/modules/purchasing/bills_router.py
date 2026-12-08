"""Purchasing API: supplier bills."""

from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, Query
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

from app.core.db import get_session
from app.modules.platform import CurrentUser, IdempotencyHeader, require_permission, run_once
from app.modules.purchasing import bills, service
from app.modules.purchasing import permissions as perm
from app.modules.purchasing.bill_schemas import BillableOut, BillIn, BillOut, BillSummary, ReasonIn
from app.modules.purchasing.constants import BillStatus
from app.modules.purchasing.models import SupplierBill

router = APIRouter()

SessionDep = Annotated[Session, Depends(get_session)]
Viewer = Annotated[CurrentUser, Depends(require_permission(perm.VIEW))]
Editor = Annotated[CurrentUser, Depends(require_permission(perm.BILLS_EDIT))]


def _out(session: Session, bill: SupplierBill) -> BillOut:
    out = BillOut.model_validate(bill)
    out.supplier_name = service.supplier_names(session, {bill.supplier_party_id}).get(bill.supplier_party_id, "")
    out.flag = bills.flag_of(session, bill)
    info = bills.line_info(session, bill)
    for line in out.lines:
        for name, value in info[line.id].items():
            setattr(line, name, value)
    return out


@router.get("/bills", response_model=list[BillSummary])
def list_bills(
    user: Viewer,
    session: SessionDep,
    status: BillStatus | None = None,
    supplier_party_id: int | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
    limit: Annotated[int, Query(ge=1, le=500)] = 200,
) -> list[BillSummary]:
    rows = bills.list_bills(session, user, status, supplier_party_id, date_from, date_to, limit)
    names = bills.names_for(session, rows)
    result = []
    for row in rows:
        item = BillSummary.model_validate(row)
        item.supplier_name = names.get(row.supplier_party_id, "")
        result.append(item)
    return result


@router.get("/bills/billable", response_model=BillableOut)
def get_billable(supplier_party_id: int, user: Viewer, session: SessionDep) -> BillableOut:
    lines, charges = bills.billable(session, user, supplier_party_id)
    return BillableOut(supplier_party_id=supplier_party_id, lines=lines, charges=charges)  # type: ignore[arg-type]


@router.post("/bills", response_model=BillOut, status_code=201)
def create_bill(
    body: BillIn, user: Editor, session: SessionDep, idempotency_key: IdempotencyHeader = None
) -> BillOut | JSONResponse:
    def create() -> BillOut:
        return _out(session, bills.create_bill(session, user, body.model_dump()))

    return run_once(session, user, idempotency_key, "POST /purchasing/bills", 201, create)  # type: ignore[return-value]


@router.get("/bills/{bill_id}", response_model=BillOut)
def get_bill(bill_id: int, user: Viewer, session: SessionDep) -> BillOut:
    return _out(session, bills.get_bill(session, bill_id, user))


@router.put("/bills/{bill_id}", response_model=BillOut)
def update_bill(bill_id: int, body: BillIn, user: Editor, session: SessionDep) -> BillOut:
    out = _out(session, bills.update_bill(session, user, bill_id, body.model_dump()))
    session.commit()
    return out


@router.post("/bills/{bill_id}/submit", response_model=BillOut)
def submit_bill(bill_id: int, user: Editor, session: SessionDep) -> BillOut:
    out = _out(session, bills.submit_bill(session, user, bill_id))
    session.commit()
    return out


@router.post("/bills/{bill_id}/cancel", response_model=BillOut)
def cancel_bill(bill_id: int, body: ReasonIn, user: Editor, session: SessionDep) -> BillOut:
    out = _out(session, bills.cancel_bill(session, user, bill_id, body.reason))
    session.commit()
    return out
