"""Purchasing tables. Prefix: pur_.

A purchase order does not store a received quantity. The receipt module (WP13) is a query on
the lines of approved goods receipts (see receipts.py).
"""

from datetime import date
from decimal import Decimal

from sqlalchemy import CheckConstraint, Date, ForeignKey, Index, Numeric, String, Text, UniqueConstraint, text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.db import Base
from app.modules.platform import Audited

_STATUSES = "'draft', 'pending', 'returned', 'rejected', 'approved', 'confirmed', 'closed', 'cancelled'"
_INCLUSIONS = "('included', 'separate', 'not_applicable')"


class PurchaseOrder(Audited, Base):
    __tablename__ = "pur_orders"
    __table_args__ = (
        CheckConstraint(f"status IN ({_STATUSES})", name="status"),
        CheckConstraint("destination_kind IN ('yard', 'direct_delivery')", name="destination_kind"),
        CheckConstraint(
            "(destination_kind = 'yard' AND location_id IS NOT NULL AND customer_site_id IS NULL)"
            " OR (destination_kind = 'direct_delivery' AND location_id IS NULL)",
            name="destination_columns",
        ),
        CheckConstraint("expected_date IS NULL OR expected_date >= order_date", name="expected_date"),
        Index("ix_pur_orders_status", "status"),
        Index("ix_pur_orders_order_date", "order_date"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    number: Mapped[str] = mapped_column(String(32), unique=True)
    supplier_party_id: Mapped[int] = mapped_column(ForeignKey("pty_parties.id"), index=True)
    order_date: Mapped[date] = mapped_column(Date)
    expected_date: Mapped[date | None] = mapped_column(Date)
    destination_kind: Mapped[str] = mapped_column(String(16))
    location_id: Mapped[int | None] = mapped_column(ForeignKey("inv_locations.id"))
    customer_site_id: Mapped[int | None] = mapped_column(ForeignKey("pty_sites.id"))
    status: Mapped[str] = mapped_column(String(12), server_default="draft")
    supplier_confirmation_ref: Mapped[str] = mapped_column(String(100), server_default="")
    supplier_confirmed_on: Mapped[date | None] = mapped_column(Date)
    notes: Mapped[str] = mapped_column(Text, server_default="")
    return_reason: Mapped[str] = mapped_column(Text, server_default="")

    lines: Mapped[list["PurchaseOrderLine"]] = relationship(
        back_populates="order", cascade="all, delete-orphan", order_by="PurchaseOrderLine.line_no"
    )


class PurchaseOrderLine(Base):
    __tablename__ = "pur_order_lines"
    __table_args__ = (
        UniqueConstraint("order_id", "line_no", name="uq_pur_order_lines_order_line"),
        CheckConstraint("quantity > 0", name="quantity"),
        CheckConstraint("rate >= 0", name="rate"),
        CheckConstraint("line_no > 0", name="line_no"),
        CheckConstraint(f"freight_inclusion IS NULL OR freight_inclusion IN {_INCLUSIONS}", name="freight_inclusion"),
        CheckConstraint(
            f"unloading_inclusion IS NULL OR unloading_inclusion IN {_INCLUSIONS}", name="unloading_inclusion"
        ),
        CheckConstraint(f"other_inclusion IS NULL OR other_inclusion IN {_INCLUSIONS}", name="other_inclusion"),
        CheckConstraint(
            "(freight_inclusion IS NULL AND unloading_inclusion IS NULL AND other_inclusion IS NULL)"
            " OR (freight_inclusion IS NOT NULL AND unloading_inclusion IS NOT NULL AND other_inclusion IS NOT NULL)",
            name="inclusions_together",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    # The foreign key has no database cascade: the ORM deletes the lines.
    order_id: Mapped[int] = mapped_column(ForeignKey("pur_orders.id"), index=True)
    line_no: Mapped[int]
    variant_id: Mapped[int] = mapped_column(ForeignKey("cat_variants.id"), index=True)
    quantity: Mapped[Decimal] = mapped_column(Numeric(18, 4))
    rate: Mapped[Decimal] = mapped_column(Numeric(18, 4))
    amount: Mapped[Decimal] = mapped_column(Numeric(18, 2))
    freight_inclusion: Mapped[str | None] = mapped_column(String(16))
    unloading_inclusion: Mapped[str | None] = mapped_column(String(16))
    other_inclusion: Mapped[str | None] = mapped_column(String(16))

    order: Mapped[PurchaseOrder] = relationship(back_populates="lines")


# --- Goods receipts (work package 13) -------------------------------------------------------

_RECEIPT_STATUSES = "'draft', 'pending', 'returned', 'rejected', 'approved', 'cancelled'"
_COST_KINDS = "'freight', 'trip_charge', 'unloading_labour', 'other'"


class GoodsReceipt(Audited, Base):
    """One purchase trip is one receipt. The stored results are set when the receipt is approved."""

    __tablename__ = "pur_goods_receipts"
    __table_args__ = (
        CheckConstraint(f"status IN ({_RECEIPT_STATUSES})", name="status"),
        CheckConstraint("supplier_document_kind IN ('gst_invoice', 'other_commercial_document', 'none')", name="kind"),
        Index(
            "uq_pur_goods_receipts_live_trip",
            "trip_id",
            unique=True,
            postgresql_where=text("status NOT IN ('cancelled', 'rejected')"),
        ),
        Index("ix_pur_goods_receipts_status", "status"),
        Index("ix_pur_goods_receipts_receipt_date", "receipt_date"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    number: Mapped[str] = mapped_column(String(32), unique=True)
    trip_id: Mapped[int] = mapped_column(ForeignKey("log_trips.id"), index=True)
    supplier_party_id: Mapped[int] = mapped_column(ForeignKey("pty_parties.id"), index=True)
    receipt_date: Mapped[date] = mapped_column(Date)
    location_id: Mapped[int] = mapped_column(ForeignKey("inv_locations.id"), index=True)
    supplier_document_kind: Mapped[str] = mapped_column(String(32), server_default="none")
    supplier_document_number: Mapped[str] = mapped_column(String(100), server_default="")
    supplier_document_date: Mapped[date | None] = mapped_column(Date)
    status: Mapped[str] = mapped_column(String(12), server_default="draft")
    notes: Mapped[str] = mapped_column(Text, server_default="")
    return_reason: Mapped[str] = mapped_column(Text, server_default="")
    # Stored at approval.
    total_cost: Mapped[Decimal | None] = mapped_column(Numeric(18, 2))
    total_abnormal_value: Mapped[Decimal | None] = mapped_column(Numeric(18, 2))
    total_landed_value: Mapped[Decimal | None] = mapped_column(Numeric(18, 2))

    lines: Mapped[list["GoodsReceiptLine"]] = relationship(
        back_populates="receipt", cascade="all, delete-orphan", order_by="GoodsReceiptLine.line_no"
    )


class GoodsReceiptLine(Base):
    __tablename__ = "pur_goods_receipt_lines"
    __table_args__ = (
        UniqueConstraint("receipt_id", "line_no", name="uq_pur_goods_receipt_lines_receipt_line"),
        UniqueConstraint("receipt_id", "trip_line_id", name="uq_pur_goods_receipt_lines_receipt_trip_line"),
        CheckConstraint("qty_declared > 0", name="qty_declared"),
        CheckConstraint("qty_received >= 0 AND qty_accepted >= 0 AND qty_damaged >= 0", name="quantities"),
        CheckConstraint("qty_received = qty_accepted + qty_damaged", name="received_sum"),
        CheckConstraint("non_creditable_tax >= 0", name="non_creditable_tax"),
        CheckConstraint("claim_party IS NULL OR claim_party IN ('supplier', 'transporter')", name="claim_party"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    receipt_id: Mapped[int] = mapped_column(ForeignKey("pur_goods_receipts.id"), index=True)
    line_no: Mapped[int]
    trip_line_id: Mapped[int] = mapped_column(ForeignKey("log_trip_lines.id"), index=True)
    order_line_id: Mapped[int] = mapped_column(ForeignKey("pur_order_lines.id"), index=True)
    variant_id: Mapped[int] = mapped_column(ForeignKey("cat_variants.id"), index=True)
    qty_declared: Mapped[Decimal] = mapped_column(Numeric(18, 4))
    qty_received: Mapped[Decimal] = mapped_column(Numeric(18, 4))
    qty_accepted: Mapped[Decimal] = mapped_column(Numeric(18, 4))
    qty_damaged: Mapped[Decimal] = mapped_column(Numeric(18, 4), server_default="0")
    non_creditable_tax: Mapped[Decimal] = mapped_column(Numeric(18, 2), server_default="0")
    claim_party: Mapped[str | None] = mapped_column(String(12))
    # Stored at approval (design 5).
    rate: Mapped[Decimal | None] = mapped_column(Numeric(18, 4))
    base_quantity: Mapped[Decimal | None] = mapped_column(Numeric(18, 4))
    normal_loss_qty: Mapped[Decimal | None] = mapped_column(Numeric(18, 4))
    abnormal_loss_qty: Mapped[Decimal | None] = mapped_column(Numeric(18, 4))
    weight_per_unit_kg: Mapped[Decimal | None] = mapped_column(Numeric(18, 4))
    tolerance_pct: Mapped[Decimal | None] = mapped_column(Numeric(7, 4))
    goods_value: Mapped[Decimal | None] = mapped_column(Numeric(18, 2))
    line_costs: Mapped[Decimal | None] = mapped_column(Numeric(18, 2))
    charge_share: Mapped[Decimal | None] = mapped_column(Numeric(18, 2))
    total_cost: Mapped[Decimal | None] = mapped_column(Numeric(18, 2))
    abnormal_value: Mapped[Decimal | None] = mapped_column(Numeric(18, 2))
    landed_value: Mapped[Decimal | None] = mapped_column(Numeric(18, 2))
    landed_unit_cost: Mapped[Decimal | None] = mapped_column(Numeric(18, 4))

    receipt: Mapped[GoodsReceipt] = relationship(back_populates="lines")
    costs: Mapped[list["ReceiptCost"]] = relationship(cascade="all, delete-orphan", order_by="ReceiptCost.id")


class ReceiptCost(Base):
    """A cost of one receipt line only (for example, extra unloading of one item)."""

    __tablename__ = "pur_receipt_costs"
    __table_args__ = (
        CheckConstraint(f"kind IN ({_COST_KINDS})", name="kind"),
        CheckConstraint("amount > 0", name="amount"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    receipt_line_id: Mapped[int] = mapped_column(ForeignKey("pur_goods_receipt_lines.id"), index=True)
    kind: Mapped[str] = mapped_column(String(24))
    payee_party_id: Mapped[int] = mapped_column(ForeignKey("pty_parties.id"), index=True)
    amount: Mapped[Decimal] = mapped_column(Numeric(18, 2))
    description: Mapped[str] = mapped_column(String(200), server_default="")


class ReceiptChargeShare(Base):
    """The share of one trip charge on one receipt line. Manual input while draft, final values after approval."""

    __tablename__ = "pur_receipt_charge_shares"
    __table_args__ = (
        UniqueConstraint(
            "receipt_id", "trip_charge_id", "receipt_line_id", name="uq_pur_receipt_charge_shares_receipt_charge_line"
        ),
        CheckConstraint("amount >= 0", name="amount"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    receipt_id: Mapped[int] = mapped_column(ForeignKey("pur_goods_receipts.id"), index=True)
    trip_charge_id: Mapped[int] = mapped_column(ForeignKey("log_trip_charges.id"), index=True)
    receipt_line_id: Mapped[int] = mapped_column(ForeignKey("pur_goods_receipt_lines.id"), index=True)
    amount: Mapped[Decimal] = mapped_column(Numeric(18, 2))


class ReceiptCharge(Base):
    """A snapshot of a trip charge, stored at approval."""

    __tablename__ = "pur_receipt_charges"
    __table_args__ = (UniqueConstraint("receipt_id", "trip_charge_id", name="uq_pur_receipt_charges_receipt_charge"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    receipt_id: Mapped[int] = mapped_column(ForeignKey("pur_goods_receipts.id"), index=True)
    trip_charge_id: Mapped[int] = mapped_column(ForeignKey("log_trip_charges.id"), index=True)
    kind: Mapped[str] = mapped_column(String(24))
    payee_party_id: Mapped[int] = mapped_column(ForeignKey("pty_parties.id"), index=True)
    amount: Mapped[Decimal] = mapped_column(Numeric(18, 2))
    allocation_method: Mapped[str] = mapped_column(String(16))


class Claim(Audited, Base):
    """A claim for abnormal loss on one receipt line. Settlement is Phase 4."""

    __tablename__ = "pur_claims"
    __table_args__ = (
        CheckConstraint("party_kind IN ('supplier', 'transporter')", name="party_kind"),
        CheckConstraint("status IN ('open', 'partly_written_off', 'written_off', 'settled')", name="status"),
        CheckConstraint("amount >= 0 AND written_off_amount >= 0 AND written_off_amount <= amount", name="amounts"),
        Index("ix_pur_claims_status", "status"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    receipt_id: Mapped[int] = mapped_column(ForeignKey("pur_goods_receipts.id"), index=True)
    # One claim for each receipt line.
    receipt_line_id: Mapped[int] = mapped_column(ForeignKey("pur_goods_receipt_lines.id"), unique=True)
    party_kind: Mapped[str] = mapped_column(String(12))
    party_id: Mapped[int] = mapped_column(ForeignKey("pty_parties.id"), index=True)
    quantity: Mapped[Decimal] = mapped_column(Numeric(18, 4))
    amount: Mapped[Decimal] = mapped_column(Numeric(18, 2))
    written_off_amount: Mapped[Decimal] = mapped_column(Numeric(18, 2), server_default="0")
    status: Mapped[str] = mapped_column(String(20), server_default="open")


class ClaimWriteOff(Audited, Base):
    __tablename__ = "pur_claim_write_offs"
    __table_args__ = (
        CheckConstraint("status IN ('pending', 'approved', 'rejected', 'returned')", name="status"),
        CheckConstraint("amount > 0", name="amount"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    number: Mapped[str] = mapped_column(String(32), unique=True)
    claim_id: Mapped[int] = mapped_column(ForeignKey("pur_claims.id"), index=True)
    write_off_date: Mapped[date] = mapped_column(Date)
    amount: Mapped[Decimal] = mapped_column(Numeric(18, 2))
    reason: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(12), server_default="pending")
    return_reason: Mapped[str] = mapped_column(Text, server_default="")
