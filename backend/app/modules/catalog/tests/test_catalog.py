"""Work package 5: catalog."""

from collections.abc import Callable
from decimal import Decimal

from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.modules.catalog.service import cbm_per_piece
from app.modules.platform import CurrentUser
from tests.fixtures import PermissionSetter, add_user

API = "/api/v1/catalog"
Api = tuple[TestClient, PermissionSetter]


def _post(client: TestClient, path: str, body: dict) -> dict:  # type: ignore[type-arg]
    r = client.post(f"{API}/{path}", json=body)
    assert r.status_code == 201, r.text
    return r.json()  # type: ignore[no-any-return]


def test_cbm_per_piece_is_l_w_h_in_metres() -> None:
    assert cbm_per_piece(600, 200, 150) == Decimal("0.018000")
    assert cbm_per_piece(625, 240, 100) == Decimal("0.015000")
    assert cbm_per_piece(600, 200, 75) == Decimal("0.009000")
    assert cbm_per_piece(230, 110, 75) == Decimal("0.001898")  # 0.0018975 rounds half up


def test_seeded_units_and_qualities(api: Api) -> None:
    client, grant = api
    grant("catalog.view")
    assert {u["code"] for u in client.get(f"{API}/units").json()} >= {"piece", "bag", "cbm", "kg"}
    assert [q["code"] for q in client.get(f"{API}/brick-qualities").json()][:3] == ["1N", "2N", "3N"]


def test_seeded_roles_have_catalog_and_party_permissions(
    api: Api, db_session: Session, act_as: Callable[[CurrentUser], None]
) -> None:
    client, _ = api
    act_as(add_user(db_session, "yard", roles=("yard_staff",)))
    assert client.get(f"{API}/units").status_code == 200
    assert client.get("/api/v1/parties").status_code == 200
    assert client.post(f"{API}/units", json={"code": "tonne", "name": "Tonne"}).status_code == 403
    act_as(add_user(db_session, "acct", roles=("accountant",)))
    assert client.post(f"{API}/units", json={"code": "tonne", "name": "Tonne"}).status_code == 201


def test_aac_variant_stores_cbm_and_converts(api: Api) -> None:
    client, grant = api
    grant(all=True)
    product = _post(client, "products", {"kind": "aac", "name": "AAC Block", "hsn_code": "6810", "base_unit": "piece"})
    brand = _post(client, "brands", {"name": "Magicrete"})
    variant = _post(
        client,
        "variants",
        {
            "product_id": product["id"],
            "brand_id": brand["id"],
            "length_mm": 600,
            "width_mm": 200,
            "height_mm": 150,
            "standard_weight_kg": "11.5",
        },
    )
    assert variant["cbm_per_piece"] == "0.018000"
    assert variant["name"] == "AAC Block - Magicrete 600x200x150 mm"
    assert len(variant["conversions"]) == 2

    def convert(q: str, f: str, t: str) -> str:
        r = client.get(f"{API}/variants/{variant['id']}/convert", params={"quantity": q, "from_unit": f, "to_unit": t})
        assert r.status_code == 200, r.text
        return r.json()["result"]  # type: ignore[no-any-return]

    assert Decimal(convert("1000", "piece", "cbm")) == Decimal("18")
    assert Decimal(convert("18", "cbm", "piece")) == Decimal("1000")
    assert Decimal(convert("1000", "piece", "kg")) == Decimal("11500")
    assert Decimal(convert("1", "cbm", "kg")).quantize(Decimal("0.01")) == Decimal("638.89")

    dup = client.post(
        f"{API}/variants",
        json={
            "product_id": product["id"],
            "brand_id": brand["id"],
            "length_mm": 600,
            "width_mm": 200,
            "height_mm": 150,
            "standard_weight_kg": "11",
        },
    )
    assert dup.status_code == 422


def test_brick_variant_needs_mark_and_quality(api: Api) -> None:
    client, grant = api
    grant(all=True)
    product = _post(
        client, "products", {"kind": "brick", "name": "Red Brick", "hsn_code": "6901", "base_unit": "piece"}
    )
    mark = _post(client, "brick-marks", {"name": "Shree"})
    quality = client.get(f"{API}/brick-qualities").json()[0]
    bad = client.post(
        f"{API}/variants", json={"product_id": product["id"], "brick_mark_id": mark["id"], "standard_weight_kg": "3"}
    )
    assert bad.status_code == 422 and "brick_quality_id" in bad.text
    extra = client.post(
        f"{API}/variants",
        json={
            "product_id": product["id"],
            "brick_mark_id": mark["id"],
            "brick_quality_id": quality["id"],
            "length_mm": 230,
            "standard_weight_kg": "3",
        },
    )
    assert extra.status_code == 422
    ok = _post(
        client,
        "variants",
        {
            "product_id": product["id"],
            "brick_mark_id": mark["id"],
            "brick_quality_id": quality["id"],
            "standard_weight_kg": "3.2",
        },
    )
    assert ok["name"] == "Red Brick - Shree 1N"
    assert ok["cbm_per_piece"] is None
    r = client.get(
        f"{API}/variants/{ok['id']}/convert", params={"quantity": "5", "from_unit": "piece", "to_unit": "cbm"}
    )
    assert r.status_code == 422


