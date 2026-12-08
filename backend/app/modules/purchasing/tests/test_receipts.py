"""Work package 13: goods receipts, landed cost, claims, write-offs (API level)."""

from collections.abc import Callable
from dataclasses import dataclass
from decimal import Decimal as D
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.config import business_today
from app.modules.accounting import create_account
from app.modules.platform import CurrentUser
from app.posting import account_balance
from tests.fixtures import PermissionSetter, add_user
from tests.ledger_setup import build_world

PUR = "/api/v1/purchasing"
LOG = "/api/v1/logistics"
APPROVALS = "/api/v1/approvals"
TODAY = business_today().isoformat()
Api = tuple[TestClient, PermissionSetter]


@dataclass
class W:
    client: TestClient
    act_as: Callable[[CurrentUser], None]
    director: CurrentUser
    clerk: CurrentUser
    session: Session
    supplier: int
    transporter: int
    labour: int
    yard: int
    aac: int
    bjm: int
    aac_order: dict[str, Any]
    bjm_order: dict[str, Any]

    # --- helpers ---
    def ok(self, r: Any, code: int = 200) -> dict[str, Any]:
        assert r.status_code == code, r.text
        return r.json()  # type: ignore[no-any-return]

    def refused(self, r: Any, code: str, status: int = 422) -> None:
        assert r.status_code == status, r.text
        assert r.json()["code"] == code, r.text

    def trip(self, **extra: Any) -> dict[str, Any]:
        self.act_as(self.clerk)
        body: dict[str, Any] = {
            "kind": "purchase",
            "transporter_party_id": self.transporter,
            "vehicle_number": "MH12AB1234",
            "dispatch_date": TODAY,
            "lines": [
                {"variant_id": self.aac, "dispatched_quantity": "100"},
                {"variant_id": self.bjm, "dispatched_quantity": "10"},
            ],
            "charges": [
                {"charge_kind": "freight", "payee_party_id": self.transporter, "basis": "per_trip", "rate": "1000"},
                {
                    "charge_kind": "unloading_labour",
                    "payee_party_id": self.labour,
                    "basis": "per_trip",
                    "rate": "200",
                    "allocation_method": "quantity",
                },
            ],
            **extra,
        }
        return self.ok(self.client.post(f"{LOG}/trips", json=body), 201)

    def body(self, trip: dict[str, Any], **extra: Any) -> dict[str, Any]:
        a, b = trip["lines"]
        base: dict[str, Any] = {
            "trip_id": trip["id"],
            "receipt_date": TODAY,
            "lines": [
                {"trip_line_id": a["id"], "order_line_id": self.aac_order["lines"][0]["id"], "qty_accepted": "100"},
                {"trip_line_id": b["id"], "order_line_id": self.bjm_order["lines"][0]["id"], "qty_accepted": "10"},
            ],
        }
        return {**base, **extra}

    def grn(self, trip: dict[str, Any] | None = None, **extra: Any) -> dict[str, Any]:
        trip = trip or self.trip()
        self.act_as(self.clerk)
        return self.ok(self.client.post(f"{PUR}/receipts", json=self.body(trip, **extra)), 201)

    def submit(self, grn_id: int) -> dict[str, Any]:
        self.act_as(self.clerk)
        return self.ok(self.client.post(f"{PUR}/receipts/{grn_id}/submit"))

    def request_id(self, doc_type: str, doc_id: int) -> int:
        self.act_as(self.director)
        rows = self.client.get(APPROVALS, params={"document_type": doc_type}).json()
        return int(max(r["id"] for r in rows if r["document_id"] == doc_id))

    def decide(self, doc_type: str, doc_id: int, action: str = "approve", **body: Any) -> Any:
        rid = self.request_id(doc_type, doc_id)
        return self.client.post(f"{APPROVALS}/{rid}/{action}", json=body)

    def approved(self, **extra: Any) -> dict[str, Any]:
        grn = self.grn(**extra)
        self.submit(grn["id"])
        r = self.decide("goods_receipt", grn["id"], override_reason="Checked at the yard")
        assert r.status_code == 200, r.text
        self.act_as(self.clerk)
        return self.ok(self.client.get(f"{PUR}/receipts/{grn['id']}"))

    def trip_status(self, trip_id: int) -> str:
        return str(self.client.get(f"{LOG}/trips/{trip_id}").json()["status"])


