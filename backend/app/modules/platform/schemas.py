from datetime import date, datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class MeOut(BaseModel):
    id: int
    email: str
    full_name: str
    roles: list[str] = []
    permissions: list[str] = Field(default=[], description='Permission codes. ["*"] means every permission')


class OnboardingStepOut(BaseModel):
    key: str
    order: int
    done: bool


class OrganizationOut(BaseModel):
    """An organisation where the user is an active member."""

    id: int
    name: str
    trades: list[str]
    plan: str


class InvitationIn(BaseModel):
    email: str = Field(max_length=320)
    roles: list[str] = Field(min_length=1, max_length=10)


class DirectorInvitationIn(BaseModel):
    email: str = Field(max_length=320)


class InvitationOut(BaseModel):
    id: int
    email: str
    roles: list[str]
    status: str
    expires_at: datetime
    created_at: datetime
    link: str = Field(description="The address to send to the person (by WhatsApp or email)")
    email_status: Literal["not_sent", "sent", "failed"] = "not_sent"
    email_at: datetime | None = None
    email_error: str = ""


class WelcomeInvitationOut(BaseModel):
    id: int
    kind: Literal["join", "register"]
    organization_name: str | None
    roles: list[str]
    invited_by: str
    expires_at: datetime


class WelcomeOut(BaseModel):
    """What the signed-in person can do first: open, join, or register an organisation."""

    email: str
    full_name: str
    organizations: list[OrganizationOut]
    invitations: list[WelcomeInvitationOut]
    can_register: bool
    is_platform_admin: bool


class OrganisationIn(BaseModel):
    name: str = Field(min_length=2, max_length=200, description="The business name (trade name)")
    legal_name: str = Field(min_length=2, max_length=200)
    address: str = Field(min_length=3, max_length=500)
    city: str = Field(min_length=2, max_length=100)
    pincode: str = Field(pattern=r"^[1-9][0-9]{5}$")
    state_code: str = Field(default="", max_length=2, description="Not needed with a GSTIN")
    gstin: str = Field(default="", max_length=15)
    pan: str = Field(default="", max_length=10, description="Needed without a GSTIN")


class AdminOrganizationOut(BaseModel):
    id: int
    name: str
    status: str
    created_at: datetime
    registered_by: str
    members: int


class OnboardingOut(BaseModel):
    steps: list[OnboardingStepOut]
    hidden: bool = Field(description="The user hid the checklist")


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


# --- Work package 2: users, roles, approval limits ------------------------------------------


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    email: str
    full_name: str
    phone: str
    status: Literal["active", "disabled"]
    roles: list[str] = []


class UserPatch(BaseModel):
    status: Literal["active", "disabled"] | None = None
    phone: str | None = Field(default=None, max_length=20)


class UserRolesIn(BaseModel):
    roles: list[str]


class RoleIn(BaseModel):
    code: str = Field(pattern=r"^[a-z][a-z0-9_]{1,31}$")
    name: str = Field(min_length=2, max_length=100)


class RoleOut(BaseModel):
    code: str
    name: str
    all_permissions: bool
    is_system: bool
    permissions: list[str]


class RolePermissionsIn(BaseModel):
    permissions: list[str]


class PermissionOut(BaseModel):
    code: str
    description: str


class ApprovalLimitIn(BaseModel):
    max_amount: Decimal | None = Field(default=None, ge=0, max_digits=18, decimal_places=2)
    reason: str = Field(min_length=5, max_length=500, description="Why the limit changes. Stored in the audit trail")


class ApprovalLimitOut(BaseModel):
    role: str
    document_type: str
    max_amount: Decimal | None
