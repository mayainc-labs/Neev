"""Multi-tenancy: each business is an organisation, and each tenant row has `org_id`.

There are two locks on the data (plan docs/plans/2026-12-09-client-onboarding.md, D1 and D2):

1. The application. `set_org(session, org_id)` puts the organisation on the session. Then:
   - each ORM SELECT gets `WHERE org_id = :org` for each tenant model (`with_loader_criteria`);
   - each new tenant object gets `org_id` before the flush.
2. The database. Each transaction of the session runs `set_config('app.org_id', …, true)`. The app
   connects with the role `neev_app`, which is not the table owner, and PostgreSQL Row-Level Security
   shows only the rows of that organisation. A query that forgets the filter cannot see other data.

Without an organisation on the session, the tenant tables show no rows, and an insert fails.
"""

from typing import Any

from sqlalchemy import ForeignKey, event, text
from sqlalchemy.engine import Connection, Engine
from sqlalchemy.orm import Mapped, ORMExecuteState, Session, declared_attr, mapped_column, with_loader_criteria

ORG_KEY = "org_id"
APP_ROLE = "neev_app"

# The value of the setting, or NULL when it is not set (never an error).
CURRENT_ORG_SQL = "NULLIF(current_setting('app.org_id', true), '')::integer"

# Tables without org_id. Everything else must be a tenant table (tests/test_tenancy.py checks it).
GLOBAL_TABLES = frozenset(
    {"plat_users", "plat_organizations", "plat_memberships", "plat_invitations", "alembic_version"}
)


class TenantMixin:
    """Add to each model that belongs to one organisation."""

    @declared_attr
    def org_id(cls) -> Mapped[int]:
        return mapped_column(
            ForeignKey("plat_organizations.id"),
            index=True,
            server_default=text(f"({CURRENT_ORG_SQL})"),
        )


class NoOrganisationError(RuntimeError):
    """Tenant data was written without an organisation on the session."""


def current_org(session: Session) -> int | None:
    value = session.info.get(ORG_KEY)
    return int(value) if value is not None else None


def _apply_setting(connection: Connection, org_id: int | None) -> None:
    connection.execute(
        text("SELECT set_config('app.org_id', :org, true)"),
        {"org": "" if org_id is None else str(org_id)},
    )


def set_org(session: Session, org_id: int | None) -> None:
    """Put the organisation on the session, also for the open transaction."""
    session.info[ORG_KEY] = org_id
    if session.in_transaction():
        _apply_setting(session.connection(), org_id)


@event.listens_for(Session, "after_begin")
def _on_begin(session: Session, _transaction: Any, connection: Connection) -> None:
    if ORG_KEY in session.info:
        _apply_setting(connection, current_org(session))


@event.listens_for(Session, "do_orm_execute")
def _filter_by_org(state: ORMExecuteState) -> None:
    org_id = current_org(state.session)
    if org_id is None or not state.is_select or state.is_column_load or state.is_relationship_load:
        return
    state.statement = state.statement.options(
        with_loader_criteria(TenantMixin, lambda cls: cls.org_id == org_id, include_aliases=True)
    )


@event.listens_for(Session, "before_flush")
def _stamp_org(session: Session, _context: Any, _instances: Any) -> None:
    for obj in session.new:
        if isinstance(obj, TenantMixin) and getattr(obj, "org_id", None) is None:
            org_id = current_org(session)
            if org_id is None and getattr(obj, "org_optional", False):
                continue
            if org_id is None:
                raise NoOrganisationError(f"{type(obj).__name__} needs an organisation")
            obj.org_id = org_id


def use_app_role(engine: Engine, role: str = APP_ROLE) -> None:
    """Each new connection of this engine works as `role`, so Row-Level Security applies."""

    @event.listens_for(engine, "connect")
    def _set_role(dbapi_connection: Any, _record: Any) -> None:
        cursor = dbapi_connection.cursor()
        cursor.execute(f'SET ROLE "{role}"')
        cursor.close()
        dbapi_connection.commit()


def optional_read_policy(table: str) -> list[str]:
    """The read policy of an `org_optional` table: the current organisation, or platform rows for a platform session."""
    return [
        f"CREATE POLICY tenant_read ON {table} FOR SELECT "
        f"USING (org_id = {CURRENT_ORG_SQL} OR (org_id IS NULL AND {CURRENT_ORG_SQL} IS NULL))",
    ]


def rls_sql(table: str, org_optional: bool = False) -> list[str]:
    """SQL that turns on Row-Level Security for a tenant table. Use it in each migration of a new table.

    `org_optional`: a row with org_id NULL (a platform event) can be inserted. Only a session without an
    organisation (a platform request) reads it; no tenant reads it. INSERT ... RETURNING also needs the read
    policy, so the platform session must read its own row.
    """
    if org_optional:
        return [
            f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY",
            *optional_read_policy(table),
            f"CREATE POLICY tenant_insert ON {table} FOR INSERT "
            f"WITH CHECK (org_id IS NULL OR org_id = {CURRENT_ORG_SQL})",
        ]
    return [
        f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY",
        f"CREATE POLICY tenant_isolation ON {table} USING (org_id = {CURRENT_ORG_SQL}) "
        f"WITH CHECK (org_id = {CURRENT_ORG_SQL})",
    ]
