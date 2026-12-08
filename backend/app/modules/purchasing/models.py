"""Purchasing tables. Prefix: pur_.

A purchase order does not store a received quantity. The receipt module (WP13) calculates it
from posted receipts.
"""

from datetime import date
from decimal import Decimal

from sqlalchemy import CheckConstraint, Date, ForeignKey, Index, Numeric, String, Text, UniqueConstraint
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
