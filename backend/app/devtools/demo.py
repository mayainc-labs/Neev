"""Demo data for a local database: `uv run python -m app.cli seed-demo <email>`.

It is for local development and demonstration only. The app registers the `demo_document` type
only when APP_ENV is "local". The demo accounts (code DEMO-...) are not a chart of accounts: the CA
gives the real accounts (rule 9). A demo document posts its amount to DEMO-STOCK and DEMO-SUPPLIERS.
"""

from datetime import timedelta
from decimal import Decimal
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import business_today, get_settings
from app.core.errors import BusinessRuleError
from app.modules.accounting.service import create_account
from app.modules.catalog.service import (
    create_brand,
    create_mark,
    create_product,
    create_variant,
    list_qualities,
)
from app.modules.inventory.service import create_location
from app.modules.parties.service import create_party, create_vehicle
from app.modules.platform import (
    CurrentUser,
    Decision,
    DocumentState,
    DocumentType,
    Submission,
    latest_request,
    next_number,
    register_approval_handler,
    register_document_types,
    submit_for_approval,
)
from app.modules.platform.models import Company, Role, User, UserRole
from app.modules.platform.service import add_gst_registration, create_financial_year, save_company
from app.posting import JournalLineIn, LotIn, PostingBatch, StockMovementIn, post, register_source_types

TYPE = "demo_document"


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
    return CurrentUser(user.id, user.clerk_user_id, user.email, user.full_name)


def seed(session: Session, director_email: str) -> str:
    if get_settings().app_env != "local":
        return "seed-demo runs only with APP_ENV=local."
    if session.get(Company, 1) is not None:
        return "The company exists already. seed-demo runs only on an empty database (make db-reset)."
    register()
    director = _user(session, director_email, "Director (demo)", "director")
    clerk = _user(session, "anita.demo@example.test", "Anita S.", "accountant")
    yard = _user(session, "vikas.demo@example.test", "Vikas M.", "yard_staff")

    save_company(
        session,
        director,
        {"legal_name": "BricksPrime Khushi Pvt Ltd (demo)", "pan": "AAPFU0939F", "state_code": "27"},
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
    create_variant(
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
    create_account(
        session,
        director,
        {"code": "DEMO-STOCK", "name": "Demo stock", "type": "asset", "is_posting": True, "parent_id": assets.id},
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

    documents: list[dict[str, Any]] = [
        {
            "by": yard,
            "party": sunrise,
            "amount": "312400.00",
            "days": 1,
            "variant": aac_600,
            "qty": "3880",
            "flag": "Short 120 pcs",
            "note": "Goods receipt · AAC 600x200x150",
            "facts": [["Truck", "MH14CK8820 · Sai Roadlines"], ["Declared", "4,000 pcs"], ["Accepted", "3,880 pcs"]],
        },
        {
            "by": yard,
            "party": bhatta,
            "amount": "84000.00",
            "days": 0,
            "variant": brick_1n,
            "qty": "12000",
            "note": "Goods receipt · bricks 1N",
            "facts": [["Mark", "Ganesh 1N"], ["Pieces", "12,000"]],
        },
        {
            "by": clerk,
            "party": bhatta,
            "amount": "126000.00",
            "days": 2,
            "variant": brick_1n,
            "qty": "18000",
            "note": "Goods receipt · bricks 1N",
            "facts": [["Mark", "Ganesh 1N"], ["Pieces", "18,000"]],
        },
        {
            "by": clerk,
            "party": sunrise,
            "amount": "54000.00",
            "days": 3,
            "variant": aac_600,
            "qty": "750",
            "note": "Goods receipt · AAC 600x200x150",
            "facts": [["Pieces", "750"]],
        },
        {
            "by": clerk,
            "party": sunrise,
            "amount": "9800.00",
            "days": 0,
            "variant": None,
            "qty": "0",
            "note": "Demo voucher, no stock",
            "facts": [["Note", "Accounts only"]],
        },
    ]
    for i, d in enumerate(documents, start=1):
        day = max(today - timedelta(days=d["days"]), today.replace(month=4, day=1) if today.month >= 4 else today)
        summary: dict[str, Any] = {
            "type_note": d["note"],
            "party_note": yard1.name,
            "facts": [{"label": k, "value": v} for k, v in d["facts"]],
            "lines": [{"label": d["note"], "amount": d["amount"]}],
        }
        if d["variant"] is not None:
            summary["demo_stock"] = {"variant_id": d["variant"].id, "location_id": yard1.id, "quantity": d["qty"]}
        submit_for_approval(
            session,
            d["by"],
            Submission(
                TYPE,
                i,
                next_number(session, TYPE, day),
                day,
                Decimal(d["amount"]),
                party_id=d["party"].id,
                party_name=d["party"].legal_name,
                flag=d.get("flag", ""),
                location_id=yard1.id,
                summary=summary,
            ),
        )
    session.commit()
    return (
        f"Demo data is ready. Director: {director_email}. {len(documents)} demo documents wait in the approval queue."
    )