def test_brick_variant_can_have_a_size(api: Api) -> None:
    client, grant = api
    grant(all=True)
    product = _post(
        client, "products", {"kind": "brick", "name": "Red Brick", "hsn_code": "6901", "base_unit": "piece"}
    )
    mark = _post(client, "brick-marks", {"name": "Shree"})
    quality = client.get(f"{API}/brick-qualities").json()[0]
    body = {
        "product_id": product["id"],
        "brick_mark_id": mark["id"],
        "brick_quality_id": quality["id"],
        "standard_weight_kg": "3.2",
    }
    sized = _post(client, "variants", {**body, "length_mm": 230, "width_mm": 110, "height_mm": 75})
    assert sized["name"] == "Red Brick - Shree 1N 230x110x75 mm"
    assert sized["cbm_per_piece"] == "0.001898"
    r = client.get(
        f"{API}/variants/{sized['id']}/convert", params={"quantity": "1000", "from_unit": "piece", "to_unit": "cbm"}
    )
    assert r.status_code == 200 and Decimal(r.json()["result"]) == Decimal("1.898")
    # The same mark and quality in another size, and with no size, are different items.
    _post(client, "variants", {**body, "length_mm": 190, "width_mm": 90, "height_mm": 90})
    _post(client, "variants", body)
    again = client.post(f"{API}/variants", json={**body, "length_mm": 230, "width_mm": 110, "height_mm": 75})
    assert again.status_code == 422 and again.json()["code"] == "duplicate_variant"
    part = client.post(f"{API}/variants", json={**body, "length_mm": 230, "width_mm": 110})
    assert part.status_code == 422 and "height_mm" in part.text


def test_bjm_weight_change_updates_kg_conversion(api: Api) -> None:
    client, grant = api
    grant(all=True)
    product = _post(client, "products", {"kind": "bjm", "name": "BJM", "hsn_code": "3214", "base_unit": "bag"})
    brand = _post(client, "brands", {"name": "UltraBond"})
    v = _post(
        client,
        "variants",
        {"product_id": product["id"], "brand_id": brand["id"], "kg_per_bag": "40", "standard_weight_kg": "40"},
    )
    assert v["name"] == "BJM - UltraBond 40 kg"
    r = client.patch(f"{API}/variants/{v['id']}", json={"standard_weight_kg": "40.5"})
    assert r.status_code == 200
    assert [c["factor"] for c in r.json()["conversions"]] == ["40.500000"]


def test_product_hsn_is_checked(api: Api) -> None:
    client, grant = api
    grant(all=True)
    r = client.post(f"{API}/products", json={"kind": "brick", "name": "X", "hsn_code": "69", "base_unit": "piece"})
    assert r.status_code == 422


def _bjm_body(client: TestClient, **extra: str) -> dict:  # type: ignore[type-arg]
    product = _post(client, "products", {"kind": "bjm", "name": "BJM", "hsn_code": "3214", "base_unit": "bag"})
    brand = _post(client, "brands", {"name": "UltraBond"})
    return {
        "product_id": product["id"],
        "brand_id": brand["id"],
        "kg_per_bag": "40",
        "standard_weight_kg": "40",
        **extra,
    }


def test_loss_tolerance_defaults_to_zero(api: Api) -> None:
    client, grant = api
    grant(all=True)
    v = _post(client, "variants", _bjm_body(client))
    assert Decimal(v["loss_tolerance_pct"]) == 0


def test_loss_tolerance_is_stored_and_returned(api: Api) -> None:
    client, grant = api
    grant(all=True)
    v = _post(client, "variants", _bjm_body(client, loss_tolerance_pct="1.5"))
    assert Decimal(v["loss_tolerance_pct"]) == Decimal("1.5")
    assert Decimal(client.get(f"{API}/variants/{v['id']}").json()["loss_tolerance_pct"]) == Decimal("1.5")


def test_loss_tolerance_patch_writes_audit(api: Api, db_session: Session) -> None:
    client, grant = api
    grant(all=True)
    v = _post(client, "variants", _bjm_body(client))
    r = client.patch(f"{API}/variants/{v['id']}", json={"loss_tolerance_pct": "2.25"})
    assert r.status_code == 200, r.text
    assert Decimal(r.json()["loss_tolerance_pct"]) == Decimal("2.25")
    rows = db_session.execute(
        text("SELECT after FROM plat_audit_log WHERE entity_type = 'variant' AND action = 'variant.update'")
    ).all()
    assert len(rows) == 1
    assert Decimal(str(rows[0].after["loss_tolerance_pct"])) == Decimal("2.25")


def test_loss_tolerance_out_of_range_is_refused(api: Api) -> None:
    client, grant = api
    grant(all=True)
    body = _bjm_body(client)
    assert client.post(f"{API}/variants", json={**body, "loss_tolerance_pct": "-1"}).status_code == 422
    assert client.post(f"{API}/variants", json={**body, "loss_tolerance_pct": "101"}).status_code == 422
    v = _post(client, "variants", body)
    for bad in ("-1", "101"):
        assert client.patch(f"{API}/variants/{v['id']}", json={"loss_tolerance_pct": bad}).status_code == 422
