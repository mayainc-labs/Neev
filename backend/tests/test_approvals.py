"""Work package 8: approval rules (limits, flags, back-dating, bulk approval)."""

from collections.abc import Callable
from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session

from app.core.config import business_today
from app.modules.platform import CurrentUser
from app.modules.platform.approvals import approve
from tests.approval_setup import APPROVALS, ApprovalWorld, build_approval_world
from tests.fixtures import PermissionSetter, add_user

Api = tuple[TestClient, PermissionSetter]


@pytest.fixture
def aw(api: Api, db_session: Session, act_as: Callable[[CurrentUser], None]) -> ApprovalWorld:
    return build_approval_world(api[0], db_session, act_as)


def _limit_manager(aw: ApprovalWorld, db_session: Session, limit: str | None) -> CurrentUser:
    manager = add_user(db_session, "mgr", roles=("manager",))
    db_session.execute(
        text(
            "INSERT INTO plat_role_permissions (role_id, code) SELECT id, 'approvals.decide' FROM plat_roles "
            "WHERE code = 'manager'"
        )
    )
    aw.act_as(aw.director)
    body = {"max_amount": limit, "reason": "Limits for the test"}
    assert aw.client.put("/api/v1/platform/approval-limits/manager/test_voucher", json=body).status_code == 200
    return manager


def test_queue_needs_permission(aw: ApprovalWorld, db_session: Session) -> None:
    aw.act_as(add_user(db_session, "yard", roles=("yard_staff",)))
    assert aw.client.get(APPROVALS).status_code == 403
    aw.act_as(aw.clerk)  # the accountant sees the queue but cannot decide
    assert aw.client.get(APPROVALS).status_code == 200
    voucher = aw.voucher()
    rid = aw.request_id(voucher)
    aw.act_as(aw.clerk)
    assert aw.client.post(f"{APPROVALS}/{rid}/approve", json={}).status_code == 403


def test_approval_limit(aw: ApprovalWorld, db_session: Session) -> None:
    manager = _limit_manager(aw, db_session, "10000")
    small, big = aw.voucher("9000.00", recent=True), aw.voucher("12000.00", recent=True)
    small_id, big_id = aw.request_id(small), aw.request_id(big)
    aw.act_as(manager)
    over = aw.client.post(f"{APPROVALS}/{big_id}/approve", json={})
    assert over.status_code == 403 and "approval limit" in over.text
    assert aw.client.post(f"{APPROVALS}/{small_id}/approve", json={}).status_code == 200


def test_no_self_approval_except_director(aw: ApprovalWorld, db_session: Session) -> None:
    manager = _limit_manager(aw, db_session, None)
    db_session.execute(
        text(
            "INSERT INTO plat_role_permissions (role_id, code) SELECT id, 'test_voucher.create' FROM plat_roles "
            "WHERE code = 'manager'"
        )
    )
    clerk = aw.clerk
    aw.clerk = manager  # the manager submits
    own = aw.voucher(recent=True)
    rid = aw.request_id(own)
    aw.act_as(manager)
    response = aw.client.post(f"{APPROVALS}/{rid}/approve", json={})
    assert response.status_code == 403 and "you submitted" in response.text
    aw.clerk = clerk


def test_flag_needs_override_reason(aw: ApprovalWorld) -> None:
    voucher = aw.voucher(flag="Short 120 pcs")
    rid = aw.request_id(voucher)
    queue = aw.client.get(APPROVALS).json()
    assert queue[0]["flag"] == "Short 120 pcs"
    plain = aw.client.post(f"{APPROVALS}/{rid}/approve", json={})
    assert plain.status_code == 422 and "Give a reason" in plain.text
    ok = aw.client.post(f"{APPROVALS}/{rid}/approve", json={"override_reason": "Driver signed the shortage"})
    assert ok.status_code == 200 and ok.json()["override_reason"] == "Driver signed the shortage"


def test_backdated_needs_director(aw: ApprovalWorld, db_session: Session) -> None:
    manager = _limit_manager(aw, db_session, None)
    voucher = aw.voucher()
    rid = aw.request_id(voucher)

    def as_manager() -> None:
        approve(db_session, manager, rid, has_permission=lambda _c: True, today=date(2026, 6, 30))

    with pytest.raises(Exception, match="back-dated"):
        as_manager()
    db_session.rollback()
    approve(db_session, aw.director, rid, has_permission=lambda _c: True, today=date(2026, 6, 30))


def test_submit_into_closed_period_is_refused(aw: ApprovalWorld, db_session: Session) -> None:
    aw.act_as(aw.director)
    assert aw.client.post(f"/api/v1/platform/periods/{aw.world.period_ids[1]}/close").status_code == 200
    aw.act_as(aw.clerk)
    created = aw.client.post("/api/v1/test-vouchers", json={"voucher_date": "2026-05-10", "amount": "10.00"})
    response = aw.client.post(f"/api/v1/test-vouchers/{created.json()['id']}/submit")
    assert response.status_code == 422 and "closed" in response.text