def _order(w: W, variant: int, qty: str, rate: str, **line: Any) -> dict[str, Any]:
    body = {
        "supplier_party_id": w.supplier,
        "order_date": TODAY,
        "destination_kind": "yard",
        "location_id": w.yard,
        "lines": [{"variant_id": variant, "quantity": qty, "rate": rate, **line}],
    }
    w.act_as(w.clerk)
    order = w.client.post(f"{PUR}/orders", json=body).json()
    w.client.post(f"{PUR}/orders/{order['id']}/submit")
    r = w.decide("purchase_order", order["id"])
    assert r.status_code == 200, r.text
    w.act_as(w.clerk)
    return w.client.get(f"{PUR}/orders/{order['id']}").json()  # type: ignore[no-any-return]


@pytest.fixture
def w(api: Api, db_session: Session, act_as: Callable[[CurrentUser], None]) -> W:
    client, grant = api
    world = build_world(db_session)
    assets = create_account(
        db_session, world.user, {"code": "DEMO-ASSETS", "name": "Demo assets", "type": "asset", "is_posting": False}
    )
    liabilities = create_account(
        db_session,
        world.user,
        {"code": "DEMO-LIABS", "name": "Demo liabilities", "type": "liability", "is_posting": False},
    )
    expenses = create_account(
        db_session, world.user, {"code": "DEMO-EXPS", "name": "Demo expenses", "type": "expense", "is_posting": False}
    )
    for code, kind, parent in (
        ("DEMO-STOCK", "asset", assets.id),
        ("DEMO-CLAIMS", "asset", assets.id),
        ("DEMO-GRNI", "liability", liabilities.id),
        ("DEMO-SUPPLIERS", "liability", liabilities.id),
        ("DEMO-OTHER-PAYABLES", "liability", liabilities.id),
        ("DEMO-LOSS", "expense", expenses.id),
        ("DEMO-ROUND-OFF", "expense", expenses.id),
        ("DEMO-GST-SUSPENSE", "asset", assets.id),
    ):
        create_account(
            db_session, world.user, {"code": code, "name": code, "type": kind, "is_posting": True, "parent_id": parent}
        )
    grant(all=True)
    c = client
    brand = c.post("/api/v1/catalog/brands", json={"name": "JK"}).json()["id"]
    product = c.post(
        "/api/v1/catalog/products", json={"kind": "bjm", "name": "BJM", "hsn_code": "3214", "base_unit": "bag"}
    ).json()["id"]
    bjm = c.post(
        "/api/v1/catalog/variants",
        json={"product_id": product, "brand_id": brand, "kg_per_bag": "40", "standard_weight_kg": "40"},
    ).json()["id"]
    transporter = c.post("/api/v1/parties", json={"legal_name": "Fast Transport", "kinds": ["transporter"]}).json()[
        "id"
    ]
    labour = c.post("/api/v1/parties", json={"legal_name": "Labour Co", "kinds": ["labour_contractor"]}).json()["id"]
    clerk = add_user(db_session, "clerk", roles=("accountant",))
    # 2 percent normal loss on the AAC item.
    db_session.execute(text("UPDATE cat_variants SET loss_tolerance_pct = 2 WHERE id = :i"), {"i": world.variant_id})
    world_ = W(
        client, act_as, world.user, clerk, db_session, world.supplier_id, transporter, labour, world.location_id,
        world.variant_id, bjm, {}, {},
    )  # fmt: skip
    world_.aac_order = _order(
        world_, world.variant_id, "100", "50",
        freight_inclusion="included", unloading_inclusion="separate", other_inclusion="not_applicable",
    )  # fmt: skip
    world_.bjm_order = _order(world_, bjm, "10", "300")
    return world_


