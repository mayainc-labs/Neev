"""Work package 11: purchase orders."""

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
from app.modules.platform import CurrentUser
from tests.fixtures import PermissionSetter, add_user
from tests.ledger_setup import build_world

API = "/api/v1/purchasing/orders"
APPROVALS = "/api/v1/approvals"
Api = tuple[TestClient, PermissionSetter]
TODAY = business_today()


@dataclass
class World:
    client: TestClient
    act_as: Callable[[CurrentUser], None]
    director: CurrentUser
    clerk: CurrentUser
    supplier: int
    yard: int
    aac: int
    brick: int
    bjm: int
    customer_site: int
    session: Session

    def body(self, **extra: Any) -> dict[str, Any]:
        base: dict[str, Any] = {
            "supplier_party_id": self.supplier,
            "order_date": TODAY.isoformat(),
            "destination_kind": "yard",
            "location_id": self.yard,
            "lines": [self.aac_line()],
        }
        return {**base, **extra}

    def aac_line(self, **extra: Any) -> dict[str, Any]:
        line = {
            "variant_id": self.aac,
            "quantity": "100",
            "rate": "50",
            "freight_inclusion": "included",
            "unloading_inclusion": "separate",
            "other_inclusion": "not_applicable",
        }
        return {**line, **extra}

    def brick_line(self, **extra: Any) -> dict[str, Any]:
        return {"variant_id": self.brick, "quantity": "1000", "rate": "7.5", **extra}

    def create(self, **extra: Any) -> dict[str, Any]:
        self.act_as(self.clerk)
        r = self.client.post(API, json=self.body(**extra))
        assert r.status_code == 201, r.text
        return r.json()  # type: ignore[no-any-return]

    def submit(self, order_id: int) -> dict[str, Any]:
        self.act_as(self.clerk)
        r = self.client.post(f"{API}/{order_id}/submit")
        assert r.status_code == 200, r.text
        return r.json()  # type: ignore[no-any-return]

    def request_id(self, order_id: int) -> int:
        self.act_as(self.director)
        rows = self.client.get(APPROVALS, params={"document_type": "purchase_order"}).json()
        return int(max(r["id"] for r in rows if r["document_id"] == order_id))

    def approve(self, order_id: int) -> None:
        rid = self.request_id(order_id)
        r = self.client.post(f"{APPROVALS}/{rid}/approve", json={})
        assert r.status_code == 200, r.text

    def approved(self) -> dict[str, Any]:
        order = self.create()
        self.submit(order["id"])
        self.approve(order["id"])
        return order

    def get(self, order_id: int) -> dict[str, Any]:
        return self.client.get(f"{API}/{order_id}").json()  # type: ignore[no-any-return]

    def count(self, table: str) -> int:
        return int(self.session.execute(text(f"SELECT count(*) FROM {table}")).scalar_one())  # noqa: S608


@pytest.fixture
def w(api: Api, db_session: Session, act_as: Callable[[CurrentUser], None]) -> World:
    client, grant = api
    world = build_world(db_session)
    grant(all=True)
    c = client
    brand = c.get("/api/v1/catalog/brands").json()[0]["id"]
    bproduct = c.post(
        "/api/v1/catalog/products", json={"kind": "bjm", "name": "BJM", "hsn_code": "3214", "base_unit": "bag"}
    ).json()["id"]
    rproduct = c.post(
        "/api/v1/catalog/products", json={"kind": "brick", "name": "Brick", "hsn_code": "6901", "base_unit": "piece"}
    ).json()["id"]
    mark = c.post("/api/v1/catalog/brick-marks", json={"name": "Ganesh"}).json()["id"]
    quality = c.get("/api/v1/catalog/brick-qualities").json()[0]["id"]
    bjm = c.post(
        "/api/v1/catalog/variants",
        json={"product_id": bproduct, "brand_id": brand, "kg_per_bag": "40", "standard_weight_kg": "40"},
    ).json()["id"]
    brick = c.post(
        "/api/v1/catalog/variants",
        json={"product_id": rproduct, "brick_mark_id": mark, "brick_quality_id": quality, "standard_weight_kg": "3"},
    ).json()["id"]
    customer = c.post("/api/v1/parties", json={"legal_name": "Patil Constructions", "kinds": ["customer"]}).json()["id"]
    site = c.post(f"/api/v1/parties/{customer}/sites", json={"name": "Wakad"}).json()["id"]
    clerk = add_user(db_session, "clerk", roles=("accountant",))
    return World(
        client,
        act_as,
        world.user,
        clerk,
        world.supplier_id,
        world.location_id,
        world.variant_id,
        brick,
        bjm,
        site,
        db_session,
    )


