"""Supplier bill rules (work package 13b). Every change writes an audit row in the same transaction.

A bill records the supplier's invoice (or other commercial document) for goods that approved GRNs
took in. It can cover several GRNs, and its rate can differ from the order rate.

This module does not calculate tax, does not decide a tax treatment, and does not post. The GST
values are stored as typed. Only the arithmetic total check and the round-off range refuse. Every
other check that looks like a tax rule is a warning (`tax_split_check`). Approval sets the status to
`approved`. WP15 posts it, when the CA has answered the open questions (design section 7).

Lock order: approval request, bill, GRN lines (in id order), receipt charges (in id order).
"""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from typing import Any

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session, selectinload

from app.core.config import business_today
from app.core.errors import BusinessRuleError, NotFoundError
from app.core.money import money
from app.modules.inventory import Location, user_location_ids
from app.modules.parties import Party, PartyGstin
from app.modules.platform import (
    CurrentUser,
    Decision,
    DocumentState,
    DocumentType,
    GstRegistration,
    Submission,
    next_number,
    record_audit,
    register_approval_handler,
    register_document_types,
    snapshot,
    submit_for_approval,
)
from app.modules.purchasing.constants import BillStatusOfReceipt
from app.modules.purchasing.models import (
    Claim,
    GoodsReceipt,
    GoodsReceiptLine,
    ReceiptCharge,
    SupplierBill,
    SupplierBillLine,
)
from app.modules.purchasing.posting import bill_batch
from app.modules.purchasing.receipts import _in_scope, _scope_location
from app.modules.purchasing.service import supplier_names
from app.posting import post

TYPE = "supplier_bill"
ENTITY = "supplier_bill"
EDITABLE = ("draft", "returned")
DEAD = ("cancelled", "rejected")
MIN_REASON = 5
ROUND_OFF_LIMIT = Decimal(1)
ZERO = Decimal(0)
OPEN_CLAIM = ("open", "partly_written_off")

register_document_types({TYPE: DocumentType("Supplier bills", "SBL")})


# --- Small helpers --------------------------------------------------------------------------


def normalise_number(raw: str) -> str:
    """Trim, upper case, and make repeated spaces one. The characters / and - stay."""
    return " ".join(raw.split()).upper()


def fy_start_of(day: date) -> date:
    """The first day (1 April) of the financial year that holds `day`."""
    return date(day.year if day.month >= 4 else day.year - 1, 4, 1)


def _need_reason(reason: str) -> str:
    reason = reason.strip()
    if len(reason) < MIN_REASON:
        raise BusinessRuleError("reason_required", f"Give a reason of at least {MIN_REASON} characters")
    return reason


# --- Quantities already billed --------------------------------------------------------------


def billed_quantities(
    session: Session,
    receipt_line_ids: Sequence[int],
    statuses: Sequence[str] = ("approved",),
    exclude_bill_id: int | None = None,
) -> dict[int, Decimal]:
    """The quantity billed on each GRN line, by bills in the given statuses."""
    if not receipt_line_ids:
        return {}
    stmt = (
        select(SupplierBillLine.receipt_line_id, func.sum(SupplierBillLine.quantity))
        .join(SupplierBill, SupplierBill.id == SupplierBillLine.bill_id)
        .where(SupplierBillLine.receipt_line_id.in_(receipt_line_ids), SupplierBill.status.in_(statuses))
        .group_by(SupplierBillLine.receipt_line_id)
    )
    if exclude_bill_id is not None:
        stmt = stmt.where(SupplierBill.id != exclude_bill_id)
    return {i: total or ZERO for i, total in session.execute(stmt) if i is not None}


def billed_amounts(
    session: Session,
    receipt_charge_ids: Sequence[int],
    statuses: Sequence[str] = ("approved",),
    exclude_bill_id: int | None = None,
) -> dict[int, Decimal]:
    """The amount billed on each receipt charge, by bills in the given statuses."""
    if not receipt_charge_ids:
        return {}
    stmt = (
        select(SupplierBillLine.receipt_charge_id, func.sum(SupplierBillLine.amount))
        .join(SupplierBill, SupplierBill.id == SupplierBillLine.bill_id)
        .where(SupplierBillLine.receipt_charge_id.in_(receipt_charge_ids), SupplierBill.status.in_(statuses))
        .group_by(SupplierBillLine.receipt_charge_id)
    )
    if exclude_bill_id is not None:
        stmt = stmt.where(SupplierBill.id != exclude_bill_id)
    return {i: total or ZERO for i, total in session.execute(stmt) if i is not None}


