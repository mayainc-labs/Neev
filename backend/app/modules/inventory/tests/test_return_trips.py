"""Return trips: a load that a customer refused comes back from in transit to a yard."""

from typing import Any

from app.modules.inventory.service import set_user_locations
from app.modules.inventory.tests.test_transfers_adjustments import (
    API,
    APPROVALS,
    TODAY,
    World,
    _lot,
    audit_actions,
    request_id,
    w,
)

__all__ = ["w"]  # the fixture

TRIPS = "/api/v1/logistics/trips"


def _trip(w: World, **change: Any) -> dict[str, Any]:
    body: dict[str, Any] = {
        "kind": "direct",
        "vehicle_number": "MH12AB1234",
        "driver_name": "Ramu",
        "dispatch_date": TODAY,
        "lines": [{"variant_id": w.ledger.variant_id, "dispatched_quantity": "50"}],
        "charges": [],
    }
    return body | change


def _return_body(w: World, first_id: int, **change: Any) -> dict[str, Any]:
    return (
        _trip(
            w,
            kind="return",
            return_of_trip_id=first_id,
            return_location_id=w.ledger.location_id,
            return_reason="Customer refused the full load",
        )
        | change
    )


def _create(w: World, body: dict[str, Any]) -> dict[str, Any]:
    r = w.client.post(TRIPS, json=body)
    assert r.status_code == 201, r.text
    return r.json()  # type: ignore[no-any-return]


def _refused(w: World, body: dict[str, Any], code: str) -> None:
    r = w.client.post(TRIPS, json=body)
    assert r.status_code == 422, r.text
    assert r.json()["code"] == code, r.text


def test_return_trip_fields_and_rules(w: World) -> None:
    w.act_as(w.director)
    first = _create(w, _trip(w))
    ret = _create(w, _return_body(w, first["id"]))
    assert ret["kind"] == "return" and ret["status"] == "open"
    assert ret["return_of_trip_id"] == first["id"]
    assert ret["return_location_id"] == w.ledger.location_id
    assert ret["return_reason"] == "Customer refused the full load"
    got = w.client.get(f"{TRIPS}/{first['id']}").json()
    assert got["return_trips"] == [{"id": ret["id"], "number": ret["number"], "status": "open"}]
    listed = w.client.get(TRIPS, params={"kind": "return"}).json()
    assert [(t["id"], t["return_location_id"]) for t in listed] == [(ret["id"], w.ledger.location_id)]

    # The full load already comes back on the first return trip.
    _refused(w, _return_body(w, first["id"]), "return_quantity")
    # A part return: the same quantity is checked on update against the other return trips.
    part = w.client.put(
        f"{TRIPS}/{ret['id']}",
        json=_return_body(
            w, first["id"], lines=[{"line_no": 1, "variant_id": w.ledger.variant_id, "dispatched_quantity": "30"}]
        ),
    )
    assert part.status_code == 200, part.text
    second = _create(
        w, _return_body(w, first["id"], lines=[{"variant_id": w.ledger.variant_id, "dispatched_quantity": "20"}])
    )
    assert second["status"] == "open"
    _refused(
        w,
        _return_body(w, first["id"], lines=[{"variant_id": w.ledger.variant_id, "dispatched_quantity": "1"}]),
        "return_quantity",
    )

    # Each field is needed, and only a return trip has them.
    purchase = _create(w, _trip(w, kind="purchase"))
    _refused(w, _return_body(w, purchase["id"]), "return_of_trip_kind")
    _refused(w, _return_body(w, first["id"], return_of_trip_id=None), "return_of_trip")
    _refused(w, _return_body(w, first["id"], return_location_id=None), "return_location")
    _refused(w, _return_body(w, first["id"], return_location_id=w.transit), "return_location_kind")
    _refused(w, _return_body(w, first["id"], return_location_id=w.inactive), "location_inactive")
    _refused(w, _return_body(w, first["id"], return_reason="no"), "return_reason")
    _refused(w, _trip(w, return_reason="Customer refused"), "return_fields")
    _refused(w, _trip(w, return_location_id=w.ledger.location_id), "return_fields")
    other_item = w.inactive_variant
    _refused(
        w,
        _return_body(w, first["id"], lines=[{"variant_id": other_item, "dispatched_quantity": "1"}]),
        "return_item",
    )
    # A return trip keeps its kind.
    change = w.client.put(f"{TRIPS}/{ret['id']}", json=_trip(w))
    assert change.json()["code"] == "trip_kind_change"


