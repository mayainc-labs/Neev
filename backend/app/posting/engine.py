"""Build and check posting batches. `app.posting.ledger` writes them."""

from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from typing import Literal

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
    stock_value_index: int | None = None
    stock_value_side: Literal["debit", "credit"] | None = None

    def __post_init__(self) -> None:
        if self.debit < 0 or self.credit < 0:
            raise ValueError("debit and credit must not be negative")
        if (self.stock_value_index is None) != (self.stock_value_side is None):
            raise ValueError("a stock value line needs an index and a side")
        if self.stock_value_index is not None:
            if self.stock_value_index < 0 or self.debit != 0 or self.credit != 0:
                raise ValueError("a stock value line needs a valid index and no fixed amount")
        elif (self.debit == 0) == (self.credit == 0):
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
    """A change of stock. An issue can ask the ledger for its pool-average value.

    The value has the sign of the quantity (in: positive, out: negative). The unit cost is
    calculated from the value for information only, so the stock value always agrees with the
    journal amount that the posting rule gives.
    """

    product_variant_id: int
    location_id: int
    quantity: Decimal  # base unit; positive = in, negative = out
    value: Decimal | None
    lot_id: int | None = None
    new_lot: LotIn | None = None
    value_from_index: int | None = None

    def __post_init__(self) -> None:
        object.__setattr__(self, "quantity", qty(self.quantity))
        if self.quantity == 0:
            raise ValueError("a stock movement must have a non-zero quantity")
        if self.value is None:
            if self.quantity > 0 and self.value_from_index is None:
                raise ValueError("a receipt needs a value")
        else:
            object.__setattr__(self, "value", money(self.value))
        if self.value_from_index is not None and (
            self.value_from_index < 0 or self.quantity < 0 or self.value is not None
        ):
            raise ValueError("a receipt value reference needs a positive quantity and no fixed value")
        if self.value is not None and self.value * self.quantity < 0:
            raise ValueError("the value must have the sign of the quantity")
        if self.new_lot is not None and (self.lot_id is not None or self.quantity < 0):
            raise ValueError("a new lot needs a receipt: a positive quantity and no lot_id")

    @property
    def unit_cost(self) -> Decimal:
        if self.value is None:
            raise ValueError("the ledger has not valued this issue")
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
        if all(line.stock_value_index is None for line in self.journal_lines) and self.total_debit != self.total_credit:
            raise UnbalancedEntryError(f"debit {self.total_debit} is not equal to credit {self.total_credit}")

    def with_stock_values(self, movements: list[StockMovementIn]) -> "PostingBatch":
        """Use the ledger's resolved movement values in the journal lines."""
        lines = []
        for line in self.journal_lines:
            index = line.stock_value_index
            if index is None:
                lines.append(line)
                continue
            if index >= len(movements) or movements[index].value is None:
                raise ValueError("a journal line refers to a missing stock value")
            value = movements[index].value
            assert value is not None
            amount = abs(value)
            if amount == 0:
                continue
            lines.append(
                JournalLineIn(
                    account_code=line.account_code,
                    debit=amount if line.stock_value_side == "debit" else Decimal(0),
                    credit=amount if line.stock_value_side == "credit" else Decimal(0),
                    party_id=line.party_id,
                    memo=line.memo,
                )
            )
        resolved = PostingBatch(self.source_type, self.source_id, lines, movements)
        resolved.validate()
        return resolved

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
                    value=-m.value if m.value is not None else None,
                    lot_id=m.lot_id,
                )
                for m in self.stock_movements
            ],
        )
