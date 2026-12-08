"""Work package 6: the structure of the chart of accounts (test accounts only)."""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.errors import BusinessRuleError
from app.modules.accounting import check_posting_account
from tests.fixtures import PermissionSetter

API = "/api/v1/accounting/accounts"
Api = tuple[TestClient, PermissionSetter]


def _add(client: TestClient, code: str, type_: str, posting: bool, parent: int | None = None) -> dict:  # type: ignore[type-arg]
    r = client.post(
        API, json={"code": code, "name": f"Test {code}", "type": type_, "is_posting": posting, "parent_id": parent}
    )
    assert r.status_code == 201, r.text
    return r.json()  # type: ignore[no-any-return]


def test_tree_rules(api: Api) -> None:
    client, grant = api
    grant(all=True)
    assets = _add(client, "T-ASSET", "asset", False)
    cash = _add(client, "T-CASH", "asset", True, assets["id"])
    # The parent must be a group of the same type.
    bad = client.post(
        API, json={"code": "T-X", "name": "Test X", "type": "asset", "is_posting": True, "parent_id": cash["id"]}
    )
    assert bad.json()["code"] == "parent_is_posting"
    bad = client.post(
        API, json={"code": "T-Y", "name": "Test Y", "type": "income", "is_posting": True, "parent_id": assets["id"]}
    )
    assert bad.json()["code"] == "parent_type"
    # No loop.
    sub = _add(client, "T-SUB", "asset", False, assets["id"])
    loop = client.patch(f"{API}/{assets['id']}", json={"parent_id": sub["id"]})
    assert loop.json()["code"] == "parent_loop"
    # A group with active children stays active.
    assert client.patch(f"{API}/{assets['id']}", json={"active": False}).json()["code"] == "group_has_children"


def test_posting_account_check(api: Api, db_session: Session) -> None:
    client, grant = api
    grant(all=True)
    group = _add(client, "T-EXP", "expense", False)
    fuel = _add(client, "T-FUEL", "expense", True, group["id"])
    assert check_posting_account(db_session, fuel["id"]).code == "T-FUEL"
    with pytest.raises(BusinessRuleError, match="group account"):
        check_posting_account(db_session, group["id"])
    client.patch(f"{API}/{fuel['id']}", json={"active": False})
    with pytest.raises(BusinessRuleError, match="not active"):
        check_posting_account(db_session, fuel["id"])


def test_edit_needs_permission(api: Api) -> None:
    client, _ = api
    assert client.get(API).status_code == 200
    assert client.post(API, json={"code": "A", "name": "AA", "type": "asset", "is_posting": True}).status_code == 403
