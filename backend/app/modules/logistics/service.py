"""Trip rules. Every change writes an audit row in the same transaction."""

import re
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from typing import Any, Protocol

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.core.errors import BusinessRuleError, NotFoundError
from app.core.money import money, qty
from app.modules.catalog import Variant
from app.modules.logistics.constants import RETURNABLE_KINDS
from app.modules.logistics.models import Trip, TripCharge, TripLine
from app.modules.parties import Driver, Party, Vehicle
from app.modules.platform import CurrentUser, next_number, record_audit, snapshot

Actor = CurrentUser | str  # an approval decision runs as the label "approval"

_REG = re.compile(r"^[A-Z0-9]{6,11}$")

# The party kind that each charge kind needs for its payee. Other kinds accept any active party.
_PAYEE_KIND = {"freight": "transporter", "unloading_labour": "labour_contractor"}


@dataclass(frozen=True)
class Totals:
    quantity: Decimal
    weight_kg: Decimal
    charges: Decimal


def _normalise_registration(number: str) -> str:
    clean = re.sub(r"[\s\-./]", "", number).upper()
    if not _REG.match(clean):
        raise BusinessRuleError("vehicle_number", f"{number} is not a vehicle registration number")
    return clean


def _full_snapshot(trip: Trip) -> dict[str, Any]:
    data = snapshot(trip)
    data["lines"] = [snapshot(line) for line in trip.lines]
    data["charges"] = [snapshot(charge) for charge in trip.charges]
    return data


def _active_party(session: Session, party_id: int, what: str) -> Party:
    party = session.get(Party, party_id)
    if party is None:
        raise NotFoundError("Party", party_id)
    if not party.active:
        raise BusinessRuleError("party_inactive", f"The {what} {party.legal_name} is not active")
    return party


def _check_header(session: Session, user: CurrentUser, data: dict[str, Any]) -> None:
    if data["kind"] == "outbound":
        raise BusinessRuleError("trip_kind", "Outbound trips are not available yet. They start in Phase 3")
    transporter_id = data.get("transporter_party_id")
    if transporter_id is not None:
        party = _active_party(session, transporter_id, "transporter")
        if "transporter" not in party.kinds:
            raise BusinessRuleError("transporter_kind", f"{party.legal_name} is not a transporter")
    vehicle_id = data.get("vehicle_id")
    if vehicle_id is not None:
        vehicle = session.get(Vehicle, vehicle_id)
        if vehicle is None:
            raise NotFoundError("Vehicle", vehicle_id)
        if not vehicle.active:
            raise BusinessRuleError("vehicle_inactive", f"Vehicle {vehicle.registration_number} is not active")
        if transporter_id is not None and vehicle.owner_party_id != transporter_id:
            raise BusinessRuleError(
                "vehicle_transporter", f"Vehicle {vehicle.registration_number} does not belong to this transporter"
            )
        data["vehicle_number"] = vehicle.registration_number
    elif data.get("vehicle_number"):
        data["vehicle_number"] = _normalise_registration(data["vehicle_number"])
    driver_id = data.get("driver_id")
    if driver_id is not None:
        driver = session.get(Driver, driver_id)
        if driver is None:
            raise NotFoundError("Driver", driver_id)
        if not driver.active:
            raise BusinessRuleError("driver_inactive", f"Driver {driver.name} is not active")
    valid_until: date | None = data.get("eway_bill_valid_until")
    if valid_until is not None and valid_until < data["dispatch_date"]:
        raise BusinessRuleError("eway_dates", "The e-way bill validity date is before the dispatch date")
    _check_return_header(session, user, data)


# --- Return trips ---------------------------------------------------------------------------


class ReturnLocationCheck(Protocol):
    """A check that the inventory module registers: the location must be an active yard in the user's scope.

    Logistics does not import inventory (inventory imports logistics), so the check comes in this way.
    """

    def __call__(self, session: Session, user: CurrentUser, location_id: int) -> None: ...


