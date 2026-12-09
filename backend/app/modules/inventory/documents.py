"""Stock transfers and stock adjustments: the document life cycle (work package 14).

Nothing posts here. Approval moves a document to `approved` and writes an audit row. Stock
checks, stock queries, and posting come with work package 15, after the CA answers.
"""

from collections.abc import Sequence
from datetime import date
from decimal import Decimal
from typing import Any

from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.core.config import business_today
from app.core.errors import BusinessRuleError, NotFoundError, PermissionDeniedError
from app.modules.catalog import Variant
from app.modules.inventory.models import Adjustment, AdjustmentLine, Location, Transfer, TransferLine
from app.modules.inventory.posting import adjustment_batch, lot_costs, transfer_batch
from app.modules.inventory.service import get_location, user_location_ids
from app.modules.logistics import (
    Trip,
    get_trip,
    lock_trip,
    register_return_location_check,
    register_trip_guard,
    unlock_trip,
)
from app.modules.platform import (
    CurrentUser,
    Decision,
    DocumentState,
    DocumentType,
    Submission,
    latest_request,
    needs_director_for_backdate,
    next_number,
    record_audit,
    register_approval_handler,
    register_document_types,
    snapshot,
    submit_for_approval,
)
from app.posting import post

TRANSFER = "stock_transfer"
ADJUSTMENT = "stock_adjustment"

# An adjustment line above this quantity gets the flag "large_adjustment".
# It becomes a company setting (inventory.adjustment_flag_quantity) later.
ADJUSTMENT_FLAG_QUANTITY = Decimal("500")

FLAG_BACKDATED = "back_dated"
FLAG_LARGE = "large_adjustment"
EDITABLE = ("draft", "returned")
DEAD = ("cancelled", "rejected")
NEGATIVE_KINDS = ("damage", "breakage", "shortage")

register_document_types(
    {TRANSFER: DocumentType("Stock transfers", "TRF"), ADJUSTMENT: DocumentType("Stock adjustments", "ADJ")}
)


# --- Shared helpers -------------------------------------------------------------------------


def _q(quantity: Decimal) -> Decimal:
    """Four decimal places, as the database stores it, so a reply looks the same before and after a reload."""
    return quantity.quantize(Decimal("0.0001"))


def _check_reason(reason: str, what: str) -> str:
    if len(reason.strip()) < 5:
        raise BusinessRuleError("reason", f"Give a {what} of at least 5 characters")
    return reason.strip()


def _active_location(session: Session, location_id: int) -> Location:
    location = get_location(session, location_id)
    if not location.active:
        raise BusinessRuleError("location_inactive", f"Location {location.code} is not active")
    return location


def _check_variant(session: Session, variant_id: int) -> None:
    variant = session.get(Variant, variant_id)
    if variant is None:
        raise NotFoundError("Variant", variant_id)
    if not variant.active:
        raise BusinessRuleError("variant_inactive", f"{variant.name} is not active")


def _in_scope(session: Session, user: CurrentUser, *location_ids: int) -> bool:
    scope = user_location_ids(session, user.id)
    return scope is None or any(i in scope for i in location_ids)


def _require_scope(session: Session, user: CurrentUser, location_id: int) -> None:
    if not _in_scope(session, user, location_id):
        raise PermissionDeniedError("You do not work at this location")


def _flag(session: Session, document_date: date, flags: list[str]) -> str:
    if needs_director_for_backdate(session, document_date, business_today()):
        flags.insert(0, FLAG_BACKDATED)
    return ",".join(flags)


def _audit(session: Session, user: CurrentUser | str, action: str, kind: str, doc: Any, **kw: Any) -> None:
    record_audit(session, user, action, kind, doc.id, **kw)


def _doc_snapshot(doc: Transfer | Adjustment) -> dict[str, Any]:
    data = snapshot(doc)
    data["lines"] = [snapshot(line, "id", "transfer_id", "adjustment_id") for line in doc.lines]
    return data


