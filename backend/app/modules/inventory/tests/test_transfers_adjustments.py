"""Stock documents, approval, and the provisional transfer posting rule."""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import timedelta
from decimal import Decimal
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.config import business_today
from app.modules.accounting import create_account
from app.modules.inventory.service import create_location, set_user_locations
from app.modules.platform import CurrentUser
from app.posting import (
    JournalLineIn,
    LotIn,
    PostingBatch,
    StockMovementIn,
    account_balance,
    post,
    register_source_types,
)
from tests.fixtures import PermissionSetter, add_user
from tests.ledger_setup import LedgerWorld, build_world

API = "/api/v1/inventory"
APPROVALS = "/api/v1/approvals"
TODAY = business_today().isoformat()


@dataclass
class World:
    client: TestClient
    ledger: LedgerWorld
    session: Session
    act_as: Callable[[CurrentUser], None]
    director: CurrentUser
    clerk: CurrentUser
    yard2: int
    transit: int
    inactive: int
    inactive_variant: int


@pytest.fixture
def w(api: tuple[TestClient, PermissionSetter], db_session: Session, act_as: Callable[[CurrentUser], None]) -> World:
    client, _ = api
    ledger = build_world(db_session)
    d = ledger.user
    expenses = create_account(
        db_session, d, {"code": "DEMO-EXPS", "name": "Demo expenses", "type": "expense", "is_posting": False}
    )
    income = create_account(
        db_session, d, {"code": "DEMO-INCOME", "name": "Demo income", "type": "income", "is_posting": False}
    )
    assets = create_account(
        db_session, d, {"code": "DEMO-ASSETS", "name": "Demo assets", "type": "asset", "is_posting": False}
    )
    for code, kind, parent in (
        ("DEMO-LOSS", "expense", expenses.id),
        ("DEMO-STOCK-DIFF", "income", income.id),
        ("DEMO-STOCK", "asset", assets.id),
    ):
        create_account(
            db_session, d, {"code": code, "name": code, "type": kind, "is_posting": True, "parent_id": parent}
        )
    yard2 = create_location(db_session, d, {"code": "Y2", "name": "Yard 2", "kind": "yard"})
    transit = create_location(db_session, d, {"code": "TRANSIT", "name": "In transit", "kind": "in_transit"})
    inactive = create_location(db_session, d, {"code": "OLD", "name": "Old yard", "kind": "yard"})
    inactive.active = False
    # An inactive copy of the test variant (a copy by SQL: tests do not import the catalog service).
    inactive_variant = db_session.execute(
        text(
            "INSERT INTO cat_variants (product_id, kind, name, spec_key, brand_id, length_mm, width_mm, height_mm,"
            " cbm_per_piece, standard_weight_kg, active) SELECT product_id, kind, name || ' old', spec_key || 'x',"
            " brand_id, length_mm, width_mm, height_mm, cbm_per_piece, standard_weight_kg, false"
            " FROM cat_variants WHERE id = :i RETURNING id"
        ),
        {"i": ledger.variant_id},
    ).scalar_one()
    clerk = add_user(db_session, "clerk", roles=("accountant",))
    act_as(clerk)
    return World(client, ledger, db_session, act_as, d, clerk, yard2.id, transit.id, inactive.id, inactive_variant)


def transfer_body(w: World, **change: Any) -> dict[str, Any]:
    body: dict[str, Any] = {
        "transfer_date": TODAY,
        "from_location_id": w.ledger.location_id,
        "to_location_id": w.yard2,
        "reason": "Balance the yards",
        "lines": [{"variant_id": w.ledger.variant_id, "quantity": "100"}],
    }
    return body | change


def adjustment_body(w: World, **change: Any) -> dict[str, Any]:
    body: dict[str, Any] = {
        "adjustment_date": TODAY,
        "location_id": w.ledger.location_id,
        "reason_kind": "damage",
        "reason": "Pallet fell in the yard",
        "lines": [{"variant_id": w.ledger.variant_id, "quantity": "-20"}],
    }
    return body | change


def make(w: World, kind: str, **change: Any) -> dict[str, Any]:
    body = transfer_body(w, **change) if kind == "transfers" else adjustment_body(w, **change)
    r = w.client.post(f"{API}/{kind}", json=body)
    assert r.status_code == 201, r.text
    return r.json()  # type: ignore[no-any-return]