_RETURN_LOCATION_CHECKS: list[ReturnLocationCheck] = []


def register_return_location_check(check: ReturnLocationCheck) -> None:
    if check not in _RETURN_LOCATION_CHECKS:
        _RETURN_LOCATION_CHECKS.append(check)


def _check_return_header(session: Session, user: CurrentUser, data: dict[str, Any]) -> None:
    if data["kind"] != "return":
        if data.get("return_of_trip_id") is not None or data.get("return_location_id") is not None:
            raise BusinessRuleError("return_fields", "Only a return trip has a first trip and a return yard")
        if (data.get("return_reason") or "").strip():
            raise BusinessRuleError("return_fields", "Only a return trip has a return reason")
        data["return_of_trip_id"] = None
        data["return_location_id"] = None
        data["return_reason"] = ""
        return
    first_id = data.get("return_of_trip_id")
    if first_id is None:
        raise BusinessRuleError("return_of_trip", "A return trip needs the trip that took the load")
    first = session.get(Trip, first_id)
    if first is None:
        raise NotFoundError("Trip", first_id)
    if first.kind not in RETURNABLE_KINDS:
        raise BusinessRuleError(
            "return_of_trip_kind", f"Trip {first.number} did not take a load to a customer. Choose a direct trip"
        )
    if first.status == "cancelled":
        raise BusinessRuleError("return_of_trip_cancelled", f"Trip {first.number} is cancelled")
    if data["dispatch_date"] < first.dispatch_date:
        raise BusinessRuleError("return_date", f"The return date is before the date of trip {first.number}")
    location_id = data.get("return_location_id")
    if location_id is None:
        raise BusinessRuleError("return_location", "Choose the yard that gets the load back")
    for check in _RETURN_LOCATION_CHECKS:
        check(session, user, location_id)
    reason = (data.get("return_reason") or "").strip()
    if len(reason) < 5:
        raise BusinessRuleError("return_reason", "Give the reason for the return (at least 5 characters)")
    data["return_reason"] = reason


def _check_return_lines(session: Session, data: dict[str, Any], trip_id: int | None) -> None:
    """Each item must be on the first trip. The return quantity of an item must not be more than the
    first trip carried, less what other return trips of the same first trip bring back."""
    if data["kind"] != "return":
        return
    first = get_trip(session, data["return_of_trip_id"])
    sent: dict[int, Decimal] = {}
    for line in first.lines:
        sent[line.variant_id] = sent.get(line.variant_id, Decimal(0)) + line.dispatched_quantity
    others = session.scalars(
        select(Trip)
        .where(Trip.return_of_trip_id == first.id, Trip.status != "cancelled")
        .options(selectinload(Trip.lines))
    ).all()
    for other in others:
        if other.id == trip_id:
            continue
        for line in other.lines:
            sent[line.variant_id] = sent.get(line.variant_id, Decimal(0)) - line.dispatched_quantity
    asked: dict[int, Decimal] = {}
    for line in data["lines"]:
        asked[line["variant_id"]] = asked.get(line["variant_id"], Decimal(0)) + line["dispatched_quantity"]
    for variant_id, quantity in asked.items():
        variant = session.get(Variant, variant_id)
        name = variant.name if variant else f"Item {variant_id}"
        if variant_id not in sent:
            raise BusinessRuleError("return_item", f"{name} was not on trip {first.number}")
        left = max(sent[variant_id], Decimal(0))
        if quantity > left:
            raise BusinessRuleError(
                "return_quantity",
                f"{name}: the return is {qty(quantity)}, but only {qty(left)} of trip {first.number} can come back",
            )


def return_trips_of(session: Session, trip_id: int) -> Sequence[Trip]:
    """The return trips that bring back a load of this trip, cancelled ones too."""
    return session.scalars(select(Trip).where(Trip.return_of_trip_id == trip_id).order_by(Trip.id)).all()