def _lock(session: Session, model: type[Transfer] | type[Adjustment], document_id: int) -> Any:
    doc = session.get(model, document_id, with_for_update=True, populate_existing=True)
    if doc is None:
        raise NotFoundError("Document", document_id)
    return doc


def _check_editable(doc: Transfer | Adjustment) -> None:
    if doc.status not in EDITABLE:
        raise BusinessRuleError(
            "not_editable", f"{doc.number} is {doc.status}. Only a draft or returned document changes"
        )


# --- Transfers ------------------------------------------------------------------------------


def _check_transfer(session: Session, user: CurrentUser, data: dict[str, Any], transfer_id: int | None = None) -> None:
    if not data["lines"]:
        raise BusinessRuleError("no_lines", "Add at least one line")
    if data["from_location_id"] == data["to_location_id"]:
        raise BusinessRuleError("same_location", "The from and to locations must be different")
    source = _active_location(session, data["from_location_id"])
    target = _active_location(session, data["to_location_id"])
    _require_scope(session, user, source.id)
    if target.kind == "in_transit":
        raise BusinessRuleError("to_in_transit", "Stock cannot be transferred to the in transit location")
    for number, line in enumerate(data["lines"], start=1):
        if line["quantity"] <= 0:
            raise BusinessRuleError("quantity", f"Line {number}: the quantity must be more than zero")
        _check_variant(session, line["variant_id"])
        lot_id = line.get("lot_id")
        if source.kind == "in_transit":
            if lot_id is None:
                raise BusinessRuleError("lot_required", f"Line {number}: stock from in transit needs a lot")
            lot = session.execute(text("SELECT variant_id FROM led_lots WHERE id = :id"), {"id": lot_id}).first()
            if lot is None:
                raise BusinessRuleError("lot_not_found", f"Line {number}: lot {lot_id} does not exist")
            if lot.variant_id != line["variant_id"]:
                raise BusinessRuleError("lot_variant", f"Line {number}: the lot is of another item")
        elif lot_id is not None:
            raise BusinessRuleError("lot_not_allowed", f"Line {number}: only stock from in transit has a lot")
    if data.get("trip_id") is not None:
        _check_return_trip(session, data, source, target, transfer_id)


def _check_return_trip(
    session: Session, data: dict[str, Any], source: Location, target: Location, transfer_id: int | None
) -> None:
    """A transfer from a return trip takes the refused load from in transit to the trip's yard."""
    trip = get_trip(session, data["trip_id"])
    if trip.kind != "return":
        raise BusinessRuleError("transfer_trip_kind", f"Trip {trip.number} is not a return trip")
    if trip.status == "cancelled":
        raise BusinessRuleError("transfer_trip_cancelled", f"Trip {trip.number} is cancelled")
    if source.kind != "in_transit":
        raise BusinessRuleError("transfer_trip_source", "A load that comes back is taken from the in transit location")
    if target.id != trip.return_location_id:
        raise BusinessRuleError("transfer_trip_target", f"Trip {trip.number} brings the load to another yard")
    other = session.scalar(
        select(Transfer.number).where(
            Transfer.trip_id == trip.id,
            Transfer.status.not_in(DEAD),
            Transfer.id != (transfer_id or 0),
        )
    )
    if other is not None:
        raise BusinessRuleError("transfer_trip_used", f"Trip {trip.number} already has the transfer {other}")
    on_trip: dict[int, Decimal] = {}
    for line in trip.lines:
        on_trip[line.variant_id] = on_trip.get(line.variant_id, Decimal(0)) + line.dispatched_quantity
    asked: dict[int, Decimal] = {}
    for line in data["lines"]:
        asked[line["variant_id"]] = asked.get(line["variant_id"], Decimal(0)) + line["quantity"]
    for variant_id, quantity in asked.items():
        if variant_id not in on_trip:
            raise BusinessRuleError(
                "transfer_trip_item", f"{_variant_name(session, variant_id)} is not on trip {trip.number}"
            )
        if quantity > on_trip[variant_id]:
            raise BusinessRuleError(
                "transfer_trip_quantity",
                f"{_variant_name(session, variant_id)}: trip {trip.number} brings back only {_q(on_trip[variant_id])}",
            )


