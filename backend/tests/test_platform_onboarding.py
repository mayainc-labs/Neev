"""The platform onboarding flow: super admin → director → organisation → team (plan 2026-12-09)."""

from collections.abc import Callable, Iterator
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.db import get_session
from app.core.tenancy import set_org
from app.main import app
from app.modules.platform.auth import get_current_user, get_token_verifier
from app.modules.platform.models import (
    AuditLog,
    Company,
    GstRegistration,
    Invitation,
    Membership,
    Organization,
    Role,
    RolePermission,
    User,
)
from app.modules.platform.permissions import get_permission_checker
from app.modules.platform.provisioning import STANDARD_ROLES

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


def _register(client: TestClient, person: Person) -> int:
    assert client.post(f"{API}/admin/invitations", json={"email": PANKAJ}, headers=person(ADMIN)).status_code == 201
    created = client.post(f"{API}/platform/organizations", json=BUSINESS, headers=person(PANKAJ))
    assert created.status_code == 201, created.text
    return int(created.json()["id"])


def test_the_full_flow_from_super_admin_to_team(flow: tuple[TestClient, Person], db_session: Session) -> None:
    client, person = flow

    # 1. Without an invitation, a person sees nothing and cannot register.
    first = client.get(f"{API}/platform/me/welcome", headers=person(PANKAJ)).json()
    assert first["organizations"] == [] and first["invitations"] == [] and not first["can_register"]
    assert client.post(f"{API}/platform/organizations", json=BUSINESS, headers=person(PANKAJ)).status_code == 403

    # 2. The super admin invites Pankaj as a director.
    sent = client.post(f"{API}/admin/invitations", json={"email": PANKAJ.upper()}, headers=person(ADMIN))
    assert sent.status_code == 201 and sent.json()["email"] == PANKAJ and sent.json()["link"].endswith("/welcome")
    welcome = client.get(f"{API}/platform/me/welcome", headers=person(PANKAJ)).json()
    assert welcome["can_register"] and welcome["invitations"][0]["kind"] == "register"

    # 3. Pankaj registers the business. The GSTIN gives the state and the PAN.
    created = client.post(f"{API}/platform/organizations", json=BUSINESS, headers=person(PANKAJ))
    assert created.status_code == 201, created.text
    org_id = created.json()["id"]
    set_org(db_session, org_id)
    company = db_session.scalar(select(Company))
    assert company is not None and company.state_code == "27" and company.pan == "AABCB4321P"
    assert db_session.scalar(select(GstRegistration.gstin)) == GSTIN
    assert {r.code for r in db_session.scalars(select(Role))} == set(STANDARD_ROLES)
    assert client.get(f"{API}/platform/me/welcome", headers=person(PANKAJ)).json()["invitations"] == []
    me = client.get(f"{API}/platform/me", headers=person(PANKAJ)).json()
    assert "director" in me["roles"]

    # 4. Pankaj invites Anita as an accountant. She accepts, and has only the accountant's access.
    asked = client.post(
        f"{API}/platform/invitations", json={"email": ANITA, "roles": ["accountant"]}, headers=person(PANKAJ)
    )
    assert asked.status_code == 201
    listed = client.get(f"{API}/platform/invitations", headers=person(PANKAJ)).json()
    assert [i["email"] for i in listed] == [ANITA]
    invitation = client.get(f"{API}/platform/me/welcome", headers=person(ANITA)).json()["invitations"][0]
    assert invitation["kind"] == "join" and invitation["organization_name"] == "BricksPrime Khushi"
    accepted = client.post(f"{API}/platform/me/invitations/{invitation['id']}/accept", headers=person(ANITA))
    assert accepted.status_code == 200 and accepted.json()["id"] == org_id
    anita = client.get(f"{API}/platform/me", headers=person(ANITA)).json()
    assert anita["roles"] == ["accountant"]
    assert "platform.users.manage" not in anita["permissions"]
    assert client.get(f"{API}/platform/invitations", headers=person(ANITA)).status_code == 403
    team = client.get(f"{API}/platform/users", headers=person(PANKAJ)).json()
    assert {u["email"]: u["status"] for u in team} == {PANKAJ: "active", ANITA: "active"}


