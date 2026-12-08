"""Exact decimal helpers. Never use float for money or quantity."""

from decimal import ROUND_HALF_UP, Decimal
from typing import Final

MONEY_PLACES: Final = Decimal("0.01")
QTY_PLACES: Final = Decimal("0.0001")
RATE_PLACES: Final = Decimal("0.0001")


def to_decimal(value: Decimal | int | str) -> Decimal:
    """Convert to Decimal. A float is refused, because it is not exact."""
    if isinstance(value, float):
        raise TypeError("float is not permitted for money or quantity; use Decimal or str")
    return Decimal(value)


def money(value: Decimal | int | str) -> Decimal:
    """Round to 2 decimal places (paise), half up."""
    return to_decimal(value).quantize(MONEY_PLACES, rounding=ROUND_HALF_UP)


def qty(value: Decimal | int | str) -> Decimal:
    """Round a quantity to 4 decimal places, half up."""
    return to_decimal(value).quantize(QTY_PLACES, rounding=ROUND_HALF_UP)


def rate(value: Decimal | int | str) -> Decimal:
    """Round a rate or a unit cost to 4 decimal places, half up."""
    return to_decimal(value).quantize(RATE_PLACES, rounding=ROUND_HALF_UP)