def _check_lines(session: Session, lines: list[dict[str, Any]]) -> dict[int, Variant]:
    if not lines:
        raise BusinessRuleError("no_lines", "A trip needs at least one line")
    variants: dict[int, Variant] = {}
    for line in lines:
        variant = session.get(Variant, line["variant_id"])
        if variant is None:
            raise NotFoundError("Variant", line["variant_id"])
        if not variant.active:
            raise BusinessRuleError("variant_inactive", f"Item {variant.name} is not active")
        variants[variant.id] = variant
    # One truck carries only one AAC brand (scope 4.2). AAC and BJM can share a truck.
    aac_brands = {v.brand_id for v in variants.values() if v.kind == "aac"}
    if len(aac_brands) > 1:
        raise BusinessRuleError("one_aac_brand", "One truck can carry only one AAC brand")
    return variants


def _charge_amount(basis: str, rate: Decimal, quantity: Decimal, weight_kg: Decimal) -> Decimal:
    if basis == "per_unit":
        return money(rate * quantity)
    if basis == "per_kg":
        return money(rate * weight_kg)
    return money(rate)  # per_trip: the rate is the typed trip amount


def _check_charge(session: Session, charge: dict[str, Any]) -> None:
    payee = _active_party(session, charge["payee_party_id"], "payee")
    needed = _PAYEE_KIND.get(charge["charge_kind"])
    if needed is not None and needed not in payee.kinds:
        raise BusinessRuleError(
            "payee_kind", f"The payee of a {charge['charge_kind']} charge must be a {needed}; {payee.legal_name} is not"
        )
    reason = charge.get("allocation_reason", "").strip()
    if charge["allocation_method"] == "manual":
        if len(reason) < 5:
            raise BusinessRuleError("allocation_reason", "A manual allocation needs a reason (at least 5 characters)")
    elif reason:
        raise BusinessRuleError("allocation_reason", "Only a manual allocation has a reason")
    charge["allocation_reason"] = reason


def _line_numbers(lines: list[dict[str, Any]]) -> list[int]:
    """The number of each input line: the given number, or the next free number after the highest given."""
    given = [line["line_no"] for line in lines if line.get("line_no") is not None]
    if len(set(given)) != len(given):
        raise BusinessRuleError("line_no", "Two lines have the same line number")
    next_free = max(given, default=0)
    numbers = []
    for line in lines:
        if line.get("line_no") is None:
            next_free += 1
            numbers.append(next_free)
        else:
            numbers.append(line["line_no"])
    return numbers


def _fill(trip: Trip, data: dict[str, Any], session: Session) -> tuple[set[int], set[int]]:
    """Check the data and set lines and charges on the trip. The header fields are set by the caller.

    Rows are updated in place, so their ids stay: a line is matched by its number, a charge by its id.
    Return the ids of the lines and the charges that the data removes.
    """
    variants = _check_lines(session, data["lines"])
    numbers = _line_numbers(data["lines"])
    quantity = sum((line["dispatched_quantity"] for line in data["lines"]), Decimal(0))
    weight = sum(
        (line["dispatched_quantity"] * variants[line["variant_id"]].standard_weight_kg for line in data["lines"]),
        Decimal(0),
    )
    old_lines = {line.line_no: line for line in trip.lines}
    old_charges = {charge.id: charge for charge in trip.charges}
    given_ids = [c["id"] for c in data["charges"] if c.get("id") is not None]
    if len(set(given_ids)) != len(given_ids):
        raise BusinessRuleError("charge_id", "Two charges have the same id")
    for charge_id in given_ids:
        if charge_id not in old_charges:
            raise NotFoundError("Charge of this trip", charge_id)

    removed_lines = {line.id for no, line in old_lines.items() if no not in numbers}
    removed_charges = {cid for cid in old_charges if cid not in given_ids}
    for charge in data["charges"]:
        _check_charge(session, charge)

    for number, line in zip(numbers, data["lines"], strict=True):
        existing = old_lines.get(number)
        if existing is None:
            trip.lines.append(
                TripLine(line_no=number, variant_id=line["variant_id"], dispatched_quantity=line["dispatched_quantity"])
            )
        else:
            existing.variant_id = line["variant_id"]
            existing.dispatched_quantity = line["dispatched_quantity"]
    for line in [x for x in trip.lines if x.id in removed_lines]:
        trip.lines.remove(line)

    for charge in data["charges"]:
        values = {k: v for k, v in charge.items() if k != "id"}
        amount = _charge_amount(values["basis"], values["rate"], quantity, weight)
        if charge.get("id") is None:
            trip.charges.append(TripCharge(**values, amount=amount))
        else:
            row = old_charges[charge["id"]]
            for name, value in values.items():
                setattr(row, name, value)
            row.amount = amount
    for charge_row in [x for x in trip.charges if x.id in removed_charges]:
        trip.charges.remove(charge_row)
    trip.lines.sort(key=lambda x: x.line_no)
    return removed_lines, removed_charges