def refused(w: World, kind: str, code: str, **change: Any) -> None:
    body = transfer_body(w, **change) if kind == "transfers" else adjustment_body(w, **change)
    r = w.client.post(f"{API}/{kind}", json=body)
    assert r.status_code == 422, r.text
    assert r.json()["code"] == code, r.text


def request_id(w: World, document_type: str, document_id: int) -> int:
    w.act_as(w.director)
    rows = w.client.get(APPROVALS, params={"document_type": document_type}).json()
    return int(next(r["id"] for r in rows if r["document_id"] == document_id))


def audit_actions(w: World, entity: str, entity_id: int) -> list[str]:
    rows = w.session.execute(
        text("SELECT action FROM plat_audit_log WHERE entity_type = :e AND entity_id = :i ORDER BY id"),
        {"e": entity, "i": str(entity_id)},
    )
    return [r[0] for r in rows]


def ledger_rows(w: World) -> int:
    return int(
        w.session.execute(
            text("SELECT (SELECT count(*) FROM led_stock_movements) + (SELECT count(*) FROM led_journal_entries)")
        ).scalar_one()
    )


# --- Transfers ------------------------------------------------------------------------------


def test_create_get_and_number_a_transfer(w: World) -> None:
    first = make(w, "transfers")
    second = make(w, "transfers")
    assert first["number"].startswith("TRF/") and first["number"].endswith("/0001")
    assert second["number"].endswith("/0002")
    assert first["status"] == "draft"
    assert first["lines"] == [{"line_no": 1, "variant_id": w.ledger.variant_id, "quantity": "100.0000", "lot_id": None}]
    got = w.client.get(f"{API}/transfers/{first['id']}")
    assert got.status_code == 200 and got.json() == first
    listed = w.client.get(f"{API}/transfers", params={"status": "draft"}).json()
    assert [t["id"] for t in listed] == [second["id"], first["id"]]
    assert w.client.get(f"{API}/transfers", params={"status": "approved"}).json() == []
    assert w.client.get(f"{API}/transfers", params={"location_id": w.yard2}).json() != []
    assert w.client.get(f"{API}/transfers", params={"date_from": "2999-01-01"}).json() == []
    assert w.client.get(f"{API}/transfers/999999").status_code == 404
    assert audit_actions(w, "transfer", first["id"]) == ["transfer.create"]


def test_idempotency_key_creates_one_transfer(w: World) -> None:
    headers = {"Idempotency-Key": "k-1"}
    a = w.client.post(f"{API}/transfers", json=transfer_body(w), headers=headers)
    b = w.client.post(f"{API}/transfers", json=transfer_body(w), headers=headers)
    assert a.status_code == 201 and b.status_code == 201
    assert a.json()["id"] == b.json()["id"]
    assert len(w.client.get(f"{API}/transfers").json()) == 1


def test_transfer_rules(w: World) -> None:
    refused(w, "transfers", "no_lines", lines=[])
    refused(w, "transfers", "same_location", to_location_id=w.ledger.location_id)
    refused(w, "transfers", "location_inactive", to_location_id=w.inactive)
    refused(w, "transfers", "location_inactive", from_location_id=w.inactive)
    refused(w, "transfers", "to_in_transit", to_location_id=w.transit)
    line = {"variant_id": w.ledger.variant_id}
    refused(w, "transfers", "quantity", lines=[{**line, "quantity": "0"}])
    refused(w, "transfers", "quantity", lines=[{**line, "quantity": "-3"}])
    refused(w, "transfers", "variant_inactive", lines=[{"variant_id": w.inactive_variant, "quantity": "5"}])
    assert (
        w.client.post(
            f"{API}/transfers", json=transfer_body(w, lines=[{**line, "quantity": "5", "variant_id": 99999}])
        ).status_code
        == 404
    )


def _lot(w: World) -> int:
    register_source_types("wp14_test")
    batch = PostingBatch(
        "wp14_test",
        1,
        journal_lines=[
            JournalLineIn("T-INV", debit=Decimal("100.00")),
            JournalLineIn("T-SUP", credit=Decimal("100.00"), party_id=w.ledger.supplier_id),
        ],
        stock_movements=[
            StockMovementIn(
                w.ledger.variant_id,
                w.transit,
                Decimal("50"),
                Decimal("100.00"),
                new_lot=LotIn(business_today(), w.ledger.supplier_id),
            )
        ],
    )
    post(w.session, batch, posting_date=business_today(), posted_by=w.director.id, memo="lot")
    return int(w.session.execute(text("SELECT max(id) FROM led_lots")).scalar_one())


