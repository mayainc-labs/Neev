"""Party rules. Every change writes an audit row in the same transaction."""

import re
from collections.abc import Sequence
from typing import Any

from sqlalchemy import or_, select
from sqlalchemy.orm import Session, selectinload

from app.core.errors import BusinessRuleError, NotFoundError
from app.core.gstin import gstin_problem
from app.modules.parties.models import BusinessGroup, Driver, Party, PartyGstin, Site, Vehicle
from app.modules.platform import CurrentUser, record_audit, snapshot


def _get[T](session: Session, model: type[T], key: int, what: str) -> T:
    row = session.get(model, key)
    if row is None:
        raise NotFoundError(what, key)
    return row


def _apply(row: object, changes: dict[str, Any]) -> None:
    for name, value in changes.items():
        setattr(row, name, value)


def _audit_change(session: Session, user: CurrentUser, entity: str, row: Any, before: dict[str, Any]) -> None:
    after = snapshot(row)
    if after != before:
        record_audit(session, user, f"{entity}.update", entity, row.id, before=before, after=after)


# --- Business groups ------------------------------------------------------------------------


def list_groups(session: Session) -> Sequence[BusinessGroup]:
    return session.scalars(select(BusinessGroup).order_by(BusinessGroup.name)).all()


def create_group(session: Session, user: CurrentUser, name: str) -> BusinessGroup:
    if session.scalar(select(BusinessGroup).where(BusinessGroup.name.ilike(name.strip()))):
        raise BusinessRuleError("duplicate_group", f"The business group {name} exists already")
    group = BusinessGroup(name=name.strip(), created_by=user.id)
    session.add(group)
    session.flush()
    record_audit(session, user, "business_group.create", "business_group", group.id, after=snapshot(group))
    return group


# --- Parties --------------------------------------------------------------------------------


def _check_party(session: Session, party_id: int | None, data: dict[str, Any]) -> None:
    if data.get("business_group_id") is not None:
        _get(session, BusinessGroup, data["business_group_id"], "Business group")
    if "kinds" in data:
        data["kinds"] = sorted(set(data["kinds"]))
    pan = data.get("pan")
    if pan:
        other = session.scalar(select(Party).where(Party.pan == pan, Party.id != (party_id or 0)))
        if other is not None:
            raise BusinessRuleError("duplicate_pan", f"PAN {pan} belongs to the party {other.legal_name} (#{other.id})")
        if party_id is not None:
            for g in session.scalars(select(PartyGstin).where(PartyGstin.party_id == party_id)):
                if g.gstin[2:12] != pan:
                    raise BusinessRuleError("pan_gstin", f"The PAN does not agree with GSTIN {g.gstin}")


def list_parties(
    session: Session, kind: str | None, q: str | None, active: bool | None, limit: int, offset: int
) -> Sequence[Party]:
    stmt = select(Party).order_by(Party.legal_name).limit(limit).offset(offset)
    if kind:
        stmt = stmt.where(Party.kinds.any(kind))  # type: ignore[arg-type]
    if active is not None:
        stmt = stmt.where(Party.active == active)
    if q:
        like = f"%{q.strip()}%"
        by_gstin = select(PartyGstin.party_id).where(PartyGstin.gstin.ilike(like))
        stmt = stmt.where(
            or_(
                Party.legal_name.ilike(like),
                Party.trade_name.ilike(like),
                Party.phone.ilike(like),
                Party.id.in_(by_gstin),
            )
        )
    return session.scalars(stmt).all()


def get_party(session: Session, party_id: int) -> Party:
    party = session.scalar(
        select(Party).where(Party.id == party_id).options(selectinload(Party.gstins), selectinload(Party.sites))
    )
    if party is None:
        raise NotFoundError("Party", party_id)
    return party


def create_party(session: Session, user: CurrentUser, data: dict[str, Any]) -> Party:
    _check_party(session, None, data)
    party = Party(**data, created_by=user.id)
    session.add(party)
    session.flush()
    record_audit(session, user, "party.create", "party", party.id, after=snapshot(party))
    return get_party(session, party.id)


def update_party(session: Session, user: CurrentUser, party_id: int, changes: dict[str, Any]) -> Party:
    party = get_party(session, party_id)
    _check_party(session, party_id, changes)
    before = snapshot(party)
    _apply(party, changes)
    session.flush()
    _audit_change(session, user, "party", party, before)
    return party


# --- GSTINs and sites -----------------------------------------------------------------------


def add_gstin(session: Session, user: CurrentUser, party_id: int, gstin: str, billing_address: str) -> PartyGstin:
    party = get_party(session, party_id)
    gstin = gstin.strip().upper()
    problem = gstin_problem(gstin)
    if problem:
        raise BusinessRuleError("gstin", problem)
    if party.pan and gstin[2:12] != party.pan:
        raise BusinessRuleError("pan_gstin", f"GSTIN {gstin} does not have the PAN of this party ({party.pan})")
    other = session.scalar(select(PartyGstin).where(PartyGstin.gstin == gstin))
    if other is not None:
        raise BusinessRuleError("duplicate_gstin", f"GSTIN {gstin} belongs to party #{other.party_id}")
    if not party.pan:  # A GSTIN holds the PAN: characters 3 to 12.
        update_party(session, user, party_id, {"pan": gstin[2:12]})
    row = PartyGstin(
        party_id=party_id, gstin=gstin, state_code=gstin[:2], billing_address=billing_address, created_by=user.id
    )
    session.add(row)
    session.flush()
    record_audit(session, user, "party_gstin.create", "party_gstin", row.id, after=snapshot(row))
    return row


