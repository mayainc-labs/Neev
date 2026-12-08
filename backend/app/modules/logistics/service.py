"""Trip rules. Every change writes an audit row in the same transaction."""

import re
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.core.errors import BusinessRuleError, NotFoundError
from app.core.money import money, qty
from app.modules.catalog import Variant
from app.modules.logistics.models import Trip, TripCharge, TripLine
from app.modules.parties import Driver, Party, Vehicle
from app.modules.platform import CurrentUser, next_number, record_audit, snapshot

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


def _check_header(session: Session, data: dict[str, Any]) -> None:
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


def _fill(trip: Trip, data: dict[str, Any], session: Session) -> None:
    """Check the data and set lines and charges on the trip. The header fields are set by the caller."""
    variants = _check_lines(session, data["lines"])
    quantity = sum((line["dispatched_quantity"] for line in data["lines"]), Decimal(0))
    weight = sum(
        (line["dispatched_quantity"] * variants[line["variant_id"]].standard_weight_kg for line in data["lines"]),
        Decimal(0),
    )
    new_charges: list[TripCharge] = []
    for charge in data["charges"]:
        _check_charge(session, charge)
        amount = _charge_amount(charge["basis"], charge["rate"], quantity, weight)
        new_charges.append(TripCharge(**charge, amount=amount))
    trip.lines = [TripLine(line_no=i, **line) for i, line in enumerate(data["lines"], start=1)]
    trip.charges = new_charges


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
    _check_header(session, data)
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
    _check_header(session, data)
    before = _full_snapshot(trip)
    for name in _HEADER_FIELDS:
        setattr(trip, name, data[name])
    # Remove the old rows first, so the line numbers do not clash.
    trip.lines = []
    trip.charges = []
    session.flush()
    _fill(trip, data, session)
    session.flush()
    session.expire(trip)
    trip = get_trip(session, trip_id)
    after = _full_snapshot(trip)
    # The new rows have new ids; compare only what the user can change.
    record_audit(session, user, "trip.update", "trip", trip.id, before=before, after=after)
    return trip


def cancel_trip(session: Session, user: CurrentUser, trip_id: int, reason: str) -> Trip:
    trip = get_trip(session, trip_id, lock=True)
    _require_open(trip)
    # TODO(WP13): refuse the cancel when a goods receipt exists for this trip.
    before = snapshot(trip)
    trip.status = "cancelled"
    trip.cancel_reason = reason.strip()
    session.flush()
    record_audit(
        session, user, "trip.cancel", "trip", trip.id, before=before, after=snapshot(trip), reason=trip.cancel_reason
    )
    return trip