def test_create_and_get(w: World) -> None:
    order = w.create(notes="First order", expected_date=(TODAY + timedelta(days=3)).isoformat())
    assert order["status"] == "draft"
    assert order["number"].startswith("PO/") and order["number"].endswith("/0001")
    assert order["supplier_name"] == "Test Supplier"
    assert order["total_amount"] == "5000.00"
    assert [x["line_no"] for x in order["lines"]] == [1]
    assert w.get(order["id"]) == order
    listed = w.client.get(API).json()
    assert [o["id"] for o in listed] == [order["id"]] and listed[0]["total_amount"] == "5000.00"
    assert w.client.get(f"{API}/999999").status_code == 404


def test_numbers_run_on_and_idempotency_key_creates_once(w: World) -> None:
    first, second = w.create(), w.create()
    assert first["number"].endswith("/0001") and second["number"].endswith("/0002")
    w.act_as(w.clerk)
    headers = {"Idempotency-Key": "abc-1"}
    a = w.client.post(API, json=w.body(), headers=headers)
    b = w.client.post(API, json=w.body(), headers=headers)
    assert a.status_code == 201 and b.json() == a.json()
    assert w.count("pur_orders") == 3


def test_list_filters(w: World) -> None:
    one = w.create()
    w.create(order_date=(TODAY - timedelta(days=2)).isoformat())
    w.submit(one["id"])
    assert len(w.client.get(API, params={"status": "pending"}).json()) == 1
    assert len(w.client.get(API, params={"supplier_party_id": w.supplier}).json()) == 2
    assert len(w.client.get(API, params={"supplier_party_id": w.supplier + 99}).json()) == 0
    assert len(w.client.get(API, params={"date_from": TODAY.isoformat()}).json()) == 1
    assert len(w.client.get(API, params={"date_to": (TODAY - timedelta(days=1)).isoformat()}).json()) == 1


def _refused(w: World, code: str, **extra: Any) -> None:
    w.act_as(w.clerk)
    r = w.client.post(API, json=w.body(**extra))
    assert r.status_code == 422, r.text
    assert r.json()["code"] == code, r.text


def test_supplier_rules(w: World) -> None:
    w.act_as(w.director)
    customer = w.client.post("/api/v1/parties", json={"legal_name": "Only Customer", "kinds": ["customer"]}).json()
    inactive = w.client.post("/api/v1/parties", json={"legal_name": "Old Supplier", "kinds": ["supplier"]}).json()
    assert w.client.patch(f"/api/v1/parties/{inactive['id']}", json={"active": False}).status_code == 200
    _refused(w, "not_a_supplier", supplier_party_id=customer["id"])
    _refused(w, "not_a_supplier", supplier_party_id=inactive["id"])


