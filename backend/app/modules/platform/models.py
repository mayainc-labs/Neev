"""Platform tables. Prefix: plat_.

Work package 1: company, GST registrations, financial years, periods, settings.
"""

from datetime import date, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import (
    ARRAY,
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
    false,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.db import Base
from app.core.tenancy import CURRENT_ORG_SQL, TenantMixin


class User(Base):
    """A person who can sign in. Clerk authenticates the person. Global: not in one organisation.

    The access to each organisation is in plat_memberships. status = 'disabled' blocks the person on
    the whole platform. A user is never deleted, because the audit trail refers to it.
    """

    __tablename__ = "plat_users"
    __table_args__ = (CheckConstraint("status IN ('active', 'disabled')", name="status"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    clerk_user_id: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    email: Mapped[str] = mapped_column(String(320))
    full_name: Mapped[str] = mapped_column(String(200), default="")
    phone: Mapped[str] = mapped_column(String(20), default="")
    status: Mapped[str] = mapped_column(String(16), default="active", server_default="active")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class Organization(Base):
    """A business that uses Neev. Each tenant row belongs to one organisation (column org_id)."""

    __tablename__ = "plat_organizations"
    __table_args__ = (
        CheckConstraint("status IN ('active', 'suspended', 'closed')", name="status"),
        CheckConstraint("plan IN ('solo', 'team', 'business')", name="plan"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(200))
    slug: Mapped[str] = mapped_column(String(64), unique=True)
    trades: Mapped[list[str]] = mapped_column(ARRAY(String(32)), server_default="{}")
    plan: Mapped[str] = mapped_column(String(16), server_default="business")
    status: Mapped[str] = mapped_column(String(16), server_default="active")
    created_by: Mapped[int | None] = mapped_column(ForeignKey("plat_users.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Membership(Base):
    """A user's access to one organisation. A user can be a member of many organisations.

    The roles of the user in the organisation are in plat_user_roles (roles belong to one organisation).
    """

    __tablename__ = "plat_memberships"
    __table_args__ = (
        CheckConstraint("status IN ('active', 'disabled')", name="status"),
        UniqueConstraint("org_id", "user_id", name="uq_plat_memberships_org_user"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    org_id: Mapped[int] = mapped_column(ForeignKey("plat_organizations.id"))
    user_id: Mapped[int] = mapped_column(ForeignKey("plat_users.id"), index=True)
    # A new member is disabled until an administrator of the organisation activates the member.
    status: Mapped[str] = mapped_column(String(16), server_default="disabled")
    joined_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Invitation(Base):
    """An invitation for one email. Global: it is read before the person is a member.

    org_id NULL: an invitation from a super admin to register a new organisation (a director).
    With org_id: an invitation to join that organisation with the roles in role_codes.
    """

    __tablename__ = "plat_invitations"
    __table_args__ = (
        CheckConstraint("status IN ('pending', 'accepted', 'revoked')", name="status"),
        CheckConstraint("email = lower(email)", name="email_lower"),
        CheckConstraint("email_status IN ('not_sent', 'sent', 'failed')", name="email_status"),
        Index(
            "uq_plat_invitations_pending",
            func.coalesce(text("org_id"), text("0")),
            "email",
            unique=True,
            postgresql_where=text("status = 'pending'"),
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    org_id: Mapped[int | None] = mapped_column(ForeignKey("plat_organizations.id"), index=True)
    email: Mapped[str] = mapped_column(String(320), index=True)
    role_codes: Mapped[list[str]] = mapped_column(ARRAY(String(32)), server_default="{}")
    status: Mapped[str] = mapped_column(String(16), server_default="pending")
    invited_by: Mapped[int] = mapped_column(ForeignKey("plat_users.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    accepted_by: Mapped[int | None] = mapped_column(ForeignKey("plat_users.id"))
    accepted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # The invitation email (plan 2026-12-10): the result of the last try, and when it was.
    email_status: Mapped[str] = mapped_column(String(16), server_default="not_sent")
    email_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    email_error: Mapped[str] = mapped_column(String(300), server_default="")


class Audited:
    """Columns that every ERP table has: who created the row and when it changed.

    The full history of changes goes to the audit trail (work package 3).
    """

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )
    created_by: Mapped[int | None] = mapped_column(ForeignKey("plat_users.id"))


class Company(TenantMixin, Audited, Base):
    """The company profile of one organisation. One row for each organisation."""

    __tablename__ = "plat_company"
    __table_args__ = (
        UniqueConstraint("org_id", name="uq_plat_company_org"),
        CheckConstraint("default_costing_pool IN ('per_location', 'company_wide')", name="costing_pool"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    legal_name: Mapped[str] = mapped_column(String(200))
    trade_name: Mapped[str] = mapped_column(String(200), default="")
    pan: Mapped[str] = mapped_column(String(10))
    address: Mapped[str] = mapped_column(Text, default="")
    state_code: Mapped[str] = mapped_column(String(2))
    # Decision D1: the costing pool for a new financial year. Each year keeps its own value.
    default_costing_pool: Mapped[str] = mapped_column(String(16), default="per_location")


class GstRegistration(TenantMixin, Audited, Base):
    """A GSTIN of the company. One for each state where the company is registered."""

    __tablename__ = "plat_gst_registrations"
    __table_args__ = (UniqueConstraint("org_id", "gstin", name="uq_plat_gst_registrations_org_gstin"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    gstin: Mapped[str] = mapped_column(String(15))
    state_code: Mapped[str] = mapped_column(String(2))
    address: Mapped[str] = mapped_column(Text, default="")
    active_from: Mapped[date] = mapped_column(Date)
    active_to: Mapped[date | None] = mapped_column(Date)


class FinancialYear(TenantMixin, Audited, Base):
    """An Indian financial year, 1 April to 31 March. Code: '2026-27'."""

    __tablename__ = "plat_financial_years"
    __table_args__ = (
        CheckConstraint("costing_pool IN ('per_location', 'company_wide')", name="costing_pool"),
        CheckConstraint("end_date > start_date", name="dates"),
        UniqueConstraint("org_id", "code", name="uq_plat_financial_years_org_code"),
        UniqueConstraint("org_id", "start_date", name="uq_plat_financial_years_org_start"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(7))
    start_date: Mapped[date] = mapped_column(Date)
    end_date: Mapped[date] = mapped_column(Date)
    costing_pool: Mapped[str] = mapped_column(String(16))
    # Set by the posting engine at the first posting in the year. After that the costing pool is fixed (D1).
    first_posting_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    periods: Mapped[list["Period"]] = relationship(back_populates="financial_year", order_by="Period.start_date")


class Period(TenantMixin, Audited, Base):
    """One calendar month of a financial year. A closed period accepts no posting (D2)."""

    __tablename__ = "plat_periods"
    __table_args__ = (
        CheckConstraint("status IN ('open', 'closed')", name="status"),
        UniqueConstraint("financial_year_id", "start_date", name="uq_plat_periods_year_start"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    financial_year_id: Mapped[int] = mapped_column(ForeignKey("plat_financial_years.id"), index=True)
    start_date: Mapped[date] = mapped_column(Date)
    end_date: Mapped[date] = mapped_column(Date)
    status: Mapped[str] = mapped_column(String(8), default="open")
    closed_by: Mapped[int | None] = mapped_column(ForeignKey("plat_users.id"))
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    reopened_by: Mapped[int | None] = mapped_column(ForeignKey("plat_users.id"))
    reopened_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    reopen_reason: Mapped[str] = mapped_column(Text, default="")

    financial_year: Mapped[FinancialYear] = relationship(back_populates="periods")


class Setting(TenantMixin, Base):
    """A company setting. Known keys and their defaults are in service.SETTING_DEFAULTS."""

    __tablename__ = "plat_settings"

    org_id: Mapped[int] = mapped_column(
        ForeignKey("plat_organizations.id"), primary_key=True, server_default=text(f"({CURRENT_ORG_SQL})")
    )
    key: Mapped[str] = mapped_column(String(64), primary_key=True)
    value: Mapped[str] = mapped_column(String(200))
    changed_by: Mapped[int | None] = mapped_column(ForeignKey("plat_users.id"))
    changed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


# --- Work package 2: roles, permissions, approval limits --------------------------------------


class Role(TenantMixin, Audited, Base):
    """A set of permissions. The `director` role has every permission (all_permissions = true)."""

    __tablename__ = "plat_roles"
    __table_args__ = (UniqueConstraint("org_id", "code", name="uq_plat_roles_org_code"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(32))
    name: Mapped[str] = mapped_column(String(100))
    all_permissions: Mapped[bool] = mapped_column(Boolean, default=False)
    is_system: Mapped[bool] = mapped_column(Boolean, default=False)  # seeded; cannot be deleted


class RolePermission(TenantMixin, Base):
    __tablename__ = "plat_role_permissions"

    role_id: Mapped[int] = mapped_column(ForeignKey("plat_roles.id", ondelete="CASCADE"), primary_key=True)
    code: Mapped[str] = mapped_column(String(64), primary_key=True)


class UserRole(TenantMixin, Base):
    __tablename__ = "plat_user_roles"

    user_id: Mapped[int] = mapped_column(ForeignKey("plat_users.id"), primary_key=True)
    role_id: Mapped[int] = mapped_column(ForeignKey("plat_roles.id"), primary_key=True)


class ApprovalLimit(TenantMixin, Audited, Base):
    """The highest document amount that a role can approve for one document type.

    max_amount NULL = no limit. No row = the role cannot approve this type (fail closed).
    """

    __tablename__ = "plat_approval_limits"
    __table_args__ = (
        UniqueConstraint("role_id", "document_type", name="uq_plat_approval_limits_role_type"),
        CheckConstraint("max_amount IS NULL OR max_amount >= 0", name="max_amount"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    role_id: Mapped[int] = mapped_column(ForeignKey("plat_roles.id", ondelete="CASCADE"))
    document_type: Mapped[str] = mapped_column(String(32))
    max_amount: Mapped[Decimal | None] = mapped_column(Numeric(18, 2))


# --- Work package 3: audit trail, numbering, idempotency ---------------------------------------


class AuditLog(TenantMixin, Base):
    """One row for each change to business data. Insert only: a database trigger refuses UPDATE and DELETE."""

    __tablename__ = "plat_audit_log"
    org_optional = True
    __table_args__ = (Index("ix_plat_audit_log_entity", "entity_type", "entity_id"),)

    # NULL for a platform event that is not in one organisation (for example a Clerk webhook).
    org_id: Mapped[int | None] = mapped_column(  # type: ignore[assignment]
        ForeignKey("plat_organizations.id"), index=True, server_default=text(f"({CURRENT_ORG_SQL})")
    )
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), index=True)
    actor_id: Mapped[int | None] = mapped_column(ForeignKey("plat_users.id"), index=True)
    actor_label: Mapped[str] = mapped_column(String(64))  # user email, "cli", or "clerk_webhook"
    action: Mapped[str] = mapped_column(String(64))
    entity_type: Mapped[str] = mapped_column(String(64))
    entity_id: Mapped[str] = mapped_column(String(64))
    before: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    after: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    reason: Mapped[str] = mapped_column(Text, default="")
    request_id: Mapped[str] = mapped_column(String(64), default="")


class NumberSeries(TenantMixin, Base):
    """The next number of one document type in one financial year: GRN/26-27/0001."""

    __tablename__ = "plat_number_series"
    __table_args__ = (
        UniqueConstraint("org_id", "document_type", "financial_year_id", name="uq_plat_number_series_type_year"),
        CheckConstraint("next_number >= 1", name="next_number"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    document_type: Mapped[str] = mapped_column(String(32))
    financial_year_id: Mapped[int] = mapped_column(ForeignKey("plat_financial_years.id"))
    prefix: Mapped[str] = mapped_column(String(32))
    next_number: Mapped[int] = mapped_column(default=1)
    padding: Mapped[int] = mapped_column(default=4)


class IdempotencyKey(TenantMixin, Base):
    """The saved answer to a create or submit request, by its Idempotency-Key header."""

    __tablename__ = "plat_idempotency_keys"

    user_id: Mapped[int] = mapped_column(ForeignKey("plat_users.id"), primary_key=True)
    key: Mapped[str] = mapped_column(String(64), primary_key=True)
    endpoint: Mapped[str] = mapped_column(String(128))
    status_code: Mapped[int]
    response: Mapped[dict[str, Any]] = mapped_column(JSONB)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class ApprovalRequest(TenantMixin, Base):
    """One submission of a document for approval. This table is the approval queue.

    A document module writes a row when a document is submitted. The queue does not read module
    tables: the row holds what the queue shows (number, party, amount, summary). A returned
    document can be submitted again; that makes a new row.
    """

    __tablename__ = "plat_approval_requests"
    __table_args__ = (
        CheckConstraint("status IN ('pending', 'approved', 'returned', 'rejected')", name="status"),
        CheckConstraint("amount >= 0", name="amount"),
        CheckConstraint("(status = 'pending') = (decided_at IS NULL)", name="decided"),
        CheckConstraint("(status = 'pending') = (decided_by IS NULL)", name="decided_by"),
        # One open request for each document.
        Index(
            "uq_plat_approval_requests_pending",
            "document_type",
            "document_id",
            unique=True,
            postgresql_where="status = 'pending'",
        ),
        Index("ix_plat_approval_requests_status_type", "status", "document_type"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    document_type: Mapped[str] = mapped_column(String(32))
    document_id: Mapped[int] = mapped_column(BigInteger)
    number: Mapped[str] = mapped_column(String(40))
    document_date: Mapped[date] = mapped_column(Date)
    amount: Mapped[Decimal] = mapped_column(Numeric(18, 2))
    party_id: Mapped[int | None] = mapped_column()
    party_name: Mapped[str] = mapped_column(String(200), server_default="")
    flag: Mapped[str] = mapped_column(String(200), server_default="")
    # For the location scope of users (inv_user_locations). NULL: the document has no location.
    location_id: Mapped[int | None] = mapped_column(ForeignKey("inv_locations.id"), index=True)
    # True when the document covers several locations: only an approver with no location limit sees it.
    all_locations: Mapped[bool] = mapped_column(Boolean, server_default=false())
    summary: Mapped[dict[str, Any]] = mapped_column(JSONB, server_default="{}")
    status: Mapped[str] = mapped_column(String(10), server_default="pending")
    submitted_by: Mapped[int] = mapped_column(ForeignKey("plat_users.id"))
    submitted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    decided_by: Mapped[int | None] = mapped_column(ForeignKey("plat_users.id"))
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    reason: Mapped[str] = mapped_column(Text, server_default="")
    override_reason: Mapped[str] = mapped_column(Text, server_default="")


class UserGuide(TenantMixin, Base):
    """One guide (a tour, or the hidden checklist) that one user has seen."""

    __tablename__ = "plat_user_guides"

    org_id: Mapped[int] = mapped_column(
        ForeignKey("plat_organizations.id"), primary_key=True, server_default=text(f"({CURRENT_ORG_SQL})")
    )
    user_id: Mapped[int] = mapped_column(ForeignKey("plat_users.id", ondelete="CASCADE"), primary_key=True)
    guide_key: Mapped[str] = mapped_column(String(40), primary_key=True)
    seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
