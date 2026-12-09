"""Goods receipt rules (work package 13). Every change writes an audit row in the same transaction.

One purchase trip is one receipt. The receipt counts what came (declared, received, accepted,
damaged) and links each trip line to one order line. The landed cost comes from `costing.py`.

Approval stores the landed values, makes claims, and posts provisional local demo entries.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from typing import Any

from sqlalchemy import delete, func, or_, select
from sqlalchemy.orm import Session, object_session, selectinload

from app.core.config import business_today
from app.core.errors import BusinessRuleError, NotFoundError, PermissionDeniedError
from app.modules.catalog import Variant
from app.modules.inventory import Location, user_location_ids
from app.modules.logistics import Trip, get_trip, lock_trip, register_trip_guard, unlock_trip
from app.modules.parties import Party
from app.modules.platform import (
    CurrentUser,
    Decision,
    DocumentState,
    DocumentType,
    Submission,
    needs_director_for_backdate,
    next_number,
    record_audit,
    register_approval_handler,
    register_document_types,
    snapshot,
    submit_for_approval,
)
from app.modules.purchasing import costing
from app.modules.purchasing.models import (
    Claim,
    GoodsReceipt,
    GoodsReceiptLine,
    PurchaseOrder,
    PurchaseOrderLine,
    ReceiptCharge,
    ReceiptChargeShare,
    ReceiptCost,
)
from app.modules.purchasing.posting import receipt_batch
from app.modules.purchasing.service import supplier_names
from app.posting import post

TYPE = "goods_receipt"
ENTITY = "goods_receipt"
EDITABLE = ("draft", "returned")
DEAD = ("cancelled", "rejected")
MIN_REASON = 5

register_document_types({TYPE: DocumentType("Goods receipts", "GRN")})


# --- Reading --------------------------------------------------------------------------------


def _scope_location(session: Session, location_id: int) -> int | None:
    """The location that decides who can see a receipt. An in transit receipt is open to all."""
    location = session.get(Location, location_id)
    return location_id if location is not None and location.kind != "in_transit" else None


def _in_scope(session: Session, user: CurrentUser, location_id: int) -> bool:
    scope_id = _scope_location(session, location_id)
    if scope_id is None:
        return True
    scope = user_location_ids(session, user.id)
    return scope is None or scope_id in scope


def _require_scope(session: Session, user: CurrentUser, location_id: int) -> None:
    if not _in_scope(session, user, location_id):
        raise PermissionDeniedError("You do not work at this location")


def get_receipt(
    session: Session, receipt_id: int, user: CurrentUser | None = None, *, lock: bool = False
) -> GoodsReceipt:
    """Get one receipt. With a user, a receipt of a yard outside the user's scope is "not found"."""
    receipt = session.get(GoodsReceipt, receipt_id, with_for_update=lock, populate_existing=lock)
    if receipt is None or (user is not None and not _in_scope(session, user, receipt.location_id)):
        raise NotFoundError("Goods receipt", receipt_id)
    return receipt


def list_receipts(
    session: Session,
    user: CurrentUser,
    status: str | None,
    supplier_party_id: int | None,
    trip_id: int | None,
    date_from: date | None,
    date_to: date | None,
    limit: int,
) -> Sequence[GoodsReceipt]:
    stmt = select(GoodsReceipt).options(selectinload(GoodsReceipt.lines))
    scope = user_location_ids(session, user.id)
    if scope is not None:
        in_transit = select(Location.id).where(Location.kind == "in_transit")
        stmt = stmt.where(or_(GoodsReceipt.location_id.in_(scope), GoodsReceipt.location_id.in_(in_transit)))
    if status:
        stmt = stmt.where(GoodsReceipt.status == status)
    if supplier_party_id is not None:
        stmt = stmt.where(GoodsReceipt.supplier_party_id == supplier_party_id)
    if trip_id is not None:
        stmt = stmt.where(GoodsReceipt.trip_id == trip_id)
    if date_from:
        stmt = stmt.where(GoodsReceipt.receipt_date >= date_from)
    if date_to:
        stmt = stmt.where(GoodsReceipt.receipt_date <= date_to)
    return session.scalars(stmt.order_by(GoodsReceipt.receipt_date.desc(), GoodsReceipt.id.desc()).limit(limit)).all()


# Open trips are few at a time; the newest 200 are enough to start a receipt.
RECEIVABLE_TRIPS_LIMIT = 200