def test_destination_rules(w: World) -> None:
    w.act_as(w.director)
    transit = w.client.post("/api/v1/inventory/locations", json={"code": "TR", "name": "Transit", "kind": "in_transit"})
    closed = w.client.post("/api/v1/inventory/locations", json={"code": "Y2", "name": "Yard 2", "kind": "yard"}).json()
    w.client.patch(f"/api/v1/inventory/locations/{closed['id']}", json={"active": False})
    _refused(w, "location_required", location_id=None)
    _refused(w, "not_a_yard", location_id=transit.json()["id"])
    _refused(w, "not_a_yard", location_id=closed["id"])
    _refused(w, "site_not_allowed", customer_site_id=w.customer_site)
    _refused(w, "location_not_allowed", destination_kind="direct_delivery")
    # a direct delivery works with no site, and with a customer site
    w.act_as(w.clerk)
    for site in (None, w.customer_site):
        r = w.client.post(API, json=w.body(destination_kind="direct_delivery", location_id=None, customer_site_id=site))
        assert r.status_code == 201, r.text


def test_site_rules(w: World) -> None:
    w.act_as(w.director)
    assert w.client.patch(f"/api/v1/parties/sites/{w.customer_site}", json={"active": False}).status_code == 200
    _refused(w, "bad_site", destination_kind="direct_delivery", location_id=None, customer_site_id=w.customer_site)


def test_line_rules(w: World) -> None:
    _refused(w, "no_lines", lines=[])
    _refused(w, "inclusion_required", lines=[w.aac_line(freight_inclusion=None)])
    all_none = w.aac_line(freight_inclusion=None, unloading_inclusion=None, other_inclusion=None)
    _refused(w, "inclusion_required", lines=[all_none])
    _refused(w, "inclusion_not_allowed", lines=[w.brick_line(freight_inclusion="included")])
    bjm = {"variant_id": w.bjm, "quantity": "10", "rate": "300", "other_inclusion": "separate"}
    _refused(w, "inclusion_not_allowed", lines=[bjm])
    w.act_as(w.director)
    w.client.patch(f"/api/v1/catalog/variants/{w.brick}", json={"active": False})
    _refused(w, "variant_inactive", lines=[w.brick_line()])
    w.act_as(w.clerk)
    for bad in ({"quantity": "0"}, {"quantity": "-1"}, {"rate": "-1"}):
        r = w.client.post(API, json=w.body(lines=[w.aac_line(**bad)]))
        assert r.status_code == 422
    r = w.client.post(API, json=w.body(lines=[w.aac_line(), bjm | {"other_inclusion": None}]))
    assert r.status_code == 201, r.text
    assert [x["line_no"] for x in r.json()["lines"]] == [1, 2]
    assert r.json()["lines"][1]["freight_inclusion"] is None


def test_expected_date_not_before_order_date(w: World) -> None:
    _refused(w, "expected_date", expected_date=(TODAY - timedelta(days=1)).isoformat())


def test_amounts_are_exact(w: World) -> None:
    order = w.create(
        lines=[
            w.aac_line(quantity="3", rate="333.3333"),
            w.brick_line(quantity="0.3333", rate="0.0050"),
            w.aac_line(quantity="1", rate="0.005"),
        ]
    )
    amounts = [Decimal(x["amount"]) for x in order["lines"]]
    assert amounts == [Decimal("1000.00"), Decimal("0.00"), Decimal("0.01")]
    assert order["lines"][0]["rate"] == "333.3333" and order["lines"][0]["quantity"] == "3.0000"
    assert Decimal(order["total_amount"]) == sum(amounts)


def test_edit_only_in_draft_or_returned(w: World) -> None:
    order = w.create()
    w.act_as(w.clerk)
    new = w.body(notes="Changed", lines=[w.brick_line(), w.aac_line(quantity="5")])
    r = w.client.put(f"{API}/{order['id']}", json=new)
    assert r.status_code == 200, r.text
    assert r.json()["notes"] == "Changed" and [x["line_no"] for x in r.json()["lines"]] == [1, 2]
    assert w.count("pur_order_lines") == 2
    w.submit(order["id"])
    r = w.client.put(f"{API}/{order['id']}", json=new)
    assert r.status_code == 422 and r.json()["code"] == "not_editable"


