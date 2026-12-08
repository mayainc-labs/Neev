"""Work package 12: trips."""

from collections.abc import Callable
from datetime import date
from decimal import Decimal
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.errors import BusinessRuleError
from app.modules.platform import CurrentUser
from tests.fixtures import PermissionSetter, add_user

API = "/api/v1/logistics"
Api = tuple[TestClient, PermissionSetter]


@pytest.fixture(autouse=True)
def financial_year(db_session: Session) -> None:
    """Trip numbers need the financial year 2026-27."""
    db_session.execute(
        text(
            "INSERT INTO plat_financial_years (code, start_date, end_date, costing_pool) "
            "VALUES ('2026-27', '2026-04-01', '2027-03-31', 'per_location')"
        )
    )
    db_session.flush()


def _post(client: TestClient, path: str, body: dict[str, Any]) -> dict[str, Any]:
    r = client.post(path, json=body)
    assert r.status_code == 201, r.text
    return r.json()  # type: ignore[no-any-return]


def _party(client: TestClient, name: str, kind: str) -> dict[str, Any]:
    return _post(client, "/api/v1/parties", {"legal_name": name, "kinds": [kind]})


def _variants(client: TestClient) -> dict[str, int]:
    """A brick variant (3.2 kg), two AAC variants of two brands (10 kg), and a BJM variant (40 kg)."""
    cat = "/api/v1/catalog"
    brick = _post(
        client, f"{cat}/products", {"kind": "brick", "name": "Red Brick", "hsn_code": "6901", "base_unit": "piece"}
    )
    mark = _post(client, f"{cat}/brick-marks", {"name": "Shree"})
    quality = client.get(f"{cat}/brick-qualities").json()[0]
    aac = _post(
        client, f"{cat}/products", {"kind": "aac", "name": "AAC Block", "hsn_code": "6810", "base_unit": "piece"}
    )
    bjm = _post(client, f"{cat}/products", {"kind": "bjm", "name": "BJM", "hsn_code": "3214", "base_unit": "bag"})
    out: dict[str, int] = {}
    out["brick"] = _post(
        client,
        f"{cat}/variants",
        {
            "product_id": brick["id"],
            "brick_mark_id": mark["id"],
            "brick_quality_id": quality["id"],
            "standard_weight_kg": "3.2",
        },
    )["id"]
    for brand_name in ("Magicrete", "Biltech"):
        brand = _post(client, f"{cat}/brands", {"name": brand_name})
        out[brand_name] = _post(
            client,
            f"{cat}/variants",
            {
                "product_id": aac["id"],
                "brand_id": brand["id"],
                "length_mm": 600,
                "width_mm": 200,
                "height_mm": 150,
                "standard_weight_kg": "10",
            },
        )["id"]
    bjm_brand = _post(client, f"{cat}/brands", {"name": "JK Putty"})
    out["bjm"] = _post(
        client,
        f"{cat}/variants",
        {"product_id": bjm["id"], "brand_id": bjm_brand["id"], "kg_per_bag": "40", "standard_weight_kg": "40"},
    )["id"]
    return out


class World:
    def __init__(self, client: TestClient) -> None:
        self.client = client
        self.transporter = _party(client, "Fast Transport", "transporter")["id"]
        self.labour = _party(client, "Labour Co", "labour_contractor")["id"]
        self.supplier = _party(client, "Kiln Supplier", "supplier")["id"]
        self.v = _variants(client)

    def body(self, **extra: Any) -> dict[str, Any]:
        body: dict[str, Any] = {
            "kind": "purchase",
            "transporter_party_id": self.transporter,
            "vehicle_number": "mh 12-ab 1234",
            "driver_name": "Ramu",
            "dispatch_date": "2026-12-08",
            "lines": [{"variant_id": self.v["brick"], "dispatched_quantity": "3333"}],
            "charges": [],
        }
        body.update(extra)
        return body

    def charge(self, **extra: Any) -> dict[str, Any]:
        charge = {"charge_kind": "freight", "payee_party_id": self.transporter, "basis": "per_trip", "rate": "5000"}
        charge.update(extra)
        return charge

    def create(self, **extra: Any) -> dict[str, Any]:
        r = self.client.post(f"{API}/trips", json=self.body(**extra))
        assert r.status_code == 201, r.text
        return r.json()  # type: ignore[no-any-return]


