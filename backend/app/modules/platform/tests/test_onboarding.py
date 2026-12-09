"""The "Getting started" checklist and the guides that each user has seen."""

from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.modules.inventory import permissions as inventory_perm
from app.modules.platform import permissions as perm
from tests.fixtures import PermissionSetter

API = "/api/v1/platform"
Api = tuple[TestClient, PermissionSetter]


def _steps(client: TestClient) -> dict[str, bool]:
    r = client.get(f"{API}/onboarding")
    assert r.status_code == 200, r.text
    return {s["key"]: s["done"] for s in r.json()["steps"]}


def test_all_steps_in_order_for_the_director(api: Api) -> None:
    client, grant = api
    grant(all=True)
    body = client.get(f"{API}/onboarding").json()
    assert [s["key"] for s in body["steps"]] == [
        "company",
        "financial_year",
        "yards",
        "users",
        "items",
        "parties",
        "first_order",
        "first_trip",
        "first_receipt",
        "first_approval",
    ]
    assert [s["order"] for s in body["steps"]] == list(range(1, 11))
    assert body["hidden"] is False


def test_only_permitted_steps(api: Api) -> None:
    client, grant = api
    grant(perm.PERIOD_MANAGE, inventory_perm.LOCATIONS_EDIT)
    assert list(_steps(client)) == ["financial_year", "yards"]
    grant()
    assert client.get(f"{API}/onboarding").json()["steps"] == []


def test_a_step_is_done_when_its_data_exists(api: Api, db_session: Session) -> None:
    client, grant = api
    grant(all=True)
    assert _steps(client)["financial_year"] is False
    assert _steps(client)["yards"] is False
    db_session.execute(
        text(
            "INSERT INTO plat_financial_years (code, start_date, end_date, costing_pool) "
            "VALUES ('2026-27', '2026-04-01', '2027-03-31', 'per_location')"
        )
    )
    db_session.execute(text("INSERT INTO inv_locations (code, name, kind) VALUES ('Y9', 'Yard 9', 'yard')"))
    db_session.flush()
    steps = _steps(client)
    assert steps["financial_year"] is True
    assert steps["yards"] is True
    assert steps["first_trip"] is False


def test_guides_seen_hidden_and_reset(api: Api) -> None:
    client, grant = api
    grant()  # the guides need no permission
    assert client.get(f"{API}/me/guides").json() == []
    assert client.post(f"{API}/me/guides/tour.receipt").status_code == 204
    assert client.post(f"{API}/me/guides/tour.receipt").status_code == 204  # again: no error
    assert client.post(f"{API}/me/guides/checklist.hidden").status_code == 204
    assert client.get(f"{API}/me/guides").json() == ["checklist.hidden", "tour.receipt"]
    grant(all=True)
    assert client.get(f"{API}/onboarding").json()["hidden"] is True
    assert client.delete(f"{API}/me/guides/checklist.hidden").status_code == 204
    assert client.get(f"{API}/me/guides").json() == ["tour.receipt"]
    assert client.delete(f"{API}/me/guides").status_code == 204
    assert client.get(f"{API}/me/guides").json() == []


def test_unknown_guide_key_is_refused(api: Api) -> None:
    client, _ = api
    r = client.post(f"{API}/me/guides/anything.else")
    assert r.status_code == 404, r.text
    assert client.delete(f"{API}/me/guides/anything.else").status_code == 404