def test_submit_shows_in_queue_and_approval_posts_nothing(w: World) -> None:
    order = w.create()
    journals, moves = w.count("led_journal_entries"), w.count("led_stock_movements")
    submitted = w.submit(order["id"])
    assert submitted["status"] == "pending"
    w.act_as(w.director)
    queue = w.client.get(APPROVALS).json()
    row = next(r for r in queue if r["document_id"] == order["id"])
    assert row["document_type"] == "purchase_order" and Decimal(row["amount"]) == Decimal("5000.00")
    assert row["location_id"] == w.yard and row["number"] == order["number"]
    w.approve(order["id"])
    assert w.get(order["id"])["status"] == "approved"
    assert (w.count("led_journal_entries"), w.count("led_stock_movements")) == (journals, moves)
    w.act_as(w.clerk)
    again = w.client.post(f"{API}/{order['id']}/submit")
    assert again.status_code == 422 and again.json()["code"] == "not_submittable"


def test_direct_delivery_can_be_approved(w: World) -> None:
    order = w.create(destination_kind="direct_delivery", location_id=None)
    w.submit(order["id"])
    w.approve(order["id"])
    assert w.get(order["id"])["status"] == "approved"


def test_return_edit_resubmit_and_reject(w: World) -> None:
    order = w.create()
    w.submit(order["id"])
    rid = w.request_id(order["id"])
    r = w.client.post(f"{APPROVALS}/{rid}/return", json={"reason": "Rate is too high"})
    assert r.status_code == 200, r.text
    returned = w.get(order["id"])
    assert returned["status"] == "returned" and returned["return_reason"] == "Rate is too high"
    w.act_as(w.clerk)
    assert w.client.put(f"{API}/{order['id']}", json=w.body(lines=[w.aac_line(rate="40")])).status_code == 200
    assert w.submit(order["id"])["return_reason"] == ""
    w.approve(order["id"])
    assert w.get(order["id"])["status"] == "approved"
    assert Decimal(w.get(order["id"])["total_amount"]) == Decimal("4000.00")

    other = w.create()
    w.submit(other["id"])
    rid = w.request_id(other["id"])
    assert w.client.post(f"{APPROVALS}/{rid}/reject", json={"reason": "No need now"}).status_code == 200
    assert w.get(other["id"])["status"] == "rejected"
    w.act_as(w.clerk)
    assert w.client.put(f"{API}/{other['id']}", json=w.body()).status_code == 422
    assert w.client.post(f"{API}/{other['id']}/cancel", json={"reason": "x"}).status_code == 422


def test_confirm(w: World) -> None:
    draft = w.create()
    w.act_as(w.clerk)
    ok = {"reference": "SUP-77", "confirmed_on": TODAY.isoformat()}
    r = w.client.post(f"{API}/{draft['id']}/confirm", json=ok)
    assert r.status_code == 422 and r.json()["code"] == "not_approved"

    order = w.approved()
    w.act_as(w.clerk)
    url = f"{API}/{order['id']}/confirm"
    cases = [
        ({"reference": "  ", "confirmed_on": TODAY.isoformat()}, "reference_required"),
        ({"reference": "R", "confirmed_on": (TODAY - timedelta(days=1)).isoformat()}, "confirm_date"),
        ({"reference": "R", "confirmed_on": (TODAY + timedelta(days=1)).isoformat()}, "confirm_date"),
    ]
    for body, code in cases:
        r = w.client.post(url, json=body)
        assert r.status_code == 422 and r.json()["code"] == code, r.text
    r = w.client.post(url, json=ok)
    assert r.status_code == 200, r.text
    got = r.json()
    assert got["status"] == "confirmed" and got["supplier_confirmation_ref"] == "SUP-77"
    assert got["supplier_confirmed_on"] == TODAY.isoformat()
    assert w.client.post(url, json=ok).status_code == 422  # not approved any more


