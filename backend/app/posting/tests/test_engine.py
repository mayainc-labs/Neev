from decimal import Decimal

import pytest
from hypothesis import given
from hypothesis import strategies as st

from app.posting import JournalLineIn, PostingBatch, StockMovementIn, UnbalancedEntryError

amounts = st.decimals(min_value=Decimal("0.01"), max_value=Decimal("100000000"), places=2)


def test_balanced_batch_is_valid() -> None:
    batch = PostingBatch(
        source_type="test",
        source_id=1,
        journal_lines=[
            JournalLineIn("1400-inventory", debit=Decimal("80000.00")),
            JournalLineIn("2100-suppliers", credit=Decimal("80000.00"), party_id=7),
        ],
    )
    batch.validate()


def test_unbalanced_batch_is_refused() -> None:
    batch = PostingBatch(
        source_type="test",
        source_id=1,
        journal_lines=[
            JournalLineIn("1400-inventory", debit=Decimal("100.00")),
            JournalLineIn("2100-suppliers", credit=Decimal("99.99")),
        ],
    )
    with pytest.raises(UnbalancedEntryError):
        batch.validate()


def test_line_with_debit_and_credit_is_refused() -> None:
    with pytest.raises(ValueError):
        JournalLineIn("1400-inventory", debit=Decimal(1), credit=Decimal(1))


def test_float_is_refused() -> None:
    with pytest.raises(TypeError):
        JournalLineIn("1400-inventory", debit=0.1)  # type: ignore[arg-type]


@given(st.lists(amounts, min_size=1, max_size=20))
def test_reversal_of_balanced_batch_is_balanced_and_cancels(values: list[Decimal]) -> None:
    total = sum(values, Decimal(0))
    lines = [JournalLineIn("1400-inventory", debit=v) for v in values]
    lines.append(JournalLineIn("2100-suppliers", credit=total))
    batch = PostingBatch(
        source_type="test",
        source_id=1,
        journal_lines=lines,
        stock_movements=[StockMovementIn(1, 1, Decimal(10000), Decimal("80000.00"))],
    )
    batch.validate()
    rev = batch.reversed()
    rev.validate()
    assert batch.total_debit == rev.total_credit
    assert sum(m.quantity for m in batch.stock_movements + rev.stock_movements) == 0
