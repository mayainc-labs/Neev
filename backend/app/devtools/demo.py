"""Demo data for a local database: `uv run python -m app.cli seed-demo <email>`.

It is for local development and demonstration only. The app registers the `demo_document` type
only when APP_ENV is "local". The demo accounts (code DEMO-...) are not a chart of accounts: the CA
gives the real accounts (rule 9). A demo document posts its amount to DEMO-STOCK and DEMO-SUPPLIERS.
"""

from dataclasses import dataclass
from datetime import timedelta
from decimal import Decimal
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import business_today, get_settings
from app.core.errors import BusinessRuleError
from app.core.money import money
from app.core.tenancy import current_org
from app.modules.accounting.service import create_account
from app.modules.catalog.service import (
    create_brand,
    create_mark,
    create_product,
    create_variant,
    list_qualities,
)
from app.modules.inventory.service import create_location
from app.modules.logistics.schemas import TripChargeIn, TripIn, TripLineIn
from app.modules.logistics.service import create_trip
from app.modules.parties.models import PartyGstin
from app.modules.parties.service import add_gstin, create_party, create_vehicle
from app.modules.platform import (
    CurrentUser,
    Decision,
    DocumentState,
    DocumentType,
    latest_request,
    register_approval_handler,
    register_document_types,
)
from app.modules.platform.approvals import approve
from app.modules.platform.models import Company, Role, User, UserRole
from app.modules.platform.organizations import ensure_membership
from app.modules.platform.service import add_gst_registration, create_financial_year, save_company
from app.modules.purchasing.bill_schemas import BillIn, BillLineIn
from app.modules.purchasing.bills import create_bill, submit_bill
from app.modules.purchasing.receipt_schemas import ReceiptIn, ReceiptLineIn
from app.modules.purchasing.receipts import create_receipt, submit_receipt
from app.modules.purchasing.schemas import OrderIn, OrderLineIn
from app.modules.purchasing.service import create_order, submit_order
from app.posting import JournalLineIn, LotIn, PostingBatch, StockMovementIn, post, register_source_types

TYPE = "demo_document"
# A valid GSTIN of a supplier in another state (the check character is correct).
SUPPLIER_GSTIN = "29AAGCB7383J1Z4"


class DemoHandler:
    """A demo document is its approval request: the request holds the amount and the stock line."""

    def _request(self, session: Session, document_id: int) -> Any:
        request = latest_request(session, TYPE, document_id)
        if request is None:
            raise BusinessRuleError("not_found", f"Demo document {document_id} does not exist")
        return request

    def validate(self, session: Session, document_id: int) -> DocumentState:
        request = self._request(session, document_id)
        return DocumentState(request.amount, request.flag)

    def post(self, session: Session, document_id: int, approver: CurrentUser) -> None:
        request = self._request(session, document_id)
        stock = request.summary.get("demo_stock", {})
        movements = []
        if stock:
            movements.append(
                StockMovementIn(
                    stock["variant_id"],
                    stock["location_id"],
                    Decimal(stock["quantity"]),
                    request.amount,
                    new_lot=LotIn(request.document_date, request.party_id),
                )
            )
        batch = PostingBatch(
            TYPE,
            document_id,
            journal_lines=[
                JournalLineIn("DEMO-STOCK", debit=request.amount, memo=request.number),
                JournalLineIn("DEMO-SUPPLIERS", credit=request.amount, party_id=request.party_id, memo=request.number),
            ],
            stock_movements=movements,
        )
        post(session, batch, posting_date=request.document_date, posted_by=approver.id, memo=request.number)

    def on_decision(self, session: Session, document_id: int, decision: Decision, reason: str) -> None:
        return None


def register() -> None:
    """Called by create_app and by the CLI, only when APP_ENV is local."""
    if get_settings().app_env != "local":
        return
    register_document_types({TYPE: DocumentType("Demo documents", "DEMO")})
    register_source_types(TYPE)
    register_approval_handler(TYPE, DemoHandler())