def test_create_draft_and_landed_cost_with_included_freight(w: W) -> None:
    grn = w.grn()
    assert grn["status"] == "draft" and grn["number"].startswith("GRN/")
    assert grn["location_id"] == w.yard and grn["supplier_party_id"] == w.supplier
    assert [D(x["qty_declared"]) for x in grn["lines"]] == [100, 10]  # from the trip
    assert w.client.get(f"{PUR}/receipts/{grn['id']}").json() == grn
    cost = w.ok(w.client.get(f"{PUR}/receipts/{grn['id']}/landed-cost"))
    assert cost["source"] == "live" and cost["flag"] == ""
    aac, bjm = cost["lines"]
    # Freight 1000 is included in the AAC rate, so it falls on BJM only.
    assert D(aac["goods_value"]) == 5000 and D(bjm["goods_value"]) == 3000
    freight = next(c for c in cost["charges"] if c["kind"] == "freight")
    assert [D(s["amount"]) for s in freight["shares"]] == [0, 1000]
    assert freight["removed_receipt_line_ids"] == [aac["receipt_line_id"]]
    # Unloading 200 by quantity (AAC unloading is separate): 100:10.
    assert D(aac["charge_share"]) == D("181.82") and D(bjm["charge_share"]) == D("1018.18")
    assert D(aac["total_cost"]) == D("5181.82") and D(bjm["total_cost"]) == D("4018.18")
    assert D(cost["totals"]["total_cost"]) == D("9200.00")
    assert D(cost["totals"]["landed_value"]) + D(cost["totals"]["abnormal_value"]) == D("9200.00")
    assert D(aac["landed_unit_cost"]) == D("51.8182")


def test_every_trip_line_needs_a_receipt_line(w: W) -> None:
    trip = w.trip()
    body = w.body(trip)
    body["lines"] = body["lines"][:1]
    w.act_as(w.clerk)
    w.refused(w.client.post(f"{PUR}/receipts", json=body), "trip_line_missing")
    body["lines"] = body["lines"] + [body["lines"][0]]
    w.refused(w.client.post(f"{PUR}/receipts", json=body), "trip_line")


def test_variant_mismatch_and_trip_kind(w: W) -> None:
    trip = w.trip()
    body = w.body(trip)
    a, b = body["lines"]
    a["order_line_id"], b["order_line_id"] = b["order_line_id"], a["order_line_id"]
    w.refused(w.client.post(f"{PUR}/receipts", json=body), "variant_mismatch")
    transfer = w.trip(kind="transfer")
    w.refused(w.client.post(f"{PUR}/receipts", json=w.body(transfer)), "trip_kind")


def test_second_live_receipt_for_a_trip_is_refused(w: W) -> None:
    trip = w.trip()
    first = w.grn(trip)
    w.refused(w.client.post(f"{PUR}/receipts", json=w.body(trip)), "receipt_exists")
    w.ok(w.client.post(f"{PUR}/receipts/{first['id']}/cancel", json={"reason": "Wrong truck"}))
    again = w.client.post(f"{PUR}/receipts", json=w.body(trip))  # a cancelled receipt does not count
    assert again.status_code == 201, again.text


