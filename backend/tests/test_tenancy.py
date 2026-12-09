"""Multi-tenancy: the data of one organisation is never seen by another (plan D1, D2).

These tests are the guard for each new table and each new endpoint:

- each table is global or has org_id and Row-Level Security;
- with organisation B on the session, no row of organisation A is seen, also by raw SQL;
- a member of B cannot read A's data through any GET endpoint, or ask for A by its header.
"""

from collections.abc import Iterator
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import inspect, select, text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session

from app.core.db import Base, get_session
from app.core.tenancy import GLOBAL_TABLES, NoOrganisationError, TenantMixin, current_org, set_org
from app.main import app
from app.modules.parties.models import Party
from app.modules.platform.auth import get_current_user, get_token_verifier
from app.modules.platform.models import Membership, Organization, Role, UserRole
from app.modules.platform.permissions import get_permission_checker
from tests.fixtures import DEFAULT_ORG, add_user

MARKER = "ORGONESECRET"  # in organisation 1's data; must never appear for organisation 2


def tenant_tables() -> list[str]:
    return sorted(t for t in Base.metadata.tables if t not in GLOBAL_TABLES)


# --- The schema ------------------------------------------------------------------------------


def test_each_table_is_global_or_a_tenant_table() -> None:
    for mapper in Base.registry.mappers:
        table = mapper.local_table.name
        if table in GLOBAL_TABLES:
            assert not issubclass(mapper.class_, TenantMixin), table
        else:
            assert issubclass(mapper.class_, TenantMixin), f"{table} must use TenantMixin"
            assert "org_id" in mapper.local_table.c, table


def test_each_tenant_table_has_row_level_security(db_session: Session) -> None:
    rows = db_session.execute(
        text(
            "SELECT c.relname, c.relrowsecurity, count(p.policyname) FROM pg_class c "
            "LEFT JOIN pg_policies p ON p.tablename = c.relname "
            "WHERE c.relkind = 'r' AND c.relnamespace = 'public'::regnamespace GROUP BY c.relname, c.relrowsecurity"
        )
    ).all()
    state = {name: (rls, policies) for name, rls, policies in rows}
    for table in tenant_tables():
        rls, policies = state[table]
        assert rls and policies > 0, f"{table} needs Row-Level Security (app.core.tenancy.rls_sql)"


def test_tenant_unique_keys_include_org_id(db_session: Session) -> None:
    """A business key (number, code, name, GSTIN) is unique in one organisation, not in the platform."""
    inspector = inspect(db_session.connection())
    for table in tenant_tables():
        keys = [u["column_names"] for u in inspector.get_unique_constraints(table)]
        keys += [i["column_names"] for i in inspector.get_indexes(table) if i["unique"]]
        for columns in keys:
            parent_keyed = any(c.endswith("_id") for c in columns if c != "org_id")
            assert "org_id" in columns or parent_keyed, f"{table} {columns} must include org_id"


# --- The database lock (Row-Level Security) ---------------------------------------------------


@pytest.fixture
def two_orgs(db_session: Session) -> Iterator[int]:
    """Organisation 1 has a secret party. Organisation 2 is new and empty. Yields the id of 2."""
    db_session.add(Party(legal_name=f"{MARKER} Traders", kinds=["supplier"]))
    org = Organization(name="Second Business", slug="second-business")
    db_session.add(org)
    db_session.flush()
    yield org.id
    set_org(db_session, DEFAULT_ORG)


def test_raw_sql_sees_no_row_of_another_organisation(db_session: Session, two_orgs: int) -> None:
    set_org(db_session, two_orgs)
    for table in tenant_tables():
        count = db_session.execute(text(f"SELECT count(*) FROM {table} WHERE org_id <> :org"), {"org": two_orgs})  # noqa: S608
        assert count.scalar_one() == 0, table


def test_a_row_cannot_be_written_into_another_organisation(db_session: Session, two_orgs: int) -> None:
    set_org(db_session, two_orgs)
    nested = db_session.begin_nested()
    with pytest.raises(DBAPIError, match="row-level security"):
        db_session.execute(
            text("INSERT INTO pty_business_groups (org_id, name) VALUES (:org, 'Moved')"), {"org": DEFAULT_ORG}
        )
    nested.rollback()
    updated = db_session.execute(text("UPDATE pty_parties SET legal_name = 'Taken' WHERE org_id = :org"), {"org": 1})
    assert updated.rowcount == 0  # type: ignore[attr-defined]


def test_without_an_organisation_nothing_is_seen_or_written(db_session: Session, two_orgs: int) -> None:
    set_org(db_session, None)
    assert db_session.execute(text("SELECT count(*) FROM pty_parties")).scalar_one() == 0
    assert db_session.scalars(select(Party)).all() == []
    db_session.add(Party(legal_name="Nobody", kinds=["supplier"]))
    with pytest.raises(NoOrganisationError):
        db_session.flush()
    db_session.rollback()


