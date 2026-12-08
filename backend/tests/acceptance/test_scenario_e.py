"""Scenario E (Phase 1 form): approval and audit, with the test-only document type `test_voucher`.

Steps from docs/plans/2026-12-08-phase1-foundation.md, section 7. Only the HTTP API is used after set-up.
"""

from collections.abc import Callable

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.modules.platform import CurrentUser
from tests.approval_setup import APPROVALS, VOUCHERS, build_approval_world
from tests.fixtures import PermissionSetter


def test_scenario_e(
    api: tuple[TestClient, PermissionSetter], db_session: Session, act_as: Callable[[CurrentUser], None]
) -> None:
    client, _ = api
    w = build_approval_world(client, db_session, act_as)

    # 1-2. The clerk creates three vouchers and submits them. They appear in the queue.
    first, second, third = (w.voucher(a) for a in ("18000.00", "5000.00", "7000.00"))
    assert first["number"].startswith("TV/26-27/")
    act_as(w.director)
    queue = client.get(APPROVALS, params={"document_type": "test_voucher"}).json()
    assert {r["number"] for r in queue} == {first["number"], second["number"], third["number"]}
    assert all(r["status"] == "pending" and r["submitted_by_name"] == "Clerk" for r in queue)

    # 3. The director approves one, returns one, and rejects one.
    ids = {r["document_id"]: r["id"] for r in queue}
    approved = client.post(f"{APPROVALS}/{ids[first['id']]}/approve", json={})
    assert approved.status_code == 200, approved.text and approved.json()["status"] == "approved"
    short = client.post(f"{APPROVALS}/{ids[second['id']]}/return", json={"reason": "no"})
    assert short.status_code == 422
    returned = client.post(f"{APPROVALS}/{ids[second['id']]}/return", json={"reason": "Wrong quantity, check the GRN"})
    assert returned.json()["status"] == "returned"
    rejected = client.post(f"{APPROVALS}/{ids[third['id']]}/reject", json={"reason": "Duplicate of another voucher"})
    assert rejected.json()["status"] == "rejected"
    assert client.get(APPROVALS).json() == []  # the queue is empty
    again = client.post(f"{APPROVALS}/{ids[first['id']]}/approve", json={})
    assert again.status_code == 422 and "approved already" in again.text

    # 4-5. Only the approved voucher has ledger rows.
    def ledger_rows(voucher_id: int) -> int:
        from sqlalchemy import text

        sql = "SELECT count(*) FROM led_journal_lines l JOIN led_journal_entries e ON e.id = l.entry_id "
        sql += "WHERE e.source_type = 'test_voucher' AND e.source_id = :id"
        return int(db_session.scalar(text(sql), {"id": voucher_id}) or 0)

    assert ledger_rows(first["id"]) == 2
    assert ledger_rows(second["id"]) == ledger_rows(third["id"]) == 0
    act_as(w.clerk)
    assert client.get(f"{VOUCHERS}/{first['id']}").json()["status"] == "approved"
    returned_doc = client.get(f"{VOUCHERS}/{second['id']}").json()
    assert returned_doc["status"] == "returned" and returned_doc["return_reason"] == "Wrong quantity, check the GRN"

    # The returned voucher is corrected and submitted again: a new request in the queue.
    assert client.patch(f"{VOUCHERS}/{second['id']}", json={"amount": "5500.00"}).status_code == 200
    assert client.post(f"{VOUCHERS}/{second['id']}/submit").status_code == 200

    # 6. The audit trail shows each step with the user, the time, and the reason.
    act_as(w.director)
    client_grant_audit = client.get("/api/v1/platform/audit", params={"entity_type": "test_voucher"})
    trail = client_grant_audit.json()
    actions = sorted((r["entity_id"], r["action"]) for r in trail)
    assert (str(first["id"]), "approval.approve") in actions
    assert (str(second["id"]), "approval.return") in actions
    assert (str(third["id"]), "approval.reject") in actions
    assert sum(1 for a in actions if a == (str(second["id"]), "approval.submit")) == 2
    returned_row = next(r for r in trail if r["action"] == "approval.return")
    assert returned_row["reason"] == "Wrong quantity, check the GRN" and returned_row["actor_label"].startswith(
        "poster"
    )
    assert all(r["at"] for r in trail)

    # 7. The posted voucher cannot change. A reversal makes a new entry that links to the original.
    act_as(w.clerk)
    locked = client.patch(f"{VOUCHERS}/{first['id']}", json={"amount": "1.00"})
    assert locked.status_code == 422 and "reversal" in locked.text
    act_as(w.director)
    rev = client.post(f"{VOUCHERS}/{first['id']}/reverse", json={"reason": "Supplier sent the wrong blocks"})
    assert rev.status_code == 200, rev.text
    assert ledger_rows(first["id"]) == 4