def test_submit_locks_the_trip_and_return_unlocks_it(w: W) -> None:
    trip = w.trip()
    grn = w.grn(trip)
    assert w.trip_status(trip["id"]) == "open"
    w.submit(grn["id"])
    t = w.client.get(f"{LOG}/trips/{trip['id']}").json()
    assert t["status"] == "locked" and t["locked_by_type"] == "goods_receipt" and t["locked_by_id"] == grn["id"]
    body = {k: t[k] for k in ("kind", "transporter_party_id", "vehicle_number", "dispatch_date")}
    body |= {"lines": [{"variant_id": x["variant_id"], "dispatched_quantity": "1"} for x in t["lines"]]}
    w.act_as(w.clerk)
    assert w.client.put(f"{LOG}/trips/{trip['id']}", json=body).status_code == 422
    assert w.client.post(f"{LOG}/trips/{trip['id']}/cancel", json={"reason": "Cancel it"}).status_code == 422
    # a pending receipt cannot be edited or cancelled
    assert w.client.put(f"{PUR}/receipts/{grn['id']}", json=w.body(trip)).status_code == 422
    w.refused(w.client.post(f"{PUR}/receipts/{grn['id']}/cancel", json={"reason": "Too late"}), "not_cancellable")

    r = w.decide("goods_receipt", grn["id"], "return", reason="Count the bags again")
    assert r.status_code == 200, r.text
    w.act_as(w.clerk)
    assert w.trip_status(trip["id"]) == "open"
    got = w.client.get(f"{PUR}/receipts/{grn['id']}").json()
    assert got["status"] == "returned" and got["return_reason"] == "Count the bags again"
    # a returned receipt is edited and submitted again
    w.ok(w.client.put(f"{PUR}/receipts/{grn['id']}", json=w.body(trip)))
    w.submit(grn["id"])
    assert w.trip_status(trip["id"]) == "locked"
    r = w.decide("goods_receipt", grn["id"], "reject", reason="Not our truck")
    assert r.status_code == 200, r.text
    w.act_as(w.clerk)
    assert w.trip_status(trip["id"]) == "open"
    assert w.client.get(f"{PUR}/receipts/{grn['id']}").json()["status"] == "rejected"
    assert w.client.post(f"{PUR}/receipts", json=w.body(trip)).status_code == 201  # a rejected receipt is dead


def test_trip_cancel_is_refused_while_a_draft_receipt_exists(w: W) -> None:
    trip = w.trip()
    grn = w.grn(trip)
    w.act_as(w.clerk)
    w.refused(w.client.post(f"{LOG}/trips/{trip['id']}/cancel", json={"reason": "Truck broke"}), "trip_has_receipt")
    # an edit that removes a line used by the receipt is refused too
    t = w.client.get(f"{LOG}/trips/{trip['id']}").json()
    body = {k: t[k] for k in ("kind", "transporter_party_id", "vehicle_number", "dispatch_date")}
    body |= {"lines": [{"line_no": 1, "variant_id": t["lines"][0]["variant_id"], "dispatched_quantity": "100"}]}
    w.refused(w.client.put(f"{LOG}/trips/{trip['id']}", json=body), "trip_line_in_use")
    # an edit that keeps the lines works, and the receipt must still match at submit
    body["lines"].append({"line_no": 2, "variant_id": t["lines"][1]["variant_id"], "dispatched_quantity": "12"})
    w.ok(w.client.put(f"{LOG}/trips/{trip['id']}", json=body))
    w.ok(w.client.post(f"{PUR}/receipts/{grn['id']}/cancel", json={"reason": "Wrong truck"}))
    w.ok(w.client.post(f"{LOG}/trips/{trip['id']}/cancel", json={"reason": "Truck broke"}))


def test_approval_stores_landed_values_and_makes_a_claim(w: W) -> None:
    trip = w.trip()
    lines = w.body(trip)["lines"]
    lines[0].update(qty_accepted="90", qty_damaged="4", claim_party="supplier")  # 100 declared, 6 lost
    grn = w.grn(trip, lines=lines)
    live = w.ok(w.client.get(f"{PUR}/receipts/{grn['id']}/landed-cost"))
    assert live["flag"] == "abnormal_loss"
    w.submit(grn["id"])
    # the warning needs an override reason
    r = w.decide("goods_receipt", grn["id"])
    assert r.status_code == 422 and r.json()["code"] == "override_reason"
    r = w.decide("goods_receipt", grn["id"], override_reason="Supplier agreed")
    assert r.status_code == 200, r.text
    w.act_as(w.clerk)
    done = w.ok(w.client.get(f"{PUR}/receipts/{grn['id']}"))
    assert done["status"] == "approved" and done["total_cost"] is not None
    a = done["lines"][0]
    # tolerance 2 percent of 100 = 2 normal; loss 10 (declared 100 - accepted 90), abnormal 8
    assert D(a["normal_loss_qty"]) == 2 and D(a["abnormal_loss_qty"]) == 8
    assert D(a["rate"]) == 50 and a["landed_value"] is not None
    stored = w.ok(w.client.get(f"{PUR}/receipts/{grn['id']}/landed-cost"))
    assert stored["source"] == "stored"
    assert D(stored["totals"]["landed_value"]) + D(stored["totals"]["abnormal_value"]) == D(done["total_cost"])
    assert stored["lines"][0]["landed_value"] == a["landed_value"]
    assert all(sum(D(s["amount"]) for s in c["shares"]) == D(c["amount"]) for c in stored["charges"])
    count = w.session.execute(text("SELECT count(*) FROM pur_receipt_charges")).scalar_one()
    assert count == 2
    claims = w.client.get(f"{PUR}/claims").json()
    assert len(claims) == 1
    claim = claims[0]
    assert claim["party_kind"] == "supplier" and claim["party_id"] == w.supplier and claim["status"] == "open"
    assert D(claim["quantity"]) == 8 and D(claim["amount"]) == D(a["abnormal_value"]) > 0
    assert w.trip_status(trip["id"]) == "locked"  # the trip stays locked
    assert w.session.execute(text("SELECT count(*) FROM led_stock_movements")).scalar_one() == 2
    assert w.client.get(f"{PUR}/claims/{claim['id']}").json()["open_balance"] == claim["amount"]


