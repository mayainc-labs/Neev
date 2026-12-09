"""Work package 3: audit trail, document numbers, duplicate-submit protection."""

from collections.abc import Callable, Iterator
from concurrent.futures import ThreadPoolExecutor
from datetime import date

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, delete, select, text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session

from app.core.errors import BusinessRuleError
from app.core.tenancy import APP_ROLE, ORG_KEY
from app.modules.platform import access, audit, numbering
from app.modules.platform import permissions as perm
from app.modules.platform.auth import CurrentUser
from app.modules.platform.models import AuditLog, FinancialYear, IdempotencyKey, NumberSeries, Period
from app.modules.platform.permissions import DocumentType, register_document_types
from tests.fixtures import DEFAULT_ORG, PermissionSetter, add_user

API = "/api/v1/platform"
COMPANY = {"legal_name": "Neev Khushi Pvt Ltd", "pan": "AAPFU0939F", "state_code": "27"}
Api = tuple[TestClient, PermissionSetter]

register_document_types({"test_doc": DocumentType("Test document", "TST")})


def audit_rows(session: Session, entity_type: str) -> list[AuditLog]:
    return list(session.scalars(select(AuditLog).where(AuditLog.entity_type == entity_type).order_by(AuditLog.id)))


# --- Audit trail ----------------------------------------------------------------------------


def test_company_change_writes_audit_with_before_and_after(api: Api, db_session: Session) -> None:
    client, grant = api
    grant(all=True)
    assert client.put(f"{API}/company", json=COMPANY).status_code == 200
    changed = {**COMPANY, "legal_name": "Neev Khushi Private Limited"}
    response = client.put(f"{API}/company", json=changed, headers={"X-Request-ID": "req-test-1"})
    assert response.headers["X-Request-ID"] == "req-test-1"

    rows = audit_rows(db_session, "company")
    assert [r.action for r in rows] == ["company.create", "company.update"]
    last = rows[-1]
    assert last.before is not None and last.after is not None
    assert last.before["legal_name"] == "Neev Khushi Pvt Ltd"
    assert last.after["legal_name"] == "Neev Khushi Private Limited"
    assert last.actor_label == "tester@example.test"
    assert last.request_id == "req-test-1"


def test_request_id_is_made_when_not_sent(client: TestClient) -> None:
    rid = client.get("/api/v1/health").headers.get("X-Request-ID")
    assert rid and len(rid) >= 16


def test_role_and_status_changes_are_audited(db_session: Session) -> None:
    director = add_user(db_session, "dir", roles=("director",))
    clerk = add_user(db_session, "clerk")
    access.set_user_roles(db_session, director, clerk.id, ["accountant"])
    access.set_user_status(db_session, director, clerk.id, "disabled")
    actions = [r.action for r in audit_rows(db_session, "user") if r.entity_id == str(clerk.id)]
    assert actions == ["user.roles", "user.status"]


def test_approval_limit_needs_reason_and_is_audited(
    api: Api, act_as: Callable[[CurrentUser], None], db_session: Session
) -> None:
    client, _ = api
    director = add_user(db_session, "boss", roles=("director",))
    act_as(director)
    body = {"max_amount": "50000", "reason": "x"}
    assert client.put(f"{API}/approval-limits/manager/test_doc", json=body).status_code == 422
    body["reason"] = "Start of the year limits"
    assert client.put(f"{API}/approval-limits/manager/test_doc", json=body).status_code == 200
    rows = audit_rows(db_session, "approval_limit")
    assert rows[-1].reason == "Start of the year limits"
    assert rows[-1].after is not None and rows[-1].after["max_amount"] == "50000"


def test_audit_log_refuses_update_and_delete(db_session: Session) -> None:
    row = audit.record(db_session, "cli", "test.event", "thing", 1, after={"a": 1})
    statements = (
        "UPDATE plat_audit_log SET reason = 'edited' WHERE id = :id",
        "DELETE FROM plat_audit_log WHERE id = :id",
    )
    # The app role has no UPDATE or DELETE policy on the audit log: the row is not touched.
    for sql in statements:
        assert db_session.execute(text(sql), {"id": row.id}).rowcount == 0  # type: ignore[attr-defined]
    nested = db_session.begin_nested()
    with pytest.raises(DBAPIError, match="permission denied"):
        db_session.execute(text("TRUNCATE plat_audit_log"))
    nested.rollback()
    # The table owner is stopped by the trigger.
    db_session.execute(text("RESET ROLE"))
    try:
        for sql in (*statements, "TRUNCATE plat_audit_log"):
            nested = db_session.begin_nested()
            with pytest.raises(DBAPIError, match="append-only"):
                db_session.execute(text(sql), {"id": row.id})
            nested.rollback()
    finally:
        db_session.execute(text(f"SET ROLE {APP_ROLE}"))


