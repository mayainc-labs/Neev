"""Purchase order rules. Every change writes an audit row in the same transaction.

Open question P5: does a purchase order need approval at all? The director has not answered.
For now an order uses the normal approval workflow (submit, then approve, return, or reject).
Approval only moves the order to `approved`. Nothing posts: an order has no ledger effect.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from typing import Any

from sqlalchemy import or_, select
from sqlalchemy.orm import Session, selectinload

from app.core.config import business_today
from app.core.errors import BusinessRuleError, NotFoundError, PermissionDeniedError
from app.core.money import money
from app.modules.catalog import Variant
from app.modules.inventory import Location, user_location_ids
from app.modules.parties import Party, Site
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
from app.modules.purchasing.models import GoodsReceipt, GoodsReceiptLine, PurchaseOrder, PurchaseOrderLine

TYPE = "purchase_order"
ENTITY = "purchase_order"
EDITABLE = ("draft", "returned")
MIN_REASON = 5

register_document_types({TYPE: DocumentType("Purchase orders", "PO")})


# --- Reading --------------------------------------------------------------------------------


def _in_scope(session: Session, user: CurrentUser, location_id: int | None) -> bool:
    """A direct delivery (no yard) is open to every user with the permission. A yard order is not."""
    if location_id is None:
        return True
    scope = user_location_ids(session, user.id)
    return scope is None or location_id in scope


def _require_scope(session: Session, user: CurrentUser, location_id: int | None) -> None:
    if not _in_scope(session, user, location_id):
        raise PermissionDeniedError("You do not work at this location")


def get_order(session: Session, order_id: int, user: CurrentUser | None = None, *, lock: bool = False) -> PurchaseOrder:
    """Get one order. With a user, an order of a yard outside the user's scope is "not found".

    The approval handler passes no user: the approval engine does its own scope check.
    """
    order = session.get(PurchaseOrder, order_id, with_for_update=lock, populate_existing=lock)
    if order is None or (user is not None and not _in_scope(session, user, order.location_id)):
        raise NotFoundError("Purchase order", order_id)
    return order


def list_orders(
    session: Session,
    user: CurrentUser,
    status: str | None,
    supplier_party_id: int | None,
    date_from: date | None,
    date_to: date | None,
    limit: int,
) -> Sequence[PurchaseOrder]:
    stmt = select(PurchaseOrder).options(selectinload(PurchaseOrder.lines))
    scope = user_location_ids(session, user.id)
    if scope is not None:
        stmt = stmt.where(or_(PurchaseOrder.location_id.is_(None), PurchaseOrder.location_id.in_(scope)))
    if status:
        stmt = stmt.where(PurchaseOrder.status == status)
    if supplier_party_id is not None:
        stmt = stmt.where(PurchaseOrder.supplier_party_id == supplier_party_id)
    if date_from:
        stmt = stmt.where(PurchaseOrder.order_date >= date_from)
    if date_to:
        stmt = stmt.where(PurchaseOrder.order_date <= date_to)
    return session.scalars(stmt.order_by(PurchaseOrder.order_date.desc(), PurchaseOrder.id.desc()).limit(limit)).all()


def list_order_lines(
    session: Session,
    user: CurrentUser,
    open_only: bool,
    supplier_party_id: int | None,
    variant_id: int | None,
    destination_kind: str | None,
    location_id: int | None,
    limit: int,
) -> Sequence[tuple[PurchaseOrderLine, PurchaseOrder]]:
    """Order lines with their order. Same location scope as `list_orders`."""
    stmt = select(PurchaseOrderLine, PurchaseOrder).join(PurchaseOrder, PurchaseOrder.id == PurchaseOrderLine.order_id)
    scope = user_location_ids(session, user.id)
    if scope is not None:
        stmt = stmt.where(or_(PurchaseOrder.location_id.is_(None), PurchaseOrder.location_id.in_(scope)))
    if open_only:
        stmt = stmt.where(PurchaseOrder.status.in_(("approved", "confirmed")))
    if supplier_party_id is not None:
        stmt = stmt.where(PurchaseOrder.supplier_party_id == supplier_party_id)
    if variant_id is not None:
        stmt = stmt.where(PurchaseOrderLine.variant_id == variant_id)
    if destination_kind:
        stmt = stmt.where(PurchaseOrder.destination_kind == destination_kind)
    if location_id is not None:
        stmt = stmt.where(PurchaseOrder.location_id == location_id)
    stmt = stmt.order_by(PurchaseOrder.order_date.desc(), PurchaseOrder.id.desc(), PurchaseOrderLine.line_no).limit(
        limit
    )
    return [(line, order) for line, order in session.execute(stmt).all()]


@dataclass
class Destinations:
    """Names of the yards and the customer sites of some orders."""

    locations: dict[int, str]
    sites: dict[int, tuple[str, int, str]]  # site id -> (site name, customer id, customer name)


def destinations(session: Session, orders: Sequence[PurchaseOrder]) -> Destinations:
    location_ids = {o.location_id for o in orders if o.location_id is not None}
    site_ids = {o.customer_site_id for o in orders if o.customer_site_id is not None}
    locations = dict(session.execute(select(Location.id, Location.name).where(Location.id.in_(location_ids))).all())
    rows = session.execute(
        select(Site.id, Site.name, Party.id, Party.legal_name)
        .join(Party, Party.id == Site.party_id)
        .where(Site.id.in_(site_ids))
    )
    return Destinations(locations, {sid: (sname, pid, pname) for sid, sname, pid, pname in rows})


def variant_names(session: Session, variant_ids: set[int]) -> dict[int, str]:
    rows = session.execute(select(Variant.id, Variant.name).where(Variant.id.in_(variant_ids)))
    return {vid: name for vid, name in rows}


def supplier_names(session: Session, party_ids: set[int]) -> dict[int, str]:
    rows = session.execute(select(Party.id, Party.legal_name).where(Party.id.in_(party_ids)))
    return {pid: name for pid, name in rows}


def total_amount(order: PurchaseOrder) -> Decimal:
    return sum((line.amount for line in order.lines), Decimal(0))


def receipt_for_order(session: Session, order_id: int) -> str | None:
    """The number of a goods receipt (not cancelled or rejected) that uses a line of this order."""
    return session.scalar(
        select(GoodsReceipt.number)
        .join(GoodsReceiptLine, GoodsReceiptLine.receipt_id == GoodsReceipt.id)
        .join(PurchaseOrderLine, PurchaseOrderLine.id == GoodsReceiptLine.order_line_id)
        .where(PurchaseOrderLine.order_id == order_id, GoodsReceipt.status.not_in(("cancelled", "rejected")))
        .limit(1)
    )


# --- Checks ---------------------------------------------------------------------------------


def _check_header(session: Session, data: dict[str, Any]) -> None:
    supplier = session.get(Party, data["supplier_party_id"])
    if supplier is None:
        raise NotFoundError("Supplier", data["supplier_party_id"])
    if not supplier.active or "supplier" not in supplier.kinds:
        raise BusinessRuleError("not_a_supplier", f"{supplier.legal_name} is not an active supplier")
    if data.get("expected_date") and data["expected_date"] < data["order_date"]:
        raise BusinessRuleError("expected_date", "The expected date is before the order date")

    location_id, site_id = data.get("location_id"), data.get("customer_site_id")
    if data["destination_kind"] == "yard":
        if location_id is None:
            raise BusinessRuleError("location_required", "A yard order needs a yard")
        if site_id is not None:
            raise BusinessRuleError("site_not_allowed", "A yard order has no customer site")
        location = session.get(Location, location_id)
        if location is None:
            raise NotFoundError("Location", location_id)
        if not location.active or location.kind != "yard":
            raise BusinessRuleError("not_a_yard", f"{location.name} is not an active yard")
    else:
        if location_id is not None:
            raise BusinessRuleError("location_not_allowed", "A direct delivery has no yard")
        if site_id is not None:
            site = session.get(Site, site_id)
            if site is None:
                raise NotFoundError("Customer site", site_id)
            owner = session.get(Party, site.party_id)
            if not site.active or owner is None or "customer" not in owner.kinds:
                raise BusinessRuleError("bad_site", f"{site.name} is not an active site of a customer")


def _check_variant(session: Session, variant_id: int, number: int) -> Variant:
    variant = session.get(Variant, variant_id)
    if variant is None:
        raise NotFoundError("Item", variant_id)
    if not variant.active:
        raise BusinessRuleError("variant_inactive", f"Line {number}: {variant.name} is not active")
    return variant


def _build_lines(session: Session, lines: list[dict[str, Any]]) -> list[PurchaseOrderLine]:
    if not lines:
        raise BusinessRuleError("no_lines", "An order needs at least one line")
    result = []
    for number, line in enumerate(lines, start=1):
        variant = _check_variant(session, line["variant_id"], number)
        flags = [line.get(k) for k in ("freight_inclusion", "unloading_inclusion", "other_inclusion")]
        if variant.kind == "aac":
            if any(f is None for f in flags):
                raise BusinessRuleError(
                    "inclusion_required", f"Line {number}: an AAC line needs freight, unloading, and other inclusion"
                )
        elif any(f is not None for f in flags):
            raise BusinessRuleError("inclusion_not_allowed", f"Line {number}: only an AAC line has inclusion flags")
        result.append(
            PurchaseOrderLine(
                line_no=number,
                variant_id=variant.id,
                quantity=line["quantity"],
                rate=line["rate"],
                amount=money(line["quantity"] * line["rate"]),
                freight_inclusion=flags[0],
                unloading_inclusion=flags[1],
                other_inclusion=flags[2],
            )
        )
    return result


def _snapshot(order: PurchaseOrder) -> dict[str, Any]:
    data = snapshot(order)
    data["lines"] = [snapshot(line, "id", "order_id") for line in order.lines]
    return data


# --- Create and edit ------------------------------------------------------------------------


def create_order(session: Session, user: CurrentUser, data: dict[str, Any]) -> PurchaseOrder:
    data = dict(data)
    lines = data.pop("lines")
    _require_scope(session, user, data.get("location_id"))
    _check_header(session, data)
    built = _build_lines(session, lines)
    order = PurchaseOrder(number=next_number(session, TYPE, data["order_date"]), status="draft", **data)
    order.lines = built
    order.created_by = user.id
    session.add(order)
    session.flush()
    record_audit(session, user, f"{ENTITY}.create", ENTITY, order.id, after=_snapshot(order))
    session.expire(order)  # read the saved values back (rounded decimals, server defaults)
    return order


def update_order(session: Session, user: CurrentUser, order_id: int, data: dict[str, Any]) -> PurchaseOrder:
    order = get_order(session, order_id, user, lock=True)  # refuses the old yard if it is out of scope
    if order.status not in EDITABLE:
        raise BusinessRuleError("not_editable", f"{order.number} is {order.status}. Only a draft can be changed")
    data = dict(data)
    lines = data.pop("lines")
    _require_scope(session, user, data.get("location_id"))  # the new yard must be in scope too
    _check_header(session, data)
    built = _build_lines(session, lines)
    before = _snapshot(order)
    for name, value in data.items():
        setattr(order, name, value)
    order.lines.clear()
    session.flush()  # delete the old lines before the new lines use the same line numbers
    order.lines.extend(built)
    session.flush()
    record_audit(session, user, f"{ENTITY}.update", ENTITY, order.id, before=before, after=_snapshot(order))
    session.expire(order)
    return order


# --- Life cycle -----------------------------------------------------------------------------


def _change_status(
    session: Session, user: CurrentUser | str, order: PurchaseOrder, status: str, action: str, reason: str = ""
) -> None:
    before = {"status": order.status}
    order.status = status
    session.flush()
    record_audit(
        session, user, f"{ENTITY}.{action}", ENTITY, order.id, before=before, after={"status": status}, reason=reason
    )


def submit_order(session: Session, user: CurrentUser, order_id: int) -> PurchaseOrder:
    order = get_order(session, order_id, user, lock=True)
    if order.status not in EDITABLE:
        raise BusinessRuleError("not_submittable", f"{order.number} is {order.status}. Only a draft can be submitted")
    supplier = session.get(Party, order.supplier_party_id)
    assert supplier is not None
    names = {
        v.id: v.name
        for v in session.scalars(select(Variant).where(Variant.id.in_([x.variant_id for x in order.lines])))
    }
    submit_for_approval(
        session,
        user,
        Submission(
            TYPE,
            order.id,
            order.number,
            order.order_date,
            total_amount(order),
            party_id=supplier.id,
            party_name=supplier.legal_name,
            location_id=order.location_id,  # None for a direct delivery
            summary={
                "type_note": "Purchase order",
                "facts": [
                    {"label": "Destination", "value": order.destination_kind.replace("_", " ")},
                    {"label": "Lines", "value": str(len(order.lines))},
                ],
                "lines": [
                    {"label": f"{names.get(x.variant_id, '')} x {x.quantity:f} at {x.rate:f}", "amount": str(x.amount)}
                    for x in order.lines
                ],
            },
        ),
    )
    order.return_reason = ""
    _change_status(session, user, order, "pending", "submit")
    return order


def confirm_order(
    session: Session, user: CurrentUser, order_id: int, reference: str, confirmed_on: date
) -> PurchaseOrder:
    order = get_order(session, order_id, user, lock=True)
    if order.status != "approved":
        raise BusinessRuleError(
            "not_approved", f"{order.number} is {order.status}. Only an approved order is confirmed"
        )
    reference = reference.strip()
    if not reference:
        raise BusinessRuleError("reference_required", "Give the reference that the supplier sent")
    if confirmed_on < order.order_date:
        raise BusinessRuleError("confirm_date", "The confirmation date is before the order date")
    if confirmed_on > business_today():
        raise BusinessRuleError("confirm_date", "The confirmation date is in the future")
    before = _snapshot(order)
    order.supplier_confirmation_ref = reference
    order.supplier_confirmed_on = confirmed_on
    order.status = "confirmed"
    session.flush()
    record_audit(session, user, f"{ENTITY}.confirm", ENTITY, order.id, before=before, after=_snapshot(order))
    return order


def _need_reason(reason: str) -> str:
    reason = reason.strip()
    if len(reason) < MIN_REASON:
        raise BusinessRuleError("reason_required", f"Give a reason of at least {MIN_REASON} characters")
    return reason


def close_order(session: Session, user: CurrentUser, order_id: int, reason: str) -> PurchaseOrder:
    order = get_order(session, order_id, user, lock=True)
    if order.status not in ("approved", "confirmed"):
        raise BusinessRuleError("not_closable", f"{order.number} is {order.status}. Only an open order is closed")
    _change_status(session, user, order, "closed", "close", _need_reason(reason))
    return order


def cancel_order(session: Session, user: CurrentUser, order_id: int, reason: str) -> PurchaseOrder:
    order = get_order(session, order_id, user, lock=True)
    if order.status not in ("draft", "returned", "approved", "confirmed"):
        raise BusinessRuleError("not_cancellable", f"{order.number} is {order.status}. It cannot be cancelled")
    live = receipt_for_order(session, order.id)
    if live is not None:
        raise BusinessRuleError(
            "order_has_receipt", f"{order.number} is used by the goods receipt {live}. Cancel the receipt first"
        )
    _change_status(session, user, order, "cancelled", "cancel", _need_reason(reason))
    return order


# --- Approval handler -----------------------------------------------------------------------


class OrderApprovalHandler:
    def validate(self, session: Session, document_id: int) -> DocumentState:
        order = get_order(session, document_id, lock=True)
        if order.status != "pending":
            raise BusinessRuleError("not_pending", f"{order.number} is {order.status}, not waiting for approval")
        # Check again: the supplier, an item, or the yard may have been made inactive after the submit.
        _check_header(
            session,
            {
                "supplier_party_id": order.supplier_party_id,
                "order_date": order.order_date,
                "expected_date": order.expected_date,
                "destination_kind": order.destination_kind,
                "location_id": order.location_id,
                "customer_site_id": order.customer_site_id,
            },
        )
        for line in order.lines:
            _check_variant(session, line.variant_id, line.line_no)
        return DocumentState(total_amount(order))

    def post(self, session: Session, document_id: int, approver: CurrentUser) -> None:
        # An order has no ledger effect. Approval only changes the status.
        order = get_order(session, document_id, lock=True)
        _change_status(session, approver, order, "approved", "approve")

    def on_decision(self, session: Session, document_id: int, decision: Decision, reason: str) -> None:
        if decision == "approved":
            return  # post() did it
        order = get_order(session, document_id, lock=True)
        if decision == "returned":
            order.return_reason = reason
            _change_status(session, "approval", order, "returned", "return", reason)
        else:
            _change_status(session, "approval", order, "rejected", "reject", reason)


register_approval_handler(TYPE, OrderApprovalHandler())
