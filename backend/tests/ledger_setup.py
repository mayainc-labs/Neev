"""A small test world for ledger tests: a year, test accounts, a location, a variant, a supplier.

The accounts are test accounts only (code T-...). They are not a chart of accounts (rule 9).
"""

from dataclasses import dataclass
from typing import Any

from sqlalchemy.orm import Session

from app.core.config import business_today
from app.modules.accounting.service import create_account
from app.modules.catalog.service import create_brand, create_product, create_variant
from app.modules.inventory.service import create_location
from app.modules.parties.service import create_party
from app.modules.platform import CurrentUser
from app.modules.platform.service import create_financial_year, save_company
from tests.fixtures import add_user


@dataclass
class LedgerWorld:
    user: CurrentUser
    year_id: int
    period_ids: list[int]
    location_id: int
    variant_id: int
    supplier_id: int


def build_world(session: Session) -> LedgerWorld:
    user = add_user(session, "poster", roles=("director",))
    save_company(session, user, {"legal_name": "Test Co", "pan": "AAPFU0939F", "state_code": "27"})
    year = create_financial_year(session, user, 2026)
    today = business_today()  # tests that need a recent date (back-date rule) use today
    today_start = today.year if today.month >= 4 else today.year - 1
    if today_start != 2026:
        create_financial_year(session, user, today_start)
    groups: dict[str, Any] = {}
    for code, kind in (("T-ASSETS", "asset"), ("T-LIABS", "liability"), ("T-EXPS", "expense")):
        groups[kind] = create_account(session, user, {"code": code, "name": code, "type": kind, "is_posting": False})
    for code, kind in (("T-INV", "asset"), ("T-CASH", "asset"), ("T-SUP", "liability"), ("T-FRT", "expense")):
        create_account(
            session,
            user,
            {"code": code, "name": code, "type": kind, "is_posting": True, "parent_id": groups[kind].id},
        )
    location = create_location(session, user, {"code": "Y1", "name": "Yard 1", "kind": "yard"})
    product = create_product(session, user, {"kind": "aac", "name": "AAC", "hsn_code": "6810", "base_unit": "piece"})
    brand = create_brand(session, user, "TestBrand")
    variant = create_variant(
        session,
        user,
        {
            "product_id": product.id,
            "brand_id": brand.id,
            "length_mm": 600,
            "width_mm": 200,
            "height_mm": 150,
            "standard_weight_kg": "11.5",
        },
    )
    supplier = create_party(session, user, {"legal_name": "Test Supplier", "kinds": ["supplier"]})
    return LedgerWorld(user, year.id, [p.id for p in year.periods], location.id, variant.id, supplier.id)
