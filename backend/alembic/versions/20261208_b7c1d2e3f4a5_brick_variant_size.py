"""brick variant size: a brick item can have L x W x H (all three or none)

Revision ID: b7c1d2e3f4a5
Revises: 66ca83a0e6c0
Create Date: 2026-12-08 11:00:00
"""

from collections.abc import Sequence

from alembic import op

revision: str = "b7c1d2e3f4a5"
down_revision: str | None = "66ca83a0e6c0"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

AAC_BJM = (
    " OR (kind = 'aac' AND brand_id IS NOT NULL AND length_mm > 0 AND width_mm > 0 AND height_mm > 0"
    " AND cbm_per_piece > 0)"
    " OR (kind = 'bjm' AND brand_id IS NOT NULL AND kg_per_bag > 0)"
)
OLD_BRICK = "(kind = 'brick' AND brick_mark_id IS NOT NULL AND brick_quality_id IS NOT NULL AND brand_id IS NULL)"
NEW_BRICK = (
    "(kind = 'brick' AND brick_mark_id IS NOT NULL AND brick_quality_id IS NOT NULL AND brand_id IS NULL"
    " AND ((length_mm IS NULL AND width_mm IS NULL AND height_mm IS NULL AND cbm_per_piece IS NULL)"
    " OR (length_mm > 0 AND width_mm > 0 AND height_mm > 0 AND cbm_per_piece > 0)))"
)


def upgrade() -> None:
    op.drop_constraint("kind_columns", "cat_variants", type_="check")
    op.create_check_constraint("kind_columns", "cat_variants", NEW_BRICK + AAC_BJM)


def downgrade() -> None:
    op.drop_constraint("kind_columns", "cat_variants", type_="check")
    op.create_check_constraint("kind_columns", "cat_variants", OLD_BRICK + AAC_BJM)
