from datetime import date, datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field

from app.modules.purchasing.constants import DestinationKind, Inclusion, OrderStatus


class OrderLineIn(BaseModel):
    variant_id: int
    quantity: Decimal = Field(gt=0, max_digits=18, decimal_places=4)
    rate: Decimal = Field(ge=0, max_digits=18, decimal_places=4)
    freight_inclusion: Inclusion | None = None
    unloading_inclusion: Inclusion | None = None
    other_inclusion: Inclusion | None = None


class OrderIn(BaseModel):
    supplier_party_id: int
    order_date: date
    expected_date: date | None = None
    destination_kind: DestinationKind
    location_id: int | None = None
    customer_site_id: int | None = None
    notes: str = Field(default="", max_length=2000)
    # The service checks that there is at least one line, and gives a clear code.
    lines: list[OrderLineIn] = []


class ConfirmIn(BaseModel):
    reference: str = Field(max_length=100, description="The reference that the supplier gave")
    confirmed_on: date


class ReasonIn(BaseModel):
    # The service strips the text and needs 5 characters. It gives the code `reason_required`.
    reason: str = Field(max_length=500)


class OrderLineOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    line_no: int
    variant_id: int
    quantity: Decimal
    rate: Decimal
    amount: Decimal
    freight_inclusion: Inclusion | None
    unloading_inclusion: Inclusion | None
    other_inclusion: Inclusion | None
    # The accepted quantity on approved goods receipts. Filled by the router.
    received_quantity: Decimal = Decimal(0)


class OrderSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    number: str
    supplier_party_id: int
    supplier_name: str = ""
    order_date: date
    expected_date: date | None
    destination_kind: DestinationKind
    location_id: int | None
    customer_site_id: int | None
    status: OrderStatus
    supplier_confirmation_ref: str
    supplier_confirmed_on: date | None
    notes: str
    return_reason: str
    total_amount: Decimal = Decimal(0)
    # Names for the screen. Filled by the router. The customer fields are set for a direct delivery.
    location_name: str = ""
    customer_party_id: int | None = None
    customer_name: str = ""
    customer_site_name: str = ""
    created_at: datetime
    updated_at: datetime


class OrderOut(OrderSummary):
    lines: list[OrderLineOut]


class OpenOrderLineOut(BaseModel):
    """One line of an approved or confirmed order, with the order facts. For the receipt screen."""

    id: int
    line_no: int
    order_id: int
    order_number: str
    supplier_party_id: int
    supplier_name: str
    destination_kind: DestinationKind
    location_id: int | None
    customer_site_id: int | None
    variant_id: int
    variant_name: str
    quantity: Decimal
    received_quantity: Decimal
    rate: Decimal
    freight_inclusion: Inclusion | None
    unloading_inclusion: Inclusion | None
    other_inclusion: Inclusion | None
