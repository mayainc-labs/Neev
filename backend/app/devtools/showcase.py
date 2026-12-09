"""Showcase data for a sample-data database: `uv run python -m app.cli seed-showcase <email>`.

It makes a made-up building-material supplier near Pune, with about five weeks of Phase 2 history.
Every document goes through the real services, as a user would make it. The data is for demos and
videos only. It runs with APP_ENV=local or demo and only on an empty database.

The provisional demo rules post approved documents to demo accounts. The fake `demo_document`
type is not registered. The GST amounts on supplier bills are typed values.

The seed makes one transaction. When it fails, nothing is saved.
"""

from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

import app.posting  # noqa: F401  (loads the ledger tables that transfer lines point to; nothing posts)
from app.core.config import business_today, get_settings
from app.core.gstin import gstin_check_char
from app.core.money import money
from app.core.tenancy import current_org
from app.modules.accounting import create_account
from app.modules.catalog.service import create_brand, create_mark, create_product, create_variant, list_qualities
from app.modules.inventory.documents import (
    create_adjustment,
    create_transfer,
    submit_adjustment,
    submit_transfer,
)
from app.modules.inventory.schemas import AdjustmentIn, AdjustmentLineIn, TransferIn, TransferLineIn
from app.modules.inventory.service import create_location, set_user_locations
from app.modules.logistics.schemas import TripChargeIn, TripIn, TripLineIn
from app.modules.logistics.service import cancel_trip, create_trip
from app.modules.parties.service import add_gstin, add_site, create_driver, create_party, create_vehicle
from app.modules.platform import CurrentUser, latest_request
from app.modules.platform.approvals import approve, return_or_reject
from app.modules.platform.models import Company, Role, User, UserRole
from app.modules.platform.organizations import ensure_membership
from app.modules.platform.service import add_gst_registration, create_financial_year, save_company
from app.modules.purchasing.bill_schemas import BillIn, BillLineIn
from app.modules.purchasing.bills import create_bill, submit_bill
from app.modules.purchasing.claims import create_write_off
from app.modules.purchasing.models import Claim, GoodsReceipt, GoodsReceiptLine, PurchaseOrder, PurchaseOrderLine
from app.modules.purchasing.receipt_schemas import LineCostIn, ManualShareIn, ReceiptIn, ReceiptLineIn
from app.modules.purchasing.receipts import create_receipt, submit_receipt, update_receipt
from app.modules.purchasing.schemas import OrderIn, OrderLineIn
from app.modules.purchasing.service import cancel_order, close_order, confirm_order, create_order, submit_order

D = Decimal

# GST percent that the supplier bills show (typed values, see the module text).
GST_PERCENT = {"aac": D("5"), "brick": D("5"), "bjm": D("18")}


@dataclass(frozen=True)
class ShowcaseProfile:
    legal_name: str = "Sahyadri Build Mart Pvt Ltd"
    trade_name: str = "Sahyadri Build Mart"
    pan: str = "AABCS6174M"
    address: str = "Gat No. 431, Chakan-Talegaon Road, Chakan, Pune 410501"
    reference_date: date | None = None
    preserve_director_name: bool = False


def _gstin(state: str, pan: str) -> str:
    """A GSTIN with the correct check character: state, PAN, entity 1, Z, check."""
    body = f"{state}{pan}1Z"
    return body + gstin_check_char(body)


@dataclass
class _Ctx:
    """The people, master data, and helpers that the history steps use."""

    session: Session
    today: date
    director: CurrentUser
    anita: CurrentUser
    suresh: CurrentUser
    vikas: CurrentUser
    ganesh: CurrentUser
    chakan: int
    wagholi: int
    gst_registration_id: int
    party: dict[str, int] = field(default_factory=dict)
    gstin: dict[str, int] = field(default_factory=dict)
    variant: dict[str, int] = field(default_factory=dict)
    kind_of: dict[int, str] = field(default_factory=dict)
    vehicle: dict[str, int] = field(default_factory=dict)
    driver: dict[str, tuple[int, str]] = field(default_factory=dict)
    # Order line ids: (order key, variant key) to id.
    order_line: dict[tuple[str, str], int] = field(default_factory=dict)
    orders: dict[str, int] = field(default_factory=dict)

    def day(self, days_ago: int) -> date:
        return self.today - timedelta(days=days_ago)


def _user(session: Session, email: str, name: str, role: str, *, preserve_name: bool = False) -> CurrentUser:
    user = session.scalar(select(User).where(User.email == email))
    if user is None:
        user = User(clerk_user_id=f"dev_{email}", email=email, full_name=name, status="active")
        session.add(user)
        session.flush()
    if not preserve_name or not user.full_name:
        user.full_name = name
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


def _approve(session: Session, director: CurrentUser, document_type: str, document_id: int, reason: str = "") -> None:
    request = latest_request(session, document_type, document_id)
    assert request is not None
    approve(session, director, request.id, override_reason=reason, has_permission=lambda _code: True)


def _decide(
    session: Session, director: CurrentUser, document_type: str, document_id: int, decision: str, reason: str
) -> None:
    request = latest_request(session, document_type, document_id)
    assert request is not None
    assert decision in ("returned", "rejected")
    return_or_reject(session, director, request.id, decision, reason)  # type: ignore[arg-type]


# --- Master data ----------------------------------------------------------------------------