def _transfer_lines(data: dict[str, Any]) -> list[TransferLine]:
    return [
        TransferLine(line_no=i, **{**line, "quantity": _q(line["quantity"])})
        for i, line in enumerate(data["lines"], start=1)
    ]


def create_transfer(session: Session, user: CurrentUser, data: dict[str, Any]) -> Transfer:
    _check_transfer(session, user, data)
    transfer = Transfer(
        number=next_number(session, TRANSFER, data["transfer_date"]),
        transfer_date=data["transfer_date"],
        from_location_id=data["from_location_id"],
        to_location_id=data["to_location_id"],
        reason=data["reason"],
        trip_id=data.get("trip_id"),
        status="draft",
        created_by=user.id,
    )
    transfer.lines = _transfer_lines(data)
    session.add(transfer)
    session.flush()
    _audit(session, user, "transfer.create", "transfer", transfer, after=_doc_snapshot(transfer))
    return transfer


def get_transfer(session: Session, user: CurrentUser, transfer_id: int, *, lock: bool = False) -> Transfer:
    transfer = _lock(session, Transfer, transfer_id) if lock else session.get(Transfer, transfer_id)
    if transfer is None or not _in_scope(session, user, transfer.from_location_id, transfer.to_location_id):
        raise NotFoundError("Transfer", transfer_id)
    return transfer


def list_transfers(
    session: Session,
    user: CurrentUser,
    status: str | None,
    location_id: int | None,
    date_from: date | None,
    date_to: date | None,
) -> Sequence[Transfer]:
    stmt = select(Transfer).order_by(Transfer.transfer_date.desc(), Transfer.id.desc())
    scope = user_location_ids(session, user.id)
    if scope is not None:
        stmt = stmt.where(Transfer.from_location_id.in_(scope) | Transfer.to_location_id.in_(scope))
    if status:
        stmt = stmt.where(Transfer.status == status)
    if location_id:
        stmt = stmt.where((Transfer.from_location_id == location_id) | (Transfer.to_location_id == location_id))
    if date_from:
        stmt = stmt.where(Transfer.transfer_date >= date_from)
    if date_to:
        stmt = stmt.where(Transfer.transfer_date <= date_to)
    return session.scalars(stmt).all()


def update_transfer(session: Session, user: CurrentUser, transfer_id: int, data: dict[str, Any]) -> Transfer:
    transfer = get_transfer(session, user, transfer_id, lock=True)
    _check_editable(transfer)
    _require_scope(session, user, transfer.from_location_id)
    _check_transfer(session, user, data, transfer.id)
    before = _doc_snapshot(transfer)
    for name in ("transfer_date", "from_location_id", "to_location_id", "reason", "trip_id"):
        setattr(transfer, name, data[name])
    transfer.lines.clear()
    session.flush()  # delete the old lines before the new ones use the same line numbers
    transfer.lines.extend(_transfer_lines(data))
    session.flush()
    _audit(session, user, "transfer.update", "transfer", transfer, before=before, after=_doc_snapshot(transfer))
    return transfer