def test_stock_queries_show_yards_and_scope_in_transit_lots(w: World) -> None:
    register_source_types("wp15_stock_test")
    post(
        w.session,
        PostingBatch(
            "wp15_stock_test",
            1,
            journal_lines=[JournalLineIn("T-INV", debit=Decimal(150)), JournalLineIn("T-SUP", credit=Decimal(150))],
            stock_movements=[
                StockMovementIn(w.ledger.variant_id, w.ledger.location_id, Decimal(10), Decimal(100)),
                StockMovementIn(w.ledger.variant_id, w.yard2, Decimal(5), Decimal(50)),
            ],
        ),
        posting_date=business_today(),
        posted_by=w.director.id,
    )
    lot_id = _lot(w)
    yard_rows = w.client.get(f"{API}/stock")
    assert yard_rows.status_code == 200, yard_rows.text
    assert [(row["location_id"], row["quantity"]) for row in yard_rows.json()] == [
        (w.ledger.location_id, "10.0000"),
        (w.yard2, "5.0000"),
    ]
    transit_rows = w.client.get(f"{API}/stock/in-transit")
    assert transit_rows.status_code == 200, transit_rows.text
    assert transit_rows.json() == [
        {
            "lot_id": lot_id,
            "variant_id": w.ledger.variant_id,
            "location_id": w.transit,
            "quantity": "50.0000",
            "landed_unit_cost": "2.0000",
        }
    ]

    set_user_locations(w.session, w.director, w.clerk.id, [w.ledger.location_id])
    assert [row["location_id"] for row in w.client.get(f"{API}/stock").json()] == [w.ledger.location_id]
    assert w.client.get(f"{API}/stock/in-transit").json() == []


def test_lot_rule_for_stock_leaving_in_transit(w: World) -> None:
    lot = _lot(w)
    v = w.ledger.variant_id
    from_transit = {"from_location_id": w.transit, "to_location_id": w.ledger.location_id}
    refused(w, "transfers", "lot_required", **from_transit)
    refused(
        w, "transfers", "lot_not_found", lines=[{"variant_id": v, "quantity": "5", "lot_id": 999999}], **from_transit
    )
    refused(w, "transfers", "lot_not_allowed", lines=[{"variant_id": v, "quantity": "5", "lot_id": lot}])
    ok = make(w, "transfers", lines=[{"variant_id": v, "quantity": "5", "lot_id": lot}], **from_transit)
    assert ok["lines"][0]["lot_id"] == lot


def test_edit_only_in_draft_or_returned_and_replace_lines(w: World) -> None:
    t = make(w, "transfers")
    body = transfer_body(
        w,
        reason="Changed",
        lines=[
            {"variant_id": w.ledger.variant_id, "quantity": "7"},
            {"variant_id": w.ledger.variant_id, "quantity": "9"},
        ],
    )
    r = w.client.put(f"{API}/transfers/{t['id']}", json=body)
    assert r.status_code == 200, r.text
    assert [(ln["line_no"], ln["quantity"]) for ln in r.json()["lines"]] == [(1, "7.0000"), (2, "9.0000")]
    assert audit_actions(w, "transfer", t["id"]) == ["transfer.create", "transfer.update"]
    # A rule still applies on update.
    bad = w.client.put(f"{API}/transfers/{t['id']}", json=transfer_body(w, to_location_id=w.transit))
    assert bad.json()["code"] == "to_in_transit"
    assert w.client.post(f"{API}/transfers/{t['id']}/submit").status_code == 200
    again = w.client.put(f"{API}/transfers/{t['id']}", json=body)
    assert again.status_code == 422 and again.json()["code"] == "not_editable"
    assert (
        w.client.post(f"{API}/transfers/{t['id']}/cancel", json={"reason": "No longer needed"}).json()["code"]
        == "not_editable"
    )