_HEADER_FIELDS = (
    "kind",
    "transporter_party_id",
    "vehicle_id",
    "vehicle_number",
    "driver_id",
    "driver_name",
    "dispatch_date",
    "eway_bill_number",
    "eway_bill_valid_until",
    "notes",
    "return_of_trip_id",
    "return_location_id",
    "return_reason",
)


def get_trip(session: Session, trip_id: int, *, lock: bool = False) -> Trip:
    """Read a trip with its lines and charges. `lock` holds the trip row until the end of the transaction."""
    stmt = select(Trip).where(Trip.id == trip_id).options(selectinload(Trip.lines), selectinload(Trip.charges))
    if lock:
        stmt = stmt.with_for_update(of=Trip).execution_options(populate_existing=True)
    trip = session.scalar(stmt)
    if trip is None:
        raise NotFoundError("Trip", trip_id)
    return trip


def totals(session: Session, trip: Trip) -> Totals:
    weights = {
        v.id: v.standard_weight_kg
        for v in session.scalars(select(Variant).where(Variant.id.in_([line.variant_id for line in trip.lines])))
    }
    return Totals(
        quantity=qty(sum((line.dispatched_quantity for line in trip.lines), Decimal(0))),
        weight_kg=qty(sum((line.dispatched_quantity * weights[line.variant_id] for line in trip.lines), Decimal(0))),
        charges=sum((c.amount for c in trip.charges), Decimal(0)),
    )


def list_trips(
    session: Session,
    kind: str | None,
    status: str | None,
    transporter_party_id: int | None,
    date_from: date | None,
    date_to: date | None,
    limit: int,
    offset: int,
) -> Sequence[Trip]:
    stmt = select(Trip).order_by(Trip.dispatch_date.desc(), Trip.id.desc()).limit(limit).offset(offset)
    if kind:
        stmt = stmt.where(Trip.kind == kind)
    if status:
        stmt = stmt.where(Trip.status == status)
    if transporter_party_id is not None:
        stmt = stmt.where(Trip.transporter_party_id == transporter_party_id)
    if date_from:
        stmt = stmt.where(Trip.dispatch_date >= date_from)
    if date_to:
        stmt = stmt.where(Trip.dispatch_date <= date_to)
    return session.scalars(stmt).all()


def create_trip(session: Session, user: CurrentUser, data: dict[str, Any]) -> Trip:
    _check_header(session, user, data)
    _check_return_lines(session, data, None)
    trip = Trip(
        number=next_number(session, "trip", data["dispatch_date"]),
        created_by=user.id,
        **{name: data[name] for name in _HEADER_FIELDS},
    )
    _fill(trip, data, session)
    session.add(trip)
    session.flush()
    record_audit(session, user, "trip.create", "trip", trip.id, after=_full_snapshot(trip))
    session.expire(trip)  # read the stored values back (scale of the numbers)
    return get_trip(session, trip.id)


def _require_open(trip: Trip) -> None:
    if trip.status != "open":
        raise BusinessRuleError("trip_not_open", f"Trip {trip.number} is {trip.status}. Only an open trip can change")