def submit_transfer(session: Session, user: CurrentUser, transfer_id: int) -> Transfer:
    transfer = get_transfer(session, user, transfer_id, lock=True)
    _check_editable(transfer)
    _require_scope(session, user, transfer.from_location_id)
    source, target = get_location(session, transfer.from_location_id), get_location(session, transfer.to_location_id)
    data = {
        "from_location_id": source.id,
        "to_location_id": target.id,
        "trip_id": transfer.trip_id,
        "lines": [{"variant_id": ln.variant_id, "quantity": ln.quantity, "lot_id": ln.lot_id} for ln in transfer.lines],
    }
    _check_transfer(session, user, data, transfer.id)  # the locations and items can change after the save
    if transfer.trip_id is not None:
        # The return trip stays locked while the transfer waits and after approval.
        lock_trip(session, user, transfer.trip_id, by_type=TRANSFER, by_id=transfer.id)
    flag = _flag(session, transfer.transfer_date, [])
    lines = [{"label": _variant_name(session, ln.variant_id), "quantity": str(ln.quantity)} for ln in transfer.lines]
    submit_for_approval(
        session,
        user,
        Submission(
            TRANSFER,
            transfer.id,
            transfer.number,
            transfer.transfer_date,
            Decimal(0),  # The stock value is not known before posting exists (work package 15).
            flag=flag,
            location_id=transfer.from_location_id,
            summary={
                "type_note": "Stock transfer",
                "party_note": f"{source.name} to {target.name}",
                "facts": [{"label": "From", "value": source.name}, {"label": "To", "value": target.name}],
                "lines": lines,
            },
        ),
    )
    before = {"status": transfer.status}
    transfer.status = "pending"
    transfer.return_reason = ""
    session.flush()
    _audit(session, user, "transfer.submit", "transfer", transfer, before=before, after={"status": "pending"})
    return transfer


def cancel_transfer(session: Session, user: CurrentUser, transfer_id: int, reason: str) -> Transfer:
    transfer = get_transfer(session, user, transfer_id, lock=True)
    _check_editable(transfer)
    _require_scope(session, user, transfer.from_location_id)
    reason = _check_reason(reason, "reason")
    before = {"status": transfer.status}
    transfer.status = "cancelled"
    session.flush()
    _audit(
        session,
        user,
        "transfer.cancel",
        "transfer",
        transfer,
        before=before,
        after={"status": "cancelled"},
        reason=reason,
    )
    return transfer


# --- Adjustments ----------------------------------------------------------------------------


def _check_adjustment(session: Session, user: CurrentUser, data: dict[str, Any]) -> None:
    _check_reason(data["reason"], "reason")
    if not data["lines"]:
        raise BusinessRuleError("no_lines", "Add at least one line")
    location = _active_location(session, data["location_id"])
    _require_scope(session, user, location.id)
    kind = data["reason_kind"]
    for number, line in enumerate(data["lines"], start=1):
        quantity = line["quantity"]
        unit_cost = line.get("unit_cost")
        if quantity == 0:
            raise BusinessRuleError("quantity", f"Line {number}: the quantity must not be zero")
        if kind in NEGATIVE_KINDS and quantity > 0:
            raise BusinessRuleError("sign", f"Line {number}: a {kind} takes stock out. Use a negative quantity")
        if kind == "excess" and quantity < 0:
            raise BusinessRuleError("sign", f"Line {number}: an excess puts stock in. Use a positive quantity")
        if quantity > 0 and (unit_cost is None or unit_cost < 0):
            raise BusinessRuleError("unit_cost", f"Line {number}: stock that goes in needs a documented unit cost")
        if quantity < 0 and unit_cost is not None:
            raise BusinessRuleError("unit_cost", f"Line {number}: stock that goes out uses the pool cost")
        _check_variant(session, line["variant_id"])


def _adjustment_lines(data: dict[str, Any]) -> list[AdjustmentLine]:
    return [
        AdjustmentLine(line_no=i, **{**line, "quantity": _q(line["quantity"])})
        for i, line in enumerate(data["lines"], start=1)
    ]


def create_adjustment(session: Session, user: CurrentUser, data: dict[str, Any]) -> Adjustment:
    data["reason"] = data["reason"].strip()
    _check_adjustment(session, user, data)
    adjustment = Adjustment(
        number=next_number(session, ADJUSTMENT, data["adjustment_date"]),
        adjustment_date=data["adjustment_date"],
        location_id=data["location_id"],
        reason_kind=data["reason_kind"],
        reason=data["reason"],
        status="draft",
        created_by=user.id,
    )
    adjustment.lines = _adjustment_lines(data)
    session.add(adjustment)
    session.flush()
    _audit(session, user, "adjustment.create", "adjustment", adjustment, after=_doc_snapshot(adjustment))
    return adjustment


