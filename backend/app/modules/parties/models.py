"""Party tables. Prefix: pty_.

A party is one legal person or business. A customer that also supplies is one party with two kinds.
"""

from decimal import Decimal

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.db import Base
from app.core.tenancy import TenantMixin
from app.modules.platform import Audited

PARTY_KINDS = ("customer", "supplier", "transporter", "labour_contractor", "employee", "associate")
_KINDS_SQL = ", ".join(f"'{k}'" for k in PARTY_KINDS)


class BusinessGroup(TenantMixin, Audited, Base):
    """Parties that belong together, for consolidated views only. A group has no ledger."""

    __tablename__ = "pty_business_groups"
    __table_args__ = (UniqueConstraint("org_id", "name", name="uq_pty_business_groups_org_name"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(200))


class Party(TenantMixin, Audited, Base):
    __tablename__ = "pty_parties"
    __table_args__ = (
        CheckConstraint(f"kinds <@ ARRAY[{_KINDS_SQL}]::varchar[] AND cardinality(kinds) >= 1", name="kinds"),
        CheckConstraint("credit_limit >= 0", name="credit_limit"),
        CheckConstraint("payment_term_days BETWEEN 0 AND 365", name="payment_term_days"),
        # One party for each PAN: a PAN is one legal person.
        Index("uq_pty_parties_pan", "org_id", "pan", unique=True, postgresql_where=text("pan <> ''")),
        Index("ix_pty_parties_kinds", "kinds", postgresql_using="gin"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    legal_name: Mapped[str] = mapped_column(String(200), index=True)
    trade_name: Mapped[str] = mapped_column(String(200), server_default="")
    kinds: Mapped[list[str]] = mapped_column(ARRAY(String(24)))
    business_group_id: Mapped[int | None] = mapped_column(ForeignKey("pty_business_groups.id"))
    pan: Mapped[str] = mapped_column(String(10), server_default="")
    phone: Mapped[str] = mapped_column(String(20), server_default="")
    email: Mapped[str] = mapped_column(String(200), server_default="")
    address: Mapped[str] = mapped_column(Text, server_default="")
    # 0 means no credit: cash or advance only. The credit check comes with sales (Phase 4).
    credit_limit: Mapped[Decimal] = mapped_column(Numeric(18, 2), server_default="0")
    payment_term_days: Mapped[int] = mapped_column(Integer, server_default="0")
    active: Mapped[bool] = mapped_column(Boolean, server_default=text("true"))

    gstins: Mapped[list["PartyGstin"]] = relationship(order_by="PartyGstin.id")
    sites: Mapped[list["Site"]] = relationship(order_by="Site.id")


class PartyGstin(TenantMixin, Audited, Base):
    """A GST registration of a party. A party can have one in each state."""

    __tablename__ = "pty_party_gstins"
    __table_args__ = (UniqueConstraint("org_id", "gstin", name="uq_pty_party_gstins_org_gstin"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    party_id: Mapped[int] = mapped_column(ForeignKey("pty_parties.id"), index=True)
    gstin: Mapped[str] = mapped_column(String(15))
    state_code: Mapped[str] = mapped_column(String(2))
    billing_address: Mapped[str] = mapped_column(Text, server_default="")
    active: Mapped[bool] = mapped_column(Boolean, server_default=text("true"))


class Site(TenantMixin, Audited, Base):
    """A delivery site of a customer."""

    __tablename__ = "pty_sites"
    __table_args__ = (UniqueConstraint("party_id", "name", name="uq_pty_sites_party_name"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    party_id: Mapped[int] = mapped_column(ForeignKey("pty_parties.id"), index=True)
    name: Mapped[str] = mapped_column(String(200))
    address: Mapped[str] = mapped_column(Text, server_default="")
    state_code: Mapped[str] = mapped_column(String(2), server_default="")
    contact_name: Mapped[str] = mapped_column(String(200), server_default="")
    contact_phone: Mapped[str] = mapped_column(String(20), server_default="")
    active: Mapped[bool] = mapped_column(Boolean, server_default=text("true"))


class Vehicle(TenantMixin, Audited, Base):
    """A truck or tractor. No owner means a company vehicle."""

    __tablename__ = "pty_vehicles"
    __table_args__ = (
        CheckConstraint("capacity_kg > 0", name="capacity_kg"),
        UniqueConstraint("org_id", "registration_number", name="uq_pty_vehicles_org_registration_number"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    registration_number: Mapped[str] = mapped_column(String(12))
    owner_party_id: Mapped[int | None] = mapped_column(ForeignKey("pty_parties.id"), index=True)
    capacity_kg: Mapped[Decimal] = mapped_column(Numeric(18, 4))
    active: Mapped[bool] = mapped_column(Boolean, server_default=text("true"))


class Driver(TenantMixin, Audited, Base):
    __tablename__ = "pty_drivers"
    __table_args__ = (
        Index(
            "uq_pty_drivers_licence",
            "org_id",
            "licence_number",
            unique=True,
            postgresql_where=text("licence_number <> ''"),
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(200))
    phone: Mapped[str] = mapped_column(String(20), server_default="")
    licence_number: Mapped[str] = mapped_column(String(20), server_default="")
    active: Mapped[bool] = mapped_column(Boolean, server_default=text("true"))