def test_return_yard_must_be_in_the_users_scope(w: World) -> None:
    w.act_as(w.director)
    first = _create(w, _trip(w))
    set_user_locations(w.session, w.director, w.director.id, [w.yard2])
    r = w.client.post(TRIPS, json=_return_body(w, first["id"]))
    assert r.status_code == 403, r.text


def _transfer_body(w: World, trip_id: int, lot: int, quantity: str = "50", **change: Any) -> dict[str, Any]:
    body: dict[str, Any] = {
        "transfer_date": TODAY,
        "from_location_id": w.transit,
        "to_location_id": w.ledger.location_id,
        "reason": "Load came back",
        "trip_id": trip_id,
        "lines": [{"variant_id": w.ledger.variant_id, "quantity": quantity, "lot_id": lot}],
    }
    return body | change


def test_transfer_from_return_trip_locks_the_trip_and_moves_the_lot(w: World) -> None:
    w.act_as(w.director)
    lot = _lot(w)
    first = _create(w, _trip(w))
    ret = _create(w, _return_body(w, first["id"]))
    purchase = _create(w, _trip(w, kind="purchase"))

    def refused(code: str, **change: Any) -> None:
        r = w.client.post(f"{API}/transfers", json=_transfer_body(w, ret["id"], lot) | change)
        assert r.status_code == 422, r.text
        assert r.json()["code"] == code, r.text

    refused("transfer_trip_kind", trip_id=purchase["id"])
    refused(
        "transfer_trip_source", from_location_id=w.yard2, lines=[{"variant_id": w.ledger.variant_id, "quantity": "5"}]
    )
    refused("transfer_trip_target", to_location_id=w.yard2)
    refused("transfer_trip_quantity", lines=[{"variant_id": w.ledger.variant_id, "quantity": "51", "lot_id": lot}])

    r = w.client.post(f"{API}/transfers", json=_transfer_body(w, ret["id"], lot))
    assert r.status_code == 201, r.text
    t = r.json()
    assert t["trip_id"] == ret["id"]
    refused("transfer_trip_used")

    assert w.client.post(f"{API}/transfers/{t['id']}/submit").status_code == 200
    trip = w.client.get(f"{TRIPS}/{ret['id']}").json()
    assert (trip["status"], trip["locked_by_type"], trip["locked_by_id"]) == ("locked", "stock_transfer", t["id"])

    # Return to the maker unlocks the trip; a resubmit locks it again.
    rid = request_id(w, "stock_transfer", t["id"])
    assert w.client.post(f"{APPROVALS}/{rid}/return", json={"reason": "Check the count"}).status_code == 200
    assert w.client.get(f"{TRIPS}/{ret['id']}").json()["status"] == "open"
    # An open return trip with a live transfer cannot be cancelled.
    cancel = w.client.post(f"{TRIPS}/{ret['id']}/cancel", json={"reason": "Wrong trip"})
    assert cancel.json()["code"] == "trip_has_transfer"
    assert w.client.post(f"{API}/transfers/{t['id']}/submit").status_code == 200

    rid = request_id(w, "stock_transfer", t["id"])
    approved = w.client.post(f"{APPROVALS}/{rid}/approve", json={})
    assert approved.status_code == 200, approved.text
    assert w.client.get(f"{TRIPS}/{ret['id']}").json()["status"] == "locked"
    assert w.client.get(f"{API}/stock/in-transit").json() == []
    yard = [(r["location_id"], r["quantity"]) for r in w.client.get(f"{API}/stock").json()]
    assert yard == [(w.ledger.location_id, "50.0000")]
    assert audit_actions(w, "trip", ret["id"])[-1] == "trip.lock"


def test_rejected_transfer_frees_the_return_trip(w: World) -> None:
    w.act_as(w.director)
    lot = _lot(w)
    first = _create(w, _trip(w))
    ret = _create(w, _return_body(w, first["id"]))
    t = w.client.post(f"{API}/transfers", json=_transfer_body(w, ret["id"], lot)).json()
    assert w.client.post(f"{API}/transfers/{t['id']}/submit").status_code == 200
    rid = request_id(w, "stock_transfer", t["id"])
    assert w.client.post(f"{APPROVALS}/{rid}/reject", json={"reason": "Wrong lot chosen"}).status_code == 200
    assert w.client.get(f"{TRIPS}/{ret['id']}").json()["status"] == "open"
    again = w.client.post(f"{API}/transfers", json=_transfer_body(w, ret["id"], lot))
    assert again.status_code == 201, again.text