def test_audit_endpoint_needs_permission_and_filters(api: Api, db_session: Session) -> None:
    client, grant = api
    audit.record(db_session, "cli", "test.event", "widget", 7, after={"n": 1})
    audit.record(db_session, "cli", "test.event", "widget", 8, after={"n": 2})
    assert client.get(f"{API}/audit").status_code == 403
    grant(perm.AUDIT_VIEW)
    rows = client.get(f"{API}/audit", params={"entity_type": "widget", "entity_id": "8"}).json()
    assert len(rows) == 1 and rows[0]["after"] == {"n": 2}
    page = client.get(f"{API}/audit", params={"entity_type": "widget", "limit": 1}).json()
    assert page[0]["entity_id"] == "8"
    older = client.get(f"{API}/audit", params={"entity_type": "widget", "before_id": page[0]["id"]}).json()
    assert [r["entity_id"] for r in older] == ["7"]


# --- Document numbers -----------------------------------------------------------------------


def _year(session: Session, start_year: int) -> FinancialYear:
    year = FinancialYear(
        code=f"{start_year}-{(start_year + 1) % 100:02d}",
        start_date=date(start_year, 4, 1),
        end_date=date(start_year + 1, 3, 31),
        costing_pool="per_location",
    )
    session.add(year)
    session.flush()
    return year


def test_numbers_follow_the_format_and_restart_each_year(db_session: Session) -> None:
    _year(db_session, 2026)
    _year(db_session, 2027)
    assert numbering.next_number(db_session, "test_doc", date(2026, 4, 1)) == "TST/26-27/0001"
    assert numbering.next_number(db_session, "test_doc", date(2027, 3, 31)) == "TST/26-27/0002"
    assert numbering.next_number(db_session, "test_doc", date(2027, 4, 1)) == "TST/27-28/0001"


def test_number_needs_known_type_and_open_year(db_session: Session) -> None:
    _year(db_session, 2026)
    with pytest.raises(BusinessRuleError, match="Unknown document type"):
        numbering.next_number(db_session, "nope", date(2026, 5, 1))
    with pytest.raises(BusinessRuleError, match="No financial year"):
        numbering.next_number(db_session, "test_doc", date(2030, 5, 1))


@pytest.fixture
def committed_year(db_engine: Engine) -> Iterator[int]:
    """A real committed year (2090-91) for the concurrency test. Removed at the end."""
    with Session(db_engine, info={ORG_KEY: DEFAULT_ORG}) as s:
        year = _year(s, 2090)
        s.commit()
        year_id = year.id
    yield year_id
    with Session(db_engine, info={ORG_KEY: DEFAULT_ORG}) as s:
        s.execute(delete(NumberSeries).where(NumberSeries.financial_year_id == year_id))
        s.execute(delete(Period).where(Period.financial_year_id == year_id))
        s.execute(delete(FinancialYear).where(FinancialYear.id == year_id))
        s.commit()


def test_fifty_concurrent_numbers_are_all_different(db_engine: Engine, committed_year: int) -> None:
    def take(_: int) -> str:
        with Session(db_engine, info={ORG_KEY: DEFAULT_ORG}) as s:
            number = numbering.next_number(s, "test_doc", date(2090, 6, 1))
            s.commit()
            return number

    with ThreadPoolExecutor(max_workers=10) as pool:
        numbers = list(pool.map(take, range(50)))
    assert len(set(numbers)) == 50
    assert sorted(numbers) == [f"TST/90-91/{n:04d}" for n in range(1, 51)]


def test_rolled_back_number_is_given_again(db_session: Session) -> None:
    _year(db_session, 2026)
    nested = db_session.begin_nested()
    assert numbering.next_number(db_session, "test_doc", date(2026, 4, 2)).endswith("0001")
    nested.rollback()
    assert numbering.next_number(db_session, "test_doc", date(2026, 4, 2)).endswith("0001")


# --- Duplicate-submit protection ------------------------------------------------------------


def test_same_idempotency_key_creates_once(api: Api, db_session: Session, test_user: CurrentUser) -> None:
    client, grant = api
    grant(all=True)
    assert client.put(f"{API}/company", json=COMPANY).status_code == 200
    headers = {"Idempotency-Key": "save-year-1"}
    first = client.post(f"{API}/financial-years", json={"start_year": 2026}, headers=headers)
    second = client.post(f"{API}/financial-years", json={"start_year": 2026}, headers=headers)
    assert first.status_code == second.status_code == 201
    assert second.headers.get("Idempotent-Replay") == "true"
    assert first.json() == second.json()
    assert db_session.scalar(select(IdempotencyKey).where(IdempotencyKey.user_id == test_user.id)) is not None
    years = db_session.scalars(select(FinancialYear).where(FinancialYear.code == "2026-27")).all()
    assert len(years) == 1


def test_idempotency_key_on_another_endpoint_is_refused(api: Api) -> None:
    client, grant = api
    grant(all=True)
    assert client.put(f"{API}/company", json=COMPANY).status_code == 200
    headers = {"Idempotency-Key": "k-1"}
    assert client.post(f"{API}/financial-years", json={"start_year": 2026}, headers=headers).status_code == 201
    gst = {"gstin": "27AAPFU0939F1ZV", "address": "Pune", "active_from": "2026-04-01"}
    response = client.post(f"{API}/gst-registrations", json=gst, headers=headers)
    assert response.status_code in (400, 409, 422)
    assert "another request" in response.text
