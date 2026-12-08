"""Schemas of supplier bills."""

from datetime import date, datetime
from decimal import Decimal
from typing import Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.modules.purchasing.constants import BillDocumentKind, BillLineKind, BillStatus

Money = Field(default=Decimal(0), ge=0, max_digits=18, decimal_places=2)


class BillLineIn(BaseModel):
    kind: BillLineKind
    # Goods line: a GRN line, the quantity billed, and the rate on the bill.
    receipt_line_id: int | None = None
    quantity: Decimal | None = Field(default=None, gt=0, max_digits=18, decimal_places=4)
    bill_rate: Decimal | None = Field(default=None, ge=0, max_digits=18, decimal_places=4)
    # Charge line: a receipt charge and the amount billed.
    receipt_charge_id: int | None = None
    amount: Decimal | None = Field(default=None, gt=0, max_digits=18, decimal_places=2)

    @model_validator(mode="after")
    def _columns_match_kind(self) -> Self:
        if self.kind == "goods":
            if self.receipt_line_id is None or self.quantity is None or self.bill_rate is None:
                raise ValueError("A goods line needs receipt_line_id, quantity, and bill_rate")
            if self.receipt_charge_id is not None or self.amount is not None:
                raise ValueError("A goods line has no receipt_charge_id and no amount")
        else:
            if self.receipt_charge_id is None or self.amount is None:
                raise ValueError("A charge line needs receipt_charge_id and amount")
            if self.receipt_line_id is not None or self.quantity is not None or self.bill_rate is not None:
                raise ValueError("A charge line has no receipt_line_id, quantity, or bill_rate")
        return self


class BillIn(BaseModel):
    supplier_party_id: int
    supplier_gstin_id: int | None = None
    # Our GST registration. Needed for a GST invoice.
    company_gst_registration_id: int | None = None
    supplier_document_kind: BillDocumentKind
    supplier_bill_number: str = Field(min_length=1, max_length=100)
    supplier_bill_date: date
    # Our document date. Default: today.
    bill_date: date | None = None
    reverse_charge: bool = False
    place_of_supply_state: str | None = Field(default=None, max_length=2)
    supplier_irn: str = Field(default="", max_length=64)
    cgst: Decimal = Money
    sgst: Decimal = Money
    igst: Decimal = Money
    cess: Decimal = Money
    # The service checks the range, and gives a clear code.
    round_off: Decimal = Field(default=Decimal(0), max_digits=18, decimal_places=2)
    bill_total: Decimal = Field(ge=0, max_digits=18, decimal_places=2)
    notes: str = Field(default="", max_length=2000)
    lines: list[BillLineIn] = []


class ReasonIn(BaseModel):
    reason: str = Field(max_length=500)


class BillLineOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    line_no: int
    kind: BillLineKind
    receipt_line_id: int | None
    receipt_charge_id: int | None
    quantity: Decimal | None
    bill_rate: Decimal | None
    grn_rate: Decimal | None
    amount: Decimal
    difference: Decimal
    # Information (not warnings). Filled by the service.
    receipt_id: int | None = None
    receipt_number: str = ""
    billable_quantity: Decimal | None = None
    quantity_short: Decimal | None = None
    open_claim_quantity: Decimal | None = None
    open_claim_value: Decimal | None = None


class BillSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    number: str
    status: BillStatus
    supplier_party_id: int
    supplier_name: str = ""
    supplier_document_kind: BillDocumentKind
    supplier_bill_number: str
    supplier_bill_date: date
    bill_date: date
    taxable_value: Decimal
    bill_total: Decimal
    created_at: datetime
    updated_at: datetime


class BillOut(BillSummary):
    supplier_gstin_id: int | None
    company_gst_registration_id: int | None
    reverse_charge: bool
    place_of_supply_state: str | None
    supplier_irn: str
    cgst: Decimal
    sgst: Decimal
    igst: Decimal
    cess: Decimal
    round_off: Decimal
    notes: str
    return_reason: str
    lines: list[BillLineOut]
    # The warnings now (sorted, joined by commas). Any warning needs an override reason at approval.
    flag: str = ""


class BillableLineOut(BaseModel):
    receipt_line_id: int
    receipt_id: int
    receipt_number: str
    receipt_date: date
    variant_id: int
    grn_rate: Decimal
    base_quantity: Decimal
    billed_quantity: Decimal
    billable_quantity: Decimal


class BillableChargeOut(BaseModel):
    receipt_charge_id: int
    receipt_id: int
    receipt_number: str
    receipt_date: date
    kind: str
    amount: Decimal
    billed_amount: Decimal
    unbilled_amount: Decimal


class BillableOut(BaseModel):
    supplier_party_id: int
    lines: list[BillableLineOut]
    charges: list[BillableChargeOut]