def receivable_trips(session: Session) -> list[tuple[Trip, int]]:
    """Open purchase or direct trips without a live receipt, each with its line count.

    Purchasing owns the receipt table, so this query lives here. It reads trips through the
    logistics package. Trips have no location scope (as in the trip list).
    """
    live = select(GoodsReceipt.trip_id).where(GoodsReceipt.trip_id == Trip.id, GoodsReceipt.status.not_in(DEAD))
    trips = session.scalars(
        select(Trip)
        .options(selectinload(Trip.lines))
        .where(Trip.status == "open", Trip.kind.in_(("purchase", "direct")), ~live.exists())
        .order_by(Trip.dispatch_date.desc(), Trip.id.desc())
        .limit(RECEIVABLE_TRIPS_LIMIT)
    ).all()
    return [(trip, len(trip.lines)) for trip in trips]


def received_quantities(session: Session, order_line_ids: Sequence[int]) -> dict[int, Decimal]:
    """The accepted quantity of each order line on approved receipts."""
    if not order_line_ids:
        return {}
    rows = session.execute(
        select(GoodsReceiptLine.order_line_id, func.sum(GoodsReceiptLine.qty_accepted))
        .join(GoodsReceipt, GoodsReceipt.id == GoodsReceiptLine.receipt_id)
        .where(GoodsReceipt.status == "approved", GoodsReceiptLine.order_line_id.in_(order_line_ids))
        .group_by(GoodsReceiptLine.order_line_id)
    )
    return {line_id: total for line_id, total in rows}


def manual_shares(session: Session, receipt: GoodsReceipt) -> list[ReceiptChargeShare]:
    return list(
        session.scalars(
            select(ReceiptChargeShare)
            .where(ReceiptChargeShare.receipt_id == receipt.id)
            .order_by(ReceiptChargeShare.id)
        )
    )


# --- Checks ---------------------------------------------------------------------------------


@dataclass
class Checked:
    supplier_party_id: int
    location_id: int


def _active_party(session: Session, party_id: int, what: str) -> Party:
    party = session.get(Party, party_id)
    if party is None:
        raise NotFoundError("Party", party_id)
    if not party.active:
        raise BusinessRuleError("party_inactive", f"The {what} {party.legal_name} is not active")
    return party


def _check(session: Session, trip: Trip, lines: list[GoodsReceiptLine], location_input: int | None) -> Checked:
    """All the rules of design section 1 and 3 that do not need the cost function."""
    if trip.kind not in ("purchase", "direct"):
        raise BusinessRuleError(
            "trip_kind", f"Trip {trip.number} is a {trip.kind} trip. Only a purchase or direct trip"
        )
    if not lines:
        raise BusinessRuleError("no_lines", "A receipt needs a line for every trip line")
    trip_lines = {line.id: line for line in trip.lines}
    seen: set[int] = set()
    for line in lines:
        if line.trip_line_id not in trip_lines:
            raise BusinessRuleError("trip_line", f"Trip line {line.trip_line_id} is not on trip {trip.number}")
        if line.trip_line_id in seen:
            raise BusinessRuleError("trip_line", f"Trip line {line.trip_line_id} is on two receipt lines")
        seen.add(line.trip_line_id)
    for tl in trip.lines:
        if tl.id not in seen:
            raise BusinessRuleError(
                "trip_line_missing", f"Trip line {tl.line_no} has no receipt line. Every trip line needs one"
            )

    rows = session.execute(
        select(PurchaseOrderLine, PurchaseOrder)
        .join(PurchaseOrder, PurchaseOrder.id == PurchaseOrderLine.order_id)
        .where(PurchaseOrderLine.id.in_([x.order_line_id for x in lines]))
    ).all()
    found = {ol.id: (ol, order) for ol, order in rows}
    for line in lines:
        if line.order_line_id not in found:
            raise NotFoundError("Order line", line.order_line_id)
    orders = {order.id: order for _, order in found.values()}
    for order in orders.values():
        if order.status not in ("approved", "confirmed"):
            raise BusinessRuleError(
                "order_not_open", f"{order.number} is {order.status}. Only an approved or confirmed order is received"
            )
    suppliers = {order.supplier_party_id for order in orders.values()}
    if len(suppliers) != 1:
        raise BusinessRuleError("one_supplier", "All order lines of one receipt must belong to the same supplier")
    wanted_kind = "yard" if trip.kind == "purchase" else "direct_delivery"
    for order in orders.values():
        if order.destination_kind != wanted_kind:
            raise BusinessRuleError(
                "destination_kind",
                f"{order.number} is a {order.destination_kind.replace('_', ' ')} order. "
                f"A {trip.kind} trip goes with a {wanted_kind.replace('_', ' ')} order",
            )

    if wanted_kind == "yard":
        yards = {order.location_id for order in orders.values()}
        if len(yards) != 1:
            raise BusinessRuleError("one_yard", "All orders of one receipt must go to the same yard")
        location_id = next(iter(yards))
        assert location_id is not None
        if location_input is not None and location_input != location_id:
            raise BusinessRuleError("location", "The location of the receipt is the yard of the orders")
    else:
        if location_input is None:
            raise BusinessRuleError("location_required", "A direct delivery needs an in transit location")
        location = session.get(Location, location_input)
        if location is None:
            raise NotFoundError("Location", location_input)
        if not location.active or location.kind != "in_transit":
            raise BusinessRuleError("not_in_transit", f"{location.name} is not an active in transit location")
        location_id = location_input

    for line in lines:
        trip_line = trip_lines[line.trip_line_id]
        order_line, _ = found[line.order_line_id]
        if trip_line.variant_id != order_line.variant_id:
            raise BusinessRuleError(
                "variant_mismatch", f"Trip line {trip_line.line_no} and its order line are not the same item"
            )
        line.variant_id = trip_line.variant_id
        if line.qty_received != line.qty_accepted + line.qty_damaged:
            raise BusinessRuleError("received_sum", f"Line {line.line_no}: received must be accepted plus damaged")
        if line.claim_party == "transporter" and trip.transporter_party_id is None:
            raise BusinessRuleError(
                "no_transporter", f"Line {line.line_no}: trip {trip.number} has no transporter to claim from"
            )
        for cost in line.costs:
            _active_party(session, cost.payee_party_id, "payee")
    supplier = _active_party(session, next(iter(suppliers)), "supplier")
    if "supplier" not in supplier.kinds:
        raise BusinessRuleError("not_a_supplier", f"{supplier.legal_name} is not a supplier")
    return Checked(supplier.id, location_id)