def _master_data(session: Session, director: CurrentUser, ctx_args: dict[str, Any]) -> _Ctx:
    ctx = _Ctx(session=session, director=director, **ctx_args)

    def party(key: str, data: dict[str, Any], gstin_state: str | None = None, city: str = "") -> None:
        row = create_party(session, director, data)
        ctx.party[key] = row.id
        if gstin_state:
            gstin = add_gstin(session, director, row.id, _gstin(gstin_state, data["pan"]), data.get("address", ""))
            ctx.gstin[key] = gstin.id

    # Suppliers. One AAC plant is in Karnataka (state 29), so its bills carry IGST.
    party(
        "kaveri",
        {
            "legal_name": "Kaveri Aerated Blocks Pvt Ltd",
            "kinds": ["supplier"],
            "pan": "AABCK5287F",
            "phone": "98450 31276",
            "email": "dispatch@kaveri-aac.example.test",
            "address": "Plot 41, KIADB Industrial Area, Belagavi, Karnataka 590008",
            "payment_term_days": 15,
        },
        "29",
    )
    party(
        "mulshi",
        {
            "legal_name": "Mulshi Aerated Concrete Pvt Ltd",
            "kinds": ["supplier"],
            "pan": "AAFCM3951D",
            "phone": "98812 64035",
            "email": "orders@mulshi-aac.example.test",
            "address": "Gat No. 212, Pirangut-Mulshi Road, Mulshi, Pune 412108",
            "payment_term_days": 15,
        },
        "27",
    )
    party(
        "shivneri",
        {
            "legal_name": "Shivneri Bhatta",
            "kinds": ["supplier"],
            "pan": "AKTPP7410R",
            "phone": "98233 70518",
            "address": "Gat No. 88, Shirur, Pune 412210",
            "payment_term_days": 7,
        },
        "27",
    )
    party(
        "malhar",
        {
            "legal_name": "Jai Malhar Bhatta",
            "kinds": ["supplier"],
            "pan": "BDLPJ3629H",
            "phone": "98604 22917",
            "address": "Jejuri Road, Purandar, Pune 412303",
            "payment_term_days": 7,
        },
    )
    party(
        "setu",
        {
            "legal_name": "Setu Bonding Products Pvt Ltd",
            "kinds": ["supplier"],
            "pan": "AAHCS8426J",
            "phone": "98900 45128",
            "email": "sales@setu-bonding.example.test",
            "address": "Plot D-27, MIDC Bhosari, Pune 411026",
            "payment_term_days": 30,
        },
        "27",
    )
    # Transporters and the labour contractor.
    party(
        "bhairavnath",
        {
            "legal_name": "Bhairavnath Roadlines",
            "kinds": ["transporter"],
            "pan": "AAGFB6038C",
            "phone": "98220 81465",
            "address": "Transport Nagar, Nigdi, Pune 411044",
        },
    )
    party(
        "jagdamba",
        {
            "legal_name": "Jagdamba Transport Co.",
            "kinds": ["transporter"],
            "pan": "AAEFJ2954Q",
            "phone": "98500 17342",
            "address": "Talawade Road, Chikhli, Pimpri-Chinchwad 411062",
        },
    )
    party(
        "gawade",
        {
            "legal_name": "Gawade Labour Services",
            "kinds": ["labour_contractor"],
            "pan": "BQRPG5120D",
            "phone": "98901 63380",
            "address": "Nanekarwadi, Chakan, Pune 410501",
        },
    )

    vehicles = [
        ("QW4471", "MH12 QW 4471", "bhairavnath", "16000", "Dattatray Shinde", "98221 40712", "MH12 20120034518"),
        ("LK2209", "MH14 LK 2209", "bhairavnath", "10000", "Bapu Gaikwad", "98814 55203", "MH14 20080071264"),
        ("RN9034", "MH12 RN 9034", "jagdamba", "18000", "Sanjay Bhosale", "98509 31877", "MH12 20150026089"),
        ("JU6128", "MH14 JU 6128", "jagdamba", "12000", "Ramesh Lokhande", "98906 72418", "MH14 20110058342"),
    ]
    for key, number, owner, capacity, driver_name, phone, licence in vehicles:
        vehicle = create_vehicle(
            session,
            director,
            {"registration_number": number, "owner_party_id": ctx.party[owner], "capacity_kg": D(capacity)},
        )
        ctx.vehicle[key] = vehicle.id
        driver = create_driver(session, director, {"name": driver_name, "phone": phone, "licence_number": licence})
        ctx.driver[key] = (driver.id, driver_name)

    # Customers: builders and contractors with sites and credit limits.
    customers = [
        (
            "Kasturi Developers LLP",
            "AAKFK4430L",
            "98225 51840",
            "1500000",
            45,
            True,
            ("Kasturi Heights, Hinjewadi Phase 3", "Survey 112, Maan Road, Hinjewadi, Pune 411057", "Mahesh Thorat"),
        ),
        (
            "Mohite Constructions",
            "AMXPM2285B",
            "98604 71193",
            "800000",
            30,
            False,
            ("Mohite Residency, Wakad", "Near Kaspate Wasti, Wakad, Pune 411057", "Prakash Mohite"),
        ),
        (
            "Tanaji Infra Projects Pvt Ltd",
            "AAECT7762N",
            "98907 24056",
            "2000000",
            45,
            True,
            ("Tanaji Enclave, Talegaon", "Gat 305, Talegaon Dabhade, Pune 410507", "Vishal Gaikwad"),
        ),
        (
            "Raut & Sons Contractors",
            "AFVFR9014E",
            "98500 38621",
            "250000",
            15,
            False,
            ("Raut Bungalow, Chikhli", "Sane Chowk, Chikhli, Pimpri-Chinchwad 411062", "Sachin Raut"),
        ),
        (
            "Aadinath Builders",
            "AAJFA3376C",
            "98810 66274",
            "1000000",
            30,
            True,
            ("Aadinath Park, Moshi", "Sector 4, Moshi, Pune 412105", "Nitin Kamble"),
        ),
        (
            "Varad Realty Pvt Ltd",
            "AAHCV6651K",
            "98222 49035",
            "1200000",
            30,
            True,
            ("Varad Greens, Ravet", "Ravet-Kiwale Road, Ravet, Pune 412101", "Amol Jagtap"),
        ),
    ]
    for name, pan, phone, limit, days, with_gstin, (site, address, contact) in customers:
        row = create_party(
            session,
            director,
            {
                "legal_name": name,
                "kinds": ["customer"],
                "pan": pan,
                "phone": phone,
                "credit_limit": D(limit),
                "payment_term_days": days,
                "address": address,
            },
        )
        if with_gstin:
            add_gstin(session, director, row.id, _gstin("27", pan), address)
        add_site(
            session,
            director,
            row.id,
            {
                "name": site,
                "address": address,
                "state_code": "27",
                "contact_name": contact,
                "contact_phone": phone,
            },
        )

    # Catalog: three AAC sizes, red bricks of two marks in 1N and 2N, and BJM bags.
    brick = create_product(
        session, director, {"kind": "brick", "name": "Red brick", "hsn_code": "6901", "base_unit": "piece"}
    )
    aac = create_product(
        session, director, {"kind": "aac", "name": "AAC block", "hsn_code": "6810", "base_unit": "piece"}
    )
    bjm = create_product(session, director, {"kind": "bjm", "name": "BJM", "hsn_code": "3214", "base_unit": "bag"})
    brand_kaveri = create_brand(session, director, "Kaveri")
    brand_mulshi = create_brand(session, director, "Mulshi")
    brand_setu = create_brand(session, director, "Setu")
    mark_shivneri = create_mark(session, director, "Shivneri", ctx.party["shivneri"])
    mark_malhar = create_mark(session, director, "Malhar", ctx.party["malhar"])
    qualities = {q.code: q.id for q in list_qualities(session)}

    def add(key: str, kind: str, data: dict[str, Any]) -> None:
        variant = create_variant(session, director, data)
        ctx.variant[key] = variant.id
        ctx.kind_of[variant.id] = kind

    aac_sizes = {"100": (100, "7.2"), "150": (150, "10.8"), "200": (200, "14.4")}  # 600x200 face, density 600 kg/m3
    for brand_key, brand, sizes in (
        ("m", brand_mulshi, ("100", "150", "200")),
        ("k", brand_kaveri, ("100", "150")),
    ):
        for size in sizes:
            height, weight = aac_sizes[size]
            add(
                f"{brand_key}{size}",
                "aac",
                {
                    "product_id": aac.id,
                    "brand_id": brand.id,
                    "length_mm": 600,
                    "width_mm": 200,
                    "height_mm": height,
                    "standard_weight_kg": weight,
                    "loss_tolerance_pct": "1",
                },
            )
    for key, mark, quality, sized in (
        ("sh1n", mark_shivneri, "1N", True),
        ("sh2n", mark_shivneri, "2N", False),
        ("ml1n", mark_malhar, "1N", False),
        ("ml2n", mark_malhar, "2N", False),
    ):
        data: dict[str, Any] = {
            "product_id": brick.id,
            "brick_mark_id": mark.id,
            "brick_quality_id": qualities[quality],
            "standard_weight_kg": "3.1",
            "loss_tolerance_pct": "2",
        }
        if sized:
            data.update({"length_mm": 230, "width_mm": 110, "height_mm": 75})
        add(key, "brick", data)
    for key, brand in (("setu40", brand_setu), ("mul40", brand_mulshi)):
        add(
            key,
            "bjm",
            {
                "product_id": bjm.id,
                "brand_id": brand.id,
                "kg_per_bag": "40",
                "standard_weight_kg": "40",
                "loss_tolerance_pct": "0.5",
            },
        )
    return ctx


