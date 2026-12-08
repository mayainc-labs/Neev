"""Location rules. Every change writes an audit row in the same transaction."""

from collections.abc import Sequence
from typing import Any

from sqlalchemy import delete, select, text
from sqlalchemy.orm import Session

from app.core.errors import BusinessRuleError, NotFoundError
from app.modules.inventory.models import Location, UserLocation
from app.modules.platform import CurrentUser, record_audit, snapshot
from app.posting import StockBalance, TransitLotBalance, stock_balances, transit_lot_balances


def _check_gst(session: Session, kind: str, gst_registration_id: int | None) -> None:
    if gst_registration_id is None:
        return
    if kind != "yard":
        raise BusinessRuleError("gst_only_yard", "Only a yard can have a GST registration")
    found = session.execute(
        text("SELECT 1 FROM plat_gst_registrations WHERE id = :id"), {"id": gst_registration_id}
    ).first()
    if found is None:
        raise NotFoundError("GST registration", gst_registration_id)


def list_locations(session: Session, kind: str | None, active: bool | None) -> Sequence[Location]:
    stmt = select(Location).order_by(Location.code)
    if kind:
        stmt = stmt.where(Location.kind == kind)
    if active is not None:
        stmt = stmt.where(Location.active == active)
    return session.scalars(stmt).all()


def get_location(session: Session, location_id: int) -> Location:
    location = session.get(Location, location_id)
    if location is None:
        raise NotFoundError("Location", location_id)
    return location


def create_location(session: Session, user: CurrentUser, data: dict[str, Any]) -> Location:
    data["code"] = data["code"].upper()
    if session.scalar(select(Location).where(Location.code == data["code"])) is not None:
        raise BusinessRuleError("duplicate_location", f"Location {data['code']} exists already")
    _check_gst(session, data["kind"], data.get("gst_registration_id"))
    location = Location(**data, created_by=user.id)
    session.add(location)
    session.flush()
    record_audit(session, user, "location.create", "location", location.id, after=snapshot(location))
    return location


def update_location(session: Session, user: CurrentUser, location_id: int, changes: dict[str, Any]) -> Location:
    location = get_location(session, location_id)
    if "gst_registration_id" in changes:
        _check_gst(session, location.kind, changes["gst_registration_id"])
    before = snapshot(location)
    for name, value in changes.items():
        setattr(location, name, value)
    session.flush()
    after = snapshot(location)
    if after != before:
        record_audit(session, user, "location.update", "location", location.id, before=before, after=after)
    return location


def user_location_ids(session: Session, user_id: int) -> set[int] | None:
    """The locations of a user. None means all locations."""
    ids = set(session.scalars(select(UserLocation.location_id).where(UserLocation.user_id == user_id)))
    return ids or None


def can_use_location(session: Session, user_id: int, location_id: int) -> bool:
    ids = user_location_ids(session, user_id)
    return ids is None or location_id in ids


def list_stock(session: Session, user: CurrentUser) -> list[StockBalance]:
    return stock_balances(session, user_location_ids(session, user.id))


def list_in_transit_stock(session: Session, user: CurrentUser) -> list[TransitLotBalance]:
    return transit_lot_balances(session, user_location_ids(session, user.id))


def set_user_locations(session: Session, actor: CurrentUser, user_id: int, location_ids: list[int]) -> set[int] | None:
    if session.execute(text("SELECT 1 FROM plat_users WHERE id = :id"), {"id": user_id}).first() is None:
        raise NotFoundError("User", user_id)
    wanted = set(location_ids)
    for location_id in wanted:
        get_location(session, location_id)
    before = user_location_ids(session, user_id)
    session.execute(delete(UserLocation).where(UserLocation.user_id == user_id))
    session.add_all(UserLocation(user_id=user_id, location_id=i) for i in sorted(wanted))
    session.flush()
    after = user_location_ids(session, user_id)
    if after != before:
        record_audit(
            session,
            actor,
            "user.locations",
            "user",
            user_id,
            before={"location_ids": sorted(before) if before else "all"},
            after={"location_ids": sorted(after) if after else "all"},
        )
    return after