def test_close_and_cancel(w: World) -> None:
    w.act_as(w.clerk)
    draft = w.create()
    w.act_as(w.clerk)
    r = w.client.post(f"{API}/{draft['id']}/close", json={"reason": "Done"})
    assert r.status_code == 422 and r.json()["code"] == "not_closable"
    r = w.client.post(f"{API}/{draft['id']}/cancel", json={"reason": " "})
    assert r.status_code == 422 and r.json()["code"] == "reason_required"
    r = w.client.post(f"{API}/{draft['id']}/cancel", json={"reason": "Wrong supplier"})
    assert r.json()["status"] == "cancelled"
    assert w.client.post(f"{API}/{draft['id']}/cancel", json={"reason": "again"}).status_code == 422

    approved = w.approved()
    w.act_as(w.clerk)
    r = w.client.post(f"{API}/{approved['id']}/close", json={"reason": "Supplier cannot supply"})
    assert r.json()["status"] == "closed"
    assert w.client.post(f"{API}/{approved['id']}/cancel", json={"reason": "late"}).status_code == 422

    confirmed = w.approved()
    w.act_as(w.clerk)
    body = {"reference": "R1", "confirmed_on": TODAY.isoformat()}
    assert w.client.post(f"{API}/{confirmed['id']}/confirm", json=body).status_code == 200
    r = w.client.post(f"{API}/{confirmed['id']}/cancel", json={"reason": "Price changed"})
    assert r.json()["status"] == "cancelled"

    returned = w.create()
    w.submit(returned["id"])
    rid = w.request_id(returned["id"])
    w.client.post(f"{APPROVALS}/{rid}/return", json={"reason": "Please check"})
    w.act_as(w.clerk)
    r = w.client.post(f"{API}/{returned['id']}/cancel", json={"reason": "Not needed"})
    assert r.json()["status"] == "cancelled"

    pending = w.create()
    w.submit(pending["id"])
    r = w.client.post(f"{API}/{pending['id']}/cancel", json={"reason": "x"})
    assert r.status_code == 422 and r.json()["code"] == "not_cancellable"


def test_permissions(w: World, db_session: Session) -> None:
    order = w.create()
    yard = add_user(db_session, "yard", roles=("yard_staff",))
    nobody = add_user(db_session, "nobody")
    viewer = add_user(db_session, "viewer", roles=("viewer",))
    w.act_as(nobody)
    assert w.client.get(API).status_code == 403
    assert w.client.get(f"{API}/{order['id']}").status_code == 403
    actions: list[tuple[str, dict[str, Any] | None]] = [
        ("submit", None),
        ("confirm", {"reference": "r", "confirmed_on": TODAY.isoformat()}),
        ("close", {"reason": "r"}),
        ("cancel", {"reason": "r"}),
    ]
    for user in (yard, viewer):
        w.act_as(user)
        assert w.client.get(API).status_code == 200
        assert w.client.get(f"{API}/{order['id']}").status_code == 200
        assert w.client.post(API, json=w.body()).status_code == 403
        assert w.client.put(f"{API}/{order['id']}", json=w.body()).status_code == 403
        for action, body in actions:
            assert w.client.post(f"{API}/{order['id']}/{action}", json=body).status_code == 403
    w.act_as(add_user(db_session, "mgr", roles=("manager",)))
    assert w.client.post(API, json=w.body()).status_code == 201


def test_audit_rows(w: World) -> None:
    order = w.create()
    w.act_as(w.clerk)
    w.client.put(f"{API}/{order['id']}", json=w.body(notes="n"))
    w.submit(order["id"])
    w.approve(order["id"])
    w.act_as(w.clerk)
    w.client.post(f"{API}/{order['id']}/confirm", json={"reference": "R", "confirmed_on": TODAY.isoformat()})
    w.client.post(f"{API}/{order['id']}/close", json={"reason": "All done"})
    other = w.create()
    w.act_as(w.clerk)
    w.client.post(f"{API}/{other['id']}/cancel", json={"reason": "Wrong"})
    rows = w.session.execute(
        text("SELECT action, reason FROM plat_audit_log WHERE entity_type = 'purchase_order' ORDER BY id")
    ).all()
    actions = [a for a, _ in rows]
    for expected in (
        "purchase_order.create",
        "purchase_order.update",
        "purchase_order.submit",
        "purchase_order.approve",
        "purchase_order.confirm",
        "purchase_order.close",
        "purchase_order.cancel",
    ):
        assert expected in actions, actions
    assert ("purchase_order.cancel", "Wrong") in [tuple(r) for r in rows]


