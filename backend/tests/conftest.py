"""Shared test fixtures.

Unit tests do not need a database. Tests that need PostgreSQL use the `db_session` fixture,
which skips the test when TEST_DATABASE_URL is not reachable.
"""

from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient

from app.main import app


@pytest.fixture
def client() -> Iterator[TestClient]:
    with TestClient(app) as c:
        yield c
    app.dependency_overrides.clear()