def test_submit_approve_moves_stock_at_pool_cost(w: World) -> None:
    register_source_types("wp15_stock_test")
    post(
        w.session,
        PostingBatch(
            "wp15_stock_test",
            2,
            journal_lines=[JournalLineIn("T-INV", debit=Decimal(100)), JournalLineIn("T-SUP", credit=Decimal(100))],
            stock_movements=[StockMovementIn(w.ledger.variant_id, w.ledger.location_id, Decimal(100), Decimal(100))],
        ),
        posting_date=business_today(),
        posted_by=w.director.id,
    )
    t = make(w, "transfers")
    before = ledger_rows(w)
    sub = w.client.post(f"{API}/transfers/{t['id']}/submit")
    assert sub.status_code == 200 and sub.json()["status"] == "pending"
    assert w.client.post(f"{API}/transfers/{t['id']}/submit").json()["code"] == "not_editable"
    rid = request_id(w, "stock_transfer", t["id"])
    row = next(r for r in w.client.get(APPROVALS).json() if r["id"] == rid)
    assert row["flag"] == "" and row["location_id"] == w.ledger.location_id and row["number"] == t["number"]
    assert w.client.post(f"{APPROVALS}/{rid}/approve", json={}).status_code == 200
    assert w.client.get(f"{API}/transfers/{t['id']}").json()["status"] == "approved"
    assert ledger_rows(w) == before + 3
    assert [(r["location_id"], r["quantity"]) for r in w.client.get(f"{API}/stock").json()] == [(w.yard2, "100.0000")]
    assert audit_actions(w, "transfer", t["id"]) == [
        "transfer.create",
        "transfer.submit",
        "transfer.approve",
    ]


def test_return_edit_resubmit_then_reject(w: World) -> None:
    t = make(w, "transfers")
    w.client.post(f"{API}/transfers/{t['id']}/submit")
    rid = request_id(w, "stock_transfer", t["id"])
    assert w.client.post(f"{APPROVALS}/{rid}/return", json={"reason": "Check the quantity"}).status_code == 200
    got = w.client.get(f"{API}/transfers/{t['id']}").json()
    assert got["status"] == "returned" and got["return_reason"] == "Check the quantity"
    w.act_as(w.clerk)
    body = transfer_body(w, lines=[{"variant_id": w.ledger.variant_id, "quantity": "60"}])
    assert w.client.put(f"{API}/transfers/{t['id']}", json=body).status_code == 200
    assert w.client.post(f"{API}/transfers/{t['id']}/submit").json()["return_reason"] == ""
    rid2 = request_id(w, "stock_transfer", t["id"])
    assert rid2 != rid
    assert w.client.post(f"{APPROVALS}/{rid2}/reject", json={"reason": "Not needed now"}).status_code == 200
    assert w.client.get(f"{API}/transfers/{t['id']}").json()["status"] == "rejected"
    assert ledger_rows(w) == 0
    w.act_as(w.clerk)
    assert w.client.put(f"{API}/transfers/{t['id']}", json=body).json()["code"] == "not_editable"


def test_cancel_transfer(w: World) -> None:
    t = make(w, "transfers")
    assert w.client.post(f"{API}/transfers/{t['id']}/cancel", json={"reason": "no"}).json()["code"] == "reason"
    r = w.client.post(f"{API}/transfers/{t['id']}/cancel", json={"reason": "Entered by mistake"})
    assert r.status_code == 200 and r.json()["status"] == "cancelled"
    assert w.client.post(f"{API}/transfers/{t['id']}/submit").json()["code"] == "not_editable"
    assert audit_actions(w, "transfer", t["id"])[-1] == "transfer.cancel"


def test_old_transfer_gets_the_back_dated_flag(w: World) -> None:
    old = (business_today() - timedelta(days=30)).isoformat()
    t = make(w, "transfers", transfer_date=old)
    w.client.post(f"{API}/transfers/{t['id']}/submit")
    w.act_as(w.director)
    row = next(r for r in w.client.get(APPROVALS).json() if r["document_id"] == t["id"])
    assert row["flag"] == "back_dated"


# --- Adjustments ----------------------------------------------------------------------------


def test_create_get_and_number_an_adjustment(w: World) -> None:
    a = make(w, "adjustments")
    assert a["number"].startswith("ADJ/") and a["number"].endswith("/0001")
    assert a["status"] == "draft" and a["lines"][0]["quantity"] == "-20.0000"
    assert w.client.get(f"{API}/adjustments/{a['id']}").json() == a
    assert [x["id"] for x in w.client.get(f"{API}/adjustments", params={"location_id": a["location_id"]}).json()] == [
        a["id"]
    ]
    assert audit_actions(w, "adjustment", a["id"]) == ["adjustment.create"]


