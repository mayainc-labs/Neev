"""Work package 2: users, roles, permissions, approval limits."""

from contextlib import nullcontext
from decimal import Decimal

import pytest
from sqlalchemy.orm import Session

from app import cli
from app.core.db import get_session
from app.modules.platform import access
from app.modules.platform.auth import CurrentUser, get_token_verifier
from app.modules.platform.models import Membership, User
from app.modules.platform.permissions import DocumentType, register_document_types
from tests.fixtures import DEFAULT_ORG, add_user

API = "/api/v1/platform"


def test_me_shows_roles_and_permissions(api, db_session: Session, act_as) -> None:  # type: ignore[no-untyped-def]
    client, _ = api
    act_as(add_user(db_session, "dir", ("director",)))
    assert client.get(f"{API}/me").json()["permissions"] == ["*"]
    act_as(add_user(db_session, "acc", ("accountant",)))
    body = client.get(f"{API}/me").json()
    assert body["roles"] == ["accountant"]
    assert "platform.period.close" in body["permissions"]
    assert "catalog.edit" in body["permissions"] and "platform.users.manage" not in body["permissions"]


def test_real_check_by_role(api, db_session: Session, act_as) -> None:  # type: ignore[no-untyped-def]
    client, _ = api
    director = add_user(db_session, "dir", ("director",))
    act_as(director)
    assert (
        client.put(f"{API}/company", json={"legal_name": "Neev", "pan": "AAPFU0939F", "state_code": "27"}).status_code
        == 200
    )
    period = client.post(f"{API}/financial-years", json={"start_year": 2026}).json()["periods"][0]["id"]

    act_as(add_user(db_session, "acc", ("accountant",)))
    assert client.post(f"{API}/periods/{period}/close").status_code == 200
    assert client.post(f"{API}/periods/{period}/reopen", json={"reason": "Correct it"}).status_code == 403
    assert client.get(f"{API}/users").status_code == 403

    act_as(director)
    assert client.post(f"{API}/periods/{period}/reopen", json={"reason": "Correct it"}).status_code == 200


def test_viewer_cannot_write(api, db_session: Session, act_as) -> None:  # type: ignore[no-untyped-def]
    client, _ = api
    act_as(add_user(db_session, "view", ("viewer",)))
    assert client.post(f"{API}/financial-years", json={"start_year": 2026}).status_code == 403


def test_disabled_user_is_refused_by_auth(client, db_session: Session) -> None:  # type: ignore[no-untyped-def]
    """The real sign-in check: a valid token of a disabled user gives 403, of an active user 200."""

    class FakeVerifier:
        def __init__(self, sub: str) -> None:
            self.sub = sub

        def verify(self, token: str) -> dict[str, str]:
            return {"sub": self.sub}

    gone = add_user(db_session, "gone", ("director",), status="disabled")
    here = add_user(db_session, "here", ("viewer",))
    overrides = client.app.dependency_overrides
    overrides[get_session] = lambda: db_session
    for user, expected in ((gone, 403), (here, 200)):
        overrides[get_token_verifier] = lambda u=user: FakeVerifier(u.clerk_user_id)
        response = client.get(f"{API}/me", headers={"Authorization": "Bearer any"})
        assert response.status_code == expected


def test_manage_users_and_roles(api, db_session: Session, act_as) -> None:  # type: ignore[no-untyped-def]
    client, _ = api
    director = add_user(db_session, "dir", ("director",))
    clerk = add_user(db_session, "clerk", status="disabled")
    act_as(director)

    users = {u["email"]: u for u in client.get(f"{API}/users").json()}
    assert users["clerk@example.test"]["status"] == "disabled"
    assert client.patch(f"{API}/users/{clerk.id}", json={"status": "active"}).json()["status"] == "active"
    body = client.put(f"{API}/users/{clerk.id}/roles", json={"roles": ["manager", "manager"]}).json()
    assert body["roles"] == ["manager"]
    assert client.put(f"{API}/users/{clerk.id}/roles", json={"roles": ["boss"]}).json()["code"] == "not_found"