def _user(session: Session, email: str, name: str, role: str) -> CurrentUser:
    user = session.scalar(select(User).where(User.email == email))
    if user is None:
        user = User(clerk_user_id=f"dev_{email}", email=email, full_name=name, status="active")
        session.add(user)
        session.flush()
    user.status = "active"
    role_row = session.scalar(select(Role).where(Role.code == role))
    assert role_row is not None
    if session.get(UserRole, (user.id, role_row.id)) is None:
        session.add(UserRole(user_id=user.id, role_id=role_row.id))
    session.flush()
    org_id = current_org(session)
    assert org_id is not None, "set the organisation first"
    ensure_membership(session, org_id, user.id).status = "active"
    session.flush()
    return CurrentUser(user.id, user.clerk_user_id, user.email, user.full_name, org_id)


@dataclass
class _Cast:
    """The people and master data that the demo documents use."""

    director: CurrentUser
    clerk: CurrentUser
    yard_user: CurrentUser
    yard_id: int
    gst_id: int
    supplier_id: int
    brick_supplier_id: int
    transporter_id: int
    aac_id: int
    bjm_id: int
    brick_id: int


def _approve(session: Session, director: CurrentUser, document_type: str, document_id: int, reason: str = "") -> None:
    request = latest_request(session, document_type, document_id)
    assert request is not None
    approve(session, director, request.id, override_reason=reason, has_permission=lambda _code: True)


def _trip(session: Session, c: _Cast, lines: list[tuple[int, str]], freight: str, days: int = 0) -> Any:
    """An open purchase trip with one freight charge. The server works out the amount."""
    data = TripIn(
        kind="purchase",
        transporter_party_id=c.transporter_id,
        vehicle_number="MH14CK8820",
        driver_name="Ramesh Pawar",
        dispatch_date=business_today() - timedelta(days=days),
        lines=[TripLineIn(variant_id=v, dispatched_quantity=Decimal(q)) for v, q in lines],
        charges=[
            TripChargeIn(
                charge_kind="freight", payee_party_id=c.transporter_id, basis="per_trip", rate=Decimal(freight)
            )
        ],
    )
    return create_trip(session, c.yard_user, data.model_dump())


def _receipt(session: Session, c: _Cast, trip: Any, order_lines: list[Any], accepted: list[str], claim: bool) -> Any:
    lines = []
    for n, (trip_line, order_line) in enumerate(zip(trip.lines, order_lines, strict=True)):
        lines.append(
            ReceiptLineIn(
                trip_line_id=trip_line.id,
                order_line_id=order_line.id,
                qty_accepted=Decimal(accepted[n]),
                claim_party="supplier" if claim and n == 0 else None,
            )
        )
    data = ReceiptIn(trip_id=trip.id, receipt_date=business_today(), lines=lines)
    return create_receipt(session, c.yard_user, data.model_dump())


