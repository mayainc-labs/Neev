from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class MeOut(BaseModel):
    id: int
    email: str
    full_name: str


# --- Work package 1: company, years, periods, settings --------------------------------------

CostingPool = Literal["per_location", "company_wide"]


class CompanyIn(BaseModel):
    legal_name: str = Field(min_length=2, max_length=200)
    trade_name: str = Field(default="", max_length=200)
    pan: str = Field(pattern=r"^[A-Z]{5}[0-9]{4}[A-Z]$")
    address: str = ""
    state_code: str = Field(pattern=r"^[0-9]{2}$")
    default_costing_pool: CostingPool = "per_location"


class CompanyOut(CompanyIn):
    model_config = ConfigDict(from_attributes=True)


class GstRegistrationIn(BaseModel):
    gstin: str = Field(min_length=15, max_length=15)
    address: str = ""
    active_from: date


class GstRegistrationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    gstin: str
    state_code: str
    address: str
    active_from: date
    active_to: date | None


class FinancialYearIn(BaseModel):
    start_year: int = Field(ge=2000, le=2100, description="The year of 1 April. 2026 creates 2026-27")


class PeriodOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    start_date: date
    end_date: date
    status: Literal["open", "closed"]
    closed_at: datetime | None
    reopened_at: datetime | None
    reopen_reason: str


class FinancialYearOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    code: str
    start_date: date
    end_date: date
    costing_pool: CostingPool
    first_posting_at: datetime | None
    periods: list[PeriodOut]


class CostingPoolIn(BaseModel):
    costing_pool: CostingPool


class ReasonIn(BaseModel):
    reason: str = Field(min_length=5, max_length=500)


class SettingIn(BaseModel):
    value: str = Field(max_length=200)
