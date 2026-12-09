from datetime import date
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field

from app.modules.logistics.constants import AllocationMethod, ChargeKind, RateBasis, TripKind, TripStatus


class TripLineIn(BaseModel):
    # An update matches a line by its number. Without a number, the line gets the next free number.
    line_no: int | None = Field(default=None, ge=1)
    variant_id: int
    dispatched_quantity: Decimal = Field(gt=0, max_digits=18, decimal_places=4)


class TripChargeIn(BaseModel):
    """The client sends the rate. The server calculates the amount."""

    # An update matches a charge by its id. A charge without an id is new.
    id: int | None = None
    charge_kind: ChargeKind
    payee_party_id: int
    basis: RateBasis
    rate: Decimal = Field(ge=0, max_digits=18, decimal_places=4)
    allocation_method: AllocationMethod = "weight"
    allocation_reason: str = Field(default="", max_length=500)
    description: str = Field(default="", max_length=200)


class TripIn(BaseModel):
    kind: TripKind
    transporter_party_id: int | None = None
    vehicle_id: int | None = None
    vehicle_number: str = Field(default="", max_length=20)
    driver_id: int | None = None
    driver_name: str = Field(default="", max_length=200)
    dispatch_date: date
    eway_bill_number: str = Field(default="", max_length=20)
    eway_bill_valid_until: date | None = None
    notes: str = ""
    # Only for kind "return".
    return_of_trip_id: int | None = None
    return_location_id: int | None = None
    return_reason: str = Field(default="", max_length=500)
    lines: list[TripLineIn] = Field(min_length=1)
    charges: list[TripChargeIn] = []


class TripCancelIn(BaseModel):
    reason: str = Field(min_length=5, max_length=500)


class TripLineOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    line_no: int
    variant_id: int
    dispatched_quantity: Decimal


class TripChargeOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    charge_kind: ChargeKind
    payee_party_id: int
    basis: RateBasis
    rate: Decimal
    amount: Decimal
    allocation_method: AllocationMethod
    allocation_reason: str
    description: str


class TripRefOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    number: str
    status: TripStatus


class TripListOut(BaseModel):
    """A row of the trip list, without lines and charges."""

    model_config = ConfigDict(from_attributes=True)
    id: int
    number: str
    kind: TripKind
    status: TripStatus
    transporter_party_id: int | None
    vehicle_number: str
    driver_name: str
    dispatch_date: date
    return_of_trip_id: int | None
    return_location_id: int | None


class TripOut(TripListOut):
    vehicle_id: int | None
    driver_id: int | None
    eway_bill_number: str
    eway_bill_valid_until: date | None
    cancel_reason: str
    locked_by_type: str | None
    locked_by_id: int | None
    notes: str
    return_reason: str
    # For a trip that took a load to a customer: the return trips of it.
    return_trips: list["TripRefOut"] = []
    lines: list[TripLineOut]
    charges: list[TripChargeOut]
    total_quantity: Decimal
    total_weight_kg: Decimal
    total_charges: Decimal