def test_adjustment_rules(w: World) -> None:
    v = w.ledger.variant_id
    refused(w, "adjustments", "reason", reason="bad")
    refused(w, "adjustments", "reason", reason="      ")
    refused(w, "adjustments", "no_lines", lines=[])
    refused(w, "adjustments", "location_inactive", location_id=w.inactive)
    refused(w, "adjustments", "quantity", lines=[{"variant_id": v, "quantity": "0"}])
    refused(w, "adjustments", "variant_inactive", lines=[{"variant_id": w.inactive_variant, "quantity": "-1"}])
    for kind in ("damage", "breakage", "shortage"):
        refused(
            w,
            "adjustments",
            "sign",
            reason_kind=kind,
            lines=[{"variant_id": v, "quantity": "-1"}, {"variant_id": v, "quantity": "2"}],
        )
        make(w, "adjustments", reason_kind=kind, lines=[{"variant_id": v, "quantity": "-3"}])
    refused(w, "adjustments", "sign", reason_kind="excess", lines=[{"variant_id": v, "quantity": "-1"}])
    refused(w, "adjustments", "unit_cost", reason_kind="excess", lines=[{"variant_id": v, "quantity": "4"}])
    make(w, "adjustments", reason_kind="excess", lines=[{"variant_id": v, "quantity": "4", "unit_cost": "1.5"}])
    make(
        w,
        "adjustments",
        reason_kind="count_correction",
        lines=[{"variant_id": v, "quantity": "4", "unit_cost": "1.5"}, {"variant_id": v, "quantity": "-2"}],
    )


def test_adjustment_life_cycle_and_large_flag(w: World) -> None:
    v = w.ledger.variant_id
    register_source_types("wp15_stock_test")
    post(
        w.session,
        PostingBatch(
            "wp15_stock_test",
            3,
            journal_lines=[
                JournalLineIn("DEMO-STOCK", debit=Decimal(1000)),
                JournalLineIn("T-SUP", credit=Decimal(1000)),
            ],
            stock_movements=[StockMovementIn(v, w.ledger.location_id, Decimal(1000), Decimal(1000))],
        ),
        posting_date=business_today(),
        posted_by=w.director.id,
    )
    small = make(w, "adjustments")
    big = make(w, "adjustments", lines=[{"variant_id": v, "quantity": "-501"}])
    edge = make(w, "adjustments", lines=[{"variant_id": v, "quantity": "-500"}])
    before = ledger_rows(w)
    for a in (small, big, edge):
        assert w.client.post(f"{API}/adjustments/{a['id']}/submit").json()["status"] == "pending"
    w.act_as(w.director)
    rows = {r["document_id"]: r for r in w.client.get(APPROVALS, params={"document_type": "stock_adjustment"}).json()}
    assert rows[small["id"]]["flag"] == "" and rows[edge["id"]]["flag"] == ""
    assert rows[big["id"]]["flag"] == "large_adjustment"
    # A flagged document needs an override reason.
    assert w.client.post(f"{APPROVALS}/{rows[big['id']]['id']}/approve", json={}).status_code == 422
    ok = w.client.post(f"{APPROVALS}/{rows[big['id']]['id']}/approve", json={"override_reason": "Counted twice"})
    assert ok.status_code == 200, ok.text
    assert w.client.post(f"{APPROVALS}/{rows[small['id']]['id']}/approve", json={}).status_code == 200
    assert w.client.get(f"{API}/adjustments/{big['id']}").json()["status"] == "approved"
    assert ledger_rows(w) == before + 4
    assert audit_actions(w, "adjustment", small["id"]) == [
        "adjustment.create",
        "adjustment.submit",
        "adjustment.approve",
    ]


def test_excess_adjustment_uses_its_documented_cost(w: World) -> None:
    row = make(
        w,
        "adjustments",
        reason_kind="excess",
        lines=[{"variant_id": w.ledger.variant_id, "quantity": "4", "unit_cost": "3.00"}],
    )
    assert Decimal(row["lines"][0]["unit_cost"]) == Decimal(3)
    assert w.client.post(f"{API}/adjustments/{row['id']}/submit").status_code == 200
    rid = request_id(w, "stock_adjustment", row["id"])
    r = w.client.post(f"{APPROVALS}/{rid}/approve", json={})
    assert r.status_code == 200, r.text
    assert w.client.get(f"{API}/stock").json()[0]["quantity"] == "4.0000"
    assert account_balance(w.session, "DEMO-STOCK") == Decimal(12)
    assert account_balance(w.session, "DEMO-STOCK-DIFF") == Decimal(-12)