# --- Purchase orders ------------------------------------------------------------------------


def _order(
    ctx: _Ctx,
    key: str,
    creator: CurrentUser,
    supplier: str,
    days_ago: int,
    yard: int,
    lines: list[tuple[str, str, str]],
    *,
    expected_in_days: int = 10,
    notes: str = "",
    approve_it: bool = True,
) -> PurchaseOrder:
    """Make an order, submit it, and (by default) let the director approve it."""
    order_date = ctx.day(days_ago)
    order_lines = []
    for variant_key, quantity, rate in lines:
        is_aac = ctx.kind_of[ctx.variant[variant_key]] == "aac"
        order_lines.append(
            OrderLineIn(
                variant_id=ctx.variant[variant_key],
                quantity=D(quantity),
                rate=D(rate),
                freight_inclusion="separate" if is_aac else None,
                unloading_inclusion="separate" if is_aac else None,
                other_inclusion="not_applicable" if is_aac else None,
            )
        )
    data = OrderIn(
        supplier_party_id=ctx.party[supplier],
        order_date=order_date,
        expected_date=order_date + timedelta(days=expected_in_days),
        destination_kind="yard",
        location_id=yard,
        notes=notes,
        lines=order_lines,
    )
    order = create_order(ctx.session, creator, data.model_dump())
    submit_order(ctx.session, creator, order.id)
    if approve_it:
        _approve(ctx.session, ctx.director, "purchase_order", order.id)
    ctx.orders[key] = order.id
    for (variant_key, _, _), line in zip(lines, order.lines, strict=True):
        ctx.order_line[(key, variant_key)] = line.id
    return order


