"""Shared test fixtures.

Unit tests do not need a database. Tests that need PostgreSQL use `db_session` or `api`.
They skip when TEST_DATABASE_URL is not reachable (start it with `make db-up`).

Each database test runs inside one transaction that is rolled back at the end.
A `session.commit()` in the code under test commits only a savepoint.
"""

import os
from collections.abc import Callable, Iterator
from pathlib import Path

import pytest
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import Engine, create_engine, select
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

from alembic import command
from app.core.config import get_settings
from app.core.db import get_session
from app.core.tenancy import set_org, use_app_role
from app.main import app
from app.modules.platform.auth import CurrentUser, get_current_user
from app.modules.platform.models import Membership, Role, User, UserRole
from app.modules.platform.permissions import get_permission_checker

DEFAULT_ORG = 1  # the organisation of the seeded data (migration efa0c4204b3c)

TEST_DATABASE_URL = os.environ.get(
    "TEST_DATABASE_URL",
    "postgresql+psycopg://neev:change-me-local-only@localhost:5432/neev_test",
)
BACKEND = Path(__file__).resolve().parents[1]


@pytest.fixture
def client() -> Iterator[TestClient]:
    with TestClient(app) as c:
        yield c
    app.dependency_overrides.clear()


@pytest.fixture(scope="session")
def db_engine() -> Iterator[Engine]:
    engine = create_engine(TEST_DATABASE_URL)
    try:
        engine.connect().close()
    except OperationalError:
        pytest.skip("The test database is not reachable. Run `make db-up`.")
    cfg = Config(str(BACKEND / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND / "alembic"))
    cfg.attributes["url"] = TEST_DATABASE_URL
    command.upgrade(cfg, "head")
    engine.dispose()
    # The tests work as the app does: role neev_app, so Row-Level Security applies.
    app_engine = create_engine(TEST_DATABASE_URL)
    use_app_role(app_engine)
    yield app_engine
    app_engine.dispose()


@pytest.fixture
def db_session(db_engine: Engine) -> Iterator[Session]:
    settings = get_settings()
    old_provisional = settings.provisional_posting_enabled
    settings.provisional_posting_enabled = True
    with db_engine.connect() as connection:
        transaction = connection.begin()
        session = Session(bind=connection, join_transaction_mode="create_savepoint")
        set_org(session, DEFAULT_ORG)
        try:
            yield session
        finally:
            session.close()
            transaction.rollback()
            settings.provisional_posting_enabled = old_provisional


def add_user(
    session: Session, name: str, roles: tuple[str, ...] = (), status: str = "active", org_id: int = DEFAULT_ORG
) -> CurrentUser:
    """Create a member of the organisation with the given role codes (seeded: director, accountant, ...).

    `status` is the membership status in the organisation.
    """
    user = User(clerk_user_id=f"user_{name}", email=f"{name}@example.test", full_name=name.title())
    session.add(user)
    session.flush()
    session.add(Membership(org_id=org_id, user_id=user.id, status=status))
    for code in roles:
        role = session.scalar(select(Role).where(Role.code == code))
        assert role is not None, code
        session.add(UserRole(user_id=user.id, role_id=role.id))
    session.flush()
    return CurrentUser(user.id, user.clerk_user_id, user.email, user.full_name, org_id)


@pytest.fixture
def test_user(db_session: Session) -> CurrentUser:
    """A user with no role. Use `grant` to give permissions, or `act_as` to sign in as another user."""
    return add_user(db_session, "tester")


@pytest.fixture
def act_as() -> Callable[[CurrentUser], None]:
    """Sign the `api` client in as another user. The real permission check applies."""

    def switch(user: CurrentUser) -> None:
        app.dependency_overrides[get_current_user] = lambda: user
        app.dependency_overrides.pop(get_permission_checker, None)

    return switch


PermissionSetter = Callable[..., None]


@pytest.fixture
def api(db_session: Session, test_user: CurrentUser) -> Iterator[tuple[TestClient, PermissionSetter]]:
    """A signed-in client on the test transaction, and a function that sets the user's permissions.

    `grant("a", "b")` gives only those codes. `grant(all=True)` gives every code.
    Without a call to `grant`, the real check runs: the test user has no role, so it gets HTTP 403.
    """

    def grant(*codes: str, all: bool = False) -> None:
        app.dependency_overrides[get_permission_checker] = lambda: lambda _u, code: all or code in codes

    app.dependency_overrides[get_session] = lambda: db_session
    app.dependency_overrides[get_current_user] = lambda: test_user
    with TestClient(app) as c:
        yield c, grant
    app.dependency_overrides.clear()
