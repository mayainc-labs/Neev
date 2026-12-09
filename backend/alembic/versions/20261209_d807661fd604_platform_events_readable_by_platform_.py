"""platform events readable by platform sessions

Revision ID: d807661fd604
Revises: 451a14e27c44
Create Date: 2026-12-09 17:42:26.940196
"""

from collections.abc import Sequence

from alembic import op
from app.core.tenancy import CURRENT_ORG_SQL, optional_read_policy

revision: str = "d807661fd604"
down_revision: str | None = "451a14e27c44"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # INSERT ... RETURNING checks the read policy. A platform event (org_id NULL) written by a session
    # without an organisation must be readable by that session.
    op.execute("DROP POLICY tenant_read ON plat_audit_log")
    for statement in optional_read_policy("plat_audit_log"):
        op.execute(statement)


def downgrade() -> None:
    op.execute("DROP POLICY tenant_read ON plat_audit_log")
    op.execute(f"CREATE POLICY tenant_read ON plat_audit_log FOR SELECT USING (org_id = {CURRENT_ORG_SQL})")
