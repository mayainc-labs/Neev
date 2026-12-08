"""variant loss tolerance

Revision ID: 417052247a1f
Revises: b7c1d2e3f4a5
Create Date: 2026-12-08 11:51:21.759805
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "417052247a1f"
down_revision: str | None = "b7c1d2e3f4a5"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "cat_variants",
        sa.Column("loss_tolerance_pct", sa.Numeric(precision=7, scale=4), server_default=sa.text("0"), nullable=False),
    )
    op.create_check_constraint(
        "loss_tolerance_pct", "cat_variants", "loss_tolerance_pct >= 0 AND loss_tolerance_pct <= 100"
    )


def downgrade() -> None:
    op.drop_constraint("loss_tolerance_pct", "cat_variants", type_="check")
    op.drop_column("cat_variants", "loss_tolerance_pct")