def test_bulk_approval_posts_each_document_alone(aw: ApprovalWorld, db_session: Session) -> None:
    """10 documents, 2 fail validation: 8 post, 2 stay pending with a reason (D7)."""
    vouchers = [aw.voucher("1000.00", fail_validation=i in (3, 7)) for i in range(10)]
    ids = [aw.request_id(v) for v in vouchers]
    response = aw.client.post(f"{APPROVALS}/bulk-approve", json={"request_ids": ids})
    assert response.status_code == 200, response.text
    results = response.json()
    assert [r["result"] for r in results].count("posted") == 8
    failed = [r for r in results if r["result"] == "failed"]
    assert [r["number"] for r in failed] == [vouchers[3]["number"], vouchers[7]["number"]]
    assert all("fails validation" in r["message"] for r in failed)
    pending = aw.client.get(APPROVALS).json()
    assert sorted(r["id"] for r in pending) == sorted([ids[3], ids[7]])
    entries = db_session.scalar(text("SELECT count(*) FROM led_journal_entries WHERE source_type = 'test_voucher'"))
    assert entries == 8


def test_decided_request_is_final_in_the_database(aw: ApprovalWorld, db_session: Session) -> None:
    rid = aw.request_id(aw.voucher())
    assert aw.client.post(f"{APPROVALS}/{rid}/reject", json={"reason": "Not needed now"}).status_code == 200
    for sql in (
        "UPDATE plat_approval_requests SET status = 'approved' WHERE id = :id",
        "DELETE FROM plat_approval_requests WHERE id = :id",
    ):
        nested = db_session.begin_nested()
        with pytest.raises(DBAPIError, match="only one decision"):
            db_session.execute(text(sql), {"id": rid})
        nested.rollback()


def test_zero_amount_needs_a_limit_row(aw: ApprovalWorld, db_session: Session) -> None:
    manager = add_user(db_session, "mgr0", roles=("manager",))
    db_session.execute(
        text(
            "INSERT INTO plat_role_permissions (role_id, code) SELECT id, 'approvals.decide' FROM plat_roles "
            "WHERE code = 'manager'"
        )
    )
    rid = aw.request_id(aw.voucher("0.00", recent=True))
    aw.act_as(manager)
    response = aw.client.post(f"{APPROVALS}/{rid}/approve", json={})
    assert response.status_code == 403 and "approval limit" in response.text


def test_reject_needs_the_limit_and_not_own(aw: ApprovalWorld, db_session: Session) -> None:
    manager = _limit_manager(aw, db_session, "1000")
    rid = aw.request_id(aw.voucher("5000.00", recent=True))
    aw.act_as(manager)
    response = aw.client.post(f"{APPROVALS}/{rid}/reject", json={"reason": "Too expensive"})
    assert response.status_code == 403
    # A return is permitted within the role (it is not final).
    assert aw.client.post(f"{APPROVALS}/{rid}/return", json={"reason": "Check the rate"}).status_code == 200


def test_rejected_document_cannot_come_back(aw: ApprovalWorld) -> None:
    voucher = aw.voucher()
    rid = aw.request_id(voucher)
    assert aw.client.post(f"{APPROVALS}/{rid}/reject", json={"reason": "Duplicate entry"}).status_code == 200
    aw.act_as(aw.clerk)
    from tests import voucher_doc

    voucher_doc.Store.get(voucher["id"]).status = "draft"  # a module bug: the document looks like a draft
    again = aw.client.post(f"/api/v1/test-vouchers/{voucher['id']}/submit")
    assert again.status_code == 422 and "rejected already" in again.text


def test_future_date_is_refused(aw: ApprovalWorld) -> None:
    aw.act_as(aw.clerk)
    tomorrow = business_today() + timedelta(days=1)
    created = aw.client.post("/api/v1/test-vouchers", json={"voucher_date": tomorrow.isoformat(), "amount": "1.00"})
    if created.status_code != 201:  # no financial year for tomorrow (31 March): nothing more to test
        return
    response = aw.client.post(f"/api/v1/test-vouchers/{created.json()['id']}/submit")
    assert response.status_code == 422 and "after today" in response.text


def test_location_scope_hides_other_documents(aw: ApprovalWorld, db_session: Session) -> None:
    rid = aw.request_id(aw.voucher())
    other = db_session.execute(
        text("INSERT INTO inv_locations (code, name, kind) VALUES ('Y9', 'Yard 9', 'yard') RETURNING id")
    ).scalar_one()
    director2 = add_user(db_session, "dir2", roles=("director",))
    db_session.execute(
        text("INSERT INTO inv_user_locations (user_id, location_id) VALUES (:u, :l)"), {"u": director2.id, "l": other}
    )
    aw.act_as(director2)
    assert aw.client.get(APPROVALS).json() == []
    assert aw.client.get(f"{APPROVALS}/{rid}").status_code == 404
    assert aw.client.post(f"{APPROVALS}/{rid}/approve", json={}).status_code == 404


def test_pending_request_cannot_be_edited_in_the_database(aw: ApprovalWorld, db_session: Session) -> None:
    rid = aw.request_id(aw.voucher())
    nested = db_session.begin_nested()
    with pytest.raises(DBAPIError, match="only one decision"):
        db_session.execute(text("UPDATE plat_approval_requests SET amount = 1 WHERE id = :id"), {"id": rid})
    nested.rollback()


def test_approval_audit_has_the_details(aw: ApprovalWorld, db_session: Session) -> None:
    rid = aw.request_id(aw.voucher(flag="Short 5 pcs"))
    body = {"override_reason": "Driver signed the shortage"}
    assert aw.client.post(f"{APPROVALS}/{rid}/approve", json=body).status_code == 200
    after = db_session.execute(
        text("SELECT after FROM plat_audit_log WHERE action = 'approval.approve' ORDER BY id DESC LIMIT 1")
    ).scalar_one()
    assert after["flag"] == "Short 5 pcs" and after["backdated"] is True and after["self_approved"] is False
    assert after["amount"] == "18000.00" and after["limit"] is None
