"""Work package 4: parties, GSTINs, sites, vehicles, drivers."""

from fastapi.testclient import TestClient

from tests.fixtures import PermissionSetter

API = "/api/v1/parties"
Api = tuple[TestClient, PermissionSetter]


def test_party_needs_permission(api: Api) -> None:
    client, _ = api
    assert client.get(API).status_code == 403


def test_party_gstin_site_flow(api: Api) -> None:
    client, grant = api
    grant(all=True)
    r = client.post(API, json={"legal_name": "Shree Bhatta", "kinds": ["supplier", "customer"]})
    assert r.status_code == 201, r.text
    pid = r.json()["id"]
    r = client.post(f"{API}/{pid}/gstins", json={"gstin": "27AAPFU0939F1ZV"})
    assert r.status_code == 201, r.text
    party = client.get(f"{API}/{pid}").json()
    assert party["pan"] == "AAPFU0939F" and party["kinds"] == ["customer", "supplier"]
    assert client.post(f"{API}/{pid}/sites", json={"name": "Wakad site"}).status_code == 201
    assert client.post(f"{API}/{pid}/sites", json={"name": "wakad site"}).status_code == 422
    other = client.post(API, json={"legal_name": "Copy", "kinds": ["supplier"], "pan": "AAPFU0939F"})
    assert other.status_code == 422
    assert [p["id"] for p in client.get(API, params={"q": "0939F"}).json()] == [pid]


def test_bad_gstin_is_refused(api: Api) -> None:
    client, grant = api
    grant(all=True)
    pid = client.post(API, json={"legal_name": "X Traders", "kinds": ["customer"]}).json()["id"]
    assert client.post(f"{API}/{pid}/gstins", json={"gstin": "27AAPFU0939F1ZX"}).status_code == 422


def test_vehicle_number_is_normalised_and_unique(api: Api) -> None:
    client, grant = api
    grant(all=True)
    r = client.post(f"{API}/vehicles", json={"registration_number": "mh 12-ab 1234", "capacity_kg": "12000"})
    assert r.status_code == 201, r.text
    assert r.json()["registration_number"] == "MH12AB1234"
    again = client.post(f"{API}/vehicles", json={"registration_number": "MH12AB1234", "capacity_kg": "1"})
    assert again.status_code == 422


def test_missing_party_gives_404(api: Api) -> None:
    client, grant = api
    grant(all=True)
    assert client.get(f"{API}/999999").status_code == 404