def test_director_safety_rules(api, db_session: Session, act_as) -> None:  # type: ignore[no-untyped-def]
    client, _ = api
    director = add_user(db_session, "dir", ("director",))
    act_as(director)
    assert client.patch(f"{API}/users/{director.id}", json={"status": "disabled"}).json()["code"] == "self_disable"
    assert client.put(f"{API}/users/{director.id}/roles", json={"roles": []}).json()["code"] == "last_director"
    second = add_user(db_session, "dir2", ("director",))
    assert client.put(f"{API}/users/{second.id}/roles", json={"roles": ["viewer"]}).status_code == 200


def test_role_permissions(api, db_session: Session, act_as) -> None:  # type: ignore[no-untyped-def]
    client, _ = api
    act_as(add_user(db_session, "dir", ("director",)))
    codes = {p["code"] for p in client.get(f"{API}/permissions").json()}
    assert "platform.users.manage" in codes

    assert client.post(f"{API}/roles", json={"code": "auditor", "name": "Auditor"}).status_code == 201
    body = client.put(f"{API}/roles/auditor/permissions", json={"permissions": ["platform.period.close"]}).json()
    assert body["permissions"] == ["platform.period.close"]
    bad = client.put(f"{API}/roles/auditor/permissions", json={"permissions": ["money.print"]}).json()
    assert bad["code"] == "unknown_permission"
    assert client.put(f"{API}/roles/director/permissions", json={"permissions": []}).json()["code"] == "director_role"


register_document_types({"grn": DocumentType("Goods receipt", "GRN")})


def test_approval_limits_fail_closed(db_session: Session) -> None:
    actor = add_user(db_session, "dir", ("director",))
    acc = add_user(db_session, "acc", ("accountant",))
    acc_viewer = add_user(db_session, "accview", ("accountant", "viewer"))
    both = add_user(db_session, "both", ("accountant", "manager"))
    nobody = add_user(db_session, "nobody")

    assert access.approval_limit(db_session, actor.id, "grn") is None  # director: no limit
    assert access.approval_limit(db_session, acc.id, "grn") == 0  # no row: cannot approve
    assert access.approval_limit(db_session, nobody.id, "grn") == 0

    access.set_approval_limit(db_session, actor, "accountant", "grn", Decimal("50000.00"))
    access.set_approval_limit(db_session, actor, "manager", "grn", Decimal("100000.00"))
    assert access.approval_limit(db_session, acc.id, "grn") == Decimal("50000.00")
    assert access.approval_limit(db_session, acc_viewer.id, "grn") == Decimal("50000.00")  # viewer adds nothing
    assert access.approval_limit(db_session, both.id, "grn") == Decimal("100000.00")
    assert access.approval_limit(db_session, acc.id, "invoice") == 0  # other type: no row

    access.set_approval_limit(db_session, actor, "manager", "grn", None)
    assert access.approval_limit(db_session, both.id, "grn") is None


def test_approval_limit_endpoint(api, db_session: Session, act_as) -> None:  # type: ignore[no-untyped-def]
    client, _ = api
    act_as(add_user(db_session, "dir", ("director",)))
    body = client.put(
        f"{API}/approval-limits/accountant/grn", json={"max_amount": "25000.50", "reason": "Start limits"}
    ).json()
    assert body == {"role": "accountant", "document_type": "grn", "max_amount": "25000.50"}
    assert client.get(f"{API}/approval-limits").json() == [body]
    assert (
        client.put(
            f"{API}/approval-limits/accountant/grn", json={"max_amount": "-1", "reason": "Start limits"}
        ).status_code
        == 422
    )
    typo = client.put(
        f"{API}/approval-limits/accountant/GRN", json={"max_amount": "1", "reason": "Start limits"}
    ).json()
    assert typo["code"] == "unknown_document_type"


# --- Escalation rules (security review of WP2) ---------------------------------------------


