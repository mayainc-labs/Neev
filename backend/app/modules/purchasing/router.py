"""Purchasing API: purchase orders."""

from datetime import date
from decimal import Decimal
from typing import Annotated

from fastapi import APIRouter, Depends, Query
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

from app.core.db import get_session
from app.modules.platform import CurrentUser, IdempotencyHeader, require_permission, run_once
from app.modules.purchasing import onboarding_steps as _onboarding_steps  # noqa: F401  register the checklist steps
from app.modules.purchasing import permissions as perm
from app.modules.purchasing import receipts, service
from app.modules.purchasing.constants import DestinationKind, OrderStatus
from app.modules.purchasing.models import PurchaseOrder
from app.modules.purchasing.schemas import ConfirmIn, OpenOrderLineOut, OrderIn, OrderOut, OrderSummary, ReasonIn

router = APIRouter(prefix="/purchasing", tags=["purchasing"])

SessionDep = Annotated[Session, Depends(get_session)]
Viewer = Annotated[CurrentUser, Depends(require_permission(perm.VIEW))]
Editor = Annotated[CurrentUser, Depends(require_permission(perm.ORDERS_EDIT))]


def _name_destination(row: OrderSummary, order: PurchaseOrder, found: service.Destinations) -> None:
    row.location_name = found.locations.get(order.location_id or 0, "")
    site = found.sites.get(order.customer_site_id or 0)
    if site is not None:
        row.customer_site_name, row.customer_party_id, row.customer_name = site


def _out(session: Session, order: PurchaseOrder) -> OrderOut:
    out = OrderOut.model_validate(order)
    _name_destination(out, order, service.destinations(session, [order]))
    out.supplier_name = service.supplier_names(session, {order.supplier_party_id}).get(order.supplier_party_id, "")
    out.total_amount = service.total_amount(order)
    received = receipts.received_quantities(session, [line.id for line in order.lines])
    for line in out.lines:
        line.received_quantity = received.get(line.id, Decimal(0))
    return out


@router.get("/orders", response_model=list[OrderSummary])
def list_orders(
    user: Viewer,
    session: SessionDep,
    status: OrderStatus | None = None,
    supplier_party_id: int | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
    limit: Annotated[int, Query(ge=1, le=500)] = 200,
) -> list[OrderSummary]:
    orders = service.list_orders(session, user, status, supplier_party_id, date_from, date_to, limit)
    names = service.supplier_names(session, {o.supplier_party_id for o in orders})
    found = service.destinations(session, orders)
    result = []
    for order in orders:
        row = OrderSummary.model_validate(order)
        _name_destination(row, order, found)
        row.supplier_name = names.get(order.supplier_party_id, "")
        row.total_amount = service.total_amount(order)
        result.append(row)
    return result


@router.get("/order-lines", response_model=list[OpenOrderLineOut])
def list_order_lines(
    user: Viewer,
    session: SessionDep,
    open: bool = False,
    supplier_party_id: int | None = None,
    variant_id: int | None = None,
    destination_kind: DestinationKind | None = None,
    location_id: int | None = None,
    limit: Annotated[int, Query(ge=1, le=500)] = 200,
) -> list[OpenOrderLineOut]:
    """Lines of approved or confirmed orders (with `open=true`), for the receipt screen."""
    rows = service.list_order_lines(
        session, user, open, supplier_party_id, variant_id, destination_kind, location_id, limit
    )
    suppliers = service.supplier_names(session, {order.supplier_party_id for _, order in rows})
    variants = service.variant_names(session, {line.variant_id for line, _ in rows})
    received = receipts.received_quantities(session, [line.id for line, _ in rows])
    return [
        OpenOrderLineOut(
            id=line.id,
            line_no=line.line_no,
            order_id=order.id,
            order_number=order.number,
            supplier_party_id=order.supplier_party_id,
            supplier_name=suppliers.get(order.supplier_party_id, ""),
            destination_kind=order.destination_kind,  # type: ignore[arg-type]
            location_id=order.location_id,
            customer_site_id=order.customer_site_id,
            variant_id=line.variant_id,
            variant_name=variants.get(line.variant_id, ""),
            quantity=line.quantity,
            received_quantity=received.get(line.id, Decimal(0)),
            rate=line.rate,
            freight_inclusion=line.freight_inclusion,  # type: ignore[arg-type]
            unloading_inclusion=line.unloading_inclusion,  # type: ignore[arg-type]
            other_inclusion=line.other_inclusion,  # type: ignore[arg-type]
        )
        for line, order in rows
    ]


@router.post("/orders", response_model=OrderOut, status_code=201)
def create_order(
    body: OrderIn, user: Editor, session: SessionDep, idempotency_key: IdempotencyHeader = None
) -> OrderOut | JSONResponse:
    def create() -> OrderOut:
        return _out(session, service.create_order(session, user, body.model_dump()))

    return run_once(session, user, idempotency_key, "POST /purchasing/orders", 201, create)  # type: ignore[return-value]


@router.get("/orders/{order_id}", response_model=OrderOut)
def get_order(order_id: int, user: Viewer, session: SessionDep) -> OrderOut:
    return _out(session, service.get_order(session, order_id, user))


@router.put("/orders/{order_id}", response_model=OrderOut)
def update_order(order_id: int, body: OrderIn, user: Editor, session: SessionDep) -> OrderOut:
    order = service.update_order(session, user, order_id, body.model_dump())
    out = _out(session, order)
    session.commit()
    return out


@router.post("/orders/{order_id}/submit", response_model=OrderOut)
def submit_order(order_id: int, user: Editor, session: SessionDep) -> OrderOut:
    out = _out(session, service.submit_order(session, user, order_id))
    session.commit()
    return out


@router.post("/orders/{order_id}/confirm", response_model=OrderOut)
def confirm_order(order_id: int, body: ConfirmIn, user: Editor, session: SessionDep) -> OrderOut:
    out = _out(session, service.confirm_order(session, user, order_id, body.reference, body.confirmed_on))
    session.commit()
    return out


@router.post("/orders/{order_id}/close", response_model=OrderOut)
def close_order(order_id: int, body: ReasonIn, user: Editor, session: SessionDep) -> OrderOut:
    out = _out(session, service.close_order(session, user, order_id, body.reason))
    session.commit()
    return out


@router.post("/orders/{order_id}/cancel", response_model=OrderOut)
def cancel_order(order_id: int, body: ReasonIn, user: Editor, session: SessionDep) -> OrderOut:
    out = _out(session, service.cancel_order(session, user, order_id, body.reason))
    session.commit()
    return out


from app.modules.purchasing.bills_router import router as bills_router  # noqa: E402
from app.modules.purchasing.receipts_router import router as receipts_router  # noqa: E402

router.include_router(receipts_router)
router.include_router(bills_router)
