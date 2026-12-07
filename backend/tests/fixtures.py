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
from sqlalchemy import Engine, create_engine
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

from alembic import command
from app.core.db import get_session
from app.main import app
from app.modules.platform.auth import CurrentUser, get_current_user
from app.modules.platform.models import User
from app.modules.platform.permissions import get_permission_checker

TEST_DATABASE_URL = os.environ.get(
    "TEST_DATABASE_URL",
    "postgresql+psycopg://bricksprime:change-me-local-only@localhost:5432/bricksprime_test",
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
    yield engine
    engine.dispose()


@pytest.fixture
def db_session(db_engine: Engine) -> Iterator[Session]:
    with db_engine.connect() as connection:
        transaction = connection.begin()
        session = Session(bind=connection, join_transaction_mode="create_savepoint")
        try:
            yield session
        finally:
            session.close()
            transaction.rollback()


@pytest.fixture
def test_user(db_session: Session) -> CurrentUser:
    user = User(clerk_user_id="user_test", email="tester@example.test", full_name="Test User")
    db_session.add(user)
    db_session.flush()
    return CurrentUser(user.id, user.clerk_user_id, user.email, user.full_name)


PermissionSetter = Callable[..., None]


@pytest.fixture
def api(db_session: Session, test_user: CurrentUser) -> Iterator[tuple[TestClient, PermissionSetter]]:
    """A signed-in client on the test transaction, and a function that sets the user's permissions.

    `grant("a", "b")` gives only those codes. `grant(all=True)` gives every code.
    Without a call to `grant`, the real check runs (until work package 2 it refuses everything).
    """

    def grant(*codes: str, all: bool = False) -> None:
        app.dependency_overrides[get_permission_checker] = lambda: lambda _u, code: all or code in codes

    app.dependency_overrides[get_session] = lambda: db_session
    app.dependency_overrides[get_current_user] = lambda: test_user
    with TestClient(app) as c:
        yield c, grant
    app.dependency_overrides.clear()
