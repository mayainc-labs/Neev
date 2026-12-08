"""`test_voucher`: a document type for tests only (Phase 1 plan, section 5).

It proves the approval workflow and the posting engine. Its posting is a fixed balanced batch
against test accounts (T-INV, T-SUP). It is not an accounting treatment (rule 9).
The documents live in memory; the approval requests and the ledger rows are real.
"""

import itertools
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from typing import Annotated

from fastapi import APIRouter, Depends, FastAPI
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.db import get_session
from app.core.errors import BusinessRuleError, NotFoundError
from app.modules.platform import (
    CurrentUser,
    Decision,
    DocumentState,
    DocumentType,
    Submission,
    next_number,
    register_approval_handler,
    register_document_types,
    register_permissions,
    require_permission,
    submit_for_approval,
)
from app.posting import JournalLineIn, LotIn, PostingBatch, StockMovementIn, post, register_source_types, reverse
from tests.ledger_setup import LedgerWorld

TYPE = "test_voucher"
CREATE = "test_voucher.create"


@dataclass
class Voucher:
    id: int
    number: str
    voucher_date: date
    amount: Decimal
    quantity: Decimal
    flag: str
    fail_validation: bool
    status: str = "draft"  # draft, pending, approved, returned, rejected, reversed
    return_reason: str = ""


class Store:
    world: LedgerWorld | None = None
    vouchers: dict[int, Voucher] = {}  # noqa: RUF012 - test store, reset by each test
    ids = itertools.count(1)

    @classmethod
    def reset(cls, world: LedgerWorld) -> None:
        cls.world = world
        cls.vouchers = {}

    @classmethod
    def get(cls, voucher_id: int) -> Voucher:
        voucher = cls.vouchers.get(voucher_id)
        if voucher is None:
            raise NotFoundError("Test voucher", voucher_id)
        return voucher


class Handler:
    def validate(self, session: Session, document_id: int) -> DocumentState:
        voucher = Store.get(document_id)
        if voucher.status != "pending":
            raise BusinessRuleError("not_pending", f"{voucher.number} is {voucher.status}")
        if voucher.fail_validation:
            raise BusinessRuleError("test_invalid", f"{voucher.number} fails validation (test)")
        return DocumentState(voucher.amount, voucher.flag)

    def post(self, session: Session, document_id: int, approver: CurrentUser) -> None:
        v, w = Store.get(document_id), Store.world
        assert w is not None
        batch = PostingBatch(
            TYPE,
            v.id,
            journal_lines=[
                JournalLineIn("T-INV", debit=v.amount, memo=v.number),
                JournalLineIn("T-SUP", credit=v.amount, party_id=w.supplier_id, memo=v.number),
            ]
            if v.amount > 0
            else [],
            stock_movements=[
                StockMovementIn(
                    w.variant_id, w.location_id, v.quantity, v.amount, new_lot=LotIn(v.voucher_date, w.supplier_id)
                )
            ],
        )
        post(session, batch, posting_date=v.voucher_date, posted_by=approver.id, memo=v.number)

    def on_decision(self, session: Session, document_id: int, decision: Decision, reason: str) -> None:
        voucher = Store.get(document_id)
        voucher.status = decision
        voucher.return_reason = reason if decision == "returned" else ""


register_permissions({CREATE: "Create test vouchers (tests only)"})
register_document_types({TYPE: DocumentType("Test voucher", "TV")})
register_source_types(TYPE)
register_approval_handler(TYPE, Handler())


class VoucherIn(BaseModel):
    voucher_date: date
    amount: Decimal = Field(ge=0, max_digits=18, decimal_places=2)
    quantity: Decimal = Field(default=Decimal(100), gt=0)
    flag: str = ""
    fail_validation: bool = False


class VoucherPatch(BaseModel):
    amount: Decimal = Field(gt=0, max_digits=18, decimal_places=2)


class ReasonIn(BaseModel):
    reason: str


router = APIRouter(prefix="/api/v1/test-vouchers", tags=["tests"])
SessionDep = Annotated[Session, Depends(get_session)]
Creator = Annotated[CurrentUser, Depends(require_permission(CREATE))]


@router.post("", status_code=201)
def create(body: VoucherIn, _: Creator, session: SessionDep) -> Voucher:
    voucher = Voucher(next(Store.ids), next_number(session, TYPE, body.voucher_date), **body.model_dump())
    session.commit()
    Store.vouchers[voucher.id] = voucher
    return voucher


@router.get("/{voucher_id}")
def read(voucher_id: int, _: Creator) -> Voucher:
    return Store.get(voucher_id)


@router.patch("/{voucher_id}")
def change(voucher_id: int, body: VoucherPatch, _: Creator) -> Voucher:
    voucher = Store.get(voucher_id)
    if voucher.status not in ("draft", "returned"):
        raise BusinessRuleError("not_editable", f"{voucher.number} is {voucher.status}. Correct it with a reversal")
    voucher.amount = body.amount
    return voucher


@router.post("/{voucher_id}/submit")
def submit(voucher_id: int, user: Creator, session: SessionDep) -> Voucher:
    v = Store.get(voucher_id)
    if v.status not in ("draft", "returned"):
        raise BusinessRuleError("not_draft", f"{v.number} is {v.status}")
    w = Store.world
    assert w is not None
    submit_for_approval(
        session,
        user,
        Submission(
            TYPE,
            v.id,
            v.number,
            v.voucher_date,
            v.amount,
            party_id=w.supplier_id,
            party_name="Test Supplier",
            flag=v.flag,
            location_id=w.location_id,
            summary={"lines": [{"label": "Test stock", "amount": str(v.amount)}]},
        ),
    )
    session.commit()
    v.status = "pending"
    return v


@router.post("/{voucher_id}/reverse")
def reverse_voucher(
    voucher_id: int,
    body: ReasonIn,
    user: Annotated[CurrentUser, Depends(require_permission("approvals.decide"))],
    session: SessionDep,
) -> Voucher:
    v = Store.get(voucher_id)
    reverse(session, TYPE, v.id, posting_date=v.voucher_date, posted_by=user.id, reason=body.reason)
    session.commit()
    v.status = "reversed"
    return v


def mount(app: FastAPI) -> None:
    if not any(getattr(r, "path", "").startswith("/api/v1/test-vouchers") for r in app.routes):
        app.include_router(router)
