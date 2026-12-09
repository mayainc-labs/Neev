"""Ledger tables. Prefix: led_. Only app.posting writes them (rule 2).

The rows are immutable (rule 3). Database triggers refuse UPDATE, DELETE, and TRUNCATE.
A deferred constraint trigger checks that each journal entry balances at commit.
"""

from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base
from app.core.tenancy import TenantMixin


class JournalEntry(TenantMixin, Base):
    """The header of one posting batch: journal lines and stock movements of one source document."""

    __tablename__ = "led_journal_entries"
    __table_args__ = (
        # A document posts once, and is reversed at most once.
        UniqueConstraint("source_type", "source_id", "is_reversal", name="uq_led_journal_entries_source"),
        CheckConstraint("is_reversal = (reverses_entry_id IS NOT NULL)", name="reversal_link"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    source_type: Mapped[str] = mapped_column(String(32))
    source_id: Mapped[int] = mapped_column(BigInteger)
    is_reversal: Mapped[bool] = mapped_column(Boolean)
    reverses_entry_id: Mapped[int | None] = mapped_column(ForeignKey("led_journal_entries.id"), unique=True)
    posting_date: Mapped[date] = mapped_column(Date, index=True)
    period_id: Mapped[int] = mapped_column(ForeignKey("plat_periods.id"))
    posted_by: Mapped[int] = mapped_column(ForeignKey("plat_users.id"))
    posted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    memo: Mapped[str] = mapped_column(Text, server_default="")


class JournalLine(TenantMixin, Base):
    __tablename__ = "led_journal_lines"
    __table_args__ = (
        CheckConstraint("debit >= 0 AND credit >= 0", name="not_negative"),
        CheckConstraint("(debit = 0) <> (credit = 0)", name="debit_or_credit"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    entry_id: Mapped[int] = mapped_column(ForeignKey("led_journal_entries.id"), index=True)
    account_id: Mapped[int] = mapped_column(ForeignKey("acc_accounts.id"), index=True)
    party_id: Mapped[int | None] = mapped_column(ForeignKey("pty_parties.id"), index=True)
    debit: Mapped[Decimal] = mapped_column(Numeric(18, 2))
    credit: Mapped[Decimal] = mapped_column(Numeric(18, 2))
    memo: Mapped[str] = mapped_column(Text, server_default="")


class Lot(TenantMixin, Base):
    """One purchase consignment of one variant (traceability). Its stock is the sum of its movements."""

    __tablename__ = "led_lots"
    __table_args__ = (
        CheckConstraint("quantity > 0", name="quantity"),
        CheckConstraint("value >= 0 AND landed_unit_cost >= 0", name="value"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    entry_id: Mapped[int] = mapped_column(ForeignKey("led_journal_entries.id"), index=True)
    variant_id: Mapped[int] = mapped_column(ForeignKey("cat_variants.id"), index=True)
    supplier_party_id: Mapped[int | None] = mapped_column(ForeignKey("pty_parties.id"))
    vehicle_id: Mapped[int | None] = mapped_column(ForeignKey("pty_vehicles.id"))
    receipt_date: Mapped[date] = mapped_column(Date)
    quantity: Mapped[Decimal] = mapped_column(Numeric(18, 4))
    value: Mapped[Decimal] = mapped_column(Numeric(18, 2))  # the landed value of the receipt
    landed_unit_cost: Mapped[Decimal] = mapped_column(Numeric(18, 4))  # value / quantity, for information


class StockMovement(TenantMixin, Base):
    __tablename__ = "led_stock_movements"
    __table_args__ = (
        CheckConstraint("quantity <> 0", name="quantity"),
        CheckConstraint("unit_cost >= 0", name="unit_cost"),
        CheckConstraint("value * quantity >= 0", name="value_sign"),
        Index("ix_led_stock_movements_variant_location", "variant_id", "location_id"),
        Index("ix_led_stock_movements_variant_location_date", "variant_id", "location_id", "posting_date"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    entry_id: Mapped[int] = mapped_column(ForeignKey("led_journal_entries.id"), index=True)
    source_type: Mapped[str] = mapped_column(String(32))
    source_id: Mapped[int] = mapped_column(BigInteger)
    posting_date: Mapped[date] = mapped_column(Date)
    variant_id: Mapped[int] = mapped_column(ForeignKey("cat_variants.id"))
    location_id: Mapped[int] = mapped_column(ForeignKey("inv_locations.id"))
    lot_id: Mapped[int | None] = mapped_column(ForeignKey("led_lots.id"), index=True)
    quantity: Mapped[Decimal] = mapped_column(Numeric(18, 4))  # base unit; + in, - out
    unit_cost: Mapped[Decimal] = mapped_column(Numeric(18, 4))  # |value / quantity|, for information
    value: Mapped[Decimal] = mapped_column(Numeric(18, 2))  # as given by the posting rule; sign of quantity
