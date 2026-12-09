"""Inventory API: locations and the location scope of users."""

from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

from app.core.db import get_session
from app.modules.inventory import documents, service
from app.modules.inventory import onboarding_steps as _onboarding_steps  # noqa: F401  register the checklist steps
from app.modules.inventory import permissions as perm
from app.modules.inventory.schemas import (
    AdjustmentIn,
    AdjustmentOut,
    CancelIn,
    DocumentStatus,
    LocationIn,
    LocationKind,
    LocationOut,
    LocationPatch,
    StockBalanceOut,
    TransferIn,
    TransferOut,
    TransitLotBalanceOut,
    UserLocationsIn,
    UserLocationsOut,
)
from app.modules.platform import CurrentUser, IdempotencyHeader, get_current_user, require_permission, run_once

router = APIRouter(prefix="/inventory", tags=["inventory"])

SessionDep = Annotated[Session, Depends(get_session)]
Reader = Annotated[CurrentUser, Depends(get_current_user)]
Editor = Annotated[CurrentUser, Depends(require_permission(perm.LOCATIONS_EDIT))]
DocViewer = Annotated[CurrentUser, Depends(require_permission(perm.VIEW))]
TransferEditor = Annotated[CurrentUser, Depends(require_permission(perm.TRANSFERS_EDIT))]
AdjustmentEditor = Annotated[CurrentUser, Depends(require_permission(perm.ADJUSTMENTS_EDIT))]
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


@router.get("/stock", response_model=list[StockBalanceOut])
def list_stock(user: DocViewer, session: SessionDep) -> list[StockBalanceOut]:
    return [StockBalanceOut.model_validate(row.__dict__) for row in service.list_stock(session, user)]


@router.get("/stock/in-transit", response_model=list[TransitLotBalanceOut])
def list_in_transit_stock(user: DocViewer, session: SessionDep) -> list[TransitLotBalanceOut]:
    return [TransitLotBalanceOut.model_validate(row.__dict__) for row in service.list_in_transit_stock(session, user)]


# --- Transfers ------------------------------------------------------------------------------


@router.get("/transfers", response_model=list[TransferOut])
def list_transfers(
    user: DocViewer,
    session: SessionDep,
    status: DocumentStatus | None = None,
    location_id: int | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
) -> list[TransferOut]:
    rows = documents.list_transfers(session, user, status, location_id, date_from, date_to)
    return [TransferOut.model_validate(t) for t in rows]


@router.post("/transfers", response_model=TransferOut, status_code=201)
def create_transfer(
    body: TransferIn, user: TransferEditor, session: SessionDep, idempotency_key: IdempotencyHeader = None
) -> TransferOut | JSONResponse:
    def create() -> TransferOut:
        return TransferOut.model_validate(documents.create_transfer(session, user, body.model_dump()))

    return run_once(session, user, idempotency_key, "POST /inventory/transfers", 201, create)  # type: ignore[return-value]


@router.get("/transfers/{transfer_id}", response_model=TransferOut)
def get_transfer(transfer_id: int, user: DocViewer, session: SessionDep) -> TransferOut:
    return TransferOut.model_validate(documents.get_transfer(session, user, transfer_id))


@router.put("/transfers/{transfer_id}", response_model=TransferOut)
def update_transfer(transfer_id: int, body: TransferIn, user: TransferEditor, session: SessionDep) -> TransferOut:
    transfer = documents.update_transfer(session, user, transfer_id, body.model_dump())
    out = TransferOut.model_validate(transfer)
    session.commit()
    return out


@router.post("/transfers/{transfer_id}/submit", response_model=TransferOut)
def submit_transfer(transfer_id: int, user: TransferEditor, session: SessionDep) -> TransferOut:
    out = TransferOut.model_validate(documents.submit_transfer(session, user, transfer_id))
    session.commit()
    return out


@router.post("/transfers/{transfer_id}/cancel", response_model=TransferOut)
def cancel_transfer(transfer_id: int, body: CancelIn, user: TransferEditor, session: SessionDep) -> TransferOut:
    out = TransferOut.model_validate(documents.cancel_transfer(session, user, transfer_id, body.reason))
    session.commit()
    return out


# --- Adjustments ----------------------------------------------------------------------------


@router.get("/adjustments", response_model=list[AdjustmentOut])
def list_adjustments(
    user: DocViewer,
    session: SessionDep,
    status: DocumentStatus | None = None,
    location_id: int | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
) -> list[AdjustmentOut]:
    rows = documents.list_adjustments(session, user, status, location_id, date_from, date_to)
    return [AdjustmentOut.model_validate(a) for a in rows]


@router.post("/adjustments", response_model=AdjustmentOut, status_code=201)
def create_adjustment(
    body: AdjustmentIn, user: AdjustmentEditor, session: SessionDep, idempotency_key: IdempotencyHeader = None
) -> AdjustmentOut | JSONResponse:
    def create() -> AdjustmentOut:
        return AdjustmentOut.model_validate(documents.create_adjustment(session, user, body.model_dump()))

    return run_once(session, user, idempotency_key, "POST /inventory/adjustments", 201, create)  # type: ignore[return-value]


@router.get("/adjustments/{adjustment_id}", response_model=AdjustmentOut)
def get_adjustment(adjustment_id: int, user: DocViewer, session: SessionDep) -> AdjustmentOut:
    return AdjustmentOut.model_validate(documents.get_adjustment(session, user, adjustment_id))


@router.put("/adjustments/{adjustment_id}", response_model=AdjustmentOut)
def update_adjustment(
    adjustment_id: int, body: AdjustmentIn, user: AdjustmentEditor, session: SessionDep
) -> AdjustmentOut:
    adjustment = documents.update_adjustment(session, user, adjustment_id, body.model_dump())
    out = AdjustmentOut.model_validate(adjustment)
    session.commit()
    return out


@router.post("/adjustments/{adjustment_id}/submit", response_model=AdjustmentOut)
def submit_adjustment(adjustment_id: int, user: AdjustmentEditor, session: SessionDep) -> AdjustmentOut:
    out = AdjustmentOut.model_validate(documents.submit_adjustment(session, user, adjustment_id))
    session.commit()
    return out


@router.post("/adjustments/{adjustment_id}/cancel", response_model=AdjustmentOut)
def cancel_adjustment(adjustment_id: int, body: CancelIn, user: AdjustmentEditor, session: SessionDep) -> AdjustmentOut:
    out = AdjustmentOut.model_validate(documents.cancel_adjustment(session, user, adjustment_id, body.reason))
    session.commit()
    return out