def _world(api: Api) -> World:
    client, grant = api
    grant(all=True)
    return World(client)


def test_create_and_get_with_totals(api: Api) -> None:
    w = _world(api)
    trip = w.create(
        lines=[
            {"variant_id": w.v["brick"], "dispatched_quantity": "3333"},
            {"variant_id": w.v["bjm"], "dispatched_quantity": "10"},
        ],
        charges=[w.charge(rate="4000"), w.charge(charge_kind="other", basis="per_unit", rate="0.5")],
    )
    assert trip["number"].startswith("TRP/26-27/")
    assert trip["status"] == "open"
    assert trip["vehicle_number"] == "MH12AB1234"
    assert [line["line_no"] for line in trip["lines"]] == [1, 2]
    assert Decimal(trip["total_quantity"]) == Decimal("3343")
    assert Decimal(trip["total_weight_kg"]) == Decimal("3333") * Decimal("3.2") + 400
    assert Decimal(trip["total_charges"]) == Decimal("4000") + Decimal("1671.50")
    got = w.client.get(f"{API}/trips/{trip['id']}").json()
    assert got == trip
    listed = w.client.get(f"{API}/trips", params={"kind": "purchase", "status": "open"}).json()
    assert [t["id"] for t in listed] == [trip["id"]]
    assert w.client.get(f"{API}/trips", params={"kind": "transfer"}).json() == []
    assert w.client.get(f"{API}/trips", params={"date_from": "2026-12-09"}).json() == []
    assert w.client.get(f"{API}/trips", params={"transporter_party_id": w.transporter}).json() != []


def test_charge_amount_for_each_basis(api: Api) -> None:
    w = _world(api)
    trip = w.create(
        charges=[
            w.charge(basis="per_kg", rate="0.35"),
            w.charge(basis="per_unit", rate="0.3333", charge_kind="trip_charge"),
            w.charge(basis="per_trip", rate="1234.565", charge_kind="other"),
        ]
    )
    amounts = [Decimal(c["amount"]) for c in trip["charges"]]
    # 0.35 x 3.2 kg x 3333 = 3732.96
    assert amounts[0] == Decimal("3732.96")
    # 0.3333 x 3333 = 1110.8889, rounded half up
    assert amounts[1] == Decimal("1110.89")
    assert amounts[2] == Decimal("1234.57")


def test_per_kg_rounds_half_up(api: Api) -> None:
    w = _world(api)
    trip = w.create(
        lines=[{"variant_id": w.v["brick"], "dispatched_quantity": "3333"}],
        charges=[w.charge(basis="per_kg", rate="0.3333")],
    )
    # 0.3333 x 10665.6 = 3554.78... check against exact decimal math
    assert Decimal(trip["charges"][0]["amount"]) == (Decimal("0.3333") * Decimal("10665.6")).quantize(Decimal("0.01"))


def test_client_cannot_send_amount(api: Api) -> None:
    w = _world(api)
    trip = w.create(charges=[w.charge(amount="1.00")])
    assert Decimal(trip["charges"][0]["amount"]) == Decimal("5000.00")


def test_one_aac_brand_per_truck(api: Api) -> None:
    w = _world(api)
    two = w.client.post(
        f"{API}/trips",
        json=w.body(
            lines=[
                {"variant_id": w.v["Magicrete"], "dispatched_quantity": "100"},
                {"variant_id": w.v["Biltech"], "dispatched_quantity": "100"},
            ]
        ),
    )
    assert two.status_code == 422 and "one AAC brand" in two.text
    ok = w.client.post(
        f"{API}/trips",
        json=w.body(
            lines=[
                {"variant_id": w.v["Magicrete"], "dispatched_quantity": "100"},
                {"variant_id": w.v["Magicrete"], "dispatched_quantity": "50"},
                {"variant_id": w.v["bjm"], "dispatched_quantity": "20"},
            ]
        ),
    )
    assert ok.status_code == 201, ok.text