def _seed_purchasing(session: Session, c: _Cast) -> int:
    """Phase 2 documents, made by the real services. Returns the number of documents in the queue."""
    today = business_today()
    order_date = today - timedelta(days=3)
    # 1. An approved order: AAC and BJM from the AAC supplier, to the first yard.
    order = create_order(
        session,
        c.clerk,
        OrderIn(
            supplier_party_id=c.supplier_id,
            order_date=order_date,
            expected_date=today + timedelta(days=7),
            destination_kind="yard",
            location_id=c.yard_id,
            notes="Monthly AAC and BJM supply",
            lines=[
                OrderLineIn(
                    variant_id=c.aac_id,
                    quantity=Decimal("10000"),
                    rate=Decimal("80"),
                    freight_inclusion="separate",
                    unloading_inclusion="separate",
                    other_inclusion="not_applicable",
                ),
                OrderLineIn(variant_id=c.bjm_id, quantity=Decimal("120"), rate=Decimal("340")),
            ],
        ).model_dump(),
    )
    submit_order(session, c.clerk, order.id)
    _approve(session, c.director, "purchase_order", order.id)
    aac_line, bjm_line = order.lines

    # 2. An approved receipt with an abnormal loss on the AAC line. It makes a claim.
    lost = _trip(session, c, [(c.aac_id, "4000"), (c.bjm_id, "20")], "5000", days=2)
    grn = _receipt(session, c, lost, [aac_line, bjm_line], ["3880", "20"], claim=True)
    submit_receipt(session, c.yard_user, grn.id)
    _approve(session, c.director, "goods_receipt", grn.id, "Short load. Claim made on the supplier")

    # 3. An approved supplier bill for that receipt. The GST values are typed, as a user would.
    lines = [
        BillLineIn(kind="goods", receipt_line_id=x.id, quantity=x.base_quantity, bill_rate=x.rate)
        for x in grn.lines
        if x.base_quantity is not None and x.rate is not None
    ]
    taxable = sum((money(x.quantity * x.bill_rate) for x in lines if x.quantity and x.bill_rate), Decimal(0))
    igst = money(taxable * Decimal("0.05"))
    supplier_gstin = session.scalar(select(PartyGstin.id).where(PartyGstin.gstin == SUPPLIER_GSTIN))
    bill = create_bill(
        session,
        c.clerk,
        BillIn(
            supplier_party_id=c.supplier_id,
            supplier_gstin_id=supplier_gstin,
            company_gst_registration_id=c.gst_id,
            supplier_document_kind="gst_invoice",
            supplier_bill_number="SAB/2627/0412",
            supplier_bill_date=today - timedelta(days=1),
            igst=igst,
            bill_total=taxable + igst,
            lines=lines,
        ).model_dump(),
    )
    submit_bill(session, c.clerk, bill.id)
    _approve(session, c.director, "supplier_bill", bill.id, "Checked against the supplier invoice")

    # 4. An open trip that waits for its receipt (the phone flow starts here).
    _trip(session, c, [(c.aac_id, "2000"), (c.bjm_id, "30")], "4500")

    # 5. A second open trip with a draft receipt.
    drafted = _trip(session, c, [(c.aac_id, "1000"), (c.bjm_id, "50")], "3800")
    _receipt(session, c, drafted, [aac_line, bjm_line], ["1000", "50"], claim=False)

    # 6. A pending order for bricks. It waits in the approval queue.
    pending = create_order(
        session,
        c.clerk,
        OrderIn(
            supplier_party_id=c.brick_supplier_id,
            order_date=today,
            expected_date=today + timedelta(days=5),
            destination_kind="yard",
            location_id=c.yard_id,
            lines=[OrderLineIn(variant_id=c.brick_id, quantity=Decimal("20000"), rate=Decimal("7"))],
        ).model_dump(),
    )
    submit_order(session, c.clerk, pending.id)
    return 1