def _build_lines(trip: Trip, data: list[dict[str, Any]]) -> list[GoodsReceiptLine]:
    trip_lines = {line.id: line for line in trip.lines}
    lines = []
    for number, item in enumerate(data, start=1):
        trip_line = trip_lines.get(item["trip_line_id"])
        declared = item.get("qty_declared")
        if declared is None:
            declared = trip_line.dispatched_quantity if trip_line is not None else Decimal(0)
        accepted, damaged = item["qty_accepted"], item.get("qty_damaged", Decimal(0))
        received = item.get("qty_received")
        line = GoodsReceiptLine(
            line_no=number,
            trip_line_id=item["trip_line_id"],
            order_line_id=item["order_line_id"],
            variant_id=trip_line.variant_id if trip_line is not None else 0,
            qty_declared=declared,
            qty_accepted=accepted,
            qty_damaged=damaged,
            qty_received=accepted + damaged if received is None else received,
            non_creditable_tax=item.get("non_creditable_tax", Decimal(0)),
            claim_party=item.get("claim_party"),
        )
        line.costs = [ReceiptCost(**cost) for cost in item.get("costs", [])]
        lines.append(line)
    return lines


def _check_manual_shares(trip: Trip, lines: list[GoodsReceiptLine], shares: list[dict[str, Any]]) -> None:
    charges = {c.id: c for c in trip.charges}
    on_receipt = {line.trip_line_id for line in lines}
    seen: set[tuple[int, int]] = set()
    for share in shares:
        charge = charges.get(share["trip_charge_id"])
        if charge is None:
            raise BusinessRuleError("manual_share", f"Charge {share['trip_charge_id']} is not on trip {trip.number}")
        if charge.allocation_method != "manual":
            raise BusinessRuleError("manual_share", f"The {charge.charge_kind} charge is not split by hand")
        if share["trip_line_id"] not in on_receipt:
            raise BusinessRuleError("manual_share", f"Trip line {share['trip_line_id']} is not on this receipt")
        key = (share["trip_charge_id"], share["trip_line_id"])
        if key in seen:
            raise BusinessRuleError("manual_share", "A manual share is given twice")
        seen.add(key)


def _snapshot(receipt: GoodsReceipt) -> dict[str, Any]:
    """The receipt with its lines, line costs, and charge shares: every input to the landed cost."""
    data = snapshot(receipt)
    data["lines"] = [
        {**snapshot(line, "id", "receipt_id"), "costs": [snapshot(c, "id", "receipt_line_id") for c in line.costs]}
        for line in receipt.lines
    ]
    session = object_session(receipt)
    shares: Any = (
        session.scalars(
            select(ReceiptChargeShare)
            .where(ReceiptChargeShare.receipt_id == receipt.id)
            .order_by(ReceiptChargeShare.id)
        )
        if session is not None and receipt.id is not None
        else []
    )
    data["charge_shares"] = [snapshot(x, "id", "receipt_id") for x in shares]
    return data


