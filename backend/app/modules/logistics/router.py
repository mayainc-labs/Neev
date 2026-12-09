"""Logistics API. Static paths come before /trips/{trip_id}."""

from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, Query
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

from app.core.db import get_session
from app.modules.logistics import onboarding_steps as _onboarding_steps  # noqa: F401  register the checklist steps
from app.modules.logistics import permissions as perm
from app.modules.logistics import service
from app.modules.logistics.constants import TripKind, TripStatus
from app.modules.logistics.models import Trip
from app.modules.logistics.schemas import (
    TripCancelIn,
    TripChargeOut,
    TripIn,
    TripLineOut,
    TripListOut,
    TripOut,
    TripRefOut,
)
from app.modules.platform import CurrentUser, IdempotencyHeader, require_permission, run_once

router = APIRouter(prefix="/logistics", tags=["logistics"])

SessionDep = Annotated[Session, Depends(get_session)]
Viewer = Annotated[CurrentUser, Depends(require_permission(perm.VIEW))]
Editor = Annotated[CurrentUser, Depends(require_permission(perm.TRIPS_EDIT))]


def _out(session: Session, trip: Trip) -> TripOut:
    t = service.totals(session, trip)
    head = TripListOut.model_validate(trip)
    return TripOut(
        **head.model_dump(),
        vehicle_id=trip.vehicle_id,
        driver_id=trip.driver_id,
        eway_bill_number=trip.eway_bill_number,
        eway_bill_valid_until=trip.eway_bill_valid_until,
        cancel_reason=trip.cancel_reason,
        locked_by_type=trip.locked_by_type,
        locked_by_id=trip.locked_by_id,
        notes=trip.notes,
        return_reason=trip.return_reason,
        return_trips=[TripRefOut.model_validate(x) for x in service.return_trips_of(session, trip.id)],
        lines=[TripLineOut.model_validate(x) for x in trip.lines],
        charges=[TripChargeOut.model_validate(x) for x in trip.charges],
        total_quantity=t.quantity,
        total_weight_kg=t.weight_kg,
        total_charges=t.charges,
    )


@router.get("/trips", response_model=list[TripListOut])
def list_trips(
    _: Viewer,
    session: SessionDep,
    kind: TripKind | None = None,
    status: TripStatus | None = None,
    transporter_party_id: int | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
    limit: Annotated[int, Query(ge=1, le=500)] = 100,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> list[TripListOut]:
    rows = service.list_trips(session, kind, status, transporter_party_id, date_from, date_to, limit, offset)
    return [TripListOut.model_validate(t) for t in rows]


@router.post("/trips", response_model=TripOut, status_code=201)
def create_trip(
    body: TripIn, user: Editor, session: SessionDep, idempotency_key: IdempotencyHeader = None
) -> TripOut | JSONResponse:
    def create() -> TripOut:
        return _out(session, service.create_trip(session, user, body.model_dump()))

    return run_once(session, user, idempotency_key, "POST /logistics/trips", 201, create)  # type: ignore[return-value]


@router.get("/trips/{trip_id}", response_model=TripOut)
def get_trip(trip_id: int, _: Viewer, session: SessionDep) -> TripOut:
    return _out(session, service.get_trip(session, trip_id))


@router.put("/trips/{trip_id}", response_model=TripOut)
def update_trip(trip_id: int, body: TripIn, user: Editor, session: SessionDep) -> TripOut:
    trip = service.update_trip(session, user, trip_id, body.model_dump())
    out = _out(session, trip)
    session.commit()
    return out


@router.post("/trips/{trip_id}/cancel", response_model=TripOut)
def cancel_trip(trip_id: int, body: TripCancelIn, user: Editor, session: SessionDep) -> TripOut:
    trip = service.cancel_trip(session, user, trip_id, body.reason)
    out = _out(session, trip)
    session.commit()
    return out