def _seed_orders(ctx: _Ctx) -> None:
    s = ctx.session
    _order(
        ctx, "po1", ctx.anita, "kaveri", 34, ctx.chakan,
        [("k150", "3000", "78.50"), ("k100", "2000", "54.00")],
        expected_in_days=14, notes="First lot from Belagavi. Plant gives dispatch in 4 to 5 days.",
    )  # fmt: skip
    confirm_order(s, ctx.anita, ctx.orders["po1"], "KAB/SO/26-27/0382", ctx.day(33))
    _order(
        ctx, "po2", ctx.suresh, "mulshi", 30, ctx.chakan,
        [("m150", "3000", "81.00"), ("m200", "1000", "108.00"), ("mul40", "100", "345.00")],
        expected_in_days=21, notes="Monthly AAC and BJM supply. Plant sends in lots of 1 truck.",
    )  # fmt: skip
    confirm_order(s, ctx.suresh, ctx.orders["po2"], "MAC/SO/2611", ctx.day(29))
    _order(
        ctx, "po3", ctx.anita, "shivneri", 28, ctx.wagholi,
        [("sh1n", "20000", "9.20"), ("sh2n", "10000", "7.80")],
        expected_in_days=25, notes="Bricks for the Wagholi yard. 1N for walls, 2N for filling.",
    )  # fmt: skip
    confirm_order(s, ctx.anita, ctx.orders["po3"], "SBH/118", ctx.day(27))
    _order(
        ctx, "po4", ctx.suresh, "malhar", 25, ctx.chakan,
        [("ml1n", "15000", "8.60"), ("ml2n", "8000", "7.40")],
        expected_in_days=20, notes="Trial order to the second kiln.",
    )  # fmt: skip
    confirm_order(s, ctx.suresh, ctx.orders["po4"], "JMB/0457", ctx.day(24))
    _order(
        ctx, "po5", ctx.anita, "setu", 21, ctx.chakan,
        [("setu40", "600", "336.00")],
        expected_in_days=14, notes="BJM 40 kg bags for the AAC customers.",
    )  # fmt: skip
    confirm_order(s, ctx.anita, ctx.orders["po5"], "SBP/26-27/SO/1045", ctx.day(20))
    _order(
        ctx, "po6", ctx.suresh, "mulshi", 14, ctx.chakan,
        [("m100", "2000", "55.50")],
        expected_in_days=10, notes="100 mm blocks for partition walls.",
    )  # fmt: skip
    cancel_order(s, ctx.suresh, ctx.orders["po6"], "Entered twice by mistake. Cancelled before the supplier confirmed.")
    # The order that the video acts on: approved, nothing received yet.
    _order(
        ctx, "po8", ctx.anita, "mulshi", 3, ctx.chakan,
        [("m150", "2000", "82.00"), ("mul40", "150", "348.00")],
        expected_in_days=3, notes="Urgent. Site demand for AAC and BJM at Hinjewadi.",
    )  # fmt: skip


# --- Trips and receipts ---------------------------------------------------------------------


def _trip(
    ctx: _Ctx,
    creator: CurrentUser,
    days_ago: int,
    vehicle: str,
    lines: list[tuple[str, str]],
    charges: list[TripChargeIn],
    *,
    kind: str = "purchase",
    eway: str = "",
    notes: str = "",
) -> Any:
    dispatch = ctx.day(days_ago)
    vehicle_row = ctx.vehicle[vehicle]
    driver_id, driver_name = ctx.driver[vehicle]
    owner = {"QW4471": "bhairavnath", "LK2209": "bhairavnath", "RN9034": "jagdamba", "JU6128": "jagdamba"}[vehicle]
    data = TripIn(
        kind=kind,  # type: ignore[arg-type]
        transporter_party_id=ctx.party[owner],
        vehicle_id=vehicle_row,
        driver_id=driver_id,
        driver_name=driver_name,
        dispatch_date=dispatch,
        eway_bill_number=eway,
        eway_bill_valid_until=dispatch + timedelta(days=3) if eway else None,
        notes=notes,
        lines=[TripLineIn(variant_id=ctx.variant[v], dispatched_quantity=D(q)) for v, q in lines],
        charges=charges,
    )
    return create_trip(ctx.session, creator, data.model_dump())


def _freight(
    ctx: _Ctx,
    owner: str,
    rate: str,
    method: str = "weight",
    *,
    basis: str = "per_trip",
    reason: str = "",
    description: str = "",
) -> TripChargeIn:
    return TripChargeIn(
        charge_kind="freight",
        payee_party_id=ctx.party[owner],
        basis=basis,  # type: ignore[arg-type]
        rate=D(rate),
        allocation_method=method,  # type: ignore[arg-type]
        allocation_reason=reason,
        description=description,
    )


def _unloading(ctx: _Ctx, rate: str, basis: str = "per_unit", method: str = "quantity") -> TripChargeIn:
    return TripChargeIn(
        charge_kind="unloading_labour",
        payee_party_id=ctx.party["gawade"],
        basis=basis,  # type: ignore[arg-type]
        rate=D(rate),
        allocation_method=method,  # type: ignore[arg-type]
        description="Unloading at the yard",
    )


def _receipt_data(
    ctx: _Ctx,
    trip: Any,
    days_ago: int,
    lines: list[tuple[str, str, str]],
    *,
    damaged: dict[str, str] | None = None,
    claim: dict[str, str] | None = None,
    costs: dict[str, list[LineCostIn]] | None = None,
    shares: list[ManualShareIn] | None = None,
    document: tuple[str, str, date] | None = None,
    notes: str = "",
) -> dict[str, Any]:
    """The input of a receipt. `lines` has (variant key, order key, accepted quantity) in trip line order."""
    receipt_lines = []
    for trip_line, (variant_key, order_key, accepted) in zip(trip.lines, lines, strict=True):
        receipt_lines.append(
            ReceiptLineIn(
                trip_line_id=trip_line.id,
                order_line_id=ctx.order_line[(order_key, variant_key)],
                qty_accepted=D(accepted),
                qty_damaged=D((damaged or {}).get(variant_key, "0")),
                claim_party=(claim or {}).get(variant_key),  # type: ignore[arg-type]
                costs=(costs or {}).get(variant_key, []),
            )
        )
    kind, number, doc_date = document or ("none", "", None)
    return ReceiptIn(
        trip_id=trip.id,
        receipt_date=ctx.day(days_ago),
        supplier_document_kind=kind,  # type: ignore[arg-type]
        supplier_document_number=number,
        supplier_document_date=doc_date,
        notes=notes,
        lines=receipt_lines,
        manual_shares=shares or [],
    ).model_dump()


