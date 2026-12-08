"""Provisional purchase posting for a sample-data demo.

The product owner chose the draft rules in docs/domain/posting-rules.md. The CA must review
the accounts and tax treatment before production use.
"""

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.errors import BusinessRuleError
from app.core.money import money
from app.modules.logistics import Trip
from app.modules.purchasing.costing import CostResult
from app.modules.purchasing.models import (
    Claim,
    ClaimWriteOff,
    GoodsReceipt,
    GoodsReceiptLine,
    SupplierBill,
    SupplierBillLine,
)
from app.posting import JournalLineIn, LotIn, PostingBatch, StockMovementIn, register_source_types

RECEIPT = "goods_receipt"
WRITE_OFF = "claim_write_off"
BILL = "supplier_bill"
register_source_types(RECEIPT, WRITE_OFF, BILL)


def _local_demo_only() -> None:
    settings = get_settings()
    if not settings.allows_provisional_posting:
        raise BusinessRuleError("ca_review", "The CA must approve the purchase posting rules before production use")


def receipt_batch(receipt: GoodsReceipt, result: CostResult, trip: Trip) -> PostingBatch:
    """Return the journal and stock rows for one approved receipt."""
    _local_demo_only()
    lines: list[JournalLineIn] = []
    movements: list[StockMovementIn] = []
    for receipt_line, cost in zip(receipt.lines, result.lines, strict=True):
        if receipt_line.id != cost.id:
            raise ValueError("receipt lines and costs have different order")
        if receipt_line.qty_accepted > 0:
            movements.append(
                StockMovementIn(
                    product_variant_id=receipt_line.variant_id,
                    location_id=receipt.location_id,
                    quantity=receipt_line.qty_accepted,
                    value=cost.landed_value,
                    new_lot=LotIn(receipt.receipt_date, receipt.supplier_party_id, trip.vehicle_id),
                )
            )
        if cost.landed_value:
            lines.append(JournalLineIn("DEMO-STOCK", debit=cost.landed_value))
        if cost.abnormal_value:
            party_id = (
                receipt.supplier_party_id if receipt_line.claim_party == "supplier" else trip.transporter_party_id
            )
            if party_id is None:
                raise BusinessRuleError("claim_party", "An abnormal loss needs a claim party")
            lines.append(JournalLineIn("DEMO-CLAIMS", debit=cost.abnormal_value, party_id=party_id))

    supplier_value = result.totals.goods_value + result.totals.non_creditable_tax
    if supplier_value:
        lines.append(JournalLineIn("DEMO-GRNI", credit=supplier_value, party_id=receipt.supplier_party_id))
    for charge in trip.charges:
        if charge.amount:
            lines.append(JournalLineIn("DEMO-OTHER-PAYABLES", credit=charge.amount, party_id=charge.payee_party_id))
    for receipt_line in receipt.lines:
        for line_cost in receipt_line.costs:
            if line_cost.amount:
                lines.append(
                    JournalLineIn("DEMO-OTHER-PAYABLES", credit=line_cost.amount, party_id=line_cost.payee_party_id)
                )
    batch = PostingBatch(RECEIPT, receipt.id, lines, movements)
    batch.validate()
    if batch.total_debit != result.totals.total_cost:
        raise ValueError("receipt journal does not agree with landed cost")
    return batch


def claim_write_off_batch(row: ClaimWriteOff, claim: Claim) -> PostingBatch:
    """Close the approved part of a claim in the local demo journal."""
    _local_demo_only()
    return PostingBatch(
        WRITE_OFF,
        row.id,
        journal_lines=[
            JournalLineIn("DEMO-LOSS", debit=row.amount),
            JournalLineIn("DEMO-CLAIMS", credit=row.amount, party_id=claim.party_id),
        ],
    )


def bill_batch(session: Session, bill: SupplierBill) -> PostingBatch:
    """Clear provisional receipt liabilities and record the supplier bill."""
    _local_demo_only()
    if bill.reverse_charge:
        raise BusinessRuleError("reverse_charge", "The CA must define the reverse charge journal")
    journal: list[JournalLineIn] = []
    noncredit = money(0)
    for line in bill.lines:
        if line.kind == "charge":
            journal.append(JournalLineIn("DEMO-OTHER-PAYABLES", debit=line.amount, party_id=bill.supplier_party_id))
            continue
        assert line.receipt_line_id is not None and line.quantity is not None and line.grn_rate is not None
        receipt_line = session.get(GoodsReceiptLine, line.receipt_line_id)
        if receipt_line is None or receipt_line.base_quantity is None:
            raise BusinessRuleError("receipt_line", "The bill needs an approved goods receipt line")
        base = money(line.quantity * line.grn_rate)
        prior_parts = session.scalars(
            select(SupplierBillLine.quantity)
            .join(SupplierBill, SupplierBill.id == SupplierBillLine.bill_id)
            .where(SupplierBillLine.receipt_line_id == receipt_line.id, SupplierBill.status == "approved")
        ).all()
        prior_quantities = [part for part in prior_parts if part is not None]
        if sum(prior_quantities, money(0)) + line.quantity == receipt_line.base_quantity:
            prior_tax = sum(
                (
                    money(receipt_line.non_creditable_tax * part / receipt_line.base_quantity)
                    for part in prior_quantities
                ),
                money(0),
            )
            line_noncredit = receipt_line.non_creditable_tax - prior_tax
        else:
            line_noncredit = money(receipt_line.non_creditable_tax * line.quantity / receipt_line.base_quantity)
        noncredit += line_noncredit
        if base + line_noncredit:
            journal.append(JournalLineIn("DEMO-GRNI", debit=base + line_noncredit, party_id=bill.supplier_party_id))
        variance = line.amount - base
        if variance:
            raise BusinessRuleError("bill_difference", "The CA must define the stock and cost of sales split")

    tax = bill.cgst + bill.sgst + bill.igst + bill.cess
    if noncredit > tax:
        raise BusinessRuleError("non_creditable_tax", "The bill tax is less than tax already included in stock cost")
    if tax > noncredit:
        journal.append(JournalLineIn("DEMO-GST-SUSPENSE", debit=tax - noncredit))
    if bill.round_off > 0:
        journal.append(JournalLineIn("DEMO-ROUND-OFF", debit=bill.round_off))
    elif bill.round_off < 0:
        journal.append(JournalLineIn("DEMO-ROUND-OFF", credit=-bill.round_off))
    if bill.bill_total <= 0:
        raise BusinessRuleError("bill_total", "A posted supplier bill needs an amount above zero")
    journal.append(JournalLineIn("DEMO-SUPPLIERS", credit=bill.bill_total, party_id=bill.supplier_party_id))
    batch = PostingBatch(BILL, bill.id, journal)
    batch.validate()
    return batch