def test_claim_party_rules(w: W) -> None:
    trip = w.trip(transporter_party_id=None)
    lines = w.body(trip)["lines"]
    lines[0].update(qty_accepted="90", claim_party="transporter")
    w.act_as(w.clerk)
    w.refused(w.client.post(f"{PUR}/receipts", json=w.body(trip, lines=lines)), "no_transporter")
    lines[0].pop("claim_party")
    grn = w.ok(w.client.post(f"{PUR}/receipts", json=w.body(trip, lines=lines)), 201)
    w.refused(w.client.post(f"{PUR}/receipts/{grn['id']}/submit"), "claim_party_required")
    lines[0]["claim_party"] = "supplier"
    w.ok(w.client.put(f"{PUR}/receipts/{grn['id']}", json=w.body(trip, lines=lines)))
    w.submit(grn["id"])
    # with a transporter, a claim against the transporter works
    trip2 = w.trip()
    lines2 = w.body(trip2)["lines"]
    lines2[1].update(qty_accepted="9", claim_party="transporter")
    grn2 = w.grn(trip2, lines=lines2)
    w.submit(grn2["id"])
    assert w.decide("goods_receipt", grn2["id"], override_reason="Truck was short").status_code == 200
    claim = w.client.get(f"{PUR}/claims").json()[0]
    assert claim["party_kind"] == "transporter" and claim["party_id"] == w.transporter


def test_excess_and_over_order_flags(w: W) -> None:
    trip = w.trip()
    lines = w.body(trip)["lines"]
    lines[0].update(qty_accepted="105")  # declared 100, ordered 100
    grn = w.grn(trip, lines=lines)
    cost = w.ok(w.client.get(f"{PUR}/receipts/{grn['id']}/landed-cost"))
    assert cost["flag"] == "excess,over_order"
    assert cost["lines"][0]["excess"] and D(cost["lines"][0]["goods_value"]) == 5250
    w.submit(grn["id"])
    r = w.decide("goods_receipt", grn["id"])
    assert r.status_code == 422 and "excess,over_order" in r.json()["message"]
    assert w.decide("goods_receipt", grn["id"], override_reason="Supplier sent extra").status_code == 200