def receipt_billing(session: Session, receipt: GoodsReceipt) -> tuple[dict[int, Decimal], BillStatusOfReceipt]:
    """The billed quantity of each GRN line (approved bills), and the bill status of the receipt.

    The status looks at the goods lines only: a charge of the trip is paid to another party.
    """
    if receipt.status != "approved":
        return {}, "unbilled"
    billed = billed_quantities(session, [line.id for line in receipt.lines])
    billable = [line for line in receipt.lines if (line.base_quantity or ZERO) > 0]
    if not billable or not any(billed.get(line.id, ZERO) > 0 for line in billable):
        return billed, "unbilled"
    full = all(billed.get(line.id, ZERO) >= (line.base_quantity or ZERO) for line in billable)
    return billed, "billed" if full else "part_billed"


# --- Scope ----------------------------------------------------------------------------------


def _receipts_of(session: Session, bill_id: int) -> list[GoodsReceipt]:
    goods = (
        select(GoodsReceiptLine.receipt_id)
        .join(SupplierBillLine, SupplierBillLine.receipt_line_id == GoodsReceiptLine.id)
        .where(SupplierBillLine.bill_id == bill_id)
    )
    charges = (
        select(ReceiptCharge.receipt_id)
        .join(SupplierBillLine, SupplierBillLine.receipt_charge_id == ReceiptCharge.id)
        .where(SupplierBillLine.bill_id == bill_id)
    )
    return list(
        session.scalars(select(GoodsReceipt).where(GoodsReceipt.id.in_(goods.union(charges))).order_by(GoodsReceipt.id))
    )


def scope_locations(session: Session, bill: SupplierBill) -> set[int]:
    """The locations of the GRNs of a bill. An in transit location is left out (it is open to all)."""
    found = {_scope_location(session, r.location_id) for r in _receipts_of(session, bill.id)}
    return {i for i in found if i is not None}


def _visible(session: Session, user: CurrentUser, bill: SupplierBill) -> bool:
    scope = user_location_ids(session, user.id)
    if scope is None:
        return True
    if not bill.lines:  # a draft with no lines: only its creator
        return bill.created_by == user.id
    return scope_locations(session, bill) <= scope


def _approval_location(session: Session, bill: SupplierBill) -> int | None:
    """The one location of the GRNs, or None (no location, or several: only an unrestricted approver)."""
    locations = scope_locations(session, bill)
    return next(iter(locations)) if len(locations) == 1 else None


# --- Reading --------------------------------------------------------------------------------


def get_bill(session: Session, bill_id: int, user: CurrentUser | None = None, *, lock: bool = False) -> SupplierBill:
    """Get one bill. With a user, a bill with a GRN of a yard outside the user's scope is "not found"."""
    bill = session.get(SupplierBill, bill_id, with_for_update=lock, populate_existing=lock)
    if bill is None or (user is not None and not _visible(session, user, bill)):
        raise NotFoundError("Supplier bill", bill_id)
    return bill


