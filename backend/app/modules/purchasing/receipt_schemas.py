"""Schemas of goods receipts, landed cost, claims, and write-offs."""

from datetime import date, datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field

from app.modules.purchasing.constants import (
    BillStatusOfReceipt,
    ClaimParty,
    ClaimStatus,
    CostKind,
    ReceiptStatus,
    SupplierDocumentKind,
    WriteOffStatus,
)

Qty = Field(max_digits=18, decimal_places=4)


class LineCostIn(BaseModel):
    kind: CostKind
    payee_party_id: int
    amount: Decimal = Field(gt=0, max_digits=18, decimal_places=2)
    description: str = Field(default="", max_length=200)


class ReceiptLineIn(BaseModel):
    trip_line_id: int
    order_line_id: int
    # Default: the dispatched quantity of the trip line.
    qty_declared: Decimal | None = Field(default=None, gt=0, max_digits=18, decimal_places=4)
    qty_accepted: Decimal = Field(ge=0, max_digits=18, decimal_places=4)
    qty_damaged: Decimal = Field(default=Decimal(0), ge=0, max_digits=18, decimal_places=4)
    # Default: accepted + damaged. When given, it must be equal to that sum.
    qty_received: Decimal | None = Field(default=None, ge=0, max_digits=18, decimal_places=4)
    non_creditable_tax: Decimal = Field(default=Decimal(0), ge=0, max_digits=18, decimal_places=2)
    claim_party: ClaimParty | None = None
    costs: list[LineCostIn] = []


class ManualShareIn(BaseModel):
    """The share of a `manual` trip charge on one trip line."""

    trip_charge_id: int
    trip_line_id: int
    amount: Decimal = Field(ge=0, max_digits=18, decimal_places=2)


class ReceiptIn(BaseModel):
    trip_id: int
    receipt_date: date
    # Needed for a direct delivery (an active in transit location). A yard order takes the yard of the orders.
    location_id: int | None = None
    supplier_document_kind: SupplierDocumentKind = "none"
    supplier_document_number: str = Field(default="", max_length=100)
    supplier_document_date: date | None = None
    notes: str = Field(default="", max_length=2000)
    lines: list[ReceiptLineIn] = []
    manual_shares: list[ManualShareIn] = []


class ReasonIn(BaseModel):
    reason: str = Field(max_length=500)


class LineCostOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    kind: CostKind
    payee_party_id: int
    amount: Decimal
    description: str


class ReceiptLineOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    line_no: int
    trip_line_id: int
    order_line_id: int
    variant_id: int
    qty_declared: Decimal
    qty_received: Decimal
    qty_accepted: Decimal
    qty_damaged: Decimal
    non_creditable_tax: Decimal
    claim_party: ClaimParty | None
    costs: list[LineCostOut]
    # The quantity on approved supplier bills (WP13b).
    billed_quantity: Decimal = Decimal(0)
    # Stored at approval. None before.
    rate: Decimal | None
    base_quantity: Decimal | None
    normal_loss_qty: Decimal | None
    abnormal_loss_qty: Decimal | None
    weight_per_unit_kg: Decimal | None
    tolerance_pct: Decimal | None
    goods_value: Decimal | None
    line_costs: Decimal | None
    charge_share: Decimal | None
    total_cost: Decimal | None
    abnormal_value: Decimal | None
    landed_value: Decimal | None
    landed_unit_cost: Decimal | None


class ManualShareOut(BaseModel):
    trip_charge_id: int
    trip_line_id: int
    amount: Decimal


class ReceiptSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    number: str
    trip_id: int
    supplier_party_id: int
    supplier_name: str = ""
    receipt_date: date
    location_id: int
    status: ReceiptStatus
    total_cost: Decimal | None
    total_abnormal_value: Decimal | None
    total_landed_value: Decimal | None
    created_at: datetime
    updated_at: datetime


class ReceiptOut(ReceiptSummary):
    supplier_document_kind: SupplierDocumentKind
    supplier_document_number: str
    supplier_document_date: date | None
    notes: str
    return_reason: str
    lines: list[ReceiptLineOut]
    manual_shares: list[ManualShareOut] = []
    # unbilled, part_billed, or billed, by the approved supplier bills (WP13b).
    bill_status: BillStatusOfReceipt = "unbilled"


class LandedLineOut(BaseModel):
    receipt_line_id: int
    line_no: int
    trip_line_id: int
    variant_id: int
    base_quantity: Decimal
    normal_loss_qty: Decimal
    abnormal_loss_qty: Decimal
    excess: bool
    weight_per_unit_kg: Decimal
    tolerance_pct: Decimal
    rate: Decimal
    goods_value: Decimal
    non_creditable_tax: Decimal
    line_costs: Decimal
    charge_share: Decimal
    total_cost: Decimal
    abnormal_value: Decimal
    landed_value: Decimal
    landed_unit_cost: Decimal | None


class ChargeShareOut(BaseModel):
    receipt_line_id: int
    amount: Decimal


class LandedChargeOut(BaseModel):
    trip_charge_id: int
    kind: str
    amount: Decimal
    method: str
    shares: list[ChargeShareOut]
    removed_receipt_line_ids: list[int]


class LandedTotalsOut(BaseModel):
    goods_value: Decimal
    non_creditable_tax: Decimal
    line_costs: Decimal
    charge_share: Decimal
    total_cost: Decimal
    abnormal_value: Decimal
    landed_value: Decimal


class LandedCostOut(BaseModel):
    receipt_id: int
    # "live" = calculated now (draft, returned, pending). "stored" = the values saved at approval.
    source: str
    flag: str
    lines: list[LandedLineOut]
    charges: list[LandedChargeOut]
    totals: LandedTotalsOut


class ClaimWriteOffOut(BaseModel):
    """One write-off in the history of a claim."""

    model_config = ConfigDict(from_attributes=True)
    id: int
    number: str
    amount: Decimal
    reason: str
    status: WriteOffStatus
    created_at: datetime
    # The time of the decision. None while the write-off waits for approval.
    decided_at: datetime | None = None


class ClaimOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    receipt_id: int
    receipt_line_id: int
    party_kind: ClaimParty
    party_id: int
    quantity: Decimal
    amount: Decimal
    written_off_amount: Decimal
    status: ClaimStatus
    created_at: datetime
    updated_at: datetime
    open_balance: Decimal = Decimal(0)
    # Names for the screen. Filled by the router.
    party_name: str = ""
    receipt_number: str = ""
    receipt_line_no: int = 0
    variant_name: str = ""
    write_offs: list[ClaimWriteOffOut] = []


class ReceivableTripOut(BaseModel):
    """A trip that can get a goods receipt now."""

    id: int
    number: str
    kind: str
    vehicle_number: str
    driver_name: str
    dispatch_date: date
    line_count: int


class WriteOffIn(BaseModel):
    amount: Decimal = Field(gt=0, max_digits=18, decimal_places=2)
    reason: str = Field(max_length=500)


class WriteOffOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    number: str
    claim_id: int
    write_off_date: date
    amount: Decimal
    reason: str
    status: WriteOffStatus
    return_reason: str
