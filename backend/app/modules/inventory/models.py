"""Inventory tables. Prefix: inv_. Stock movements are ledger rows in app.posting (led_)."""

from datetime import date
from decimal import Decimal

from sqlalchemy import Boolean, CheckConstraint, Date, ForeignKey, Numeric, String, Text, UniqueConstraint, text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.db import Base
from app.core.tenancy import TenantMixin
from app.modules.platform import Audited

LOCATION_KINDS = ("yard", "in_transit", "site")
DOCUMENT_STATUSES = ("draft", "pending", "returned", "rejected", "approved", "cancelled")
ADJUSTMENT_REASON_KINDS = ("damage", "breakage", "shortage", "excess", "count_correction")

_STATUS_CHECK = "status IN ('draft', 'pending', 'returned', 'rejected', 'approved', 'cancelled')"


class Location(TenantMixin, Audited, Base):
    """A place that holds stock. A branch (scope 4.1) is a yard with its own GST registration."""

    __tablename__ = "inv_locations"
    __table_args__ = (
        UniqueConstraint("org_id", "code", name="uq_inv_locations_org_code"),
        CheckConstraint("kind IN ('yard', 'in_transit', 'site')", name="kind"),
        CheckConstraint("code ~ '^[A-Z0-9][A-Z0-9_-]{1,15}$'", name="code"),
        CheckConstraint("gst_registration_id IS NULL OR kind = 'yard'", name="gst_only_yard"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(16))
    name: Mapped[str] = mapped_column(String(200))
    kind: Mapped[str] = mapped_column(String(12))
    address: Mapped[str] = mapped_column(Text, server_default="")
    gst_registration_id: Mapped[int | None] = mapped_column(ForeignKey("plat_gst_registrations.id"))
    active: Mapped[bool] = mapped_column(Boolean, server_default=text("true"))


class UserLocation(TenantMixin, Base):
    """The locations where a user can work. A user with no row works at all locations."""

    __tablename__ = "inv_user_locations"

    user_id: Mapped[int] = mapped_column(ForeignKey("plat_users.id"), primary_key=True)
    location_id: Mapped[int] = mapped_column(ForeignKey("inv_locations.id"), primary_key=True)


class Transfer(TenantMixin, Audited, Base):
    """Stock moves from one location to another. Work package 14 keeps the life cycle only: no posting."""

    __tablename__ = "inv_transfers"
    __table_args__ = (
        UniqueConstraint("org_id", "number", name="uq_inv_transfers_org_number"),
        CheckConstraint(_STATUS_CHECK, name="status"),
        CheckConstraint("from_location_id <> to_location_id", name="locations_differ"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    number: Mapped[str] = mapped_column(String(32))
    transfer_date: Mapped[date] = mapped_column(Date, index=True)
    from_location_id: Mapped[int] = mapped_column(ForeignKey("inv_locations.id"), index=True)
    to_location_id: Mapped[int] = mapped_column(ForeignKey("inv_locations.id"), index=True)
    status: Mapped[str] = mapped_column(String(12), server_default="draft", index=True)
    reason: Mapped[str] = mapped_column(Text, server_default="")
    return_reason: Mapped[str] = mapped_column(Text, server_default="")
    # The return trip that brought the load back, when the transfer takes a refused load from in transit.
    trip_id: Mapped[int | None] = mapped_column(ForeignKey("log_trips.id"), index=True)
    lines: Mapped[list["TransferLine"]] = relationship(order_by="TransferLine.line_no", cascade="all, delete-orphan")


class TransferLine(TenantMixin, Base):
    __tablename__ = "inv_transfer_lines"
    __table_args__ = (
        UniqueConstraint("transfer_id", "line_no", name="uq_inv_transfer_lines_no"),
        CheckConstraint("quantity > 0", name="quantity"),
        CheckConstraint("line_no > 0", name="line_no"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    transfer_id: Mapped[int] = mapped_column(ForeignKey("inv_transfers.id"), index=True)
    line_no: Mapped[int]
    variant_id: Mapped[int] = mapped_column(ForeignKey("cat_variants.id"))
    quantity: Mapped[Decimal] = mapped_column(Numeric(18, 4))
    lot_id: Mapped[int | None] = mapped_column(ForeignKey("led_lots.id"))


class Adjustment(TenantMixin, Audited, Base):
    """A correction of stock at one location (damage, breakage, shortage, excess, count). No posting yet."""

    __tablename__ = "inv_adjustments"
    __table_args__ = (
        UniqueConstraint("org_id", "number", name="uq_inv_adjustments_org_number"),
        CheckConstraint(_STATUS_CHECK, name="status"),
        CheckConstraint(
            "reason_kind IN ('damage', 'breakage', 'shortage', 'excess', 'count_correction')", name="reason_kind"
        ),
        CheckConstraint("char_length(btrim(reason)) >= 5", name="reason_length"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    number: Mapped[str] = mapped_column(String(32))
    adjustment_date: Mapped[date] = mapped_column(Date, index=True)
    location_id: Mapped[int] = mapped_column(ForeignKey("inv_locations.id"), index=True)
    reason_kind: Mapped[str] = mapped_column(String(16))
    reason: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(12), server_default="draft", index=True)
    return_reason: Mapped[str] = mapped_column(Text, server_default="")
    lines: Mapped[list["AdjustmentLine"]] = relationship(
        order_by="AdjustmentLine.line_no", cascade="all, delete-orphan"
    )


class AdjustmentLine(TenantMixin, Base):
    __tablename__ = "inv_adjustment_lines"
    __table_args__ = (
        UniqueConstraint("adjustment_id", "line_no", name="uq_inv_adjustment_lines_no"),
        CheckConstraint("quantity <> 0", name="quantity"),
        CheckConstraint("line_no > 0", name="line_no"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    adjustment_id: Mapped[int] = mapped_column(ForeignKey("inv_adjustments.id"), index=True)
    line_no: Mapped[int]
    variant_id: Mapped[int] = mapped_column(ForeignKey("cat_variants.id"))
    quantity: Mapped[Decimal] = mapped_column(Numeric(18, 4), doc="Signed: minus takes stock out, plus puts it in")
    unit_cost: Mapped[Decimal | None] = mapped_column(Numeric(18, 4))
