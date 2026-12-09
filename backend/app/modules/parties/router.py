"""Parties API. Static paths come before /parties/{party_id}."""

from typing import Annotated

from fastapi import APIRouter, Depends, Query
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

from app.core.db import get_session
from app.modules.parties import onboarding_steps as _onboarding_steps  # noqa: F401  register the checklist steps
from app.modules.parties import permissions as perm
from app.modules.parties import service
from app.modules.parties.schemas import (
    BusinessGroupIn,
    BusinessGroupOut,
    DriverIn,
    DriverOut,
    DriverPatch,
    GstinIn,
    GstinOut,
    GstinPatch,
    PartyDetailOut,
    PartyIn,
    PartyKind,
    PartyOut,
    PartyPatch,
    SiteIn,
    SiteOut,
    SitePatch,
    VehicleIn,
    VehicleOut,
    VehiclePatch,
)
from app.modules.platform import CurrentUser, IdempotencyHeader, require_permission, run_once

router = APIRouter(prefix="/parties", tags=["parties"])

SessionDep = Annotated[Session, Depends(get_session)]
Viewer = Annotated[CurrentUser, Depends(require_permission(perm.VIEW))]
Editor = Annotated[CurrentUser, Depends(require_permission(perm.EDIT))]


# --- Business groups ------------------------------------------------------------------------


@router.get("/business-groups", response_model=list[BusinessGroupOut])
def list_groups(_: Viewer, session: SessionDep) -> list[BusinessGroupOut]:
    return [BusinessGroupOut.model_validate(g) for g in service.list_groups(session)]


@router.post("/business-groups", response_model=BusinessGroupOut, status_code=201)
def create_group(body: BusinessGroupIn, user: Editor, session: SessionDep) -> BusinessGroupOut:
    group = service.create_group(session, user, body.name)
    session.commit()
    return BusinessGroupOut.model_validate(group)


# --- Vehicles -------------------------------------------------------------------------------


@router.get("/vehicles", response_model=list[VehicleOut])
def list_vehicles(_: Viewer, session: SessionDep, q: str | None = None, active: bool | None = None) -> list[VehicleOut]:
    return [VehicleOut.model_validate(v) for v in service.list_vehicles(session, q, active)]


@router.post("/vehicles", response_model=VehicleOut, status_code=201)
def create_vehicle(
    body: VehicleIn, user: Editor, session: SessionDep, idempotency_key: IdempotencyHeader = None
) -> VehicleOut | JSONResponse:
    def create() -> VehicleOut:
        return VehicleOut.model_validate(service.create_vehicle(session, user, body.model_dump()))

    return run_once(session, user, idempotency_key, "POST /parties/vehicles", 201, create)  # type: ignore[return-value]


@router.patch("/vehicles/{vehicle_id}", response_model=VehicleOut)
def update_vehicle(vehicle_id: int, body: VehiclePatch, user: Editor, session: SessionDep) -> VehicleOut:
    vehicle = service.update_vehicle(session, user, vehicle_id, body.model_dump(exclude_unset=True))
    session.commit()
    return VehicleOut.model_validate(vehicle)


# --- Drivers --------------------------------------------------------------------------------


@router.get("/drivers", response_model=list[DriverOut])
def list_drivers(_: Viewer, session: SessionDep, q: str | None = None, active: bool | None = None) -> list[DriverOut]:
    return [DriverOut.model_validate(d) for d in service.list_drivers(session, q, active)]


@router.post("/drivers", response_model=DriverOut, status_code=201)
def create_driver(
    body: DriverIn, user: Editor, session: SessionDep, idempotency_key: IdempotencyHeader = None
) -> DriverOut | JSONResponse:
    def create() -> DriverOut:
        return DriverOut.model_validate(service.create_driver(session, user, body.model_dump()))

    return run_once(session, user, idempotency_key, "POST /parties/drivers", 201, create)  # type: ignore[return-value]


@router.patch("/drivers/{driver_id}", response_model=DriverOut)
def update_driver(driver_id: int, body: DriverPatch, user: Editor, session: SessionDep) -> DriverOut:
    driver = service.update_driver(session, user, driver_id, body.model_dump(exclude_unset=True))
    session.commit()
    return DriverOut.model_validate(driver)


# --- GSTINs and sites (by their own id) -----------------------------------------------------


@router.patch("/gstins/{gstin_id}", response_model=GstinOut)
def update_gstin(gstin_id: int, body: GstinPatch, user: Editor, session: SessionDep) -> GstinOut:
    row = service.update_gstin(session, user, gstin_id, body.model_dump(exclude_unset=True))
    session.commit()
    return GstinOut.model_validate(row)


@router.patch("/sites/{site_id}", response_model=SiteOut)
def update_site(site_id: int, body: SitePatch, user: Editor, session: SessionDep) -> SiteOut:
    site = service.update_site(session, user, site_id, body.model_dump(exclude_unset=True))
    session.commit()
    return SiteOut.model_validate(site)


# --- Parties --------------------------------------------------------------------------------


@router.get("", response_model=list[PartyOut])
def list_parties(
    _: Viewer,
    session: SessionDep,
    kind: PartyKind | None = None,
    q: Annotated[str | None, Query(description="Part of the name, phone, or GSTIN")] = None,
    active: bool | None = None,
    limit: Annotated[int, Query(ge=1, le=500)] = 100,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> list[PartyOut]:
    return [PartyOut.model_validate(p) for p in service.list_parties(session, kind, q, active, limit, offset)]


@router.post("", response_model=PartyDetailOut, status_code=201)
def create_party(
    body: PartyIn, user: Editor, session: SessionDep, idempotency_key: IdempotencyHeader = None
) -> PartyDetailOut | JSONResponse:
    def create() -> PartyDetailOut:
        return PartyDetailOut.model_validate(service.create_party(session, user, body.model_dump()))

    return run_once(session, user, idempotency_key, "POST /parties", 201, create)  # type: ignore[return-value]


@router.get("/{party_id}", response_model=PartyDetailOut)
def get_party(party_id: int, _: Viewer, session: SessionDep) -> PartyDetailOut:
    return PartyDetailOut.model_validate(service.get_party(session, party_id))


@router.patch("/{party_id}", response_model=PartyDetailOut)
def update_party(party_id: int, body: PartyPatch, user: Editor, session: SessionDep) -> PartyDetailOut:
    service.update_party(session, user, party_id, body.model_dump(exclude_unset=True))
    session.commit()
    return PartyDetailOut.model_validate(service.get_party(session, party_id))


@router.post("/{party_id}/gstins", response_model=GstinOut, status_code=201)
def add_gstin(party_id: int, body: GstinIn, user: Editor, session: SessionDep) -> GstinOut:
    row = service.add_gstin(session, user, party_id, body.gstin, body.billing_address)
    session.commit()
    return GstinOut.model_validate(row)


@router.post("/{party_id}/sites", response_model=SiteOut, status_code=201)
def add_site(party_id: int, body: SiteIn, user: Editor, session: SessionDep) -> SiteOut:
    site = service.add_site(session, user, party_id, body.model_dump())
    session.commit()
    return SiteOut.model_validate(site)