def test_order_cancel_refused_with_a_live_receipt_and_received_quantity(w: W) -> None:
    grn = w.grn()
    order_id = w.aac_order["id"]
    w.act_as(w.clerk)
    r = w.client.post(f"{PUR}/orders/{order_id}/cancel", json={"reason": "Changed my mind"})
    w.refused(r, "order_has_receipt")
    assert w.client.get(f"{PUR}/orders/{order_id}").json()["lines"][0]["received_quantity"] in ("0", "0.0000")
    w.submit(grn["id"])
    assert w.decide("goods_receipt", grn["id"]).status_code == 200
    w.act_as(w.clerk)
    order = w.client.get(f"{PUR}/orders/{order_id}").json()
    assert D(order["lines"][0]["received_quantity"]) == 100
    assert D(w.client.get(f"{PUR}/orders/{w.bjm_order['id']}").json()["lines"][0]["received_quantity"]) == 10
    w.refused(w.client.post(f"{PUR}/orders/{order_id}/cancel", json={"reason": "Changed my mind"}), "order_has_receipt")
    # a cancelled receipt frees the order
    other = _order(
        w, w.aac, "10", "50", freight_inclusion="separate", unloading_inclusion="separate", other_inclusion="separate"
    )
    trip = w.trip(lines=[{"variant_id": w.aac, "dispatched_quantity": "10"}], charges=[])
    body = {
        "trip_id": trip["id"],
        "receipt_date": TODAY,
        "lines": [
            {"trip_line_id": trip["lines"][0]["id"], "order_line_id": other["lines"][0]["id"], "qty_accepted": "10"}
        ],
    }
    g2 = w.ok(w.client.post(f"{PUR}/receipts", json=body), 201)
    w.refused(
        w.client.post(f"{PUR}/orders/{other['id']}/cancel", json={"reason": "Changed my mind"}), "order_has_receipt"
    )
    w.ok(w.client.post(f"{PUR}/receipts/{g2['id']}/cancel", json={"reason": "Wrong truck"}))
    w.ok(w.client.post(f"{PUR}/orders/{other['id']}/cancel", json={"reason": "Changed my mind"}))


def test_write_off_partial_then_full(w: W) -> None:
    trip = w.trip()
    lines = w.body(trip)["lines"]
    lines[0].update(qty_accepted="90", claim_party="supplier")
    grn = w.grn(trip, lines=lines)
    w.submit(grn["id"])
    assert w.decide("goods_receipt", grn["id"], override_reason="Supplier agreed").status_code == 200
    w.act_as(w.clerk)
    claim = w.client.get(f"{PUR}/claims").json()[0]
    total = D(claim["amount"])
    url = f"{PUR}/claims/{claim['id']}/write-offs"
    w.refused(w.client.post(url, json={"amount": "10", "reason": "no"}), "reason_required")
    w.refused(w.client.post(url, json={"amount": str(total + 1), "reason": "Supplier will not pay"}), "over_balance")
    first = w.ok(w.client.post(url, json={"amount": "10", "reason": "Supplier will not pay"}), 201)
    assert first["status"] == "pending" and first["number"].startswith("CWO/")
    # a pending write-off reduces what can still be asked
    w.refused(w.client.post(url, json={"amount": str(total - 5), "reason": "Write off the rest"}), "over_balance")
    # a clerk cannot approve; the director gives a reason for the write_off warning
    w.act_as(w.clerk)
    rid = w.request_id("claim_write_off", first["id"])
    w.act_as(w.clerk)
    assert w.client.post(f"{APPROVALS}/{rid}/approve", json={}).status_code == 403
    r = w.decide("claim_write_off", first["id"])
    assert r.status_code == 422 and r.json()["code"] == "override_reason"
    assert w.decide("claim_write_off", first["id"], override_reason="Agreed with the owner").status_code == 200
    w.act_as(w.clerk)
    c = w.client.get(f"{PUR}/claims/{claim['id']}").json()
    assert c["status"] == "partly_written_off" and D(c["written_off_amount"]) == 10
    assert D(c["open_balance"]) == total - 10
    rest = w.ok(w.client.post(url, json={"amount": str(total - 10), "reason": "Write off the rest"}), 201)
    assert w.decide("claim_write_off", rest["id"], override_reason="Agreed with the owner").status_code == 200
    w.act_as(w.clerk)
    c = w.client.get(f"{PUR}/claims/{claim['id']}").json()
    assert c["status"] == "written_off" and D(c["open_balance"]) == 0
    assert account_balance(w.session, "DEMO-CLAIMS", party_id=w.supplier) == 0
    assert account_balance(w.session, "DEMO-LOSS") == total
    w.refused(w.client.post(url, json={"amount": "1", "reason": "One more rupee"}), "claim_closed")
    audit = (
        w.session.execute(
            text("SELECT action FROM plat_audit_log WHERE entity_type = 'claim' AND entity_id = :i ORDER BY id"),
            {"i": str(claim["id"])},
        )
        .scalars()
        .all()
    )
    assert audit == ["claim.create", "claim.write_off", "claim.write_off"]