def get_adjustment(session: Session, user: CurrentUser, adjustment_id: int, *, lock: bool = False) -> Adjustment:
    adjustment = _lock(session, Adjustment, adjustment_id) if lock else session.get(Adjustment, adjustment_id)
    if adjustment is None or not _in_scope(session, user, adjustment.location_id):
        raise NotFoundError("Adjustment", adjustment_id)
    return adjustment


def list_adjustments(
    session: Session,
    user: CurrentUser,
    status: str | None,
    location_id: int | None,
    date_from: date | None,
    date_to: date | None,
) -> Sequence[Adjustment]:
    stmt = select(Adjustment).order_by(Adjustment.adjustment_date.desc(), Adjustment.id.desc())
    scope = user_location_ids(session, user.id)
    if scope is not None:
        stmt = stmt.where(Adjustment.location_id.in_(scope))
    if status:
        stmt = stmt.where(Adjustment.status == status)
    if location_id:
        stmt = stmt.where(Adjustment.location_id == location_id)
    if date_from:
        stmt = stmt.where(Adjustment.adjustment_date >= date_from)
    if date_to:
        stmt = stmt.where(Adjustment.adjustment_date <= date_to)
    return session.scalars(stmt).all()


def update_adjustment(session: Session, user: CurrentUser, adjustment_id: int, data: dict[str, Any]) -> Adjustment:
    adjustment = get_adjustment(session, user, adjustment_id, lock=True)
    _check_editable(adjustment)
    data["reason"] = data["reason"].strip()
    _check_adjustment(session, user, data)
    before = _doc_snapshot(adjustment)
    for name in ("adjustment_date", "location_id", "reason_kind", "reason"):
        setattr(adjustment, name, data[name])
    adjustment.lines.clear()
    session.flush()
    adjustment.lines.extend(_adjustment_lines(data))
    session.flush()
    _audit(session, user, "adjustment.update", "adjustment", adjustment, before=before, after=_doc_snapshot(adjustment))
    return adjustment


def _adjustment_flag(session: Session, adjustment: Adjustment) -> str:
    flags = [FLAG_LARGE] if any(abs(ln.quantity) > ADJUSTMENT_FLAG_QUANTITY for ln in adjustment.lines) else []
    return _flag(session, adjustment.adjustment_date, flags)


def _variant_name(session: Session, variant_id: int) -> str:
    variant = session.get(Variant, variant_id)
    return variant.name if variant else f"Variant {variant_id}"


def submit_adjustment(session: Session, user: CurrentUser, adjustment_id: int) -> Adjustment:
    adjustment = get_adjustment(session, user, adjustment_id, lock=True)
    _check_editable(adjustment)
    location = get_location(session, adjustment.location_id)
    data = {
        "reason": adjustment.reason,
        "reason_kind": adjustment.reason_kind,
        "location_id": adjustment.location_id,
        "lines": [
            {"variant_id": ln.variant_id, "quantity": ln.quantity, "unit_cost": ln.unit_cost} for ln in adjustment.lines
        ],
    }
    _check_adjustment(session, user, data)
    lines = [{"label": _variant_name(session, ln.variant_id), "quantity": str(ln.quantity)} for ln in adjustment.lines]
    submit_for_approval(
        session,
        user,
        Submission(
            ADJUSTMENT,
            adjustment.id,
            adjustment.number,
            adjustment.adjustment_date,
            Decimal(0),  # The stock value is not known before posting exists (work package 15).
            flag=_adjustment_flag(session, adjustment),
            location_id=adjustment.location_id,
            summary={
                "type_note": f"Stock adjustment ({adjustment.reason_kind})",
                "party_note": location.name,
                "facts": [
                    {"label": "Location", "value": location.name},
                    {"label": "Reason", "value": adjustment.reason},
                ],
                "lines": lines,
            },
        ),
    )
    before = {"status": adjustment.status}
    adjustment.status = "pending"
    adjustment.return_reason = ""
    session.flush()
    _audit(session, user, "adjustment.submit", "adjustment", adjustment, before=before, after={"status": "pending"})
    return adjustment


