"""Work package 1: company, GST registrations, financial years, periods, settings."""

from datetime import date

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.errors import BusinessRuleError
from app.modules.platform import permissions as perm
from app.modules.platform import service
from app.modules.platform.models import FinancialYear
from tests.fixtures import PermissionSetter

API = "/api/v1/platform"
COMPANY = {
    "legal_name": "BricksPrime Khushi Pvt Ltd",
    "pan": "AAPFU0939F",  # matches the sample GSTIN 27AAPFU0939F1ZV
    "state_code": "27",
}

Api = tuple[TestClient, PermissionSetter]


def setup_company(api: Api) -> None:
    client, grant = api
    grant(all=True)
    assert client.put(f"{API}/company", json=COMPANY).status_code == 200


def create_year(api: Api, start_year: int = 2026) -> dict:  # type: ignore[type-arg]
    client, _ = api
    response = client.post(f"{API}/financial-years", json={"start_year": start_year})
    assert response.status_code == 201, response.text
    return response.json()  # type: ignore[no-any-return]


# --- Permissions ----------------------------------------------------------------------------


def test_no_token_gives_401(client: TestClient) -> None:
    assert client.put(f"{API}/company", json=COMPANY).status_code == 401


def test_write_fails_closed_before_roles_exist(api: Api) -> None:
    client, _ = api
    response = client.put(f"{API}/company", json=COMPANY)
    assert response.status_code == 403


def test_reopen_needs_its_own_permission(api: Api) -> None:
    setup_company(api)
    year = create_year(api)
    client, grant = api
    period_id = year["periods"][0]["id"]
    grant(perm.PERIOD_CLOSE)
    assert client.post(f"{API}/periods/{period_id}/close").status_code == 200
    response = client.post(f"{API}/periods/{period_id}/reopen", json={"reason": "Correct a GRN"})
    assert response.status_code == 403


# --- Company and GST ------------------------------------------------------------------------


def test_company_save_and_read(api: Api) -> None:
    client, _ = api
    assert client.get(f"{API}/company").status_code == 404
    setup_company(api)
    body = client.get(f"{API}/company").json()
    assert body["legal_name"] == COMPANY["legal_name"]
    assert body["default_costing_pool"] == "per_location"


def test_company_refuses_bad_pan(api: Api) -> None:
    client, grant = api
    grant(all=True)
    assert client.put(f"{API}/company", json=COMPANY | {"pan": "AAP123"}).status_code == 422


def test_gst_registration(api: Api) -> None:
    setup_company(api)
    client, _ = api
    good = {"gstin": "27aapfu0939f1zv", "active_from": "2026-04-01"}
    response = client.post(f"{API}/gst-registrations", json=good)
    assert response.status_code == 201
    assert response.json()["gstin"] == "27AAPFU0939F1ZV"
    assert response.json()["state_code"] == "27"
    assert client.post(f"{API}/gst-registrations", json=good).json()["code"] == "gstin_duplicate"


def test_gst_registration_refuses_other_pan_and_typing_mistake(api: Api) -> None:
    setup_company(api)
    client, _ = api
    other_pan = client.post(f"{API}/gst-registrations", json={"gstin": "29AAGCB7383J1Z4", "active_from": "2026-04-01"})
    assert other_pan.json()["code"] == "gstin_pan"
    typo = client.post(f"{API}/gst-registrations", json={"gstin": "27AAPFU0939F1ZW", "active_from": "2026-04-01"})
    assert typo.json()["code"] == "gstin"


# --- Financial years ------------------------------------------------------------------------


def test_year_has_twelve_monthly_periods(api: Api) -> None:
    setup_company(api)
    year = create_year(api, 2027)
    assert year["code"] == "2027-28"
    periods = year["periods"]
    assert len(periods) == 12
    assert (periods[0]["start_date"], periods[0]["end_date"]) == ("2027-04-01", "2027-04-30")
    assert (periods[10]["start_date"], periods[10]["end_date"]) == ("2028-02-01", "2028-02-29")  # leap year
    assert (periods[11]["start_date"], periods[11]["end_date"]) == ("2028-03-01", "2028-03-31")
    assert all(p["status"] == "open" for p in periods)


def test_year_needs_company_and_is_unique(api: Api) -> None:
    client, grant = api
    grant(all=True)
    assert client.post(f"{API}/financial-years", json={"start_year": 2026}).json()["code"] == "company_missing"
    setup_company(api)
    create_year(api)
    assert client.post(f"{API}/financial-years", json={"start_year": 2026}).json()["code"] == "year_exists"


def test_costing_pool_is_fixed_after_first_posting(api: Api, db_session: Session) -> None:
    setup_company(api)
    year = create_year(api)
    client, _ = api
    url = f"{API}/financial-years/{year['id']}/costing-pool"
    assert client.put(url, json={"costing_pool": "company_wide"}).json()["costing_pool"] == "company_wide"
    row = db_session.get(FinancialYear, year["id"])
    assert row is not None
    row.first_posting_at = row.created_at  # the posting engine sets this (work package 7)
    db_session.flush()
    assert client.put(url, json={"costing_pool": "per_location"}).json()["code"] == "costing_pool_fixed"


# --- Periods --------------------------------------------------------------------------------


def test_close_and_reopen(api: Api, db_session: Session) -> None:
    setup_company(api)
    year = create_year(api)
    client, _ = api
    april = year["periods"][0]["id"]
    day = date(2026, 4, 15)

    assert service.check_posting_date(db_session, day).id == april
    assert client.post(f"{API}/periods/{april}/close").json()["status"] == "closed"
    with pytest.raises(BusinessRuleError, match="closed"):
        service.check_posting_date(db_session, day)
    assert client.post(f"{API}/periods/{april}/close").json()["code"] == "period_closed"

    assert client.post(f"{API}/periods/{april}/reopen", json={"reason": "ok"}).status_code == 422
    reopened = client.post(f"{API}/periods/{april}/reopen", json={"reason": "Correct GRN-0411"}).json()
    assert reopened["status"] == "open"
    assert reopened["reopen_reason"] == "Correct GRN-0411"
    assert service.check_posting_date(db_session, day).id == april


def test_no_year_for_date(db_session: Session) -> None:
    with pytest.raises(BusinessRuleError, match="No financial year"):
        service.check_posting_date(db_session, date(1999, 1, 1))


# --- Settings and back-dated entries --------------------------------------------------------


def test_backdate_limit_default_and_change(api: Api, db_session: Session) -> None:
    client, grant = api
    today = date(2026, 6, 20)
    assert client.get(f"{API}/settings").json() == {"backdate_days_limit": "7"}
    assert not service.needs_director_for_backdate(db_session, date(2026, 6, 13), today)  # 7 days
    assert service.needs_director_for_backdate(db_session, date(2026, 6, 12), today)  # 8 days

    grant(perm.SETTINGS_EDIT)
    assert client.put(f"{API}/settings/backdate_days_limit", json={"value": "3"}).status_code == 200
    assert service.needs_director_for_backdate(db_session, date(2026, 6, 16), today)
    assert client.put(f"{API}/settings/backdate_days_limit", json={"value": "-1"}).status_code == 422
    assert client.put(f"{API}/settings/unknown", json={"value": "1"}).json()["code"] == "unknown_setting"