def update_trip(session: Session, user: CurrentUser, trip_id: int, data: dict[str, Any]) -> Trip:
    trip = get_trip(session, trip_id, lock=True)
    _require_open(trip)
    if data["kind"] != trip.kind and "return" in (data["kind"], trip.kind):
        raise BusinessRuleError("trip_kind_change", "A return trip cannot change to another kind, or back")
    _check_header(session, user, data)
    _check_return_lines(session, data, trip.id)
    # The guards run before any change, so a refusal leaves the trip as it was.
    numbers = _line_numbers(data["lines"])
    given_ids = {c["id"] for c in data["charges"] if c.get("id") is not None}
    removed_lines = frozenset(line.id for line in trip.lines if line.line_no not in numbers)
    removed_charges = frozenset(c.id for c in trip.charges if c.id not in given_ids)
    for guard in _GUARDS:
        guard(session, trip, "update", removed_lines, removed_charges)
    before = _full_snapshot(trip)
    for name in _HEADER_FIELDS:
        setattr(trip, name, data[name])
    _fill(trip, data, session)
    session.flush()
    session.expire(trip)
    trip = get_trip(session, trip_id)
    record_audit(session, user, "trip.update", "trip", trip.id, before=before, after=_full_snapshot(trip))
    return trip


def cancel_trip(session: Session, user: CurrentUser, trip_id: int, reason: str) -> Trip:
    trip = get_trip(session, trip_id, lock=True)
    _require_open(trip)
    for guard in _GUARDS:  # for example, purchasing refuses while a goods receipt uses the trip
        guard(session, trip, "cancel", frozenset(), frozenset())
    before = snapshot(trip)
    trip.status = "cancelled"
    trip.cancel_reason = reason.strip()
    session.flush()
    record_audit(
        session, user, "trip.cancel", "trip", trip.id, before=before, after=snapshot(trip), reason=trip.cancel_reason
    )
    return trip


# --- Lock and guards ------------------------------------------------------------------------


class TripGuard(Protocol):
    """A check that another module registers. It raises BusinessRuleError to refuse the action.

    `action` is "update" or "cancel". For an update, the ids of the lines and of the charges that
    the update removes are given. The trip row is locked when a guard runs.
    """

    def __call__(
        self,
        session: Session,
        trip: Trip,
        action: str,
        removed_line_ids: frozenset[int],
        removed_charge_ids: frozenset[int],
    ) -> None: ...


_GUARDS: list[TripGuard] = []


def register_trip_guard(guard: TripGuard) -> None:
    if guard not in _GUARDS:
        _GUARDS.append(guard)


def lock_trip(session: Session, actor: Actor, trip_id: int, *, by_type: str, by_id: int) -> Trip:
    """An open trip becomes `locked` by one document. Nobody can edit or cancel it until that document unlocks it."""
    trip = get_trip(session, trip_id, lock=True)
    if trip.status != "open":
        raise BusinessRuleError("trip_not_open", f"Trip {trip.number} is {trip.status}. Only an open trip is locked")
    before = snapshot(trip)
    trip.status = "locked"
    trip.locked_by_type = by_type
    trip.locked_by_id = by_id
    session.flush()
    record_audit(session, actor, "trip.lock", "trip", trip.id, before=before, after=snapshot(trip))
    return trip


def unlock_trip(session: Session, actor: Actor, trip_id: int, *, by_type: str, by_id: int) -> Trip:
    """Only the document that locked the trip can unlock it."""
    trip = get_trip(session, trip_id, lock=True)
    if trip.status != "locked" or trip.locked_by_type != by_type or trip.locked_by_id != by_id:
        raise BusinessRuleError("trip_not_locked", f"Trip {trip.number} is not locked by this document")
    before = snapshot(trip)
    trip.status = "open"
    trip.locked_by_type = None
    trip.locked_by_id = None
    session.flush()
    record_audit(session, actor, "trip.unlock", "trip", trip.id, before=before, after=snapshot(trip))
    return trip