# --- Landed cost ----------------------------------------------------------------------------


def _inputs(
    session: Session, receipt: GoodsReceipt, trip: Trip
) -> tuple[list[costing.LineInput], list[costing.ChargeInput], list[costing.LineCostInput]]:
    variants = {
        v.id: v for v in session.scalars(select(Variant).where(Variant.id.in_([x.variant_id for x in receipt.lines])))
    }
    order_lines = {
        ol.id: ol
        for ol in session.scalars(
            # Lock the order lines (in id order), so two receipts for one order line cannot both
            # miss the over-order flag when they are approved at the same time.
            select(PurchaseOrderLine)
            .where(PurchaseOrderLine.id.in_([x.order_line_id for x in receipt.lines]))
            .order_by(PurchaseOrderLine.id)
            .with_for_update()
        )
    }
    lines = []
    for line in receipt.lines:
        variant, order_line = variants[line.variant_id], order_lines[line.order_line_id]
        lines.append(
            costing.LineInput(
                id=line.id,
                line_no=line.line_no,
                weight_per_unit=variant.standard_weight_kg,
                declared=line.qty_declared,
                accepted=line.qty_accepted,
                rate=order_line.rate,
                tolerance_pct=variant.loss_tolerance_pct,
                non_creditable_tax=line.non_creditable_tax,
                freight_flag=order_line.freight_inclusion,
                unloading_flag=order_line.unloading_inclusion,
                other_flag=order_line.other_inclusion,
            )
        )
    by_charge: dict[int, dict[int, Decimal]] = {}
    for share in manual_shares(session, receipt):
        by_charge.setdefault(share.trip_charge_id, {})[share.receipt_line_id] = share.amount
    charges = [
        costing.ChargeInput(
            id=c.id,
            kind=c.charge_kind,
            amount=c.amount,
            method=c.allocation_method,
            manual_shares=by_charge.get(c.id, {}),
        )
        for c in trip.charges
    ]
    costs = [costing.LineCostInput(line.id, cost.kind, cost.amount) for line in receipt.lines for cost in line.costs]
    return lines, charges, costs


def _compute(session: Session, receipt: GoodsReceipt, trip: Trip) -> costing.CostResult:
    lines, charges, costs = _inputs(session, receipt, trip)
    return costing.compute(lines, charges, costs)


def _flag(session: Session, receipt: GoodsReceipt, result: costing.CostResult | None) -> str:
    """The warnings of a receipt, sorted and joined by commas, so the "changed" check is stable."""
    flags: set[str] = set()
    if result is not None:
        if any(r.abnormal_loss_qty > 0 for r in result.lines):
            flags.add("abnormal_loss")
        if any(r.excess for r in result.lines):
            flags.add("excess")
    if needs_director_for_backdate(session, receipt.receipt_date, business_today()):
        flags.add("back_dated")
    ordered = {
        ol.id: ol.quantity
        for ol in session.scalars(
            # Lock the order lines (in id order), so two receipts for one order line cannot both
            # miss the over-order flag when they are approved at the same time.
            select(PurchaseOrderLine)
            .where(PurchaseOrderLine.id.in_([x.order_line_id for x in receipt.lines]))
            .order_by(PurchaseOrderLine.id)
            .with_for_update()
        )
    }
    already = received_quantities(session, list(ordered))
    this: dict[int, Decimal] = {}
    for line in receipt.lines:
        this[line.order_line_id] = this.get(line.order_line_id, Decimal(0)) + line.qty_accepted
    # An approved receipt is part of `already`. Take it out, so it is not counted twice.
    if receipt.status == "approved":
        for order_line_id, quantity in this.items():
            already[order_line_id] = already.get(order_line_id, Decimal(0)) - quantity
    if any(already.get(i, Decimal(0)) + this.get(i, Decimal(0)) > ordered[i] for i in ordered):
        flags.add("over_order")
    return ",".join(sorted(flags))