def test_yard_scope_and_permissions(w: W) -> None:
    grn = w.grn()
    w.act_as(w.director)
    other_yard = w.client.post(
        "/api/v1/inventory/locations", json={"code": "YB", "name": "Yard B", "kind": "yard"}
    ).json()
    limited = add_user(w.session, "yard_b_clerk", roles=("accountant",))
    w.session.execute(
        text("INSERT INTO inv_user_locations (user_id, location_id) VALUES (:u, :l)"),
        {"u": limited.id, "l": other_yard["id"]},
    )
    w.act_as(limited)
    assert w.client.get(f"{PUR}/receipts/{grn['id']}").status_code == 404
    assert w.client.get(f"{PUR}/receipts/{grn['id']}/landed-cost").status_code == 404
    assert w.client.get(f"{PUR}/receipts").json() == []
    assert w.client.get(f"{PUR}/claims").json() == []
    w.act_as(w.clerk)
    assert [r["id"] for r in w.client.get(f"{PUR}/receipts").json()] == [grn["id"]]
    # a viewer can read but not write; a user with no role gets 403
    w.act_as(add_user(w.session, "viewer1", roles=("viewer",)))
    assert w.client.get(f"{PUR}/receipts/{grn['id']}").status_code == 200
    assert w.client.post(f"{PUR}/receipts/{grn['id']}/submit").status_code == 403
    assert w.client.post(f"{PUR}/claims/1/write-offs", json={"amount": "1", "reason": "Not allowed"}).status_code == 403
    w.act_as(add_user(w.session, "nobody"))
    assert w.client.get(f"{PUR}/receipts").status_code == 403


def test_idempotent_create_and_edit_rules(w: W) -> None:
    trip = w.trip()
    w.act_as(w.clerk)
    h = {"Idempotency-Key": "grn-1"}
    a = w.client.post(f"{PUR}/receipts", json=w.body(trip), headers=h)
    b = w.client.post(f"{PUR}/receipts", json=w.body(trip), headers=h)
    assert a.status_code == 201 and b.json() == a.json()
    grn = a.json()
    # received must equal accepted + damaged
    lines = w.body(trip)["lines"]
    lines[0].update(qty_received="99", qty_accepted="90", qty_damaged="5")
    w.refused(w.client.put(f"{PUR}/receipts/{grn['id']}", json=w.body(trip, lines=lines)), "received_sum")
    # a receipt cannot move to another trip
    other = w.trip()
    w.refused(w.client.put(f"{PUR}/receipts/{grn['id']}", json=w.body(other)), "trip_change")
    # manual shares: only for a manual charge, and they must add up
    w.ok(w.client.put(f"{PUR}/receipts/{grn['id']}", json=w.body(trip)))
    charge = trip["charges"][0]
    bad = {"trip_charge_id": charge["id"], "trip_line_id": trip["lines"][0]["id"], "amount": "1"}
    w.refused(w.client.put(f"{PUR}/receipts/{grn['id']}", json=w.body(trip, manual_shares=[bad])), "manual_share")


