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
from app.modules.platform.approvals import bulk_approve
from app.modules.platform.models import User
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


def test_seed_demo_fills_the_queue_and_documents_post(dev_settings: None, db_session: Session) -> None:
    message = demo.seed(db_session, DEV)
    assert "Demo data is ready" in message
    assert "exists already" in demo.seed(db_session, DEV)
    director = db_session.query(User).filter_by(email=DEV).one()
    pending = db_session.execute(text("SELECT id, flag FROM plat_approval_requests WHERE status = 'pending'")).all()
    assert len(pending) == 5
    from app.modules.platform import CurrentUser

    user = CurrentUser(director.id, director.clerk_user_id, director.email, director.full_name)
    results = bulk_approve(db_session, user, [p.id for p in pending], has_permission=lambda _c: True)
    assert [r.result for r in results].count("posted") == 4  # the flagged one needs an override reason
    stock = db_session.scalar(text("SELECT sum(quantity) FROM led_stock_movements"))
    assert stock is not None and stock > 0