def landed_cost(session: Session, user: CurrentUser, receipt_id: int) -> dict[str, Any]:
    """The landed cost of a receipt: live for an open receipt, the stored values after approval."""
    receipt = get_receipt(session, receipt_id, user)
    trip = get_trip(session, receipt.trip_id)
    if receipt.status != "approved":
        result = _compute(session, receipt, trip)
        return {
            "receipt_id": receipt.id,
            "source": "live",
            "flag": _flag(session, receipt, result),
            "lines": [
                {
                    "receipt_line_id": r.id,
                    "line_no": r.line_no,
                    "trip_line_id": next(x.trip_line_id for x in receipt.lines if x.id == r.id),
                    "variant_id": next(x.variant_id for x in receipt.lines if x.id == r.id),
                    "base_quantity": r.base_quantity,
                    "normal_loss_qty": r.normal_loss_qty,
                    "abnormal_loss_qty": r.abnormal_loss_qty,
                    "excess": r.excess,
                    "weight_per_unit_kg": r.weight_per_unit,
                    "tolerance_pct": r.tolerance_pct,
                    "rate": r.rate,
                    "goods_value": r.goods_value,
                    "non_creditable_tax": r.non_creditable_tax,
                    "line_costs": r.line_costs,
                    "charge_share": r.charge_share,
                    "total_cost": r.total_cost,
                    "abnormal_value": r.abnormal_value,
                    "landed_value": r.landed_value,
                    "landed_unit_cost": r.landed_unit_cost,
                }
                for r in result.lines
            ],
            "charges": [
                {
                    "trip_charge_id": c.id,
                    "kind": c.kind,
                    "amount": c.amount,
                    "method": c.method,
                    "shares": [{"receipt_line_id": i, "amount": a} for i, a in c.shares.items()],
                    "removed_receipt_line_ids": list(c.removed_line_ids),
                }
                for c in result.charges
            ],
            "totals": {
                "goods_value": result.totals.goods_value,
                "non_creditable_tax": result.totals.non_creditable_tax,
                "line_costs": result.totals.line_costs,
                "charge_share": result.totals.charge_share,
                "total_cost": result.totals.total_cost,
                "abnormal_value": result.totals.abnormal_value,
                "landed_value": result.totals.landed_value,
            },
        }
    return _stored_landed_cost(session, receipt)


def _stored_landed_cost(session: Session, receipt: GoodsReceipt) -> dict[str, Any]:
    zero = Decimal(0)
    stored_charges = list(
        session.scalars(select(ReceiptCharge).where(ReceiptCharge.receipt_id == receipt.id).order_by(ReceiptCharge.id))
    )
    shares = manual_shares(session, receipt)
    lines = []
    for x in receipt.lines:
        assert x.total_cost is not None and x.landed_value is not None
        lines.append(
            {
                "receipt_line_id": x.id,
                "line_no": x.line_no,
                "trip_line_id": x.trip_line_id,
                "variant_id": x.variant_id,
                "base_quantity": x.base_quantity,
                "normal_loss_qty": x.normal_loss_qty,
                "abnormal_loss_qty": x.abnormal_loss_qty,
                "excess": x.qty_accepted > x.qty_declared,
                "weight_per_unit_kg": x.weight_per_unit_kg,
                "tolerance_pct": x.tolerance_pct,
                "rate": x.rate,
                "goods_value": x.goods_value,
                "non_creditable_tax": x.non_creditable_tax,
                "line_costs": x.line_costs,
                "charge_share": x.charge_share,
                "total_cost": x.total_cost,
                "abnormal_value": x.abnormal_value,
                "landed_value": x.landed_value,
                "landed_unit_cost": x.landed_unit_cost,
            }
        )
    return {
        "receipt_id": receipt.id,
        "source": "stored",
        "flag": _flag_stored(session, receipt),
        "lines": lines,
        "charges": [
            {
                "trip_charge_id": c.trip_charge_id,
                "kind": c.kind,
                "amount": c.amount,
                "method": c.allocation_method,
                "shares": [
                    {"receipt_line_id": s.receipt_line_id, "amount": s.amount}
                    for s in shares
                    if s.trip_charge_id == c.trip_charge_id
                ],
                "removed_receipt_line_ids": [],
            }
            for c in stored_charges
        ],
        "totals": {
            "goods_value": sum((Decimal(x["goods_value"] or 0) for x in lines), zero),
            "non_creditable_tax": sum((Decimal(x["non_creditable_tax"] or 0) for x in lines), zero),
            "line_costs": sum((Decimal(x["line_costs"] or 0) for x in lines), zero),
            "charge_share": sum((Decimal(x["charge_share"] or 0) for x in lines), zero),
            "total_cost": receipt.total_cost,
            "abnormal_value": receipt.total_abnormal_value,
            "landed_value": receipt.total_landed_value,
        },
    }


def _flag_stored(session: Session, receipt: GoodsReceipt) -> str:
    flags = set(filter(None, _flag(session, receipt, None).split(",")))
    if any((x.abnormal_loss_qty or 0) > 0 for x in receipt.lines):
        flags.add("abnormal_loss")
    if any(x.qty_accepted > x.qty_declared for x in receipt.lines):
        flags.add("excess")
    return ",".join(sorted(flags))


# --- Create and edit ------------------------------------------------------------------------