def test_only_the_invited_email_can_accept(flow: tuple[TestClient, Person], db_session: Session) -> None:
    client, person = flow
    _register(client, person)
    client.post(f"{API}/platform/invitations", json={"email": ANITA, "roles": ["manager"]}, headers=person(PANKAJ))
    invitation_id = db_session.scalar(select(Invitation.id).where(Invitation.email == ANITA))
    other = client.post(f"{API}/platform/me/invitations/{invitation_id}/accept", headers=person("eve@other.test"))
    assert other.status_code == 404


def test_new_organisation_starts_with_its_own_data(flow: tuple[TestClient, Person], db_session: Session) -> None:
    client, person = flow
    org_id = _register(client, person)
    parties = client.get(f"{API}/parties", headers=person(PANKAJ))
    assert parties.status_code == 200 and parties.json() == []  # nothing of organisation 1
    set_org(db_session, org_id)
    driver = db_session.scalar(select(Role).where(Role.code == "driver"))
    assert driver is not None
    codes = set(db_session.scalars(select(RolePermission.code).where(RolePermission.role_id == driver.id)))
    assert codes == {"logistics.view", "parties.view", "catalog.view"}
    units = client.get(f"{API}/catalog/units", headers=person(PANKAJ)).json()
    assert {u["code"] for u in units} == {"piece", "bag", "cbm", "kg"}


def test_invitation_rules(flow: tuple[TestClient, Person], db_session: Session) -> None:
    client, person = flow
    _register(client, person)
    url = f"{API}/platform/invitations"
    headers = person(PANKAJ)

    assert client.post(url, json={"email": "not-an-email", "roles": ["manager"]}, headers=headers).status_code == 422
    assert client.post(url, json={"email": ANITA, "roles": ["no_such_role"]}, headers=headers).status_code == 422
    assert client.post(url, json={"email": PANKAJ, "roles": ["manager"]}, headers=headers).json()["code"] == (
        "already_member"
    )
    # Inviting again renews the same invitation with the new roles.
    first = client.post(url, json={"email": ANITA, "roles": ["manager"]}, headers=headers).json()
    again = client.post(url, json={"email": ANITA, "roles": ["accountant", "manager"]}, headers=headers).json()
    assert first["id"] == again["id"] and again["roles"] == ["accountant", "manager"]
    # Revoke.
    assert client.delete(f"{url}/{first['id']}", headers=headers).status_code == 204
    assert client.get(url, headers=headers).json() == []
    assert client.get(f"{API}/platform/me/welcome", headers=person(ANITA)).json()["invitations"] == []


def test_an_expired_invitation_cannot_be_accepted(flow: tuple[TestClient, Person], db_session: Session) -> None:
    client, person = flow
    _register(client, person)
    client.post(f"{API}/platform/invitations", json={"email": ANITA, "roles": ["viewer"]}, headers=person(PANKAJ))
    row = db_session.scalar(select(Invitation).where(Invitation.email == ANITA))
    assert row is not None
    row.expires_at = datetime.now(UTC) - timedelta(minutes=1)
    db_session.flush()
    assert client.get(f"{API}/platform/me/welcome", headers=person(ANITA)).json()["invitations"] == []
    assert client.post(f"{API}/platform/me/invitations/{row.id}/accept", headers=person(ANITA)).status_code == 404