def _receive(
    ctx: _Ctx, creator: CurrentUser, trip: Any, days_ago: int, lines: list[tuple[str, str, str]], reason: str = "",
    **options: Any,
) -> GoodsReceipt:  # fmt: skip
    """Make a receipt, submit it, and let the director approve it. The reason is for a warning flag."""
    receipt = create_receipt(ctx.session, creator, _receipt_data(ctx, trip, days_ago, lines, **options))
    submit_receipt(ctx.session, creator, receipt.id)
    _approve(ctx.session, ctx.director, "goods_receipt", receipt.id, reason)
    return receipt


@dataclass
class _Receipts:
    by_key: dict[str, GoodsReceipt] = field(default_factory=dict)


def _seed_receiving(ctx: _Ctx) -> _Receipts:
    s = ctx.session
    done = _Receipts()
    checked = "Checked against the supplier challan and the weighbridge slip."

    # d31: first Kaveri truck.
    t = _trip(
        ctx, ctx.vikas, 31, "QW4471", [("k150", "1000"), ("k100", "600")],
        [_freight(ctx, "bhairavnath", "9000", description="Belagavi to Chakan"), _unloading(ctx, "1.25")],
        eway="271084420963",
    )  # fmt: skip
    done.by_key["ra"] = _receive(
        ctx, ctx.vikas, t, 30, [("k150", "po1", "1000"), ("k100", "po1", "600")], checked,
        document=("gst_invoice", "KAB/26-27/2291", ctx.day(31)),
    )  # fmt: skip

    # d27: first Mulshi truck.
    t = _trip(
        ctx, ctx.vikas, 27, "RN9034", [("m150", "900"), ("m200", "400")],
        [_freight(ctx, "jagdamba", "5500", "value", description="Mulshi to Chakan"), _unloading(ctx, "1.50")],
        eway="271084477105",
    )  # fmt: skip
    done.by_key["rb"] = _receive(
        ctx, ctx.vikas, t, 26, [("m150", "po2", "900"), ("m200", "po2", "400")], checked,
        document=("gst_invoice", "MAC/INV/4417", ctx.day(27)),
    )  # fmt: skip

    # d26: second Kaveri truck. It comes short: abnormal loss, claim on the supplier.
    t = _trip(
        ctx, ctx.vikas, 26, "LK2209", [("k150", "800")],
        [_freight(ctx, "bhairavnath", "7500", description="Belagavi to Chakan")],
        eway="271084481552",
    )  # fmt: skip
    done.by_key["rc"] = _receive(
        ctx, ctx.vikas, t, 25, [("k150", "po1", "772")],
        "Short load confirmed by a count at unloading. Claim raised on the supplier.",
        claim={"k150": "supplier"},
        document=("gst_invoice", "KAB/26-27/2467", ctx.day(26)),
        notes="28 blocks short. 8 are normal loss, 20 go to the claim.",
    )  # fmt: skip

    # d24: Shivneri bricks to Wagholi. Breakage in transit: claim on the transporter.
    t = _trip(
        ctx, ctx.ganesh, 24, "QW4471", [("sh1n", "5000")],
        [_freight(ctx, "bhairavnath", "3800", description="Shirur to Wagholi"), _unloading(ctx, "0.35")],
    )  # fmt: skip
    done.by_key["rd"] = _receive(
        ctx, ctx.ganesh, t, 23, [("sh1n", "po3", "4880")],
        "Breakage in transit, counted at the Wagholi yard. Claim raised on the transporter.",
        damaged={"sh1n": "20"}, claim={"sh1n": "transporter"},
        notes="Driver took a bad road near Kesnand. 20 bricks broken, 100 more lost in the stack.",
    )  # fmt: skip

    # d21: Malhar bricks. The yard rejects the load, the trip is cancelled.
    t = _trip(
        ctx, ctx.vikas, 21, "RN9034", [("ml1n", "5000")], [_freight(ctx, "jagdamba", "4500")],
    )  # fmt: skip
    rejected = create_receipt(
        s, ctx.vikas,
        _receipt_data(
            ctx, t, 20, [("ml1n", "po4", "3400")], damaged={"ml1n": "1600"}, claim={"ml1n": "supplier"},
            notes="Many bricks are cracked and overburnt.",
        ),
    )  # fmt: skip
    submit_receipt(s, ctx.vikas, rejected.id)
    _decide(
        s, ctx.director, "goods_receipt", rejected.id, "rejected",
        "Load is cracked and overburnt. Send the truck back and ask the bhatta for a fresh load.",
    )  # fmt: skip
    cancel_trip(s, ctx.vikas, t.id, "Load rejected at the yard and sent back to the bhatta.")
    done.by_key["re"] = rejected

    # d20: second Mulshi truck with 6 blocks of excess.
    t = _trip(
        ctx, ctx.vikas, 20, "JU6128", [("m150", "800"), ("mul40", "80")], [_freight(ctx, "jagdamba", "6000")],
        eway="271084498316",
    )  # fmt: skip
    done.by_key["rf"] = _receive(
        ctx, ctx.vikas, t, 19, [("m150", "po2", "806"), ("mul40", "po2", "80")],
        "Supplier loaded 6 blocks more than the challan. Accepted, and the plant is told.",
        document=("gst_invoice", "MAC/INV/4562", ctx.day(20)),
    )  # fmt: skip

    # d18: replacement bricks from Malhar. The director returns the receipt, the yard fixes it.
    t = _trip(
        ctx, ctx.vikas, 18, "QW4471", [("ml1n", "5000")], [_freight(ctx, "bhairavnath", "4500")],
    )  # fmt: skip
    fixed = create_receipt(s, ctx.vikas, _receipt_data(ctx, t, 17, [("ml1n", "po4", "4950")]))
    submit_receipt(s, ctx.vikas, fixed.id)
    _decide(
        s, ctx.director, "goods_receipt", fixed.id, "returned",
        "The unloading labour cost is missing. Add it and submit again.",
    )  # fmt: skip
    update_receipt(
        s, ctx.vikas, fixed.id,
        _receipt_data(
            ctx, t, 17, [("ml1n", "po4", "4950")],
            costs={
                "ml1n": [
                    LineCostIn(
                        kind="unloading_labour", payee_party_id=ctx.party["gawade"], amount=D("1750"),
                        description="Unloading 5,000 bricks",
                    )
                ]
            },
            notes="Unloading cost added after the return.",
        ),
    )  # fmt: skip
    submit_receipt(s, ctx.vikas, fixed.id)
    _approve(s, ctx.director, "goods_receipt", fixed.id, checked)
    done.by_key["rg"] = fixed

    # d17: Shivneri truck with two items. The freight is split by hand.
    freight = _freight(
        ctx,
        "jagdamba",
        "4200",
        "manual",
        reason="Rate agreed for each item at loading.",
        description="Shirur to Wagholi",
    )
    t = _trip(ctx, ctx.ganesh, 17, "RN9034", [("sh1n", "4000"), ("sh2n", "1500")], [freight])
    charge = t.charges[0]
    shares = [
        ManualShareIn(trip_charge_id=charge.id, trip_line_id=t.lines[0].id, amount=D("3000")),
        ManualShareIn(trip_charge_id=charge.id, trip_line_id=t.lines[1].id, amount=D("1200")),
    ]
    done.by_key["rh"] = _receive(
        ctx, ctx.ganesh, t, 16, [("sh1n", "po3", "4000"), ("sh2n", "po3", "1480")], checked, shares=shares,
    )  # fmt: skip

    # d15: Setu BJM. Torn bags: claim on the supplier.
    t = _trip(
        ctx, ctx.vikas, 15, "JU6128", [("setu40", "200")], [_freight(ctx, "jagdamba", "4000", "quantity")],
        eway="271084512740",
    )  # fmt: skip
    done.by_key["ri"] = _receive(
        ctx, ctx.vikas, t, 14, [("setu40", "po5", "195")],
        "Torn bags counted with the driver. Claim raised on the supplier.",
        claim={"setu40": "supplier"},
        document=("gst_invoice", "SBP/2627/0391", ctx.day(15)),
    )  # fmt: skip

    # d12: a transfer truck (the transfer document is made later), and the third Malhar truck.
    _trip(
        ctx, ctx.vikas, 12, "JU6128", [("m150", "400"), ("mul40", "40")],
        [_freight(ctx, "jagdamba", "3500", description="Chakan to Wagholi")],
        kind="transfer", notes="Stock for the Wagholi counter.",
    )  # fmt: skip
    t = _trip(
        ctx, ctx.vikas, 12, "LK2209", [("ml2n", "3000")], [_freight(ctx, "bhairavnath", "3800")],
    )  # fmt: skip
    done.by_key["rk"] = _receive(ctx, ctx.vikas, t, 11, [("ml2n", "po4", "3000")], checked)

    # d9: Shivneri 2N to Wagholi.
    t = _trip(ctx, ctx.ganesh, 9, "LK2209", [("sh2n", "3000")], [_freight(ctx, "bhairavnath", "3500")])
    done.by_key["rl"] = _receive(ctx, ctx.ganesh, t, 8, [("sh2n", "po3", "3000")], checked)

    # d7: third Mulshi truck. It is recent, so it needs no override.
    t = _trip(
        ctx, ctx.vikas, 7, "JU6128", [("m150", "700"), ("m200", "300")],
        [_freight(ctx, "jagdamba", "5800", "quantity"), _unloading(ctx, "1.50")],
        eway="271084530194",
    )  # fmt: skip
    done.by_key["rm"] = _receive(ctx, ctx.vikas, t, 6, [("m150", "po2", "700"), ("m200", "po2", "300")])
    return done


