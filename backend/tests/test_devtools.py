"""Local development tools: the sign-in without Clerk, and the demo data."""

from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.db import get_session
from app.devtools import demo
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