def test_payee_kind_rules(api: Api) -> None:
    w = _world(api)

    def post(**charge: Any) -> int:
        return w.client.post(f"{API}/trips", json=w.body(charges=[w.charge(**charge)])).status_code

    assert post(payee_party_id=w.supplier) == 422  # freight needs a transporter
    assert post(charge_kind="unloading_labour", payee_party_id=w.transporter) == 422
    assert post(charge_kind="unloading_labour", payee_party_id=w.labour) == 201
    assert post(charge_kind="other", payee_party_id=w.supplier) == 201
    assert post(charge_kind="trip_charge", payee_party_id=w.labour) == 201


def test_manual_allocation_needs_a_reason(api: Api) -> None:
    w = _world(api)

    def post(**charge: Any) -> Any:
        return w.client.post(f"{API}/trips", json=w.body(charges=[w.charge(**charge)]))

    assert post(allocation_method="manual").status_code == 422
    assert post(allocation_method="manual", allocation_reason="abc").status_code == 422
    assert post(allocation_method="weight", allocation_reason="no need").status_code == 422
    ok = post(allocation_method="manual", allocation_reason="Heavy items at the back")
    assert ok.status_code == 201
    assert ok.json()["charges"][0]["allocation_reason"] == "Heavy items at the back"
    assert post(allocation_method="value").status_code == 201


def test_outbound_is_refused(api: Api) -> None:
    w = _world(api)
    r = w.client.post(f"{API}/trips", json=w.body(kind="outbound"))
    assert r.status_code == 422 and "Phase 3" in r.text


def test_header_rules(api: Api) -> None:
    w = _world(api)
    client = w.client

    def post(**extra: Any) -> Any:
        return client.post(f"{API}/trips", json=w.body(**extra))

    assert post(eway_bill_valid_until="2026-12-07").status_code == 422
    assert post(eway_bill_valid_until="2026-12-08", eway_bill_number="123456789012").status_code == 201
    assert post(lines=[]).status_code == 422
    assert post(vehicle_number="x").status_code == 422
    assert post(transporter_party_id=w.supplier).status_code == 422  # not a transporter
    # A vehicle must belong to the transporter.
    other = _party(client, "Other Transport", "transporter")["id"]
    vehicle = _post(
        client,
        "/api/v1/parties/vehicles",
        {"registration_number": "MH14CD5678", "capacity_kg": "9000", "owner_party_id": other},
    )
    assert post(vehicle_id=vehicle["id"]).status_code == 422
    ok = post(vehicle_id=vehicle["id"], transporter_party_id=other, vehicle_number="")
    assert ok.status_code == 201 and ok.json()["vehicle_number"] == "MH14CD5678"
    # A truck without a transporter is allowed.
    assert post(transporter_party_id=None, vehicle_id=vehicle["id"]).status_code == 201
    # An inactive driver is refused.
    driver = _post(client, "/api/v1/parties/drivers", {"name": "Old Driver"})
    client.patch(f"/api/v1/parties/drivers/{driver['id']}", json={"active": False})
    assert post(driver_id=driver["id"]).status_code == 422


def test_edit_only_while_open_and_cancel(api: Api) -> None:
    w = _world(api)
    trip = w.create(charges=[w.charge()])
    new = w.body(
        driver_name="Shyam",
        lines=[{"variant_id": w.v["bjm"], "dispatched_quantity": "5"}],
        charges=[w.charge(basis="per_unit", rate="2")],
    )
    put = w.client.put(f"{API}/trips/{trip['id']}", json=new)
    assert put.status_code == 200, put.text
    body = put.json()
    assert body["number"] == trip["number"]
    assert body["driver_name"] == "Shyam"
    assert len(body["lines"]) == 1 and len(body["charges"]) == 1
    assert Decimal(body["charges"][0]["amount"]) == Decimal("10.00")

    short = w.client.post(f"{API}/trips/{trip['id']}/cancel", json={"reason": "no"})
    assert short.status_code == 422
    cancelled = w.client.post(f"{API}/trips/{trip['id']}/cancel", json={"reason": "Truck broke down"})
    assert cancelled.status_code == 200
    assert cancelled.json()["status"] == "cancelled"
    assert cancelled.json()["cancel_reason"] == "Truck broke down"
    assert w.client.put(f"{API}/trips/{trip['id']}", json=new).status_code == 422
    assert w.client.post(f"{API}/trips/{trip['id']}/cancel", json={"reason": "Again, please"}).status_code == 422
    assert w.client.get(f"{API}/trips/99999").status_code == 404