# --- Supplier bills -------------------------------------------------------------------------


def _bill(
    ctx: _Ctx,
    creator: CurrentUser,
    supplier: str,
    supplier_bill_number: str,
    supplier_bill_days_ago: int,
    bill_days_ago: int,
    lines: list[tuple[GoodsReceiptLine, str, str]],
    *,
    interstate: bool = False,
) -> Any:
    """A bill with GST typed as the supplier invoice shows it. `lines` has (GRN line, quantity, bill rate)."""
    bill_lines = [
        BillLineIn(kind="goods", receipt_line_id=line.id, quantity=D(quantity), bill_rate=D(rate))
        for line, quantity, rate in lines
    ]
    taxable = sum((money(D(q) * D(r)) for _, q, r in lines), D(0))
    tax = sum((money(D(q) * D(r)) * GST_PERCENT[ctx.kind_of[line.variant_id]] / 100 for line, q, r in lines), D(0))
    half = money(tax / 2)
    cgst, sgst, igst = (D(0), D(0), money(tax)) if interstate else (half, half, D(0))
    exact = taxable + cgst + sgst + igst
    total = exact.quantize(D("1"), rounding=ROUND_HALF_UP)
    data = BillIn(
        supplier_party_id=ctx.party[supplier],
        supplier_gstin_id=ctx.gstin[supplier],
        company_gst_registration_id=ctx.gst_registration_id,
        supplier_document_kind="gst_invoice",
        supplier_bill_number=supplier_bill_number,
        supplier_bill_date=ctx.day(supplier_bill_days_ago),
        bill_date=ctx.day(bill_days_ago),
        place_of_supply_state="27",
        cgst=cgst,
        sgst=sgst,
        igst=igst,
        round_off=total - exact,
        bill_total=total,
        lines=bill_lines,
    )
    return create_bill(ctx.session, creator, data.model_dump())