def _store_shares(session: Session, receipt: GoodsReceipt, shares: list[dict[str, Any]]) -> None:
    by_trip_line = {line.trip_line_id: line.id for line in receipt.lines}
    session.add_all(
        ReceiptChargeShare(
            receipt_id=receipt.id,
            trip_charge_id=s["trip_charge_id"],
            receipt_line_id=by_trip_line[s["trip_line_id"]],
            amount=s["amount"],
        )
        for s in shares
    )
    session.flush()


def _require_open_trip(trip: Trip) -> None:
    if trip.status != "open":
        raise BusinessRuleError("trip_not_open", f"Trip {trip.number} is {trip.status}. Only an open trip is received")


def create_receipt(session: Session, user: CurrentUser, data: dict[str, Any]) -> GoodsReceipt:
    data = dict(data)
    trip = get_trip(session, data["trip_id"], lock=True)  # the trip lock makes two creates wait for each other
    _require_open_trip(trip)
    live = session.scalar(
        select(GoodsReceipt.number).where(GoodsReceipt.trip_id == trip.id, GoodsReceipt.status.not_in(DEAD))
    )
    if live is not None:
        raise BusinessRuleError("receipt_exists", f"Trip {trip.number} has the receipt {live} already")
    lines = _build_lines(trip, data.pop("lines"))
    shares = data.pop("manual_shares")
    checked = _check(session, trip, lines, data.pop("location_id"))
    _require_scope(session, user, checked.location_id)
    _check_manual_shares(trip, lines, shares)
    receipt = GoodsReceipt(
        number=next_number(session, TYPE, data["receipt_date"]),
        status="draft",
        supplier_party_id=checked.supplier_party_id,
        location_id=checked.location_id,
        created_by=user.id,
        **data,
    )
    receipt.lines = lines
    session.add(receipt)
    session.flush()
    _store_shares(session, receipt, shares)
    record_audit(session, user, f"{ENTITY}.create", ENTITY, receipt.id, after=_snapshot(receipt))
    session.expire(receipt)
    return receipt


def update_receipt(session: Session, user: CurrentUser, receipt_id: int, data: dict[str, Any]) -> GoodsReceipt:
    receipt = get_receipt(session, receipt_id, user, lock=True)
    if receipt.status not in EDITABLE:
        raise BusinessRuleError("not_editable", f"{receipt.number} is {receipt.status}. Only a draft can be changed")
    data = dict(data)
    if data.pop("trip_id") != receipt.trip_id:
        raise BusinessRuleError("trip_change", "A receipt cannot move to another trip")
    trip = get_trip(session, receipt.trip_id, lock=True)
    _require_open_trip(trip)
    lines = _build_lines(trip, data.pop("lines"))
    shares = data.pop("manual_shares")
    checked = _check(session, trip, lines, data.pop("location_id"))
    _require_scope(session, user, checked.location_id)
    _check_manual_shares(trip, lines, shares)
    before = _snapshot(receipt)
    for name, value in data.items():
        setattr(receipt, name, value)
    receipt.supplier_party_id = checked.supplier_party_id
    receipt.location_id = checked.location_id
    session.execute(delete(ReceiptChargeShare).where(ReceiptChargeShare.receipt_id == receipt.id))
    receipt.lines.clear()
    session.flush()  # delete the old lines before the new ones use the same line numbers
    receipt.lines.extend(lines)
    session.flush()
    _store_shares(session, receipt, shares)
    record_audit(session, user, f"{ENTITY}.update", ENTITY, receipt.id, before=before, after=_snapshot(receipt))
    session.expire(receipt)
    return receipt


def _need_reason(reason: str) -> str:
    reason = reason.strip()
    if len(reason) < MIN_REASON:
        raise BusinessRuleError("reason_required", f"Give a reason of at least {MIN_REASON} characters")
    return reason


def cancel_receipt(session: Session, user: CurrentUser, receipt_id: int, reason: str) -> GoodsReceipt:
    receipt = get_receipt(session, receipt_id, user, lock=True)
    if receipt.status not in EDITABLE:
        raise BusinessRuleError("not_cancellable", f"{receipt.number} is {receipt.status}. It cannot be cancelled")
    _change_status(session, user, receipt, "cancelled", "cancel", _need_reason(reason))
    return receipt


# --- Life cycle -----------------------------------------------------------------------------


def _change_status(
    session: Session, actor: CurrentUser | str, receipt: GoodsReceipt, status: str, action: str, reason: str = ""
) -> None:
    before = {"status": receipt.status}
    receipt.status = status
    session.flush()
    record_audit(
        session, actor, f"{ENTITY}.{action}", ENTITY, receipt.id, before=before, after={"status": status}, reason=reason
    )


