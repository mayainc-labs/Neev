"""Logistics tables. Prefix: log_.

A trip is a record of one truck run. It owns its charges, so freight is entered once.
It is not an approval document.
"""

from datetime import date
from decimal import Decimal

from sqlalchemy import CheckConstraint, Date, ForeignKey, Index, Numeric, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.db import Base
from app.core.tenancy import TenantMixin
from app.modules.logistics.constants import ALLOCATION_METHODS, CHARGE_KINDS, RATE_BASES, TRIP_KINDS, TRIP_STATUSES
from app.modules.platform import Audited


def _in(column: str, values: tuple[str, ...]) -> str:
    return f"{column} IN ({', '.join(repr(v) for v in values)})"


class Trip(TenantMixin, Audited, Base):
    __tablename__ = "log_trips"
    __table_args__ = (
        UniqueConstraint("org_id", "number", name="uq_log_trips_org_number"),
        CheckConstraint(_in("kind", TRIP_KINDS), name="kind"),
        CheckConstraint(_in("status", TRIP_STATUSES), name="status"),
        CheckConstraint("eway_bill_valid_until IS NULL OR eway_bill_valid_until >= dispatch_date", name="eway_dates"),
        CheckConstraint(
            "(status = 'locked' AND locked_by_type IS NOT NULL AND locked_by_id IS NOT NULL)"
            " OR (status <> 'locked' AND locked_by_type IS NULL AND locked_by_id IS NULL)",
            name="lock_columns",
        ),
        CheckConstraint(
            "(kind = 'return' AND return_of_trip_id IS NOT NULL AND return_location_id IS NOT NULL"
            " AND return_reason <> '')"
            " OR (kind <> 'return' AND return_of_trip_id IS NULL AND return_location_id IS NULL"
            " AND return_reason = '')",
            name="return_fields",
        ),
        Index("ix_log_trips_dispatch_date", "dispatch_date"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    number: Mapped[str] = mapped_column(String(32))
    kind: Mapped[str] = mapped_column(String(16))
    # A supplier's own truck can have no transporter.
    transporter_party_id: Mapped[int | None] = mapped_column(ForeignKey("pty_parties.id"), index=True)
    vehicle_id: Mapped[int | None] = mapped_column(ForeignKey("pty_vehicles.id"))
    # The registration, also when the vehicle is not in master data.
    vehicle_number: Mapped[str] = mapped_column(String(12), server_default="")
    driver_id: Mapped[int | None] = mapped_column(ForeignKey("pty_drivers.id"))
    driver_name: Mapped[str] = mapped_column(String(200), server_default="")
    dispatch_date: Mapped[date] = mapped_column(Date)
    eway_bill_number: Mapped[str] = mapped_column(String(20), server_default="")
    eway_bill_valid_until: Mapped[date | None] = mapped_column(Date)
    status: Mapped[str] = mapped_column(String(16), server_default="open")
    cancel_reason: Mapped[str] = mapped_column(Text, server_default="")
    # Set while status is "locked": the document (type and id) that holds the trip.
    locked_by_type: Mapped[str | None] = mapped_column(String(32))
    locked_by_id: Mapped[int | None]
    notes: Mapped[str] = mapped_column(Text, server_default="")
    # Only for a return trip: the trip that took the load, the yard that gets it back, and why.
    return_of_trip_id: Mapped[int | None] = mapped_column(ForeignKey("log_trips.id"), index=True)
    return_location_id: Mapped[int | None] = mapped_column(ForeignKey("inv_locations.id"))
    return_reason: Mapped[str] = mapped_column(Text, server_default="")

    lines: Mapped[list["TripLine"]] = relationship(order_by="TripLine.line_no", cascade="all, delete-orphan")
    charges: Mapped[list["TripCharge"]] = relationship(order_by="TripCharge.id", cascade="all, delete-orphan")


class TripLine(TenantMixin, Audited, Base):
    # Documents point to trip lines (a goods receipt line, a transfer line). A trip line never points out.
    __tablename__ = "log_trip_lines"
    __table_args__ = (
        UniqueConstraint("trip_id", "line_no", name="uq_log_trip_lines_trip_line"),
        CheckConstraint("dispatched_quantity > 0", name="dispatched_quantity"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    trip_id: Mapped[int] = mapped_column(ForeignKey("log_trips.id"))
    line_no: Mapped[int]
    variant_id: Mapped[int] = mapped_column(ForeignKey("cat_variants.id"), index=True)
    dispatched_quantity: Mapped[Decimal] = mapped_column(Numeric(18, 4))


class TripCharge(TenantMixin, Audited, Base):
    __tablename__ = "log_trip_charges"
    __table_args__ = (
        CheckConstraint(_in("charge_kind", CHARGE_KINDS), name="charge_kind"),
        CheckConstraint(_in("basis", RATE_BASES), name="basis"),
        CheckConstraint(_in("allocation_method", ALLOCATION_METHODS), name="allocation_method"),
        CheckConstraint("rate >= 0", name="rate"),
        CheckConstraint("amount >= 0", name="amount"),
        CheckConstraint(
            "(allocation_method = 'manual' AND allocation_reason <> '')"
            " OR (allocation_method <> 'manual' AND allocation_reason = '')",
            name="allocation_reason",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    trip_id: Mapped[int] = mapped_column(ForeignKey("log_trips.id"), index=True)
    charge_kind: Mapped[str] = mapped_column(String(24))
    payee_party_id: Mapped[int] = mapped_column(ForeignKey("pty_parties.id"), index=True)
    basis: Mapped[str] = mapped_column(String(16))
    rate: Mapped[Decimal] = mapped_column(Numeric(18, 4))
    # Calculated by the service from the basis. For per_trip it is the rate.
    amount: Mapped[Decimal] = mapped_column(Numeric(18, 2))
    allocation_method: Mapped[str] = mapped_column(String(16), server_default="weight")
    allocation_reason: Mapped[str] = mapped_column(Text, server_default="")
    description: Mapped[str] = mapped_column(String(200), server_default="")