def _seed_bills(ctx: _Ctx, r: _Receipts) -> tuple[Any, Any]:
    """Return the draft bill and the pending bill (the pending bill has a rate warning)."""
    s = ctx.session
    ra, rb, rc, rd, rf, ri = (r.by_key[k] for k in ("ra", "rb", "rc", "rd", "rf", "ri"))

    bill = _bill(
        ctx, ctx.anita, "kaveri", "KAB/26-27/2291", 31, 28,
        [(ra.lines[0], "1000", "78.50"), (ra.lines[1], "600", "54.00")], interstate=True,
    )  # fmt: skip
    submit_bill(s, ctx.anita, bill.id)
    _approve(s, ctx.director, "supplier_bill", bill.id)

    # Use the receipt rate for an approved demo bill.
    bill = _bill(
        ctx, ctx.anita, "mulshi", "MAC/INV/4417", 27, 24,
        [(rb.lines[0], "900", "81.00"), (rb.lines[1], "400", "108.00")],
    )  # fmt: skip
    submit_bill(s, ctx.anita, bill.id)
    _approve(s, ctx.director, "supplier_bill", bill.id)

    bill = _bill(
        ctx, ctx.anita, "mulshi", "MAC/INV/4562", 20, 17,
        [(rf.lines[0], "806", "81.00"), (rf.lines[1], "80", "345.00")],
    )  # fmt: skip
    submit_bill(s, ctx.anita, bill.id)
    _approve(s, ctx.director, "supplier_bill", bill.id)

    bill = _bill(ctx, ctx.anita, "setu", "SBP/2627/0391", 15, 12, [(ri.lines[0], "200", "336.00")])
    submit_bill(s, ctx.anita, bill.id)
    _approve(s, ctx.director, "supplier_bill", bill.id)

    # A draft bill: the short Kaveri load. The accountant has not sent it yet.
    draft = _bill(
        ctx, ctx.anita, "kaveri", "KAB/26-27/2467", 26, 3, [(rc.lines[0], "800", "78.50")], interstate=True
    )  # fmt: skip

    # A pending bill with a warning: the bhatta asks 9.50, the order says 9.20.
    pending = _bill(ctx, ctx.anita, "shivneri", "SBH/0198", 22, 1, [(rd.lines[0], "5000", "9.50")])
    submit_bill(s, ctx.anita, pending.id)
    return draft, pending


# --- Claims, transfers, adjustments ---------------------------------------------------------


def _claim_of(ctx: _Ctx, receipt: GoodsReceipt) -> Claim:
    claim = ctx.session.scalar(select(Claim).where(Claim.receipt_id == receipt.id))
    assert claim is not None
    return claim


def _seed_claims(ctx: _Ctx, r: _Receipts) -> Any:
    """One claim partly written off (approved). One write-off waits for approval; return it."""
    s = ctx.session
    claim = _claim_of(ctx, r.by_key["rc"])
    part = (claim.amount * D("0.4") / 50).to_integral_value(rounding="ROUND_DOWN") * 50
    write_off = create_write_off(
        s, ctx.anita, claim.id, D(part),
        "Plant agreed a credit for most of the short load. The rest is written off as small breakage.",
    )  # fmt: skip
    _approve(s, ctx.director, "claim_write_off", write_off.id, "Credit agreed with the plant. Small balance.")
    claim = _claim_of(ctx, r.by_key["ri"])
    return create_write_off(
        s, ctx.suresh, claim.id, claim.amount,
        "Setu will not give credit for the torn bags. Value is small, so write it off.",
    )  # fmt: skip


def _transfer(
    ctx: _Ctx, creator: CurrentUser, days_ago: int, lines: list[tuple[str, str]], reason: str, *, approve_it: bool,
    override: str = "",
) -> Any:  # fmt: skip
    data = TransferIn(
        transfer_date=ctx.day(days_ago),
        from_location_id=ctx.chakan,
        to_location_id=ctx.wagholi,
        reason=reason,
        lines=[TransferLineIn(variant_id=ctx.variant[v], quantity=D(q)) for v, q in lines],
    )
    transfer = create_transfer(ctx.session, creator, data.model_dump())
    submit_transfer(ctx.session, creator, transfer.id)
    if approve_it:
        _approve(ctx.session, ctx.director, "stock_transfer", transfer.id, override)
    return transfer


def _adjustment(
    ctx: _Ctx, creator: CurrentUser, days_ago: int, yard: int, kind: str, variant: str, quantity: str, reason: str,
    *, approve_it: bool,
) -> Any:  # fmt: skip
    data = AdjustmentIn(
        adjustment_date=ctx.day(days_ago),
        location_id=yard,
        reason_kind=kind,  # type: ignore[arg-type]
        reason=reason,
        lines=[AdjustmentLineIn(variant_id=ctx.variant[variant], quantity=D(quantity))],
    )
    adjustment = create_adjustment(ctx.session, creator, data.model_dump())
    submit_adjustment(ctx.session, creator, adjustment.id)
    if approve_it:
        _approve(ctx.session, ctx.director, "stock_adjustment", adjustment.id)
    return adjustment


# --- Entry point ----------------------------------------------------------------------------


