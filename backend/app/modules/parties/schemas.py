from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

PartyKind = Literal["customer", "supplier", "transporter", "labour_contractor", "employee", "associate"]
PAN = r"^([A-Z]{5}[0-9]{4}[A-Z])?$"
PHONE = r"^([0-9+][0-9 -]{6,18})?$"


class BusinessGroupIn(BaseModel):
    name: str = Field(min_length=2, max_length=200)


class BusinessGroupOut(BusinessGroupIn):
    model_config = ConfigDict(from_attributes=True)
    id: int


class PartyBase(BaseModel):
    legal_name: str = Field(min_length=2, max_length=200)
    trade_name: str = Field(default="", max_length=200)
    kinds: list[PartyKind] = Field(min_length=1)
    business_group_id: int | None = None
    pan: str = Field(default="", pattern=PAN)
    phone: str = Field(default="", pattern=PHONE)
    email: str = Field(default="", max_length=200)
    address: str = ""
    credit_limit: Decimal = Field(default=Decimal("0"), ge=0, max_digits=18, decimal_places=2)
    payment_term_days: int = Field(default=0, ge=0, le=365)


class PartyIn(PartyBase):
    pass


class PartyPatch(BaseModel):
    """Send only the fields to change."""

    legal_name: str | None = Field(default=None, min_length=2, max_length=200)
    trade_name: str | None = Field(default=None, max_length=200)
    kinds: list[PartyKind] | None = Field(default=None, min_length=1)
    business_group_id: int | None = None
    pan: str | None = Field(default=None, pattern=PAN)
    phone: str | None = Field(default=None, pattern=PHONE)
    email: str | None = Field(default=None, max_length=200)
    address: str | None = None
    credit_limit: Decimal | None = Field(default=None, ge=0, max_digits=18, decimal_places=2)
    payment_term_days: int | None = Field(default=None, ge=0, le=365)
    active: bool | None = None


class GstinIn(BaseModel):
    gstin: str = Field(min_length=15, max_length=15)
    billing_address: str = ""


class GstinPatch(BaseModel):
    billing_address: str | None = None
    active: bool | None = None


class GstinOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    party_id: int
    gstin: str
    state_code: str
    billing_address: str
    active: bool


class SiteIn(BaseModel):
    name: str = Field(min_length=2, max_length=200)
    address: str = ""
    state_code: str = Field(default="", pattern=r"^([0-9]{2})?$")
    contact_name: str = Field(default="", max_length=200)
    contact_phone: str = Field(default="", pattern=PHONE)


class SitePatch(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=200)
    address: str | None = None
    state_code: str | None = Field(default=None, pattern=r"^([0-9]{2})?$")
    contact_name: str | None = Field(default=None, max_length=200)
    contact_phone: str | None = Field(default=None, pattern=PHONE)
    active: bool | None = None


class SiteOut(SiteIn):
    model_config = ConfigDict(from_attributes=True)
    id: int
    party_id: int
    active: bool


class PartyOut(PartyBase):
    model_config = ConfigDict(from_attributes=True)
    id: int
    active: bool


class PartyDetailOut(PartyOut):
    gstins: list[GstinOut]
    sites: list[SiteOut]


class VehicleIn(BaseModel):
    registration_number: str = Field(min_length=6, max_length=16, description="Spaces and dashes are removed")
    owner_party_id: int | None = Field(default=None, description="Empty for a company vehicle")
    capacity_kg: Decimal = Field(gt=0, max_digits=18, decimal_places=4)


class VehiclePatch(BaseModel):
    owner_party_id: int | None = None
    capacity_kg: Decimal | None = Field(default=None, gt=0, max_digits=18, decimal_places=4)
    active: bool | None = None


class VehicleOut(VehicleIn):
    model_config = ConfigDict(from_attributes=True)
    id: int
    active: bool


class DriverIn(BaseModel):
    name: str = Field(min_length=2, max_length=200)
    phone: str = Field(default="", pattern=PHONE)
    licence_number: str = Field(default="", max_length=20)


class DriverPatch(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=200)
    phone: str | None = Field(default=None, pattern=PHONE)
    licence_number: str | None = Field(default=None, max_length=20)
    active: bool | None = None


class DriverOut(DriverIn):
    model_config = ConfigDict(from_attributes=True)
    id: int
    active: bool