def list_bills(
    session: Session,
    user: CurrentUser,
    status: str | None,
    supplier_party_id: int | None,
    date_from: date | None,
    date_to: date | None,
    limit: int,
) -> Sequence[SupplierBill]:
    stmt = select(SupplierBill)
    scope = user_location_ids(session, user.id)
    if scope is not None:
        in_transit = select(Location.id).where(Location.kind == "in_transit")
        outside = select(GoodsReceipt.id).where(
            GoodsReceipt.location_id.not_in(scope), GoodsReceipt.location_id.not_in(in_transit)
        )
        bad_goods = (
            select(SupplierBillLine.bill_id)
            .join(GoodsReceiptLine, GoodsReceiptLine.id == SupplierBillLine.receipt_line_id)
            .where(GoodsReceiptLine.receipt_id.in_(outside))
        )
        bad_charges = (
            select(SupplierBillLine.bill_id)
            .join(ReceiptCharge, ReceiptCharge.id == SupplierBillLine.receipt_charge_id)
            .where(ReceiptCharge.receipt_id.in_(outside))
        )
        stmt = stmt.where(
            SupplierBill.id.not_in(bad_goods),
            SupplierBill.id.not_in(bad_charges),
            or_(SupplierBill.id.in_(select(SupplierBillLine.bill_id)), SupplierBill.created_by == user.id),
        )
    if status:
        stmt = stmt.where(SupplierBill.status == status)
    if supplier_party_id is not None:
        stmt = stmt.where(SupplierBill.supplier_party_id == supplier_party_id)
    if date_from:
        stmt = stmt.where(SupplierBill.bill_date >= date_from)
    if date_to:
        stmt = stmt.where(SupplierBill.bill_date <= date_to)
    return session.scalars(
        stmt.options(selectinload(SupplierBill.lines))
        .order_by(SupplierBill.bill_date.desc(), SupplierBill.id.desc())
        .limit(limit)
    ).all()


def names_for(session: Session, bills: Sequence[SupplierBill]) -> dict[int, str]:
    return supplier_names(session, {b.supplier_party_id for b in bills})


# --- Checks ---------------------------------------------------------------------------------


@dataclass
class Facts:
    """The GRN lines, receipts, and receipt charges that the lines of a bill point to."""

    receipt_lines: dict[int, GoodsReceiptLine]
    charges: dict[int, ReceiptCharge]
    receipts: dict[int, GoodsReceipt]


def _load_facts(session: Session, lines: Sequence[SupplierBillLine]) -> Facts:
    """Read and lock the GRN lines and then the receipt charges, each in id order (design section 3)."""
    line_ids = sorted({x.receipt_line_id for x in lines if x.receipt_line_id is not None})
    charge_ids = sorted({x.receipt_charge_id for x in lines if x.receipt_charge_id is not None})
    receipt_lines = {
        r.id: r
        for r in session.scalars(
            select(GoodsReceiptLine)
            .where(GoodsReceiptLine.id.in_(line_ids))
            .order_by(GoodsReceiptLine.id)
            .with_for_update()
        )
    }
    for i in line_ids:
        if i not in receipt_lines:
            raise NotFoundError("Goods receipt line", i)
    charges = {
        c.id: c
        for c in session.scalars(
            select(ReceiptCharge).where(ReceiptCharge.id.in_(charge_ids)).order_by(ReceiptCharge.id).with_for_update()
        )
    }
    for i in charge_ids:
        if i not in charges:
            raise NotFoundError("Receipt charge", i)
    receipt_ids = {r.receipt_id for r in receipt_lines.values()} | {c.receipt_id for c in charges.values()}
    receipts = {r.id: r for r in session.scalars(select(GoodsReceipt).where(GoodsReceipt.id.in_(receipt_ids)))}
    return Facts(receipt_lines, charges, receipts)


def _check_party(session: Session, header: SupplierBill) -> None:
    supplier = session.get(Party, header.supplier_party_id)
    if supplier is None:
        raise NotFoundError("Party", header.supplier_party_id)
    if not supplier.active:
        raise BusinessRuleError("party_inactive", f"The supplier {supplier.legal_name} is not active")
    if "supplier" not in supplier.kinds:
        raise BusinessRuleError("not_a_supplier", f"{supplier.legal_name} is not a supplier")
    if header.supplier_gstin_id is not None:
        gstin = session.get(PartyGstin, header.supplier_gstin_id)
        if gstin is None or gstin.party_id != supplier.id:
            raise BusinessRuleError("supplier_gstin", "This GSTIN does not belong to the supplier")
    if header.company_gst_registration_id is not None:
        if session.get(GstRegistration, header.company_gst_registration_id) is None:
            raise NotFoundError("GST registration", header.company_gst_registration_id)
    elif header.supplier_document_kind == "gst_invoice":
        raise BusinessRuleError(
            "company_registration", "A GST invoice needs our GST registration (the GSTIN that the bill names)"
        )