def test_short_reason_is_refused_on_close_and_cancel(w: World) -> None:
    approved = w.approved()
    w.act_as(w.clerk)
    for action in ("close", "cancel"):
        for reason in ("Done", "  abcd  ", ""):
            r = w.client.post(f"{API}/{approved['id']}/{action}", json={"reason": reason})
            assert r.status_code == 422 and r.json()["code"] == "reason_required", (action, reason)
    r = w.client.post(f"{API}/{approved['id']}/close", json={"reason": " Done! "})
    assert r.status_code == 200 and r.json()["status"] == "closed"


def _refuse_approval(w: World, order_id: int, code: str) -> None:
    w.act_as(w.director)
    rid = w.request_id(order_id)
    r = w.client.post(f"{APPROVALS}/{rid}/approve", json={})
    assert r.status_code == 422 and r.json()["code"] == code, r.text
    w.act_as(w.clerk)
    assert w.get(order_id)["status"] == "pending"


def test_approval_refused_when_supplier_became_inactive(w: World) -> None:
    order = w.create()
    w.submit(order["id"])
    w.act_as(w.director)
    assert w.client.patch(f"/api/v1/parties/{w.supplier}", json={"active": False}).status_code == 200
    _refuse_approval(w, order["id"], "not_a_supplier")


def test_approval_refused_when_item_became_inactive(w: World) -> None:
    order = w.create()
    w.submit(order["id"])
    w.act_as(w.director)
    assert w.client.patch(f"/api/v1/catalog/variants/{w.aac}", json={"active": False}).status_code == 200
    _refuse_approval(w, order["id"], "variant_inactive")


def test_approval_refused_when_yard_became_inactive(w: World) -> None:
    order = w.create()
    w.submit(order["id"])
    w.act_as(w.director)
    assert w.client.patch(f"/api/v1/inventory/locations/{w.yard}", json={"active": False}).status_code == 200
    _refuse_approval(w, order["id"], "not_a_yard")


def test_yard_scope(w: World) -> None:
    w.act_as(w.director)
    r = w.client.post("/api/v1/inventory/locations", json={"code": "YB", "name": "Yard B", "kind": "yard"})
    assert r.status_code == 201, r.text
    yard_b = r.json()["id"]
    in_a = w.create()
    in_b = w.create(location_id=yard_b)
    direct = w.create(destination_kind="direct_delivery", location_id=None)
    ids = {in_a["id"], in_b["id"], direct["id"]}

    # A user with all locations sees everything.
    w.act_as(w.clerk)
    assert ids <= {o["id"] for o in w.client.get(API).json()}

    limited = add_user(w.session, "yard_a_clerk", roles=("accountant",))
    w.session.execute(
        text("INSERT INTO inv_user_locations (user_id, location_id) VALUES (:u, :l)"),
        {"u": limited.id, "l": w.yard},
    )
    w.act_as(limited)
    seen = {o["id"] for o in w.client.get(API).json()}
    assert in_a["id"] in seen and direct["id"] in seen and in_b["id"] not in seen
    assert w.client.get(f"{API}/{direct['id']}").status_code == 200

    # An order of another yard looks like it does not exist.
    url = f"{API}/{in_b['id']}"
    assert w.client.get(url).status_code == 404
    assert w.client.put(url, json=w.body(location_id=yard_b)).status_code == 404
    assert w.client.put(url, json=w.body()).status_code == 404
    assert w.client.post(f"{url}/submit").status_code == 404
    confirm = {"reference": "R1", "confirmed_on": TODAY.isoformat()}
    assert w.client.post(f"{url}/confirm", json=confirm).status_code == 404
    assert w.client.post(f"{url}/close", json={"reason": "Not needed"}).status_code == 404
    assert w.client.post(f"{url}/cancel", json={"reason": "Not needed"}).status_code == 404

    # A new order for another yard is refused. A move to another yard is refused too.
    r = w.client.post(API, json=w.body(location_id=yard_b))
    assert r.status_code == 403 and r.json()["message"] == "You do not work at this location"
    r = w.client.put(f"{API}/{in_a['id']}", json=w.body(location_id=yard_b))
    assert r.status_code == 403
    assert w.client.post(API, json=w.body()).status_code == 201

    # The order of the other yard is unchanged.
    w.act_as(w.clerk)
    assert w.get(in_b["id"])["status"] == "draft"