def test_idempotent_create(api: Api) -> None:
    w = _world(api)
    headers = {"Idempotency-Key": "trip-1"}
    first = w.client.post(f"{API}/trips", json=w.body(), headers=headers)
    second = w.client.post(f"{API}/trips", json=w.body(), headers=headers)
    assert first.status_code == second.status_code == 201
    assert first.json()["id"] == second.json()["id"]
    assert len(w.client.get(f"{API}/trips").json()) == 1


def test_audit_rows(api: Api, db_session: Session) -> None:
    w = _world(api)
    trip = w.create(charges=[w.charge()])
    w.client.put(f"{API}/trips/{trip['id']}", json=w.body(driver_name="Shyam"))
    w.client.post(f"{API}/trips/{trip['id']}/cancel", json={"reason": "Truck broke down"})
    rows = db_session.execute(
        text(
            "SELECT action, before, after, reason FROM plat_audit_log "
            "WHERE entity_type = 'trip' AND entity_id = :id ORDER BY id"
        ),
        {"id": str(trip["id"])},
    ).all()
    assert [r.action for r in rows] == ["trip.create", "trip.update", "trip.cancel"]
    assert rows[1].before["driver_name"] == "Ramu" and rows[1].after["driver_name"] == "Shyam"
    assert rows[2].reason == "Truck broke down"


def test_permissions(api: Api, db_session: Session, act_as: Callable[[CurrentUser], None]) -> None:
    w = _world(api)
    trip = w.create()
    client = w.client
    act_as(add_user(db_session, "nobody"))
    assert client.get(f"{API}/trips").status_code == 403
    assert client.post(f"{API}/trips", json=w.body()).status_code == 403
    act_as(add_user(db_session, "viewer1", roles=("viewer",)))
    assert client.get(f"{API}/trips/{trip['id']}").status_code == 200
    assert client.post(f"{API}/trips", json=w.body()).status_code == 403
    assert client.put(f"{API}/trips/{trip['id']}", json=w.body()).status_code == 403
    assert client.post(f"{API}/trips/{trip['id']}/cancel", json={"reason": "Not allowed"}).status_code == 403
    for role in ("yard_staff", "manager", "accountant"):
        act_as(add_user(db_session, role, roles=(role,)))
        assert client.post(f"{API}/trips", json=w.body(dispatch_date=date(2026, 12, 8).isoformat())).status_code == 201


def test_update_keeps_ids_and_matches_lines_by_number_and_charges_by_id(api: Api) -> None:
    w = _world(api)
    trip = w.create(
        lines=[
            {"variant_id": w.v["brick"], "dispatched_quantity": "100"},
            {"variant_id": w.v["bjm"], "dispatched_quantity": "10"},
        ],
        charges=[w.charge(), w.charge(charge_kind="other", payee_party_id=w.supplier, rate="10")],
    )
    l1, l2 = trip["lines"]
    c1, c2 = trip["charges"]
    body = w.body(
        lines=[
            {"line_no": 1, "variant_id": w.v["brick"], "dispatched_quantity": "150"},
            {"variant_id": w.v["Magicrete"], "dispatched_quantity": "5"},  # new: gets line 2... after the given 1 -> 2
        ],
        charges=[{**w.charge(rate="6000"), "id": c1["id"]}],  # c2 is removed
    )
    put = w.client.put(f"{API}/trips/{trip['id']}", json=body)
    assert put.status_code == 200, put.text
    out = put.json()
    assert out["lines"][0]["id"] == l1["id"] and Decimal(out["lines"][0]["dispatched_quantity"]) == 150
    # line 2 is matched by its number, so it is the same row with a new item
    assert out["lines"][1]["id"] == l2["id"] and out["lines"][1]["variant_id"] == w.v["Magicrete"]
    assert [c["id"] for c in out["charges"]] == [c1["id"]]
    assert Decimal(out["charges"][0]["amount"]) == Decimal("6000.00")
    assert c2["id"] not in [c["id"] for c in out["charges"]]
    # a charge id of another trip is refused
    other = w.create()
    bad = w.body(charges=[{**w.charge(), "id": c1["id"] + 1000}])
    assert w.client.put(f"{API}/trips/{other['id']}", json=bad).status_code == 404
    # fewer lines: the last line goes
    short = w.client.put(f"{API}/trips/{trip['id']}", json=w.body(lines=[body["lines"][0]]))
    assert [x["id"] for x in short.json()["lines"]] == [l1["id"]]