def _check_lines(
    session: Session, header: SupplierBill, bill_id: int | None, user: CurrentUser | None, *, with_pending: bool
) -> None:
    """Check each line against its GRN, set the derived values, and count against the limits.

    `with_pending` counts pending bills too (at save and submit). Approval counts approved bills only,
    under the row locks, because a pending bill that waits is not yet a claim on the quantity.
    """
    lines = header.lines
    facts = _load_facts(session, lines)
    statuses = ("approved", "pending") if with_pending else ("approved",)
    for line in lines:
        if line.kind == "goods":
            assert line.receipt_line_id is not None
            receipt_line = facts.receipt_lines[line.receipt_line_id]
            receipt = facts.receipts[receipt_line.receipt_id]
        else:
            assert line.receipt_charge_id is not None
            charge = facts.charges[line.receipt_charge_id]
            receipt = facts.receipts[charge.receipt_id]
        if user is not None and not _in_scope(session, user, receipt.location_id):
            raise NotFoundError("Goods receipt", receipt.id)
        if receipt.status != "approved":
            raise BusinessRuleError(
                "grn_not_approved", f"Line {line.line_no}: {receipt.number} is {receipt.status}, not approved"
            )
        if receipt.supplier_party_id != header.supplier_party_id:
            raise BusinessRuleError("other_supplier", f"Line {line.line_no}: {receipt.number} is of another supplier")
        if line.kind == "goods":
            rate = receipt_line.rate
            assert rate is not None
            quantity, bill_rate = line.quantity, line.bill_rate
            assert quantity is not None and bill_rate is not None
            line.grn_rate = rate
            line.amount = money(quantity * bill_rate)
            line.difference = line.amount - money(quantity * rate)
        else:
            if charge.payee_party_id != header.supplier_party_id:
                raise BusinessRuleError(
                    "charge_payee", f"Line {line.line_no}: the payee of this charge is not the supplier"
                )
            line.difference = line.amount - charge.amount

    this_quantity: dict[int, Decimal] = {}
    this_amount: dict[int, Decimal] = {}
    for line in lines:
        if line.kind == "goods":
            assert line.receipt_line_id is not None and line.quantity is not None
            this_quantity[line.receipt_line_id] = this_quantity.get(line.receipt_line_id, ZERO) + line.quantity
        else:
            assert line.receipt_charge_id is not None
            this_amount[line.receipt_charge_id] = this_amount.get(line.receipt_charge_id, ZERO) + line.amount
    done_quantity = billed_quantities(session, list(this_quantity), statuses, bill_id)
    for line_id, quantity in this_quantity.items():
        limit = facts.receipt_lines[line_id].base_quantity
        assert limit is not None
        total = done_quantity.get(line_id, ZERO) + quantity
        if total > limit:
            raise BusinessRuleError(
                "over_billed",
                f"GRN line {line_id}: the billed quantity {total:f} is above the billable quantity {limit:f}",
            )
    done_amount = billed_amounts(session, list(this_amount), statuses, bill_id)
    for charge_id, amount in this_amount.items():
        total = done_amount.get(charge_id, ZERO) + amount
        if total > facts.charges[charge_id].amount:
            raise BusinessRuleError(
                "over_charge",
                f"Receipt charge {charge_id}: the billed amount {total} is above the charge "
                f"{facts.charges[charge_id].amount}",
            )


def _check_totals(header: SupplierBill) -> None:
    """The only arithmetic checks. The GST values are as typed."""
    header.taxable_value = sum((x.amount for x in header.lines), ZERO)
    if not -ROUND_OFF_LIMIT <= header.round_off <= ROUND_OFF_LIMIT:
        raise BusinessRuleError("round_off_range", "The round off must be from -1.00 to +1.00")
    expected = header.taxable_value + header.cgst + header.sgst + header.igst + header.cess + header.round_off
    if header.bill_total != expected:
        raise BusinessRuleError(
            "total_mismatch",
            f"The bill total {header.bill_total} is not the sum of the parts. "
            f"Lines {header.taxable_value} + GST and cess {header.cgst + header.sgst + header.igst + header.cess} "
            f"+ round off {header.round_off} = {expected}",
        )