def test_adjustment_return_edit_resubmit_and_cancel(w: World) -> None:
    a = make(w, "adjustments")
    w.client.post(f"{API}/adjustments/{a['id']}/submit")
    rid = request_id(w, "stock_adjustment", a["id"])
    assert w.client.post(f"{APPROVALS}/{rid}/return", json={"reason": "Give a better reason"}).status_code == 200
    w.act_as(w.clerk)
    got = w.client.get(f"{API}/adjustments/{a['id']}").json()
    assert got["status"] == "returned" and got["return_reason"] == "Give a better reason"
    body = adjustment_body(w, reason="A pallet fell from the forklift")
    r = w.client.put(f"{API}/adjustments/{a['id']}", json=body)
    assert r.status_code == 200 and r.json()["reason"] == "A pallet fell from the forklift"
    assert w.client.put(f"{API}/adjustments/{a['id']}", json=adjustment_body(w, reason="no")).json()["code"] == "reason"
    assert w.client.post(f"{API}/adjustments/{a['id']}/submit").status_code == 200
    rid2 = request_id(w, "stock_adjustment", a["id"])
    assert w.client.post(f"{APPROVALS}/{rid2}/reject", json={"reason": "Count it again"}).status_code == 200
    assert w.client.get(f"{API}/adjustments/{a['id']}").json()["status"] == "rejected"

    b = make(w, "adjustments")
    w.act_as(w.clerk)
    assert (
        w.client.post(f"{API}/adjustments/{b['id']}/cancel", json={"reason": "Wrong yard"}).json()["status"]
        == "cancelled"
    )
    assert w.client.put(f"{API}/adjustments/{b['id']}", json=body).json()["code"] == "not_editable"


# --- Permissions and scope ------------------------------------------------------------------


def test_permissions(w: World) -> None:
    staff = add_user(w.session, "yardman", roles=("yard_staff",))
    viewer = add_user(w.session, "viewer", roles=("viewer",))
    nobody = add_user(w.session, "nobody")
    t = make(w, "transfers")
    a = make(w, "adjustments")

    w.act_as(staff)
    assert w.client.post(f"{API}/transfers", json=transfer_body(w)).status_code == 201
    assert w.client.get(f"{API}/adjustments").status_code == 200
    assert w.client.post(f"{API}/adjustments", json=adjustment_body(w)).status_code == 403
    assert w.client.post(f"{API}/adjustments/{a['id']}/submit").status_code == 403

    w.act_as(viewer)
    assert w.client.get(f"{API}/transfers/{t['id']}").status_code == 200
    assert w.client.get(f"{API}/adjustments/{a['id']}").status_code == 200
    for path, body in (
        ("transfers", transfer_body(w)),
        ("adjustments", adjustment_body(w)),
    ):
        assert w.client.post(f"{API}/{path}", json=body).status_code == 403
    assert w.client.put(f"{API}/transfers/{t['id']}", json=transfer_body(w)).status_code == 403
    assert w.client.post(f"{API}/transfers/{t['id']}/submit").status_code == 403
    assert w.client.post(f"{API}/transfers/{t['id']}/cancel", json={"reason": "Not needed"}).status_code == 403

    w.act_as(nobody)
    assert w.client.get(f"{API}/transfers").status_code == 403
    assert w.client.get(f"{API}/adjustments").status_code == 403
    # The location endpoints still work for any active user.
    assert w.client.get(f"{API}/locations").status_code == 200


def test_location_scope(w: World) -> None:
    t = make(w, "transfers")
    a = make(w, "adjustments")
    w.client.post(f"{API}/transfers/{t['id']}/submit")
    w.client.post(f"{API}/adjustments/{a['id']}/submit")
    rid = request_id(w, "stock_transfer", t["id"])

    limited = add_user(w.session, "limited", roles=("director",))
    w.session.execute(
        text("INSERT INTO inv_user_locations (user_id, location_id) VALUES (:u, :l)"),
        {"u": limited.id, "l": w.inactive},
    )
    w.act_as(limited)
    assert w.client.get(f"{API}/transfers").json() == []
    assert w.client.get(f"{API}/adjustments").json() == []
    assert w.client.get(f"{API}/transfers/{t['id']}").status_code == 404
    assert w.client.get(f"{API}/adjustments/{a['id']}").status_code == 404
    assert w.client.get(APPROVALS).json() == []
    assert w.client.post(f"{APPROVALS}/{rid}/approve", json={}).status_code == 404
    assert w.client.post(f"{API}/transfers/{t['id']}/cancel", json={"reason": "Not needed"}).status_code == 404
    # A user cannot create a document for a location outside the scope.
    r = w.client.post(f"{API}/adjustments", json=adjustment_body(w))
    assert r.status_code == 403 and r.json()["message"] == "You do not work at this location"
