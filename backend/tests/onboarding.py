"""Shared parts of the onboarding tests: the people, the business, and the `flow` fixture (a client on the
test transaction, where `person(email)` gives the headers of that signed-in person)."""

from collections.abc import Callable, Iterator
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.db import get_session
from app.main import app
from app.modules.platform.auth import get_current_user, get_token_verifier
from app.modules.platform.models import User
from app.modules.platform.permissions import get_permission_checker

ADMIN = "owner@platform.test"
PANKAJ = "pankaj@bricksprime.test"
ANITA = "anita@bricksprime.test"
GSTIN = "27AABCB4321P1ZL"  # a valid check character (app.core.gstin)

API = "/api/v1"
BUSINESS = {
    "name": "BricksPrime Khushi",
    "legal_name": "BricksPrime Khushi Private Limited",
    "address": "Plot 4, MIDC Chakan",
    "city": "Pune",
    "pincode": "410501",
    "gstin": GSTIN,
}

Person = Callable[[str], dict[str, str]]


class FakeVerifier:
    def verify(self, token: str) -> dict[str, Any]:
        return {"sub": token}


@pytest.fixture
def flow(db_session: Session, monkeypatch: pytest.MonkeyPatch) -> Iterator[tuple[TestClient, Person]]:
    """A client on the test transaction. `person(email)` gives the headers of that signed-in person."""
    monkeypatch.setattr(get_settings(), "platform_admin_emails", ADMIN)

    def person(email: str) -> dict[str, str]:
        user = db_session.scalar(select(User).where(User.email == email))
        if user is None:
            user = User(clerk_user_id=f"clerk_{email}", email=email, full_name=email.split("@")[0].title())
            db_session.add(user)
            db_session.flush()
        return {"Authorization": f"Bearer {user.clerk_user_id}"}

    app.dependency_overrides[get_session] = lambda: db_session
    app.dependency_overrides[get_token_verifier] = lambda: FakeVerifier()
    app.dependency_overrides.pop(get_current_user, None)
    app.dependency_overrides.pop(get_permission_checker, None)
    with TestClient(app) as client:
        yield client, person
    app.dependency_overrides.clear()


def register(client: TestClient, person: Person) -> int:
    assert client.post(f"{API}/admin/invitations", json={"email": PANKAJ}, headers=person(ADMIN)).status_code == 201
    created = client.post(f"{API}/platform/organizations", json=BUSINESS, headers=person(PANKAJ))
    assert created.status_code == 201, created.text
    return int(created.json()["id"])