def test_order_lines_list_open_lines_with_order_facts(w: World) -> None:
    approved = w.approved()
    w.create(lines=[w.brick_line()])  # a draft order: not open
    w.act_as(w.clerk)
    rows = w.client.get(f"{API.replace('/orders', '/order-lines')}", params={"open": "true"}).json()
    assert [r["order_id"] for r in rows] == [approved["id"]]
    row = rows[0]
    assert row["order_number"] == approved["number"] and row["supplier_name"] == "Test Supplier"
    assert row["variant_id"] == w.aac and row["variant_name"] and row["destination_kind"] == "yard"
    assert row["location_id"] == w.yard and row["customer_site_id"] is None
    assert Decimal(row["quantity"]) == 100 and Decimal(row["received_quantity"]) == 0 and Decimal(row["rate"]) == 50
    assert row["freight_inclusion"] == "included" and row["other_inclusion"] == "not_applicable"
    # Without `open`, the draft order's line shows too.
    assert len(w.client.get(API.replace("/orders", "/order-lines")).json()) == 2


def test_order_lines_filters_and_permission(w: World) -> None:
    w.approved()
    url = API.replace("/orders", "/order-lines")
    w.act_as(w.clerk)
    assert w.client.get(url, params={"open": "true", "variant_id": w.aac}).json() != []
    assert w.client.get(url, params={"open": "true", "variant_id": w.bjm}).json() == []
    assert w.client.get(url, params={"open": "true", "supplier_party_id": w.supplier + 99}).json() == []
    assert w.client.get(url, params={"open": "true", "destination_kind": "direct_delivery"}).json() == []
    assert w.client.get(url, params={"open": "true", "destination_kind": "yard", "location_id": w.yard}).json() != []
    assert w.client.get(url, params={"open": "true", "location_id": w.yard + 99}).json() == []
    # no permission: refused
    nobody = add_user(w.session, "nobody")
    w.act_as(nobody)
    assert w.client.get(url).status_code == 403


def test_order_names_the_yard_and_the_customer_site(w: World) -> None:
    yard_order = w.create()
    direct = w.create(destination_kind="direct_delivery", location_id=None, customer_site_id=w.customer_site)
    w.act_as(w.clerk)
    one = w.client.get(f"{API}/{yard_order['id']}").json()
    assert one["location_name"] == "Yard 1" and one["customer_site_name"] == "" and one["customer_party_id"] is None
    two = w.client.get(f"{API}/{direct['id']}").json()
    assert two["location_name"] == "" and two["customer_site_name"] == "Wakad"
    assert two["customer_name"] == "Patil Constructions" and two["customer_party_id"] is not None
    rows = {r["id"]: r for r in w.client.get(API).json()}
    assert rows[yard_order["id"]]["location_name"] == "Yard 1"
    assert rows[direct["id"]]["customer_site_name"] == "Wakad"