def _check_duplicate(session: Session, header: SupplierBill, bill_id: int | None) -> None:
    other = session.scalar(
        select(SupplierBill.number).where(
            SupplierBill.supplier_party_id == header.supplier_party_id,
            func.coalesce(SupplierBill.supplier_gstin_id, 0) == (header.supplier_gstin_id or 0),
            SupplierBill.supplier_bill_number_norm == header.supplier_bill_number_norm,
            SupplierBill.fy_start == header.fy_start,
            SupplierBill.status.not_in(DEAD),
            SupplierBill.id != (bill_id or 0),
        )
    )
    if other is not None:
        raise BusinessRuleError(
            "duplicate_bill_number",
            f"The supplier bill number {header.supplier_bill_number} is on {other} already in this financial year",
        )


def _validate(
    session: Session, header: SupplierBill, bill_id: int | None, user: CurrentUser | None, *, with_pending: bool
) -> None:
    _check_party(session, header)
    _check_lines(session, header, bill_id, user, with_pending=with_pending)
    _check_totals(header)
    _check_duplicate(session, header, bill_id)


def _build(data: dict[str, Any]) -> SupplierBill:
    """A bill that is not in the session yet. The service checks it, then saves it."""
    data = dict(data)
    lines = [
        SupplierBillLine(
            line_no=number,
            kind=item["kind"],
            receipt_line_id=item.get("receipt_line_id"),
            receipt_charge_id=item.get("receipt_charge_id"),
            quantity=item.get("quantity"),
            bill_rate=item.get("bill_rate"),
            amount=item["amount"] if item["kind"] == "charge" else ZERO,
            difference=ZERO,
        )
        for number, item in enumerate(data.pop("lines"), start=1)
    ]
    data["bill_date"] = data.get("bill_date") or business_today()
    number = data["supplier_bill_number"].strip()
    data["supplier_bill_number"] = number
    state = (data.get("place_of_supply_state") or "").strip()
    data["place_of_supply_state"] = state or None
    header = SupplierBill(
        supplier_bill_number_norm=normalise_number(number),
        fy_start=fy_start_of(data["supplier_bill_date"]),
        taxable_value=ZERO,
        **data,
    )
    header.lines = lines
    return header


# --- Warnings and information ---------------------------------------------------------------


def flag_of(session: Session, bill: SupplierBill) -> str:
    """The warnings of a bill, sorted and joined by commas, so the "changed" check is stable."""
    flags: set[str] = set()
    if any(x.kind == "goods" and x.bill_rate != x.grn_rate for x in bill.lines):
        flags.add("rate_difference")
    gst = bill.cgst + bill.sgst + bill.igst + bill.cess
    if (
        (bill.igst > 0 and (bill.cgst > 0 or bill.sgst > 0))
        or bill.cgst != bill.sgst
        or (bill.supplier_document_kind == "other_commercial_document" and gst > 0)
        or (bill.supplier_document_kind == "gst_invoice" and bill.supplier_gstin_id is None)
    ):
        flags.add("tax_split_check")
    twin = session.scalar(
        select(SupplierBill.id)
        .where(
            SupplierBill.supplier_party_id == bill.supplier_party_id,
            SupplierBill.id != bill.id,
            SupplierBill.status.not_in(DEAD),
            SupplierBill.bill_total == bill.bill_total,
            SupplierBill.supplier_bill_date == bill.supplier_bill_date,
        )
        .limit(1)
    )
    if twin is not None:
        flags.add("possible_duplicate")
    return ",".join(sorted(flags))