def _user_admin(db_session: Session, name: str = "admin") -> CurrentUser:
    """A non-director with platform.users.manage (through a custom role)."""
    actor = add_user(db_session, "dir_seed", ("director",))
    access.create_role(db_session, actor, "user_admin", "User admin")
    access.set_role_permissions(db_session, actor, "user_admin", ["platform.users.manage"])
    return add_user(db_session, name, ("user_admin",))


def test_user_admin_cannot_become_director(api, db_session: Session, act_as) -> None:  # type: ignore[no-untyped-def]
    client, _ = api
    admin = _user_admin(db_session)
    clerk = add_user(db_session, "clerk")
    act_as(admin)
    assert client.put(f"{API}/users/{admin.id}/roles", json={"roles": ["director"]}).status_code == 403
    assert client.put(f"{API}/users/{admin.id}/roles", json={"roles": ["viewer"]}).status_code == 403
    assert client.put(f"{API}/users/{clerk.id}/roles", json={"roles": ["director"]}).status_code == 403
    assert client.put(f"{API}/users/{clerk.id}/roles", json={"roles": ["accountant"]}).status_code == 200


def test_user_admin_cannot_touch_a_director(api, db_session: Session, act_as) -> None:  # type: ignore[no-untyped-def]
    client, _ = api
    admin = _user_admin(db_session)
    other_director = add_user(db_session, "dir2", ("director",))
    sleeping_director = add_user(db_session, "dir3", ("director",), status="disabled")
    act_as(admin)
    assert client.patch(f"{API}/users/{other_director.id}", json={"status": "disabled"}).status_code == 403
    assert client.put(f"{API}/users/{other_director.id}/roles", json={"roles": []}).status_code == 403
    assert client.patch(f"{API}/users/{sleeping_director.id}", json={"status": "active"}).status_code == 403


def test_user_admin_cannot_edit_roles_or_limits(api, db_session: Session, act_as) -> None:  # type: ignore[no-untyped-def]
    client, _ = api
    act_as(_user_admin(db_session))
    assert client.post(f"{API}/roles", json={"code": "superuser", "name": "Super"}).status_code == 403
    perms = {"permissions": ["platform.users.manage", "platform.period.reopen"]}
    assert client.put(f"{API}/roles/user_admin/permissions", json=perms).status_code == 403
    assert (
        client.put(
            f"{API}/approval-limits/user_admin/grn", json={"max_amount": None, "reason": "Give me no limit"}
        ).status_code
        == 403
    )


def test_director_only_codes_cannot_be_given(api, db_session: Session, act_as) -> None:  # type: ignore[no-untyped-def]
    client, _ = api
    act_as(add_user(db_session, "dir", ("director",)))
    for code in ("platform.period.reopen", "platform.roles.manage", "platform.approval_limits.manage"):
        body = client.put(f"{API}/roles/manager/permissions", json={"permissions": [code]}).json()
        assert body["code"] == "director_only"


def test_new_member_is_disabled_and_new_user_can_sign_in(db_session: Session) -> None:
    user = User(clerk_user_id="user_new", email="new@example.test")
    db_session.add(user)
    db_session.flush()
    member = Membership(org_id=DEFAULT_ORG, user_id=user.id)
    db_session.add(member)
    db_session.flush()
    db_session.refresh(user)
    db_session.refresh(member)
    assert user.status == "active"
    assert member.status == "disabled"


def test_cli_make_director(db_session: Session, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(cli, "SessionLocal", lambda: nullcontext(db_session))
    user: CurrentUser = add_user(db_session, "first", status="disabled")
    assert "No user" in cli.make_director("nobody@example.test")
    assert "is now an active director" in cli.make_director(user.email)
    assert access.role_codes(db_session, user.id) == ["director"]
    assert db_session.get(User, user.id).status == "active"  # type: ignore[union-attr]

    second = add_user(db_session, "second", status="disabled")
    assert "An active director exists" in cli.make_director(second.email)
    assert "is now an active director" in cli.make_director(second.email, force=True)
    add_user(db_session, "twin1")
    db_session.add(User(clerk_user_id="user_twin2", email="twin1@example.test"))
    db_session.flush()
    assert "More than one user" in cli.make_director("twin1@example.test", force=True)
