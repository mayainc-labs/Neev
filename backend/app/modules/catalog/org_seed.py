"""The catalog start data of a new organisation: the units and the brick qualities."""

from sqlalchemy.orm import Session

from app.modules.catalog.models import BrickQuality, Unit
from app.modules.platform import register_org_seed

UNITS = {"piece": "Piece", "bag": "Bag", "cbm": "Cubic metre", "kg": "Kilogram"}
QUALITIES = ("1N", "2N", "3N")


def seed_catalog(session: Session) -> None:
    session.add_all(Unit(code=code, name=name) for code, name in UNITS.items())
    session.add_all(BrickQuality(code=code, sort_order=i) for i, code in enumerate(QUALITIES, start=1))
    session.flush()


register_org_seed("catalog.units", seed_catalog)