def update_gstin(session: Session, user: CurrentUser, gstin_id: int, changes: dict[str, Any]) -> PartyGstin:
    row = _get(session, PartyGstin, gstin_id, "GSTIN")
    before = snapshot(row)
    _apply(row, changes)
    session.flush()
    _audit_change(session, user, "party_gstin", row, before)
    return row


def _check_site_name(session: Session, party_id: int, name: str, site_id: int | None) -> None:
    clash = session.scalar(
        select(Site).where(Site.party_id == party_id, Site.name.ilike(name), Site.id != (site_id or 0))
    )
    if clash is not None:
        raise BusinessRuleError("duplicate_site", f"This party has a site named {name} already")


def add_site(session: Session, user: CurrentUser, party_id: int, data: dict[str, Any]) -> Site:
    party = get_party(session, party_id)
    if "customer" not in party.kinds:
        raise BusinessRuleError("site_needs_customer", "Only a customer has delivery sites")
    _check_site_name(session, party_id, data["name"], None)
    site = Site(party_id=party_id, **data, created_by=user.id)
    session.add(site)
    session.flush()
    record_audit(session, user, "site.create", "site", site.id, after=snapshot(site))
    return site


def update_site(session: Session, user: CurrentUser, site_id: int, changes: dict[str, Any]) -> Site:
    site = _get(session, Site, site_id, "Site")
    if changes.get("name"):
        _check_site_name(session, site.party_id, changes["name"], site_id)
    before = snapshot(site)
    _apply(site, changes)
    session.flush()
    _audit_change(session, user, "site", site, before)
    return site


# --- Vehicles and drivers -------------------------------------------------------------------

_REG = re.compile(r"^[A-Z0-9]{6,11}$")


def normalise_registration(number: str) -> str:
    """'MH 12-AB 1234' gives 'MH12AB1234'."""
    clean = re.sub(r"[\s\-./]", "", number).upper()
    if not _REG.match(clean):
        raise BusinessRuleError("registration_number", f"{number} is not a vehicle registration number")
    return clean


def _check_owner(session: Session, owner_id: int | None) -> None:
    if owner_id is not None:
        _get(session, Party, owner_id, "Party")


def list_vehicles(session: Session, q: str | None, active: bool | None) -> Sequence[Vehicle]:
    stmt = select(Vehicle).order_by(Vehicle.registration_number)
    if q:
        stmt = stmt.where(Vehicle.registration_number.ilike(f"%{re.sub(r'[^A-Za-z0-9]', '', q)}%"))
    if active is not None:
        stmt = stmt.where(Vehicle.active == active)
    return session.scalars(stmt).all()


def create_vehicle(session: Session, user: CurrentUser, data: dict[str, Any]) -> Vehicle:
    data["registration_number"] = normalise_registration(data["registration_number"])
    if session.scalar(select(Vehicle).where(Vehicle.registration_number == data["registration_number"])):
        raise BusinessRuleError("duplicate_vehicle", f"Vehicle {data['registration_number']} exists already")
    _check_owner(session, data.get("owner_party_id"))
    vehicle = Vehicle(**data, created_by=user.id)
    session.add(vehicle)
    session.flush()
    record_audit(session, user, "vehicle.create", "vehicle", vehicle.id, after=snapshot(vehicle))
    return vehicle


def update_vehicle(session: Session, user: CurrentUser, vehicle_id: int, changes: dict[str, Any]) -> Vehicle:
    vehicle = _get(session, Vehicle, vehicle_id, "Vehicle")
    if "owner_party_id" in changes:
        _check_owner(session, changes["owner_party_id"])
    before = snapshot(vehicle)
    _apply(vehicle, changes)
    session.flush()
    _audit_change(session, user, "vehicle", vehicle, before)
    return vehicle


def list_drivers(session: Session, q: str | None, active: bool | None) -> Sequence[Driver]:
    stmt = select(Driver).order_by(Driver.name)
    if q:
        stmt = stmt.where(or_(Driver.name.ilike(f"%{q}%"), Driver.phone.ilike(f"%{q}%")))
    if active is not None:
        stmt = stmt.where(Driver.active == active)
    return session.scalars(stmt).all()


def _check_licence(session: Session, licence: str, driver_id: int | None) -> str:
    licence = re.sub(r"[\s\-]", "", licence).upper()
    if licence:
        clash = session.scalar(select(Driver).where(Driver.licence_number == licence, Driver.id != (driver_id or 0)))
        if clash is not None:
            raise BusinessRuleError("duplicate_licence", f"Licence {licence} belongs to {clash.name}")
    return licence


def create_driver(session: Session, user: CurrentUser, data: dict[str, Any]) -> Driver:
    data["licence_number"] = _check_licence(session, data.get("licence_number", ""), None)
    driver = Driver(**data, created_by=user.id)
    session.add(driver)
    session.flush()
    record_audit(session, user, "driver.create", "driver", driver.id, after=snapshot(driver))
    return driver


def update_driver(session: Session, user: CurrentUser, driver_id: int, changes: dict[str, Any]) -> Driver:
    driver = _get(session, Driver, driver_id, "Driver")
    if changes.get("licence_number") is not None:
        changes["licence_number"] = _check_licence(session, changes["licence_number"], driver_id)
    before = snapshot(driver)
    _apply(driver, changes)
    session.flush()
    _audit_change(session, user, "driver", driver, before)
    return driver
