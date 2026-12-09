"""Local development tools: the sign-in without Clerk, and the demo data."""

from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.config import business_today, get_settings
from app.core.db import get_session
from app.core.gstin import gstin_problem
from app.devtools import demo, showcase
from app.main import app, create_app
from tests.fixtures import add_user

DEV = "dev.director@example.test"


@pytest.fixture
def dev_settings(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    settings = get_settings()
    monkeypatch.setattr(settings, "app_env", "local")
    monkeypatch.setattr(settings, "dev_auth_user", DEV)
    yield


@pytest.fixture
def local_client(db_session: Session) -> Iterator[TestClient]:
    app.dependency_overrides[get_session] = lambda: db_session
    with TestClient(app, client=("127.0.0.1", 50000)) as c:
        yield c
    app.dependency_overrides.clear()


def test_dev_sign_in_works_only_with_every_condition(
    dev_settings: None, local_client: TestClient, db_session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    add_user(db_session, "dev.director", roles=("director",))
    me = "/api/v1/platform/me"
    assert local_client.get(me, headers={"X-Dev-User": DEV}).json()["email"] == DEV
    assert local_client.get(me, headers={"X-Dev-User": "other@example.test"}).status_code == 401
    assert local_client.get(me).status_code == 401
    # Not from this computer.
    with TestClient(app, client=("10.0.0.5", 50000)) as remote:
        assert remote.get(me, headers={"X-Dev-User": DEV}).status_code == 401
    # Not local.
    monkeypatch.setattr(get_settings(), "app_env", "production")
    assert local_client.get(me, headers={"X-Dev-User": DEV}).status_code == 401
    monkeypatch.setattr(get_settings(), "app_env", "demo")
    assert local_client.get(me, headers={"X-Dev-User": DEV}).status_code == 401


def test_dev_sign_in_refuses_a_disabled_user(dev_settings: None, local_client: TestClient, db_session: Session) -> None:
    add_user(db_session, "dev.director", roles=("director",), status="disabled")
    response = local_client.get("/api/v1/platform/me", headers={"X-Dev-User": DEV})
    assert response.status_code == 403


def test_app_does_not_start_with_dev_sign_in_outside_local(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(get_settings(), "app_env", "production")
    monkeypatch.setattr(get_settings(), "dev_auth_user", DEV)
    with pytest.raises(RuntimeError, match="DEV_AUTH_USER"):
        create_app()


def test_seed_demo_makes_phase_2_documents_and_a_pending_order(dev_settings: None, db_session: Session) -> None:
    message = demo.seed(db_session, DEV)
    assert "Demo data is ready" in message
    assert "exists already" in demo.seed(db_session, DEV)

    def count(sql: str) -> int:
        return int(db_session.execute(text(sql)).scalar_one())

    # The queue holds only real document types, never the fake demo type.
    types = (
        db_session.execute(text("SELECT document_type FROM plat_approval_requests WHERE status = 'pending'"))
        .scalars()
        .all()
    )
    assert types == ["purchase_order"]
    assert count("SELECT count(*) FROM plat_approval_requests WHERE document_type = 'demo_document'") == 0
    assert count("SELECT count(*) FROM pur_orders WHERE status = 'approved'") == 1
    assert count("SELECT count(*) FROM pur_goods_receipts WHERE status = 'approved'") == 1
    assert count("SELECT count(*) FROM pur_goods_receipts WHERE status = 'draft'") == 1
    assert count("SELECT count(*) FROM pur_bills WHERE status = 'approved'") == 1
    assert count("SELECT count(*) FROM pur_claims WHERE status = 'open'") == 1
    # Two open trips wait: one has a draft receipt, one has none.
    assert count("SELECT count(*) FROM log_trips WHERE status = 'open'") == 2
    assert count("SELECT count(*) FROM log_trips WHERE status = 'locked'") == 1


def test_approval_type_labels_are_plural() -> None:
    from app.main import app as _app  # noqa: F401 - importing the app registers every module
    from app.modules.platform.permissions import DOCUMENT_TYPES

    labels = {code: t.label for code, t in DOCUMENT_TYPES.items() if code != "demo_document"}
    assert labels["stock_transfer"] == "Stock transfers" and labels["stock_adjustment"] == "Stock adjustments"
    assert labels["purchase_order"] == "Purchase orders" and labels["goods_receipt"] == "Goods receipts"
    assert labels["supplier_bill"] == "Supplier bills" and labels["claim_write_off"] == "Claim write-offs"
    assert labels["trip"] == "Trips"


def test_sample_demo_environment_can_seed_showcase(
    dev_settings: None, db_session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(get_settings(), "app_env", "demo")
    assert "Showcase data is ready" in showcase.seed(db_session, DEV)


def test_seed_showcase_makes_five_weeks_of_history_and_open_items(dev_settings: None, db_session: Session) -> None:
    message = showcase.seed(db_session, "director@example.test")
    assert "Showcase data is ready" in message
    assert "exists already" in showcase.seed(db_session, "director@example.test")

    def count(sql: str) -> int:
        return int(db_session.execute(text(sql)).scalar_one())

    def rows(sql: str) -> list[tuple[object, ...]]:
        return [tuple(r) for r in db_session.execute(text(sql)).all()]

    # Approved documents post stock and journal rows.
    assert count("SELECT count(*) FROM led_journal_entries") > 0
    assert count("SELECT count(*) FROM led_stock_movements") > 0
    assert count("SELECT count(*) FROM plat_approval_requests WHERE document_type = 'demo_document'") == 0

    users = dict(
        rows(
            "SELECT u.email, string_agg(r.code, ',') FROM plat_users u JOIN plat_user_roles ur ON ur.user_id = u.id "
            "JOIN plat_roles r ON r.id = ur.role_id GROUP BY u.email"
        )
    )
    assert users == {
        "director@example.test": "director",
        "anita@example.test": "accountant",
        "suresh@example.test": "manager",
        "vikas@example.test": "yard_staff",
        "ganesh@example.test": "yard_staff",
    }
    scopes = rows(
        "SELECT u.email, l.code FROM inv_user_locations ul JOIN plat_users u ON u.id = ul.user_id "
        "JOIN inv_locations l ON l.id = ul.location_id ORDER BY 1"
    )
    assert scopes == [("ganesh@example.test", "WAGHOLI"), ("vikas@example.test", "CHAKAN")]
    assert count("SELECT count(*) FROM inv_locations") == 3
    assert all(gstin_problem(str(g)) is None for (g,) in rows("SELECT gstin FROM pty_party_gstins"))

    # History.
    assert count("SELECT count(*) FROM pur_orders") == 8
    assert count("SELECT count(*) FROM pur_orders WHERE status = 'closed'") == 1
    assert count("SELECT count(*) FROM pur_orders WHERE status = 'cancelled'") == 1
    assert count("SELECT count(*) FROM pur_orders WHERE status = 'confirmed'") == 4
    assert count("SELECT count(*) FROM log_trips") == 14
    assert count("SELECT count(*) FROM log_trips WHERE kind = 'transfer'") == 1
    assert count("SELECT count(*) FROM pur_goods_receipts WHERE status = 'approved'") == 11
    assert count("SELECT count(*) FROM pur_goods_receipts WHERE status = 'rejected'") == 1
    returned = (
        "SELECT count(*) FROM plat_approval_requests WHERE document_type = 'goods_receipt' AND status = 'returned'"
    )
    assert count(returned) == 1
    claims = rows("SELECT party_kind, count(*) FROM pur_claims GROUP BY 1 ORDER BY 1")
    assert claims == [("supplier", 2), ("transporter", 1)]
    assert count("SELECT count(*) FROM pur_claims WHERE status = 'partly_written_off'") == 1
    assert count("SELECT count(*) FROM pur_bills") == 6
    assert count("SELECT count(*) FROM pur_bills WHERE status = 'draft'") == 1
    assert count("SELECT count(*) FROM pur_bills WHERE status = 'approved'") == 4
    assert count("SELECT count(*) FROM pur_bills WHERE igst > 0") == 2
    assert count("SELECT count(*) FROM pur_bill_lines WHERE difference <> 0") >= 1
    assert count("SELECT count(*) FROM inv_transfers WHERE status = 'approved'") == 2
    assert count("SELECT count(*) FROM inv_adjustments WHERE status = 'approved' AND reason_kind = 'breakage'") == 1

    # Open items for the video.
    open_orders = rows(
        "SELECT o.number, s.legal_name, l.code FROM pur_orders o JOIN pty_parties s ON s.id = o.supplier_party_id "
        "JOIN inv_locations l ON l.id = o.location_id WHERE o.status = 'approved'"
    )
    assert len(open_orders) == 1 and open_orders[0][1:] == ("Mulshi Aerated Concrete Pvt Ltd", "CHAKAN")
    open_trips = rows(
        "SELECT t.id, t.dispatch_date, t.vehicle_number, t.driver_name, "
        "(SELECT count(*) FROM log_trip_lines x WHERE x.trip_id = t.id), "
        "(SELECT count(*) FROM log_trip_charges c WHERE c.trip_id = t.id AND c.basis = 'per_kg' "
        "AND c.charge_kind = 'freight'), "
        "(SELECT count(*) FROM pur_goods_receipts g WHERE g.trip_id = t.id) "
        "FROM log_trips t WHERE t.status = 'open' AND t.kind = 'purchase'"
    )
    assert len(open_trips) == 1
    _, dispatched, vehicle, driver, line_count, freight, receipts = open_trips[0]
    assert dispatched == business_today()
    assert vehicle and driver and line_count == 2 and freight == 1 and receipts == 0
    kinds = rows(
        "SELECT DISTINCT v.kind FROM pur_order_lines ol JOIN pur_orders o ON o.id = ol.order_id "
        "JOIN cat_variants v ON v.id = ol.variant_id WHERE o.status = 'approved' ORDER BY 1"
    )
    assert kinds == [("aac",), ("bjm",)]

    pending = rows("SELECT document_type, submitted_by FROM plat_approval_requests WHERE status = 'pending'")
    assert sorted(str(t) for t, _ in pending) == [
        "claim_write_off",
        "purchase_order",
        "stock_adjustment",
        "stock_transfer",
        "supplier_bill",
    ]
    assert len({u for _, u in pending}) >= 4
    flag = rows("SELECT flag FROM plat_approval_requests WHERE status = 'pending' AND document_type = 'supplier_bill'")
    assert flag == [("rate_difference",)]
    assert count("SELECT count(*) FROM plat_approval_requests WHERE submitted_at > now()") == 0
