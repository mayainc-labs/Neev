"""Create a repeatable BricksPrime sample history in an empty local database."""

from datetime import date
from decimal import Decimal

from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from app.core.config import business_today, get_settings
from app.devtools import showcase
from app.modules.inventory.service import create_location
from app.modules.parties.service import add_site, create_party
from app.modules.platform.models import Company, User
from app.modules.platform.permissions import user_permissions
from app.modules.purchasing.bills import submit_bill

_CUSTOMERS = (
    "Amber Heights Projects",
    "Basalt Ridge Builders",
    "Cedarline Construction",
    "Dawnfield Homes",
    "Everstone Civil Works",
    "Fortline Developers",
    "Granite Gate Estates",
    "Hillcrest Habitat",
    "Indus Arc Contractors",
    "Juniper Square Projects",
    "Keystone Habitat",
    "Lakebend Construction",
    "Maple Court Developers",
    "Northstar Site Works",
)
_NEW_SUPPLIERS = (
    "Deccan AAC Works",
    "Western Kiln Bricks",
    "Pragati Bonding Materials",
    "Nira Blocks Supply",
)
_SUPPLIES = (
    ("kaveri", "k150", "78.50", "1000", "970", "aac", True),
    ("mulshi", "m150", "81.00", "1000", "970", "aac", False),
    ("shivneri", "sh1n", "9.20", "1500", "1440", "brick", False),
    ("setu", "setu40", "336.00", "50", "50", "bjm", False),
)
_VEHICLES = ("QW4471", "RN9034", "LK2209", "JU6128")
_MINIMUM_COUNTS = {
    "pty_parties": 32,
    "pur_orders": 35,
    "log_trips": 28,
    "pur_goods_receipts": 24,
    "pur_bills": 18,
    "pur_claims": 6,
    "inv_transfers": 8,
    "inv_adjustments": 5,
}


def _counts(session: Session) -> dict[str, int]:
    # The table names come from the fixed map above. No input value enters the SQL text.
    return {
        table: int(session.execute(text(f"SELECT count(*) FROM {table}")).scalar_one())  # noqa: S608
        for table in _MINIMUM_COUNTS
    }


def _validate(session: Session, reference_date: date) -> None:
    session.flush()
    counts = _counts(session)
    if any(counts[table] < minimum for table, minimum in _MINIMUM_COUNTS.items()):
        raise ValueError("The BricksPrime sample has fewer documents than the plan requires")
    first = session.execute(text("SELECT min(order_date) FROM pur_orders")).scalar_one()
    last = session.execute(text("SELECT max(order_date) FROM pur_orders")).scalar_one()
    if first is None or last is None or (reference_date - first).days < 89 or last > reference_date:
        raise ValueError("The BricksPrime order dates do not cover the planned 90 day period")
    unbalanced = session.execute(
        text(
            "SELECT count(*) FROM (SELECT entry_id FROM led_journal_lines GROUP BY entry_id "
            "HAVING sum(debit) <> sum(credit)) AS bad"
        )
    ).scalar_one()
    if unbalanced:
        raise ValueError("A BricksPrime journal entry does not balance")
    negative_stock = session.execute(
        text(
            "SELECT count(*) FROM (SELECT variant_id, location_id FROM led_stock_movements "
            "GROUP BY variant_id, location_id HAVING sum(quantity) < 0) AS bad"
        )
    ).scalar_one()
    if negative_stock:
        raise ValueError("A BricksPrime stock balance is negative")


