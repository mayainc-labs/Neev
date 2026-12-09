"""invitation email status

Revision ID: 162a9d5452f2
Revises: d807661fd604
Create Date: 2026-12-09 23:50:30.859484
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "162a9d5452f2"
down_revision: str | None = "d807661fd604"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # The result of the last invitation email (plan 2026-12-10-invitation-email-ses.md).
    op.add_column(
        "plat_invitations", sa.Column("email_status", sa.String(length=16), server_default="not_sent", nullable=False)
    )
    op.add_column("plat_invitations", sa.Column("email_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column(
        "plat_invitations", sa.Column("email_error", sa.String(length=300), server_default="", nullable=False)
    )
    op.create_check_constraint(
        op.f("ck_plat_invitations_email_status"), "plat_invitations", "email_status IN ('not_sent', 'sent', 'failed')"
    )


def downgrade() -> None:
    op.drop_constraint(op.f("ck_plat_invitations_email_status"), "plat_invitations", type_="check")
    op.drop_column("plat_invitations", "email_error")
    op.drop_column("plat_invitations", "email_at")
    op.drop_column("plat_invitations", "email_status")
