"""Inventory API: locations and the location scope of users."""

from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.db import get_session
from app.modules.inventory import permissions as perm
from app.modules.inventory import service
from app.modules.inventory.schemas import (
    LocationIn,
    LocationKind,
    LocationOut,
    LocationPatch,
    UserLocationsIn,
    UserLocationsOut,
)
from app.modules.platform import CurrentUser, get_current_user, require_permission

router = APIRouter(prefix="/inventory", tags=["inventory"])

SessionDep = Annotated[Session, Depends(get_session)]
Reader = Annotated[CurrentUser, Depends(get_current_user)]
Editor = Annotated[CurrentUser, Depends(require_permission(perm.LOCATIONS_EDIT))]
UserManager = Annotated[CurrentUser, Depends(require_permission("platform.users.manage"))]


def _scope(user_id: int, ids: set[int] | None) -> UserLocationsOut:
    return UserLocationsOut(user_id=user_id, all_locations=ids is None, location_ids=sorted(ids or []))


@router.get("/locations", response_model=list[LocationOut])
def list_locations(
    _: Reader, session: SessionDep, kind: LocationKind | None = None, active: bool | None = None
) -> list[LocationOut]:
    return [LocationOut.model_validate(loc) for loc in service.list_locations(session, kind, active)]


@router.post("/locations", response_model=LocationOut, status_code=201)
def create_location(body: LocationIn, user: Editor, session: SessionDep) -> LocationOut:
    location = service.create_location(session, user, body.model_dump())
    session.commit()
    return LocationOut.model_validate(location)


@router.patch("/locations/{location_id}", response_model=LocationOut)
def update_location(location_id: int, body: LocationPatch, user: Editor, session: SessionDep) -> LocationOut:
    location = service.update_location(session, user, location_id, body.model_dump(exclude_unset=True))
    session.commit()
    return LocationOut.model_validate(location)


@router.get("/my-locations", response_model=UserLocationsOut)
def my_locations(user: Reader, session: SessionDep) -> UserLocationsOut:
    return _scope(user.id, service.user_location_ids(session, user.id))


@router.get("/users/{user_id}/locations", response_model=UserLocationsOut)
def user_locations(user_id: int, _: UserManager, session: SessionDep) -> UserLocationsOut:
    return _scope(user_id, service.user_location_ids(session, user_id))


@router.put("/users/{user_id}/locations", response_model=UserLocationsOut)
def set_user_locations(
    user_id: int, body: UserLocationsIn, actor: UserManager, session: SessionDep
) -> UserLocationsOut:
    ids = service.set_user_locations(session, actor, user_id, body.location_ids)
    session.commit()
    return _scope(user_id, ids)
