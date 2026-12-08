"""Build and check posting batches. `app.posting.ledger` writes them."""

from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal

from app.core.money import money, qty, rate


class UnbalancedEntryError(ValueError):
    """The total debit and the total credit of a batch are not equal."""


@dataclass(frozen=True)
class JournalLineIn:
    account_code: str
    debit: Decimal = Decimal(0)
    credit: Decimal = Decimal(0)
    party_id: int | None = None
    memo: str = ""

    def __post_init__(self) -> None:
        if self.debit < 0 or self.credit < 0:
            raise ValueError("debit and credit must not be negative")
        if (self.debit == 0) == (self.credit == 0):
            raise ValueError("a journal line must have a debit or a credit, not both and not neither")
        object.__setattr__(self, "debit", money(self.debit))
        object.__setattr__(self, "credit", money(self.credit))


@dataclass(frozen=True)
class LotIn:
    """A new purchase consignment. The movement that carries it is its receipt."""

    receipt_date: date
    supplier_party_id: int | None = None
    vehicle_id: int | None = None


@dataclass(frozen=True)
class StockMovementIn:
    """A change of stock. The caller gives the money value; the ledger keeps it as given.

    The value has the sign of the quantity (in: positive, out: negative). The unit cost is
    calculated from the value for information only, so the stock value always agrees with the
    journal amount that the posting rule gives.
    """

    product_variant_id: int
    location_id: int
    quantity: Decimal  # base unit; positive = in, negative = out
    value: Decimal
    lot_id: int | None = None
    new_lot: LotIn | None = None

    def __post_init__(self) -> None:
        object.__setattr__(self, "quantity", qty(self.quantity))
        object.__setattr__(self, "value", money(self.value))
        if self.quantity == 0:
            raise ValueError("a stock movement must have a non-zero quantity")
        if self.value * self.quantity < 0:
            raise ValueError("the value must have the sign of the quantity")
        if self.new_lot is not None and (self.lot_id is not None or self.quantity < 0):
            raise ValueError("a new lot needs a receipt: a positive quantity and no lot_id")

    @property
    def unit_cost(self) -> Decimal:
        return rate(self.value / self.quantity)


@dataclass(frozen=True)
class PostingBatch:
    source_type: str
    source_id: int
    journal_lines: list[JournalLineIn] = field(default_factory=list)
    stock_movements: list[StockMovementIn] = field(default_factory=list)

    @property
    def total_debit(self) -> Decimal:
        return sum((line.debit for line in self.journal_lines), Decimal(0))

    @property
    def total_credit(self) -> Decimal:
        return sum((line.credit for line in self.journal_lines), Decimal(0))

    def validate(self) -> None:
        if not self.journal_lines and not self.stock_movements:
            raise ValueError("a posting batch must not be empty")
        if self.total_debit != self.total_credit:
            raise UnbalancedEntryError(f"debit {self.total_debit} is not equal to credit {self.total_credit}")

    def reversed(self) -> "PostingBatch":
        """Return the reversal batch: debit and credit change places, stock quantity changes sign."""
        return PostingBatch(
            source_type=self.source_type,
            source_id=self.source_id,
            journal_lines=[
                JournalLineIn(
                    account_code=line.account_code,
                    debit=line.credit,
                    credit=line.debit,
                    party_id=line.party_id,
                    memo=f"Reversal: {line.memo}".strip(),
                )
                for line in self.journal_lines
            ],
            stock_movements=[
                StockMovementIn(
                    product_variant_id=m.product_variant_id,
                    location_id=m.location_id,
                    quantity=-m.quantity,
                    value=-m.value,
                    lot_id=m.lot_id,
                )
                for m in self.stock_movements
            ],
        )