def test_manual_charge_split_is_stored(w: W) -> None:
    w.act_as(w.clerk)
    trip = w.trip(
        charges=[
            {
                "charge_kind": "other",
                "payee_party_id": w.supplier,
                "basis": "per_trip",
                "rate": "100",
                "allocation_method": "manual",
                "allocation_reason": "Agreed with the driver",
            }
        ]
    )
    charge = trip["charges"][0]
    a, b = trip["lines"]
    shares = [
        {"trip_charge_id": charge["id"], "trip_line_id": a["id"], "amount": "70"},
        {"trip_charge_id": charge["id"], "trip_line_id": b["id"], "amount": "30"},
    ]
    grn = w.grn(trip, manual_shares=shares)
    assert len(grn["manual_shares"]) == 2
    cost = w.ok(w.client.get(f"{PUR}/receipts/{grn['id']}/landed-cost"))
    assert [D(x["charge_share"]) for x in cost["lines"]] == [70, 30]
    # shares that do not add up refuse the submit
    shares[1]["amount"] = "20"
    w.ok(w.client.put(f"{PUR}/receipts/{grn['id']}", json=w.body(trip, manual_shares=shares)))
    w.refused(w.client.post(f"{PUR}/receipts/{grn['id']}/submit"), "manual_share")


def test_receivable_trips_list(w: W) -> None:
    free = w.trip()
    taken = w.trip()
    w.grn(taken)
    transfer = w.trip(kind="transfer")
    cancelled = w.trip()
    w.client.post(f"{LOG}/trips/{cancelled['id']}/cancel", json={"reason": "Wrong truck"})
    w.act_as(w.clerk)
    response = w.client.get(f"{PUR}/receivable-trips")
    assert response.status_code == 200, response.text
    rows = response.json()
    assert [r["id"] for r in rows] == [free["id"]]
    row = rows[0]
    assert row["number"] == free["number"] and row["kind"] == "purchase" and row["vehicle_number"] == "MH12AB1234"
    assert row["dispatch_date"] == TODAY and row["line_count"] == 2 and "driver_name" in row
    assert transfer["id"] not in [r["id"] for r in rows]
    # A cancelled receipt frees the trip again.
    grn = w.client.get(f"{PUR}/receipts", params={"trip_id": taken["id"]}).json()[0]
    w.ok(w.client.post(f"{PUR}/receipts/{grn['id']}/cancel", json={"reason": "Entered by mistake"}))
    again = w.client.get(f"{PUR}/receivable-trips").json()
    assert {r["id"] for r in again} == {free["id"], taken["id"]}
    # The receipts list can be filtered by trip (for "Locked by GRN-...").
    assert [r["trip_id"] for r in w.client.get(f"{PUR}/receipts", params={"trip_id": free["id"]}).json()] == []


def test_receivable_trips_needs_permission(w: W) -> None:
    nobody = add_user(w.session, "nobody")
    w.act_as(nobody)
    assert w.client.get(f"{PUR}/receivable-trips").status_code == 403


def test_claim_has_names_and_write_off_history(w: W) -> None:
    trip = w.trip()
    lines = w.body(trip)["lines"]
    lines[0].update(qty_accepted="90", claim_party="supplier")
    grn = w.grn(trip, lines=lines)
    w.submit(grn["id"])
    assert w.decide("goods_receipt", grn["id"], override_reason="Supplier agreed").status_code == 200
    w.act_as(w.clerk)
    claim = w.client.get(f"{PUR}/claims").json()[0]
    assert claim["party_name"] == "Test Supplier" and claim["receipt_number"] == grn["number"]
    assert claim["receipt_line_no"] == 1 and claim["variant_name"] and claim["write_offs"] == []
    first = w.ok(
        w.client.post(f"{PUR}/claims/{claim['id']}/write-offs", json={"amount": "10", "reason": "Not paid"}), 201
    )
    pending = w.client.get(f"{PUR}/claims/{claim['id']}").json()["write_offs"]
    assert [(x["id"], x["status"], x["decided_at"]) for x in pending] == [(first["id"], "pending", None)]
    assert pending[0]["amount"] == "10.00" and pending[0]["reason"] == "Not paid" and pending[0]["created_at"]
    assert w.decide("claim_write_off", first["id"], override_reason="Agreed with the owner").status_code == 200
    w.act_as(w.clerk)
    done = w.client.get(f"{PUR}/claims/{claim['id']}").json()["write_offs"][0]
    assert done["status"] == "approved" and done["decided_at"] is not None
    # The list carries the same history.
    assert w.client.get(f"{PUR}/claims").json()[0]["write_offs"][0]["id"] == first["id"]
