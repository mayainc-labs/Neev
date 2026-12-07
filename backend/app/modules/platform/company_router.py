"""Endpoints for the company, GST registrations, financial years, periods, and settings.

Routers are thin: check the permission, call the service, commit, return a schema.
"""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import JSONResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.db import get_session
from app.modules.platform import permissions as perm
from app.modules.platform import service
from app.modules.platform.auth import CurrentUser, get_current_user
from app.modules.platform.idempotency import IdempotencyHeader, run_once
from app.modules.platform.models import FinancialYear, GstRegistration
from app.modules.platform.permissions import require_permission
from app.modules.platform.schemas import (
    CompanyIn,
    CompanyOut,
    CostingPoolIn,
    FinancialYearIn,
    FinancialYearOut,
    GstRegistrationIn,
    GstRegistrationOut,
    PeriodOut,
    ReasonIn,
    SettingIn,
)

router = APIRouter()
SessionDep = Annotated[Session, Depends(get_session)]
SignedIn = Annotated[CurrentUser, Depends(get_current_user)]


@router.get("/company", response_model=CompanyOut)
def read_company(_: SignedIn, session: SessionDep) -> CompanyOut:
    company = service.get_company(session)
    if company is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "The company is not set up yet")
    return CompanyOut.model_validate(company)


@router.put("/company", response_model=CompanyOut)
def save_company(
    body: CompanyIn,
    user: Annotated[CurrentUser, Depends(require_permission(perm.COMPANY_EDIT))],
    session: SessionDep,
) -> CompanyOut:
    company = service.save_company(session, user, body.model_dump())
    session.commit()
    return CompanyOut.model_validate(company)


@router.get("/gst-registrations", response_model=list[GstRegistrationOut])
def list_gst_registrations(_: SignedIn, session: SessionDep) -> list[GstRegistrationOut]:
    rows = session.scalars(select(GstRegistration).order_by(GstRegistration.gstin))
    return [GstRegistrationOut.model_validate(r) for r in rows]


@router.post("/gst-registrations", response_model=GstRegistrationOut, status_code=201)
def add_gst_registration(
    body: GstRegistrationIn,
    user: Annotated[CurrentUser, Depends(require_permission(perm.COMPANY_EDIT))],
    session: SessionDep,
    idempotency_key: IdempotencyHeader = None,
) -> GstRegistrationOut | JSONResponse:
    def create() -> GstRegistrationOut:
        reg = service.add_gst_registration(session, user, body.gstin, body.address, body.active_from)
        return GstRegistrationOut.model_validate(reg)

    return run_once(session, user, idempotency_key, "POST /platform/gst-registrations", 201, create)  # type: ignore[return-value]


@router.get("/financial-years", response_model=list[FinancialYearOut])
def list_financial_years(_: SignedIn, session: SessionDep) -> list[FinancialYearOut]:
    rows = session.scalars(select(FinancialYear).order_by(FinancialYear.start_date.desc()))
    return [FinancialYearOut.model_validate(r) for r in rows]


@router.post("/financial-years", response_model=FinancialYearOut, status_code=201)
def create_financial_year(
    body: FinancialYearIn,
    user: Annotated[CurrentUser, Depends(require_permission(perm.PERIOD_MANAGE))],
    session: SessionDep,
    idempotency_key: IdempotencyHeader = None,
) -> FinancialYearOut | JSONResponse:
    def create() -> FinancialYearOut:
        return FinancialYearOut.model_validate(service.create_financial_year(session, user, body.start_year))

    return run_once(session, user, idempotency_key, "POST /platform/financial-years", 201, create)  # type: ignore[return-value]


@router.put("/financial-years/{year_id}/costing-pool", response_model=FinancialYearOut)
def set_costing_pool(
    year_id: int,
    body: CostingPoolIn,
    user: Annotated[CurrentUser, Depends(require_permission(perm.COMPANY_EDIT))],
    session: SessionDep,
) -> FinancialYearOut:
    year = service.set_costing_pool(session, user, year_id, body.costing_pool)
    session.commit()
    return FinancialYearOut.model_validate(year)


@router.post("/periods/{period_id}/close", response_model=PeriodOut)
def close_period(
    period_id: int,
    user: Annotated[CurrentUser, Depends(require_permission(perm.PERIOD_CLOSE))],
    session: SessionDep,
) -> PeriodOut:
    period = service.close_period(session, user, period_id)
    session.commit()
    return PeriodOut.model_validate(period)


@router.post("/periods/{period_id}/reopen", response_model=PeriodOut)
def reopen_period(
    period_id: int,
    body: ReasonIn,
    user: Annotated[CurrentUser, Depends(require_permission(perm.PERIOD_REOPEN))],
    session: SessionDep,
) -> PeriodOut:
    period = service.reopen_period(session, user, period_id, body.reason)
    session.commit()
    return PeriodOut.model_validate(period)


@router.get("/settings", response_model=dict[str, str])
def read_settings(_: SignedIn, session: SessionDep) -> dict[str, str]:
    return service.all_settings(session)


@router.put("/settings/{key}", response_model=dict[str, str])
def save_setting(
    key: str,
    body: SettingIn,
    user: Annotated[CurrentUser, Depends(require_permission(perm.SETTINGS_EDIT))],
    session: SessionDep,
) -> dict[str, str]:
    service.set_setting(session, user, key, body.value)
    session.commit()
    return service.all_settings(session)