def seed(
    session: Session,
    director_email: str,
    *,
    profile: ShowcaseProfile | None = None,
    extend: Callable[[_Ctx], None] | None = None,
) -> str:
    if not get_settings().allows_provisional_posting:
        return "seed-showcase needs APP_ENV=local or demo, and PROVISIONAL_POSTING_ENABLED=true."
    if session.scalar(select(Company)) is not None:
        return "The company exists already. seed-showcase runs only on an empty database (make db-reset)."

    profile = profile or ShowcaseProfile()
    today = profile.reference_date or business_today()
    director = _user(
        session, director_email, "Rajesh Kulkarni", "director", preserve_name=profile.preserve_director_name
    )
    anita = _user(session, "anita@example.test", "Anita Deshpande", "accountant")
    suresh = _user(session, "suresh@example.test", "Suresh Patil", "manager")
    vikas = _user(session, "vikas@example.test", "Vikas More", "yard_staff")
    ganesh = _user(session, "ganesh@example.test", "Ganesh Jadhav", "yard_staff")

    save_company(
        session,
        director,
        {
            "legal_name": profile.legal_name,
            "trade_name": profile.trade_name,
            "pan": profile.pan,
            "state_code": "27",
            "address": profile.address,
        },
    )
    # Create the financial years that the profile can use.
    first_day = 89 if extend is not None else 40
    starts = {d.year if d.month >= 4 else d.year - 1 for d in (today, today - timedelta(days=first_day))}
    for start in sorted(starts):
        create_financial_year(session, director, start)
    gst = add_gst_registration(session, director, _gstin("27", profile.pan), "Chakan, Pune", date(min(starts), 4, 1))

    chakan = create_location(
        session, director, {"code": "CHAKAN", "name": "Yard 1, Chakan", "kind": "yard", "gst_registration_id": gst.id}
    )
    wagholi = create_location(
        session, director, {"code": "WAGHOLI", "name": "Yard 2, Wagholi", "kind": "yard", "gst_registration_id": gst.id}
    )
    create_location(session, director, {"code": "TRANSIT", "name": "In transit", "kind": "in_transit"})
    groups = {
        kind: create_account(
            session, director, {"code": f"DEMO-{code}", "name": f"Demo {kind}", "type": kind, "is_posting": False}
        ).id
        for kind, code in (("asset", "ASSETS"), ("liability", "LIABS"), ("expense", "EXPS"), ("income", "INCOME"))
    }
    for code, kind in (
        ("DEMO-STOCK", "asset"),
        ("DEMO-CLAIMS", "asset"),
        ("DEMO-GST-SUSPENSE", "asset"),
        ("DEMO-GRNI", "liability"),
        ("DEMO-OTHER-PAYABLES", "liability"),
        ("DEMO-SUPPLIERS", "liability"),
        ("DEMO-LOSS", "expense"),
        ("DEMO-ROUND-OFF", "expense"),
        ("DEMO-STOCK-DIFF", "income"),
    ):
        create_account(
            session,
            director,
            {"code": code, "name": code, "type": kind, "is_posting": True, "parent_id": groups[kind]},
        )
    set_user_locations(session, director, vikas.id, [chakan.id])
    set_user_locations(session, director, ganesh.id, [wagholi.id])

    ctx = _master_data(
        session,
        director,
        {
            "today": today,
            "anita": anita,
            "suresh": suresh,
            "vikas": vikas,
            "ganesh": ganesh,
            "chakan": chakan.id,
            "wagholi": wagholi.id,
            "gst_registration_id": gst.id,
        },
    )
    session.flush()
    session.expire_all()  # the services below read the master data fresh, as an API call does

    _seed_orders(ctx)
    receipts = _seed_receiving(ctx)
    close_order(
        session, ctx.suresh, ctx.orders["po1"], "Plant stopped for maintenance. The rest of the order is not supplied."
    )
    draft_bill, pending_bill = _seed_bills(ctx, receipts)
    pending_write_off = _seed_claims(ctx, receipts)

    _transfer(
        ctx, vikas, 12, [("m150", "400"), ("mul40", "40")], "Stock for the Wagholi counter. Truck MH14 JU 6128.",
        approve_it=True, override="Transfer sheet and gate pass checked.",
    )  # fmt: skip
    _transfer(
        ctx, suresh, 5, [("ml1n", "2000")], "Bricks for the Wagholi yard orders.", approve_it=True,
    )  # fmt: skip
    _adjustment(
        ctx, vikas, 4, ctx.chakan, "breakage", "ml1n", "-120",
        "Cracked bricks found while stacking the Malhar load. Counted and removed.", approve_it=True,
    )  # fmt: skip

    # The approval queue: five pending documents of different types, from different users.
    pending_order = _order(
        ctx, "po7", suresh, "malhar", 1, ctx.chakan, [("ml2n", "10000", "7.50")],
        expected_in_days=7, notes="2N bricks for filling work at the Chakan yard.", approve_it=False,
    )  # fmt: skip
    pending_transfer = _transfer(
        ctx, vikas, 0, [("m150", "300"), ("m200", "100")], "Blocks for a customer pick-up at Wagholi.",
        approve_it=False,
    )  # fmt: skip
    pending_adjustment = _adjustment(
        ctx, ganesh, 1, ctx.wagholi, "damage", "sh1n", "-80",
        "Bricks broke while loading a tractor trolley. Broken pieces counted.", approve_it=False,
    )  # fmt: skip

    # The open items for the video.
    open_order = session.get(PurchaseOrder, ctx.orders["po8"])
    open_line_ids = [
        x.id for x in session.scalars(select(PurchaseOrderLine).where(PurchaseOrderLine.order_id == ctx.orders["po8"]))
    ]
    assert open_order is not None and open_line_ids
    open_trip = _trip(
        ctx, vikas, 0, "QW4471", [("m150", "800"), ("mul40", "100")],
        [_freight(ctx, "bhairavnath", "0.55", basis="per_kg", description="Mulshi to Chakan, by weight")],
        eway="271084552817", notes="Loaded this morning. Driver will call at the gate.",
    )  # fmt: skip

    if extend is not None:
        extend(ctx)

    session.commit()
    return (
        f"Showcase data is ready. Director: {director_email}. "
        f"Open order: {open_order.number}. Open trip: {open_trip.number}. "
        f"Draft bill: {draft_bill.number}. Pending: {pending_order.number}, {pending_bill.number}, "
        f"{pending_write_off.number}, {pending_adjustment.number}, {pending_transfer.number}."
    )