def _claim_parties(receipt: GoodsReceipt, result: costing.CostResult) -> None:
    by_id = {line.id: line for line in receipt.lines}
    for r in result.lines:
        if r.abnormal_loss_qty > 0 and by_id[r.id].claim_party is None:
            raise BusinessRuleError(
                "claim_party_required",
                f"Line {r.line_no} has an abnormal loss. Say who pays the claim: the supplier or the transporter",
            )


def submit_receipt(session: Session, user: CurrentUser, receipt_id: int) -> GoodsReceipt:
    receipt = get_receipt(session, receipt_id, user, lock=True)
    if receipt.status not in EDITABLE:
        raise BusinessRuleError("not_submittable", f"{receipt.number} is {receipt.status}. Only a draft is submitted")
    trip = get_trip(session, receipt.trip_id, lock=True)
    _require_open_trip(trip)
    checked = _check(session, trip, list(receipt.lines), receipt.location_id if trip.kind == "direct" else None)
    result = _compute(session, receipt, trip)  # refuses a bad charge split
    _claim_parties(receipt, result)
    receipt.supplier_party_id = checked.supplier_party_id
    flag = _flag(session, receipt, result)
    supplier = session.get(Party, receipt.supplier_party_id)
    location = session.get(Location, receipt.location_id)
    assert supplier is not None and location is not None
    names = {
        v.id: v.name
        for v in session.scalars(select(Variant).where(Variant.id.in_([x.variant_id for x in receipt.lines])))
    }
    accepted = {line.id: line for line in receipt.lines}
    lock_trip(session, user, trip.id, by_type=TYPE, by_id=receipt.id)
    submit_for_approval(
        session,
        user,
        Submission(
            TYPE,
            receipt.id,
            receipt.number,
            receipt.receipt_date,
            result.totals.total_cost,
            party_id=supplier.id,
            party_name=supplier.legal_name,
            flag=flag,
            location_id=_scope_location(session, receipt.location_id),
            summary={
                "type_note": "Goods receipt",
                "facts": [
                    {"label": "Trip", "value": trip.number},
                    {"label": "Location", "value": location.name},
                    {"label": "Landed value", "value": str(result.totals.landed_value)},
                    {"label": "Abnormal loss value", "value": str(result.totals.abnormal_value)},
                ],
                "lines": [
                    {
                        "label": f"{names.get(accepted[r.id].variant_id, '')}: accepted {accepted[r.id].qty_accepted:f}"
                        f" of {accepted[r.id].qty_declared:f}",
                        "amount": str(r.total_cost),
                    }
                    for r in result.lines
                ],
            },
        ),
    )
    receipt.return_reason = ""
    _change_status(session, user, receipt, "pending", "submit")
    return receipt


# --- Approval handler -----------------------------------------------------------------------


