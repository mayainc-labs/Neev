from datetime import date
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field

LocationKind = Literal["yard", "in_transit", "site"]


class LocationIn(BaseModel):
    code: str = Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9_-]{1,15}$", description="Saved in capitals")
    name: str = Field(min_length=2, max_length=200)
    kind: LocationKind
    address: str = ""
    gst_registration_id: int | None = Field(default=None, description="Only for a yard")


class LocationPatch(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=200)
    address: str | None = None
    gst_registration_id: int | None = None
    active: bool | None = None


class LocationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    code: str
    name: str
    kind: LocationKind
    address: str
    gst_registration_id: int | None
    active: bool


class UserLocationsIn(BaseModel):
    location_ids: list[int] = Field(description="Empty list: the user works at all locations")


class UserLocationsOut(BaseModel):
    user_id: int
    all_locations: bool
    location_ids: list[int]


class StockBalanceOut(BaseModel):
    variant_id: int
    location_id: int
    quantity: Decimal


class TransitLotBalanceOut(StockBalanceOut):
    lot_id: int
    landed_unit_cost: Decimal


# --- Transfers and adjustments --------------------------------------------------------------

DocumentStatus = Literal["draft", "pending", "returned", "rejected", "approved", "cancelled"]
AdjustmentReasonKind = Literal["damage", "breakage", "shortage", "excess", "count_correction"]
Quantity = Annotated[Decimal, Field(max_digits=18, decimal_places=4)]


class TransferLineIn(BaseModel):
    variant_id: int
    quantity: Quantity
    lot_id: int | None = Field(default=None, description="Needed only when the stock leaves 'in transit'")


class TransferIn(BaseModel):
    transfer_date: date
    from_location_id: int
    to_location_id: int
    reason: str = ""
    trip_id: int | None = Field(default=None, description="A return trip: the transfer takes its load from in transit")
    lines: list[TransferLineIn]


class TransferLineOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    line_no: int
    variant_id: int
    quantity: Decimal
    lot_id: int | None


class TransferOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    number: str
    transfer_date: date
    from_location_id: int
    to_location_id: int
    status: DocumentStatus
    reason: str
    return_reason: str
    trip_id: int | None
    lines: list[TransferLineOut]


class AdjustmentLineIn(BaseModel):
    variant_id: int
    quantity: Quantity = Field(description="Signed. Minus takes stock out, plus puts stock in. Not zero")
    unit_cost: Quantity | None = Field(default=None, description="Documented cost per unit for stock that goes in")


class AdjustmentIn(BaseModel):
    adjustment_date: date
    location_id: int
    reason_kind: AdjustmentReasonKind
    reason: str
    lines: list[AdjustmentLineIn]


class AdjustmentLineOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    line_no: int
    variant_id: int
    quantity: Decimal
    unit_cost: Decimal | None


class AdjustmentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    number: str
    adjustment_date: date
    location_id: int
    reason_kind: AdjustmentReasonKind
    reason: str
    status: DocumentStatus
    return_reason: str
    lines: list[AdjustmentLineOut]


class CancelIn(BaseModel):
    reason: str