def cancel_adjustment(session: Session, user: CurrentUser, adjustment_id: int, reason: str) -> Adjustment:
    adjustment = get_adjustment(session, user, adjustment_id, lock=True)
    _check_editable(adjustment)
    reason = _check_reason(reason, "reason")
    before = {"status": adjustment.status}
    adjustment.status = "cancelled"
    session.flush()
    _audit(
        session, user, "adjustment.cancel", "adjustment", adjustment,
        before=before, after={"status": "cancelled"}, reason=reason,
    )  # fmt: skip
    return adjustment


# --- Approval handlers ----------------------------------------------------------------------


class _Handler:
    """Approval moves the document to `approved`. It posts nothing (work package 15 adds posting)."""

    def __init__(self, model: type[Transfer] | type[Adjustment], document_type: str, entity: str) -> None:
        self.model, self.document_type, self.entity = model, document_type, entity

    def validate(self, session: Session, document_id: int) -> DocumentState:
        doc = _lock(session, self.model, document_id)
        if doc.status != "pending":
            raise BusinessRuleError("not_pending", f"{doc.number} is {doc.status}")
        request = latest_request(session, self.document_type, document_id)
        # A pending document cannot change, so the flag from the submit is still true.
        # Re-reading it would make a back-date flag change from day to day.
        return DocumentState(Decimal(0), request.flag if request else "", director_only=True)

    def post(self, session: Session, document_id: int, approver: CurrentUser) -> None:
        doc = _lock(session, self.model, document_id)
        if isinstance(doc, Transfer):
            source = get_location(session, doc.from_location_id)
            target = get_location(session, doc.to_location_id)
            post(
                session,
                transfer_batch(doc, source, target, lot_costs(session, source)),
                posting_date=doc.transfer_date,
                posted_by=approver.id,
                memo=doc.number,
            )
        else:
            location = get_location(session, doc.location_id)
            post(
                session,
                adjustment_batch(doc, location),
                posting_date=doc.adjustment_date,
                posted_by=approver.id,
                memo=doc.number,
            )
        doc.status = "approved"
        session.flush()
        _audit(
            session, approver, f"{self.entity}.approve", self.entity, doc,
            before={"status": "pending"}, after={"status": "approved"},
        )  # fmt: skip

    def on_decision(self, session: Session, document_id: int, decision: Decision, reason: str) -> None:
        if decision == "approved":
            return  # post() did it
        doc = _lock(session, self.model, document_id)
        if isinstance(doc, Transfer) and doc.trip_id is not None:
            unlock_trip(session, "approval", doc.trip_id, by_type=TRANSFER, by_id=doc.id)
        doc.status = decision
        doc.return_reason = reason if decision == "returned" else ""
        session.flush()
        _audit(
            session, "approval", f"{self.entity}.{decision}", self.entity, doc,
            before={"status": "pending"}, after={"status": decision}, reason=reason,
        )  # fmt: skip


register_approval_handler(TRANSFER, _Handler(Transfer, TRANSFER, "transfer"))
register_approval_handler(ADJUSTMENT, _Handler(Adjustment, ADJUSTMENT, "adjustment"))


# --- Return trips ---------------------------------------------------------------------------


def _check_return_location(session: Session, user: CurrentUser, location_id: int) -> None:
    """Logistics calls this for the yard of a return trip."""
    location = _active_location(session, location_id)
    if location.kind != "yard":
        raise BusinessRuleError("return_location_kind", f"{location.name} is not a yard")
    _require_scope(session, user, location.id)


def _trip_guard(
    session: Session, trip: Trip, action: str, removed_line_ids: frozenset[int], removed_charge_ids: frozenset[int]
) -> None:
    """A return trip with a live transfer cannot be cancelled."""
    if action != "cancel":
        return
    live = session.scalar(select(Transfer.number).where(Transfer.trip_id == trip.id, Transfer.status.not_in(DEAD)))
    if live is not None:
        raise BusinessRuleError("trip_has_transfer", f"Trip {trip.number} has the transfer {live}. Cancel it first")


register_return_location_check(_check_return_location)
register_trip_guard(_trip_guard)
