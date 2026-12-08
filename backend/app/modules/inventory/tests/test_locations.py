"""Work package 6: locations and the location scope of users."""

from collections.abc import Callable

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.modules.platform import CurrentUser
from tests.fixtures import PermissionSetter, add_user

API = "/api/v1/inventory"
Api = tuple[TestClient, PermissionSetter]


def _gst(client: TestClient) -> int:
    company = {"legal_name": "BricksPrime Khushi Pvt Ltd", "pan": "AAPFU0939F", "state_code": "27"}
    assert client.put("/api/v1/platform/company", json=company).status_code == 200
    body = {"gstin": "27AAPFU0939F1ZV", "address": "Pune", "active_from": "2026-04-01"}
    r = client.post("/api/v1/platform/gst-registrations", json=body)
    assert r.status_code == 201, r.text
    return r.json()["id"]  # type: ignore[no-any-return]


def test_branch_is_a_yard_with_gst(api: Api) -> None:
    client, grant = api
    grant(all=True)
    gst_id = _gst(client)
    r = client.post(
        f"{API}/locations", json={"code": "pune-1", "name": "Pune yard", "kind": "yard", "gst_registration_id": gst_id}
    )
    assert r.status_code == 201, r.text
    assert r.json()["code"] == "PUNE-1"
    site = client.post(
        f"{API}/locations", json={"code": "SITE1", "name": "Direct site", "kind": "site", "gst_registration_id": gst_id}
    )
    assert site.status_code == 422
    dup = client.post(f"{API}/locations", json={"code": "PUNE-1", "name": "Again", "kind": "yard"})
    assert dup.status_code == 422


def test_any_active_user_reads_locations_but_edit_needs_permission(api: Api) -> None:
    client, _ = api
    assert client.get(f"{API}/locations").status_code == 200
    assert client.post(f"{API}/locations", json={"code": "Y1", "name": "Yard", "kind": "yard"}).status_code == 403


def test_user_location_scope(api: Api, db_session: Session, act_as: Callable[[CurrentUser], None]) -> None:
    client, grant = api
    grant(all=True)
    y1 = client.post(f"{API}/locations", json={"code": "Y1", "name": "Yard 1", "kind": "yard"}).json()["id"]
    y2 = client.post(f"{API}/locations", json={"code": "Y2", "name": "Yard 2", "kind": "yard"}).json()["id"]
    staff = add_user(db_session, "yardman", roles=("yard_staff",))
    assert client.get(f"{API}/users/{staff.id}/locations").json()["all_locations"] is True
    r = client.put(f"{API}/users/{staff.id}/locations", json={"location_ids": [y2]})
    assert r.json() == {"user_id": staff.id, "all_locations": False, "location_ids": [y2]}
    assert client.put(f"{API}/users/{staff.id}/locations", json={"location_ids": [999999]}).status_code == 404

    act_as(staff)
    assert client.get(f"{API}/my-locations").json()["location_ids"] == [y2]
    assert client.put(f"{API}/users/{staff.id}/locations", json={"location_ids": [y1, y2]}).status_code == 403