def _extend(ctx: showcase._Ctx) -> None:
    session = ctx.session
    create_location(
        session,
        ctx.director,
        {
            "code": "TALEGAON",
            "name": "Yard 3, Talegaon (sample)",
            "kind": "yard",
            "gst_registration_id": ctx.gst_registration_id,
        },
    )
    for index, name in enumerate(_CUSTOMERS, start=1):
        party = create_party(
            session,
            ctx.director,
            {
                "legal_name": f"{name} (sample)",
                "kinds": ["customer"],
                "credit_limit": Decimal(250000 + (index % 5) * 150000),
                "payment_term_days": (15, 30, 45)[index % 3],
                "address": f"Sample Site Road {index}, Pune, Maharashtra",
            },
        )
        add_site(
            session,
            ctx.director,
            party.id,
            {
                "name": f"{name} Site {index}",
                "address": f"Sample Site Road {index}, Pune, Maharashtra",
                "state_code": "27",
                "contact_name": f"Site contact {index}",
            },
        )
    for name in _NEW_SUPPLIERS:
        create_party(session, ctx.director, {"legal_name": f"{name} (sample)", "kinds": ["supplier"]})

    # Older orders show the long purchase cycle. The recent orders have linked deliveries.
    for index in range(15):
        supplier, variant, rate, *_ = _SUPPLIES[index % len(_SUPPLIES)]
        showcase._order(
            ctx,
            f"history-{index}",
            ctx.anita if index % 2 else ctx.suresh,
            supplier,
            89 - index * 5,
            ctx.chakan if index % 3 else ctx.wagholi,
            [(variant, "1500" if variant != "setu40" else "80", rate)],
            expected_in_days=14,
            notes=f"Sample order from week {index + 1}. Supplier plans the next load.",
        )

    for index in range(12):
        supplier, variant, rate, dispatched, accepted_on_claim, kind, interstate = _SUPPLIES[index % 4]
        key = f"delivery-{index}"
        quantity = "3000" if kind == "aac" else "5000" if kind == "brick" else "150"
        showcase._order(
            ctx,
            key,
            ctx.anita,
            supplier,
            8 - index % 4,
            ctx.chakan,
            [(variant, quantity, rate)],
            expected_in_days=10,
            notes="A scheduled BricksPrime yard replenishment (sample).",
        )
        vehicle = _VEHICLES[index % len(_VEHICLES)]
        trip = showcase._trip(
            ctx,
            ctx.vikas,
            2 - index % 2,
            vehicle,
            [(variant, dispatched)],
            [
                showcase._freight(
                    ctx, "bhairavnath" if index % 2 == 0 else "jagdamba", "4200", description="Sample yard load"
                )
            ],
            notes="Supplier load checked against the order (sample).",
        )
        has_claim = index in (0, 1, 2)
        accepted = accepted_on_claim if has_claim else dispatched
        receipt = showcase._receive(
            ctx,
            ctx.vikas,
            trip,
            1 - index % 2,
            [(variant, key, accepted)],
            "Short quantity counted with the driver. A supplier claim is required." if has_claim else "",
            claim={variant: "supplier"} if has_claim else None,
            notes="Sample goods receipt. The yard counted each item.",
        )
        bill = showcase._bill(
            ctx,
            ctx.anita,
            supplier,
            f"BP-SAMPLE-{index + 1:04d}",
            1 - index % 2,
            0,
            [(receipt.lines[0], accepted, rate)],
            interstate=interstate,
        )
        submit_bill(session, ctx.anita, bill.id)
        showcase._approve(
            session,
            ctx.director,
            "supplier_bill",
            bill.id,
            "The sample invoice number and receipt line were checked.",
        )

    for index in range(2):
        supplier, variant, _, dispatched, *_ = _SUPPLIES[index]
        showcase._trip(
            ctx,
            ctx.vikas,
            0,
            _VEHICLES[index],
            [(variant, dispatched)],
            [showcase._freight(ctx, "bhairavnath", "3900")],
            notes=f"Open BricksPrime load {index + 1} (sample).",
        )

    for index, (variant, quantity) in enumerate(
        (("m150", "40"), ("k150", "30"), ("mul40", "5"), ("ml1n", "100"), ("sh1n", "100"))
    ):
        showcase._transfer(
            ctx,
            ctx.vikas,
            0,
            [(variant, quantity)],
            f"Sample replenishment {index + 1} for the Wagholi yard.",
            approve_it=True,
        )
    for index, (variant, quantity) in enumerate((("m150", "-2"), ("ml1n", "-5"), ("sh1n", "-4"))):
        showcase._adjustment(
            ctx,
            ctx.vikas,
            0,
            ctx.chakan,
            "breakage",
            variant,
            quantity,
            f"Sample count correction {index + 1}. Damaged units were counted.",
            approve_it=True,
        )
    _validate(session, ctx.today)


def seed(session: Session, director_email: str, reference_date: date | None = None) -> str:
    settings = get_settings()
    if settings.app_env != "local" or not settings.provisional_posting_enabled:
        return "BricksPrime sample data needs APP_ENV=local and PROVISIONAL_POSTING_ENABLED=true."
    if session.scalar(select(Company)) is not None:
        return "The company exists already. BricksPrime sample data needs an empty business database."
    users = list(session.scalars(select(User).where(func.lower(User.email) == director_email.lower())))
    if len(users) != 1 or users[0].status != "active" or "*" not in user_permissions(session, users[0].id):
        return "The director must be an active ERP user before the sample data is added."
    profile = showcase.ShowcaseProfile(
        legal_name="BricksPrime Building Materials Pvt Ltd (sample)",
        trade_name="BricksPrime Sample",
        pan="AABCB4321P",
        address="Sample Yard Road, Chakan, Pune, Maharashtra 410501",
        reference_date=reference_date or business_today(),
        preserve_director_name=True,
    )
    result = showcase.seed(session, director_email, profile=profile, extend=_extend)
    summary = ", ".join(f"{table}={count}" for table, count in _counts(session).items())
    linked = result.replace("Showcase data is ready.", "Linked records are ready.")
    return f"BricksPrime sample data is ready. {summary}. {linked}"