class ReceiptApprovalHandler:
    def validate(self, session: Session, document_id: int) -> DocumentState:
        receipt = get_receipt(session, document_id, lock=True)
        if receipt.status != "pending":
            raise BusinessRuleError("not_pending", f"{receipt.number} is {receipt.status}, not waiting for approval")
        trip = get_trip(session, receipt.trip_id, lock=True)
        if trip.status != "locked" or trip.locked_by_type != TYPE or trip.locked_by_id != receipt.id:
            raise BusinessRuleError("trip_not_locked", f"Trip {trip.number} is not locked by {receipt.number}")
        _check(session, trip, list(receipt.lines), receipt.location_id if trip.kind == "direct" else None)
        result = _compute(session, receipt, trip)
        _claim_parties(receipt, result)
        return DocumentState(result.totals.total_cost, _flag(session, receipt, result))

    def post(self, session: Session, document_id: int, approver: CurrentUser) -> None:
        """Store the landed values and post stock in the same transaction."""
        receipt = get_receipt(session, document_id, lock=True)
        trip = get_trip(session, receipt.trip_id, lock=True)
        result = _compute(session, receipt, trip)
        by_id = {r.id: r for r in result.lines}
        for line in receipt.lines:
            r = by_id[line.id]
            line.rate = r.rate
            line.base_quantity = r.base_quantity
            line.normal_loss_qty = r.normal_loss_qty
            line.abnormal_loss_qty = r.abnormal_loss_qty
            line.weight_per_unit_kg = r.weight_per_unit
            line.tolerance_pct = r.tolerance_pct
            line.goods_value = r.goods_value
            line.line_costs = r.line_costs
            line.charge_share = r.charge_share
            line.total_cost = r.total_cost
            line.abnormal_value = r.abnormal_value
            line.landed_value = r.landed_value
            line.landed_unit_cost = r.landed_unit_cost
        receipt.total_cost = result.totals.total_cost
        receipt.total_abnormal_value = result.totals.abnormal_value
        receipt.total_landed_value = result.totals.landed_value
        # From now on the shares hold the final split of every charge on every line.
        session.execute(delete(ReceiptChargeShare).where(ReceiptChargeShare.receipt_id == receipt.id))
        session.flush()
        for charge, trip_charge in zip(result.charges, trip.charges, strict=True):
            session.add(
                ReceiptCharge(
                    receipt_id=receipt.id,
                    trip_charge_id=charge.id,
                    kind=charge.kind,
                    payee_party_id=trip_charge.payee_party_id,
                    amount=charge.amount,
                    allocation_method=charge.method,
                )
            )
            session.add_all(
                ReceiptChargeShare(
                    receipt_id=receipt.id, trip_charge_id=charge.id, receipt_line_id=line_id, amount=amount
                )
                for line_id, amount in charge.shares.items()
            )
        for line in receipt.lines:
            if (line.abnormal_loss_qty or 0) > 0:
                assert line.claim_party is not None and line.abnormal_value is not None
                party_id = receipt.supplier_party_id if line.claim_party == "supplier" else trip.transporter_party_id
                assert party_id is not None
                claim = Claim(
                    receipt_id=receipt.id,
                    receipt_line_id=line.id,
                    party_kind=line.claim_party,
                    party_id=party_id,
                    quantity=line.abnormal_loss_qty,
                    amount=line.abnormal_value,
                    written_off_amount=Decimal(0),
                    status="open",
                    created_by=approver.id,
                )
                session.add(claim)
                session.flush()
                record_audit(session, approver, "claim.create", "claim", claim.id, after=snapshot(claim))
        session.flush()
        post(
            session,
            receipt_batch(receipt, result, trip),
            posting_date=receipt.receipt_date,
            posted_by=approver.id,
            memo=receipt.number,
        )
        record_audit(session, approver, f"{ENTITY}.store_landed_cost", ENTITY, receipt.id, after=_snapshot(receipt))
        _change_status(session, approver, receipt, "approved", "approve")

    def on_decision(self, session: Session, document_id: int, decision: Decision, reason: str) -> None:
        if decision == "approved":
            return  # post() did it
        receipt = get_receipt(session, document_id, lock=True)
        # Lock order: approval request, receipt, trip.
        unlock_trip(session, "approval", receipt.trip_id, by_type=TYPE, by_id=receipt.id)
        if decision == "returned":
            receipt.return_reason = reason
            _change_status(session, "approval", receipt, "returned", "return", reason)
        else:
            _change_status(session, "approval", receipt, "rejected", "reject", reason)


register_approval_handler(TYPE, ReceiptApprovalHandler())


# --- Trip guard -----------------------------------------------------------------------------


def _trip_guard(
    session: Session,
    trip: Trip,
    action: str,
    removed_line_ids: frozenset[int],
    removed_charge_ids: frozenset[int],
) -> None:
    """Logistics calls this before it edits or cancels an open trip."""
    if action == "cancel":
        live = session.scalar(
            select(GoodsReceipt.number).where(GoodsReceipt.trip_id == trip.id, GoodsReceipt.status.not_in(DEAD))
        )
        if live is not None:
            raise BusinessRuleError(
                "trip_has_receipt", f"Trip {trip.number} has the receipt {live}. Cancel the receipt first"
            )
        return
    if removed_line_ids:
        used = session.scalar(
            # Also dead receipts: their lines keep the foreign key to the trip line.
            select(GoodsReceiptLine.id).where(GoodsReceiptLine.trip_line_id.in_(removed_line_ids)).limit(1)
        )
        if used is not None:
            raise BusinessRuleError(
                "trip_line_in_use", "A receipt uses a trip line that this change removes. Change the receipt first"
            )
    if removed_charge_ids:
        used = session.scalar(
            select(ReceiptChargeShare.id).where(ReceiptChargeShare.trip_charge_id.in_(removed_charge_ids)).limit(1)
        ) or session.scalar(
            select(ReceiptCharge.id).where(ReceiptCharge.trip_charge_id.in_(removed_charge_ids)).limit(1)
        )
        if used is not None:
            raise BusinessRuleError(
                "trip_charge_in_use", "A receipt uses a charge that this change removes. Change the receipt first"
            )


register_trip_guard(_trip_guard)


def names_for(session: Session, receipts: Sequence[GoodsReceipt]) -> dict[int, str]:
    return supplier_names(session, {r.supplier_party_id for r in receipts})