def test_lock_and_unlock(api: Api, db_session: Session, test_user: CurrentUser) -> None:
    from app.modules.logistics import get_trip, lock_trip, unlock_trip

    w = _world(api)
    trip = w.create()
    actor = test_user
    lock_trip(db_session, actor, trip["id"], by_type="goods_receipt", by_id=7)
    locked = get_trip(db_session, trip["id"])
    assert (locked.status, locked.locked_by_type, locked.locked_by_id) == ("locked", "goods_receipt", 7)
    got = w.client.get(f"{API}/trips/{trip['id']}").json()
    assert got["status"] == "locked" and got["locked_by_id"] == 7
    # no edit, no cancel, no second lock
    assert w.client.put(f"{API}/trips/{trip['id']}", json=w.body()).status_code == 422
    assert w.client.post(f"{API}/trips/{trip['id']}/cancel", json={"reason": "Not now"}).status_code == 422
    with pytest.raises(BusinessRuleError):
        lock_trip(db_session, actor, trip["id"], by_type="goods_receipt", by_id=8)
    # only the same document unlocks
    with pytest.raises(BusinessRuleError):
        unlock_trip(db_session, "approval", trip["id"], by_type="goods_receipt", by_id=8)
    unlock_trip(db_session, "approval", trip["id"], by_type="goods_receipt", by_id=7)
    reopened = get_trip(db_session, trip["id"])
    assert reopened.status == "open" and reopened.locked_by_type is None
    with pytest.raises(BusinessRuleError):
        unlock_trip(db_session, "approval", trip["id"], by_type="goods_receipt", by_id=7)
    actions = (
        db_session.execute(
            text("SELECT action FROM plat_audit_log WHERE entity_type = 'trip' AND entity_id = :id ORDER BY id"),
            {"id": str(trip["id"])},
        )
        .scalars()
        .all()
    )
    assert actions == ["trip.create", "trip.lock", "trip.unlock"]


def test_guards_run_on_update_and_cancel(api: Api, monkeypatch: pytest.MonkeyPatch) -> None:
    from app.modules.logistics import service

    calls: list[tuple[str, frozenset[int], frozenset[int]]] = []

    def guard(session: Session, trip: Any, action: str, lines: frozenset[int], charges: frozenset[int]) -> None:
        calls.append((action, lines, charges))
        if trip.notes == "refuse":
            raise BusinessRuleError("guard", "A guard refuses")

    monkeypatch.setattr(service, "_GUARDS", [guard])
    w = _world(api)
    trip = w.create(charges=[w.charge()])
    new = w.body(lines=[{"variant_id": w.v["bjm"], "dispatched_quantity": "5"}])  # the charge is removed
    assert w.client.put(f"{API}/trips/{trip['id']}", json=new).status_code == 200
    action, removed_lines, removed_charges = calls[-1]
    assert action == "update" and removed_lines == frozenset() and removed_charges == {trip["charges"][0]["id"]}
    refused = w.client.post(f"{API}/trips/{trip['id']}/cancel", json={"reason": "Truck broke down"})
    assert refused.status_code == 200 and calls[-1][0] == "cancel"
    other = w.create(notes="refuse")
    r = w.client.post(f"{API}/trips/{other['id']}/cancel", json={"reason": "Truck broke down"})
    assert r.status_code == 422 and r.json()["code"] == "guard"
    assert w.client.put(f"{API}/trips/{other['id']}", json=w.body(notes="refuse")).status_code == 422