def test_only_a_director_can_invite_a_director(flow: tuple[TestClient, Person], db_session: Session) -> None:
    client, person = flow
    org_id = _register(client, person)
    # A manager role with the users permission, but not a director.
    set_org(db_session, org_id)
    manager = db_session.scalar(select(Role).where(Role.code == "manager"))
    assert manager is not None
    db_session.add(RolePermission(role_id=manager.id, code="platform.users.manage"))
    db_session.flush()
    client.post(f"{API}/platform/invitations", json={"email": ANITA, "roles": ["manager"]}, headers=person(PANKAJ))
    inv_id = db_session.scalar(select(Invitation.id).where(Invitation.email == ANITA))
    client.post(f"{API}/platform/me/invitations/{inv_id}/accept", headers=person(ANITA))
    asked = client.post(
        f"{API}/platform/invitations",
        json={"email": "x@bricksprime.test", "roles": ["director"]},
        headers=person(ANITA),
    )
    assert asked.status_code == 403
    fine = client.post(
        f"{API}/platform/invitations", json={"email": "x@bricksprime.test", "roles": ["driver"]}, headers=person(ANITA)
    )
    assert fine.status_code == 201


def test_super_admin_screen_is_only_for_super_admins(flow: tuple[TestClient, Person], db_session: Session) -> None:
    client, person = flow
    org_id = _register(client, person)
    for path in ("/admin/organizations", "/admin/invitations"):
        assert client.get(f"{API}{path}", headers=person(PANKAJ)).status_code == 403
    assert client.post(f"{API}/admin/invitations", json={"email": ANITA}, headers=person(PANKAJ)).status_code == 403
    orgs = client.get(f"{API}/admin/organizations", headers=person(ADMIN)).json()
    mine = next(o for o in orgs if o["id"] == org_id)
    assert mine == {**mine, "name": "BricksPrime Khushi", "registered_by": PANKAJ, "members": 1}
    assert set(mine) == {"id", "name", "status", "created_at", "registered_by", "members"}  # no business data
    # The super admin is not a member: no access to the business data.
    assert client.get(f"{API}/parties", headers={**person(ADMIN), "X-Org-Id": str(org_id)}).status_code == 403
    welcome = client.get(f"{API}/platform/me/welcome", headers=person(ADMIN)).json()
    assert welcome["is_platform_admin"] and welcome["can_register"]


def test_registration_checks(flow: tuple[TestClient, Person], db_session: Session) -> None:
    client, person = flow
    client.post(f"{API}/admin/invitations", json={"email": PANKAJ}, headers=person(ADMIN))
    url = f"{API}/platform/organizations"
    bad_gstin = client.post(url, json={**BUSINESS, "gstin": "27AABCB4321P1Z9"}, headers=person(PANKAJ))
    assert bad_gstin.status_code == 422 and bad_gstin.json()["code"] == "gstin"
    no_pan = client.post(url, json={**BUSINESS, "gstin": "", "state_code": "27"}, headers=person(PANKAJ))
    assert no_pan.json()["code"] == "pan"
    no_state = client.post(url, json={**BUSINESS, "gstin": "", "pan": "AABCB4321P"}, headers=person(PANKAJ))
    assert no_state.json()["code"] == "state_code"
    ok = client.post(
        url, json={**BUSINESS, "gstin": "", "pan": "aabcb4321p", "state_code": "27"}, headers=person(PANKAJ)
    )
    assert ok.status_code == 201
    assert (
        db_session.scalar(select(Organization.slug).where(Organization.id == ok.json()["id"])) == "bricksprime-khushi"
    )
    assert db_session.scalar(select(Membership.status).where(Membership.org_id == ok.json()["id"])) == "active"
    # The invitation is used: a second registration needs a new one.
    assert client.post(url, json={**BUSINESS, "gstin": ""}, headers=person(PANKAJ)).status_code in (403, 422)


def test_a_platform_event_has_no_organisation(flow: tuple[TestClient, Person], db_session: Session) -> None:
    """The super admin's request has no organisation. Its audit record has org_id NULL, and no tenant reads it."""
    client, person = flow
    headers = person(ADMIN)
    set_org(db_session, None)  # as in a real platform request
    assert client.post(f"{API}/admin/invitations", json={"email": PANKAJ}, headers=headers).status_code == 201
    event = select(AuditLog).where(AuditLog.action == "invitation.director")
    row = db_session.scalar(event)
    assert row is not None and row.org_id is None
    set_org(db_session, 1)
    assert db_session.scalar(event) is None