def seed(session: Session, director_email: str) -> str:
    if not get_settings().allows_provisional_posting:
        return "seed-demo needs APP_ENV=local or demo, and PROVISIONAL_POSTING_ENABLED=true."
    if session.scalar(select(Company)) is not None:
        return "The company exists already. seed-demo runs only on an empty database (make db-reset)."
    register()
    director = _user(session, director_email, "Director (demo)", "director")
    clerk = _user(session, "anita.demo@example.test", "Anita S.", "accountant")
    yard = _user(session, "vikas.demo@example.test", "Vikas M.", "yard_staff")

    save_company(
        session,
        director,
        {"legal_name": "Neev Khushi Pvt Ltd (demo)", "pan": "AAPFU0939F", "state_code": "27"},
    )
    today = business_today()
    start = today.year if today.month >= 4 else today.year - 1
    create_financial_year(session, director, start)
    gst = add_gst_registration(session, director, "27AAPFU0939F1ZV", "Chakan, Pune", today.replace(month=4, day=1))

    yard1 = create_location(
        session, director, {"code": "CHAKAN", "name": "Yard 1, Chakan", "kind": "yard", "gst_registration_id": gst.id}
    )
    create_location(session, director, {"code": "WAGHOLI", "name": "Yard 2, Wagholi", "kind": "yard"})
    create_location(session, director, {"code": "TRANSIT", "name": "In transit", "kind": "in_transit"})

    sunrise = create_party(session, director, {"legal_name": "Sunrise AAC Blocks", "kinds": ["supplier"]})
    add_gstin(session, director, sunrise.id, SUPPLIER_GSTIN, "Bengaluru")
    bhatta = create_party(
        session, director, {"legal_name": "Shree Ganesh Bhatta", "kinds": ["supplier"], "phone": "98220 00001"}
    )
    sai = create_party(session, director, {"legal_name": "Sai Roadlines", "kinds": ["transporter"]})
    create_party(
        session,
        director,
        {"legal_name": "Patil Constructions", "kinds": ["customer"], "credit_limit": "500000", "payment_term_days": 30},
    )
    create_party(session, director, {"legal_name": "Kale Infra LLP", "kinds": ["customer"]})
    create_vehicle(
        session, director, {"registration_number": "MH14 CK 8820", "owner_party_id": sai.id, "capacity_kg": "16000"}
    )

    brick = create_product(
        session, director, {"kind": "brick", "name": "Red brick", "hsn_code": "6901", "base_unit": "piece"}
    )
    aac = create_product(
        session, director, {"kind": "aac", "name": "AAC block", "hsn_code": "6810", "base_unit": "piece"}
    )
    bjm = create_product(session, director, {"kind": "bjm", "name": "BJM", "hsn_code": "3214", "base_unit": "bag"})
    mark = create_mark(session, director, "Ganesh", bhatta.id)
    q1 = list_qualities(session)[0]
    magic = create_brand(session, director, "Sunrise")
    brick_1n = create_variant(
        session,
        director,
        {
            "product_id": brick.id,
            "brick_mark_id": mark.id,
            "brick_quality_id": q1.id,
            "standard_weight_kg": "3.2",
            "loss_tolerance_pct": "2",
        },
    )
    aac_600 = create_variant(
        session,
        director,
        {
            "product_id": aac.id,
            "brand_id": magic.id,
            "length_mm": 600,
            "width_mm": 200,
            "height_mm": 150,
            "standard_weight_kg": "11.5",
            "loss_tolerance_pct": "1",
        },
    )
    bjm_40 = create_variant(
        session,
        director,
        {
            "product_id": bjm.id,
            "brand_id": magic.id,
            "kg_per_bag": "40",
            "standard_weight_kg": "40",
            "loss_tolerance_pct": "0.5",
        },
    )

    assets = create_account(
        session, director, {"code": "DEMO-ASSETS", "name": "Demo assets", "type": "asset", "is_posting": False}
    )
    liabs = create_account(
        session, director, {"code": "DEMO-LIABS", "name": "Demo liabilities", "type": "liability", "is_posting": False}
    )
    expenses = create_account(
        session, director, {"code": "DEMO-EXPENSES", "name": "Demo expenses", "type": "expense", "is_posting": False}
    )
    income = create_account(
        session, director, {"code": "DEMO-INCOME", "name": "Demo income", "type": "income", "is_posting": False}
    )
    create_account(
        session,
        director,
        {"code": "DEMO-STOCK", "name": "Demo stock", "type": "asset", "is_posting": True, "parent_id": assets.id},
    )
    create_account(
        session,
        director,
        {"code": "DEMO-CLAIMS", "name": "Demo claims", "type": "asset", "is_posting": True, "parent_id": assets.id},
    )
    create_account(
        session,
        director,
        {
            "code": "DEMO-GST-SUSPENSE",
            "name": "Demo GST suspense",
            "type": "asset",
            "is_posting": True,
            "parent_id": assets.id,
        },
    )
    create_account(
        session,
        director,
        {"code": "DEMO-GRNI", "name": "Demo GRNI", "type": "liability", "is_posting": True, "parent_id": liabs.id},
    )
    create_account(
        session,
        director,
        {
            "code": "DEMO-OTHER-PAYABLES",
            "name": "Demo other payables",
            "type": "liability",
            "is_posting": True,
            "parent_id": liabs.id,
        },
    )
    create_account(
        session,
        director,
        {
            "code": "DEMO-LOSS",
            "name": "Demo stock loss",
            "type": "expense",
            "is_posting": True,
            "parent_id": expenses.id,
        },
    )
    for code, name in (("DEMO-ROUND-OFF", "Demo bill round off"),):
        create_account(
            session,
            director,
            {"code": code, "name": name, "type": "expense", "is_posting": True, "parent_id": expenses.id},
        )
    create_account(
        session,
        director,
        {
            "code": "DEMO-STOCK-DIFF",
            "name": "Demo stock excess",
            "type": "income",
            "is_posting": True,
            "parent_id": income.id,
        },
    )
    create_account(
        session,
        director,
        {
            "code": "DEMO-SUPPLIERS",
            "name": "Demo suppliers",
            "type": "liability",
            "is_posting": True,
            "parent_id": liabs.id,
        },
    )

    session.commit()
    session.expire_all()  # the services below read the master data fresh, as an API call does
    documents = _seed_purchasing(
        session,
        _Cast(
            director, clerk, yard, yard1.id, gst.id, sunrise.id, bhatta.id, sai.id, aac_600.id, bjm_40.id, brick_1n.id
        ),
    )
    session.commit()
    return f"Demo data is ready. Director: {director_email}. {documents} documents wait in the approval queue."