def line_info(session: Session, bill: SupplierBill) -> dict[int, dict[str, Any]]:
    """Information for each line (not warnings): the GRN, the billable quantity, the short quantity,
    and the open claim against the supplier. The bill never closes or reduces a claim (CA 4.2)."""
    receipt_line_ids = [x.receipt_line_id for x in bill.lines if x.receipt_line_id is not None]
    charge_ids = [x.receipt_charge_id for x in bill.lines if x.receipt_charge_id is not None]
    receipt_lines = {
        r.id: r for r in session.scalars(select(GoodsReceiptLine).where(GoodsReceiptLine.id.in_(receipt_line_ids)))
    }
    charges = {c.id: c for c in session.scalars(select(ReceiptCharge).where(ReceiptCharge.id.in_(charge_ids)))}
    receipt_ids = {r.receipt_id for r in receipt_lines.values()} | {c.receipt_id for c in charges.values()}
    receipts = {r.id: r for r in session.scalars(select(GoodsReceipt).where(GoodsReceipt.id.in_(receipt_ids)))}
    others = billed_quantities(session, receipt_line_ids, ("approved", "pending"), bill.id)
    mine: dict[int, Decimal] = {}
    for x in bill.lines:
        if x.receipt_line_id is not None and x.quantity is not None:
            mine[x.receipt_line_id] = mine.get(x.receipt_line_id, ZERO) + x.quantity
    claims = {
        c.receipt_line_id: c
        for c in session.scalars(
            select(Claim).where(
                Claim.receipt_line_id.in_(receipt_line_ids),
                Claim.party_kind == "supplier",
                Claim.party_id == bill.supplier_party_id,
                Claim.status.in_(OPEN_CLAIM),
            )
        )
    }
    result: dict[int, dict[str, Any]] = {}
    for x in bill.lines:
        info: dict[str, Any] = {}
        if x.receipt_line_id is not None:
            rl = receipt_lines[x.receipt_line_id]
            billable = rl.base_quantity or ZERO
            info["receipt_id"] = rl.receipt_id
            info["receipt_number"] = receipts[rl.receipt_id].number
            info["billable_quantity"] = billable
            info["quantity_short"] = max(billable - others.get(rl.id, ZERO) - mine[rl.id], ZERO)
            claim = claims.get(rl.id)
            if claim is not None:
                info["open_claim_quantity"] = claim.quantity
                info["open_claim_value"] = claim.amount - claim.written_off_amount
        elif x.receipt_charge_id is not None:
            charge = charges[x.receipt_charge_id]
            info["receipt_id"] = charge.receipt_id
            info["receipt_number"] = receipts[charge.receipt_id].number
        result[x.id] = info
    return result


def _summary(session: Session, bill: SupplierBill) -> dict[str, Any]:
    info = line_info(session, bill)
    short = [f"{x.line_no}: {info[x.id]['quantity_short']:f}" for x in bill.lines if info[x.id].get("quantity_short")]
    claims = [
        f"{x.line_no}: {info[x.id]['open_claim_quantity']:f} for {info[x.id]['open_claim_value']}"
        for x in bill.lines
        if info[x.id].get("open_claim_quantity")
    ]
    facts = [
        {"label": "Supplier bill", "value": f"{bill.supplier_bill_number} dated {bill.supplier_bill_date:%d-%m-%Y}"},
        {"label": "Taxable value", "value": str(bill.taxable_value)},
        {
            "label": "GST as typed",
            "value": f"CGST {bill.cgst}, SGST {bill.sgst}, IGST {bill.igst}, cess {bill.cess}, "
            f"round off {bill.round_off}",
        },
    ]
    if short:
        facts.append({"label": "Quantity short (line: quantity)", "value": "; ".join(short)})
    if claims:
        facts.append(
            {"label": "Open claims against the supplier (line: quantity for value)", "value": "; ".join(claims)}
        )
    return {
        "type_note": "Supplier bill",
        "facts": facts,
        "lines": [
            {
                "label": f"{info[x.id].get('receipt_number', '')}: "
                + (f"{x.quantity:f} at {x.bill_rate:f} (GRN rate {x.grn_rate:f})" if x.kind == "goods" else "charge"),
                "amount": str(x.amount),
            }
            for x in bill.lines
        ],
    }


def _snapshot(bill: SupplierBill) -> dict[str, Any]:
    data = snapshot(bill)
    data["lines"] = [snapshot(x, "id", "bill_id") for x in bill.lines]
    return data


# --- Create and edit ------------------------------------------------------------------------


def create_bill(session: Session, user: CurrentUser, data: dict[str, Any]) -> SupplierBill:
    bill = _build(data)
    _validate(session, bill, None, user, with_pending=True)
    bill.number = next_number(session, TYPE, bill.bill_date)
    bill.status = "draft"
    bill.created_by = user.id
    session.add(bill)
    session.flush()
    record_audit(session, user, f"{ENTITY}.create", ENTITY, bill.id, after=_snapshot(bill))
    session.expire(bill)
    return bill