def test_the_orm_filter_also_works_without_the_database_lock(db_session: Session, two_orgs: int) -> None:
    """As the table owner, Row-Level Security is off: the application filter must still apply."""
    db_session.execute(text("RESET ROLE"))
    try:
        set_org(db_session, two_orgs)
        assert db_session.scalars(select(Party)).all() == []
        set_org(db_session, DEFAULT_ORG)
        assert any(MARKER in p.legal_name for p in db_session.scalars(select(Party)))
    finally:
        db_session.execute(text("SET ROLE neev_app"))


def test_the_same_business_key_is_allowed_in_two_organisations(db_session: Session, two_orgs: int) -> None:
    set_org(db_session, two_orgs)
    db_session.add(Party(legal_name=f"{MARKER} Traders", kinds=["supplier"]))
    db_session.flush()
    assert current_org(db_session) == two_orgs


# --- The application lock (API) ---------------------------------------------------------------


class FakeVerifier:
    """Accept the token text as the Clerk user id."""

    def verify(self, token: str) -> dict[str, Any]:
        return {"sub": token}


@pytest.fixture
def org2_client(db_session: Session, two_orgs: int) -> Iterator[tuple[TestClient, dict[str, str], int]]:
    """A director of organisation 2, signed in through the real dependencies (no override of the user)."""
    set_org(db_session, two_orgs)
    director = Role(code="director", name="Director", all_permissions=True)
    db_session.add(director)
    db_session.flush()
    user = add_user(db_session, "otherdirector", org_id=two_orgs)
    db_session.add(UserRole(user_id=user.id, role_id=director.id))
    db_session.flush()
    app.dependency_overrides[get_session] = lambda: db_session
    app.dependency_overrides[get_token_verifier] = lambda: FakeVerifier()
    app.dependency_overrides.pop(get_current_user, None)
    app.dependency_overrides.pop(get_permission_checker, None)
    with TestClient(app) as client:
        yield client, {"Authorization": f"Bearer {user.clerk_user_id}"}, two_orgs
    app.dependency_overrides.clear()


def _get_routes() -> list[str]:
    """Each GET endpoint without a path parameter, from the OpenAPI schema (so a new one is included)."""
    paths: dict[str, dict[str, Any]] = app.openapi()["paths"]
    return sorted(p for p, ops in paths.items() if "get" in ops and p.startswith("/api/v1") and "{" not in p)


def test_no_get_endpoint_shows_data_of_another_organisation(
    org2_client: tuple[TestClient, dict[str, str], int],
) -> None:
    client, headers, _ = org2_client
    routes = _get_routes()
    assert len(routes) > 20
    for path in routes:
        response = client.get(path, headers=headers)
        assert response.status_code < 500, path
        assert MARKER not in response.text, f"{path} shows data of another organisation"


def test_a_record_of_another_organisation_is_not_found(
    db_session: Session, org2_client: tuple[TestClient, dict[str, str], int]
) -> None:
    client, headers, _ = org2_client
    set_org(db_session, DEFAULT_ORG)
    secret_id = db_session.scalar(select(Party.id).where(Party.legal_name.contains(MARKER)))
    response = client.get(f"/api/v1/parties/{secret_id}", headers=headers)
    assert response.status_code == 404
    assert MARKER not in response.text


def test_the_org_header_never_gives_access_by_itself(org2_client: tuple[TestClient, dict[str, str], int]) -> None:
    client, headers, org2 = org2_client
    assert client.get("/api/v1/parties", headers={**headers, "X-Org-Id": str(DEFAULT_ORG)}).status_code == 403
    assert client.get("/api/v1/parties", headers={**headers, "X-Org-Id": str(org2)}).status_code == 200


def test_a_member_of_two_organisations_must_choose(
    db_session: Session, org2_client: tuple[TestClient, dict[str, str], int]
) -> None:
    client, headers, org2 = org2_client
    user_id = db_session.scalar(select(Membership.user_id).where(Membership.org_id == org2))
    assert user_id is not None
    db_session.add(Membership(org_id=DEFAULT_ORG, user_id=user_id, status="active"))
    set_org(db_session, DEFAULT_ORG)
    role_id = db_session.scalar(select(Role.id).where(Role.code == "director"))
    db_session.add(UserRole(user_id=user_id, role_id=role_id))
    db_session.flush()
    assert client.get("/api/v1/parties", headers=headers).status_code == 409
    listed = client.get("/api/v1/parties", headers={**headers, "X-Org-Id": str(DEFAULT_ORG)})
    assert listed.status_code == 200  # the member sees organisation 1 only when the user asks for it


def test_a_disabled_membership_has_no_access(
    db_session: Session, org2_client: tuple[TestClient, dict[str, str], int]
) -> None:
    client, headers, org2 = org2_client
    member = db_session.scalar(select(Membership).where(Membership.org_id == org2))
    assert member is not None
    member.status = "disabled"
    db_session.flush()
    assert client.get("/api/v1/parties", headers=headers).status_code == 403


def test_the_user_lists_only_own_organisations(
    db_session: Session, org2_client: tuple[TestClient, dict[str, str], int]
) -> None:
    client, headers, org2 = org2_client
    listed = client.get("/api/v1/platform/me/organizations", headers=headers).json()
    assert [o["id"] for o in listed] == [org2]
