"""Shared set-up for approval tests: a ledger world, the test voucher API, and two users."""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import date
from typing import Any

from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.config import business_today
from app.modules.platform import CurrentUser
from tests import voucher_doc
from tests.fixtures import add_user
from tests.ledger_setup import LedgerWorld, build_world

VOUCHERS = "/api/v1/test-vouchers"
APPROVALS = "/api/v1/approvals"
DAY = date(2026, 5, 10)


@dataclass
class ApprovalWorld:
    client: TestClient
    world: LedgerWorld
    director: CurrentUser
    clerk: CurrentUser
    act_as: Callable[[CurrentUser], None]

    def voucher(self, amount: str = "18000.00", *, recent: bool = False, **extra: Any) -> dict[str, Any]:
        """Create and submit a voucher as the clerk. `recent`: dated today, not back-dated. Return the voucher."""
        self.act_as(self.clerk)
        day = business_today() if recent else DAY
        body = {"voucher_date": day.isoformat(), "amount": amount, **extra}
        created = self.client.post(VOUCHERS, json=body)
        assert created.status_code == 201, created.text
        submitted = self.client.post(f"{VOUCHERS}/{created.json()['id']}/submit")
        assert submitted.status_code == 200, submitted.text
        return submitted.json()  # type: ignore[no-any-return]

    def request_id(self, voucher: dict[str, Any]) -> int:
        self.act_as(self.director)
        rows = self.client.get(APPROVALS, params={"document_type": "test_voucher"}).json()
        return next(r["id"] for r in rows if r["document_id"] == voucher["id"])


def build_approval_world(client: TestClient, session: Session, act_as: Callable[[CurrentUser], None]) -> ApprovalWorld:
    world = build_world(session)
    voucher_doc.Store.reset(world)
    voucher_doc.mount(client.app)  # type: ignore[arg-type]
    session.execute(
        text(
            "INSERT INTO plat_role_permissions (role_id, code) "
            "SELECT id, :code FROM plat_roles WHERE code = 'accountant'"
        ),
        {"code": voucher_doc.CREATE},
    )
    clerk = add_user(session, "clerk", roles=("accountant",))
    return ApprovalWorld(client, world, world.user, clerk, act_as)