def update_bill(session: Session, user: CurrentUser, bill_id: int, data: dict[str, Any]) -> SupplierBill:
    bill = get_bill(session, bill_id, user, lock=True)
    if bill.status not in EDITABLE:
        raise BusinessRuleError("not_editable", f"{bill.number} is {bill.status}. Only a draft can be changed")
    candidate = _build(data)
    _validate(session, candidate, bill.id, user, with_pending=True)
    before = _snapshot(bill)
    # New line objects: the lines of the candidate point to the candidate, which must stay out of the session.
    new_lines = [
        SupplierBillLine(
            line_no=x.line_no,
            kind=x.kind,
            receipt_line_id=x.receipt_line_id,
            receipt_charge_id=x.receipt_charge_id,
            quantity=x.quantity,
            bill_rate=x.bill_rate,
            grn_rate=x.grn_rate,
            amount=x.amount,
            difference=x.difference,
        )
        for x in candidate.lines
    ]
    for name in (
        "supplier_party_id", "supplier_gstin_id", "company_gst_registration_id", "supplier_document_kind",
        "supplier_bill_number", "supplier_bill_number_norm", "supplier_bill_date", "bill_date", "fy_start",
        "reverse_charge", "place_of_supply_state", "supplier_irn", "taxable_value", "cgst", "sgst", "igst",
        "cess", "round_off", "bill_total", "notes",
    ):  # fmt: skip
        setattr(bill, name, getattr(candidate, name))
    bill.lines.clear()
    session.flush()  # delete the old lines before the new ones use the same line numbers
    bill.lines.extend(new_lines)
    session.flush()
    record_audit(session, user, f"{ENTITY}.update", ENTITY, bill.id, before=before, after=_snapshot(bill))
    session.expire(bill)
    return bill


def _change_status(
    session: Session, actor: CurrentUser | str, bill: SupplierBill, status: str, action: str, reason: str = ""
) -> None:
    before = {"status": bill.status}
    bill.status = status
    session.flush()
    record_audit(
        session, actor, f"{ENTITY}.{action}", ENTITY, bill.id, before=before, after={"status": status}, reason=reason
    )


def cancel_bill(session: Session, user: CurrentUser, bill_id: int, reason: str) -> SupplierBill:
    bill = get_bill(session, bill_id, user, lock=True)
    if bill.status not in EDITABLE:
        raise BusinessRuleError("not_cancellable", f"{bill.number} is {bill.status}. It cannot be cancelled")
    _change_status(session, user, bill, "cancelled", "cancel", _need_reason(reason))
    return bill


def submit_bill(session: Session, user: CurrentUser, bill_id: int) -> SupplierBill:
    bill = get_bill(session, bill_id, user, lock=True)
    if bill.status not in EDITABLE:
        raise BusinessRuleError("not_submittable", f"{bill.number} is {bill.status}. Only a draft is submitted")
    if not bill.lines:
        raise BusinessRuleError("no_lines", "A bill needs at least one line")
    _validate(session, bill, bill.id, user, with_pending=True)
    supplier = session.get(Party, bill.supplier_party_id)
    assert supplier is not None
    flag = flag_of(session, bill)
    submit_for_approval(
        session,
        user,
        Submission(
            TYPE,
            bill.id,
            bill.number,
            bill.bill_date,
            bill.bill_total,
            party_id=supplier.id,
            party_name=supplier.legal_name,
            flag=flag,
            location_id=_approval_location(session, bill),
            all_locations=len(scope_locations(session, bill)) > 1,
            summary=_summary(session, bill),
        ),
    )
    bill.return_reason = ""
    _change_status(session, user, bill, "pending", "submit")
    return bill


# --- Billable lines -------------------------------------------------------------------------


