"""Accounting tables. Prefix: acc_. Journal rows are ledger rows in app.posting (led_).

Phase 1 has the structure of the chart of accounts only. The real accounts come from the CA.
"""

from sqlalchemy import Boolean, CheckConstraint, ForeignKey, String, UniqueConstraint, text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base
from app.core.tenancy import TenantMixin
from app.modules.platform import Audited

ACCOUNT_TYPES = ("asset", "liability", "equity", "income", "expense")


class Account(TenantMixin, Audited, Base):
    """A group account holds other accounts. Only a posting account takes journal lines."""

    __tablename__ = "acc_accounts"
    __table_args__ = (
        UniqueConstraint("org_id", "code", name="uq_acc_accounts_org_code"),
        CheckConstraint("type IN ('asset', 'liability', 'equity', 'income', 'expense')", name="type"),
        CheckConstraint("code ~ '^[A-Z0-9][A-Z0-9.-]{0,19}$'", name="code"),
        CheckConstraint("parent_id IS NULL OR parent_id <> id", name="not_own_parent"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(20))
    name: Mapped[str] = mapped_column(String(200))
    type: Mapped[str] = mapped_column(String(10))
    parent_id: Mapped[int | None] = mapped_column(ForeignKey("acc_accounts.id"), index=True)
    is_posting: Mapped[bool] = mapped_column(Boolean)
    active: Mapped[bool] = mapped_column(Boolean, server_default=text("true"))