def billable(
    session: Session, user: CurrentUser, supplier_party_id: int
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Approved GRN lines and receipt charges of the supplier that a new bill can still use."""
    lines: list[dict[str, Any]] = []
    charges: list[dict[str, Any]] = []
    pending = ("approved", "pending")
    found = session.execute(
        select(GoodsReceiptLine, GoodsReceipt)
        .join(GoodsReceipt, GoodsReceipt.id == GoodsReceiptLine.receipt_id)
        .where(GoodsReceipt.status == "approved", GoodsReceipt.supplier_party_id == supplier_party_id)
        .order_by(GoodsReceipt.receipt_date, GoodsReceipt.id, GoodsReceiptLine.line_no)
    ).all()
    rows = [(line, receipt) for line, receipt in found if _in_scope(session, user, receipt.location_id)]
    done = billed_quantities(session, [line.id for line, _ in rows], pending)
    for line, receipt in rows:
        base = line.base_quantity or ZERO
        left = base - done.get(line.id, ZERO)
        if left > 0 and line.rate is not None:
            lines.append(
                {
                    "receipt_line_id": line.id,
                    "receipt_id": receipt.id,
                    "receipt_number": receipt.number,
                    "receipt_date": receipt.receipt_date,
                    "variant_id": line.variant_id,
                    "grn_rate": line.rate,
                    "base_quantity": base,
                    "billed_quantity": done.get(line.id, ZERO),
                    "billable_quantity": left,
                }
            )
    found_charges = session.execute(
        select(ReceiptCharge, GoodsReceipt)
        .join(GoodsReceipt, GoodsReceipt.id == ReceiptCharge.receipt_id)
        .where(
            GoodsReceipt.status == "approved",
            GoodsReceipt.supplier_party_id == supplier_party_id,
            ReceiptCharge.payee_party_id == supplier_party_id,
        )
        .order_by(GoodsReceipt.receipt_date, GoodsReceipt.id, ReceiptCharge.id)
    ).all()
    charge_rows = [(c, r) for c, r in found_charges if _in_scope(session, user, r.location_id)]
    paid = billed_amounts(session, [c.id for c, _ in charge_rows], pending)
    for charge, receipt in charge_rows:
        left = charge.amount - paid.get(charge.id, ZERO)
        if left > 0:
            charges.append(
                {
                    "receipt_charge_id": charge.id,
                    "receipt_id": receipt.id,
                    "receipt_number": receipt.number,
                    "receipt_date": receipt.receipt_date,
                    "kind": charge.kind,
                    "amount": charge.amount,
                    "billed_amount": paid.get(charge.id, ZERO),
                    "unbilled_amount": left,
                }
            )
    return lines, charges


# --- Approval handler -----------------------------------------------------------------------


class BillApprovalHandler:
    def validate(self, session: Session, document_id: int) -> DocumentState:
        bill = get_bill(session, document_id, lock=True)
        if bill.status != "pending":
            raise BusinessRuleError("not_pending", f"{bill.number} is {bill.status}, not waiting for approval")
        # Locks the GRN lines and receipt charges, then counts approved bills plus this one.
        _validate(session, bill, bill.id, None, with_pending=False)
        return DocumentState(bill.bill_total, flag_of(session, bill))

    def post(self, session: Session, document_id: int, approver: CurrentUser) -> None:
        """Post the bill journal and approve it in one transaction."""
        bill = get_bill(session, document_id, lock=True)
        # The request has a location only when all GRNs are at one location. For GRNs of several
        # locations the request is marked `all_locations`, so the engine hides it from approvers with a
        # location limit (approve, return, reject, and the queue). This check is a second guard.
        if len(scope_locations(session, bill)) > 1 and user_location_ids(session, approver.id) is not None:
            raise BusinessRuleError(
                "approver_scope", f"{bill.number} has GRNs of several locations. Only an approver with all locations"
            )
        post(
            session,
            bill_batch(session, bill),
            posting_date=bill.bill_date,
            posted_by=approver.id,
            memo=bill.number,
        )
        _change_status(session, approver, bill, "approved", "approve")

    def on_decision(self, session: Session, document_id: int, decision: Decision, reason: str) -> None:
        if decision == "approved":
            return  # post() did it
        bill = get_bill(session, document_id, lock=True)
        if decision == "returned":
            bill.return_reason = reason
            _change_status(session, "approval", bill, "returned", "return", reason)
        else:
            _change_status(session, "approval", bill, "rejected", "reject", reason)


register_approval_handler(TYPE, BillApprovalHandler())
