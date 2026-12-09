"""Work package 7: the posting engine writes the ledger, and the database protects it."""

import itertools
from datetime import date
from decimal import Decimal

import pytest
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st
from sqlalchemy import select, text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session

from app.core.errors import BusinessRuleError
from app.modules.accounting.service import account_by_code, update_account
from app.modules.inventory.service import create_location
from app.modules.platform.models import FinancialYear
from app.modules.platform.service import close_period, create_financial_year, set_costing_pool
from app.posting import (
    JournalLineIn,
    LotIn,
    PostingBatch,
    PostingError,
    StockMovementIn,
    account_balance,
    entry_for,
    post,
    register_source_types,
    reverse,
    stock_on_hand,
)
from app.posting.models import Lot
from tests.ledger_setup import LedgerWorld, build_world

DAY = date(2026, 5, 10)
source_ids = itertools.count(1000)
register_source_types("test_voucher")


@pytest.fixture
def world(db_session: Session) -> LedgerWorld:
    return build_world(db_session)


def receipt(w: LedgerWorld, source_id: int, amount: str = "18000.00", pieces: str = "1000") -> PostingBatch:
    """A test batch: stock in, supplier credit. Not an approved posting rule; it only tests the engine."""
    return PostingBatch(
        source_type="test_voucher",
        source_id=source_id,
        journal_lines=[
            JournalLineIn("T-INV", debit=Decimal(amount)),
            JournalLineIn("T-SUP", credit=Decimal(amount), party_id=w.supplier_id),
        ],
        stock_movements=[
            StockMovementIn(
                w.variant_id,
                w.location_id,
                Decimal(pieces),
                Decimal(amount),
                new_lot=LotIn(DAY, supplier_party_id=w.supplier_id),
            )
        ],
    )


def test_post_writes_entry_lines_stock_and_lot(db_session: Session, world: LedgerWorld) -> None:
    posted = post(db_session, receipt(world, 1), posting_date=DAY, posted_by=world.user.id)
    assert (posted.journal_line_count, posted.stock_movement_count) == (2, 1)
    assert account_balance(db_session, "T-INV") == Decimal("18000.00")
    assert account_balance(db_session, "T-SUP", party_id=world.supplier_id) == Decimal("-18000.00")
    assert stock_on_hand(db_session, world.variant_id, world.location_id) == Decimal("1000")
    lot = db_session.scalars(select(Lot)).one()
    assert (lot.quantity, lot.value, lot.landed_unit_cost) == (Decimal("1000"), Decimal("18000.00"), Decimal("18"))
    year = db_session.get(FinancialYear, world.year_id)
    assert year is not None
    db_session.refresh(year)  # the engine sets it with SQL, not through the ORM object
    assert year.first_posting_at is not None


def test_second_post_of_same_document_fails(db_session: Session, world: LedgerWorld) -> None:
    post(db_session, receipt(world, 2), posting_date=DAY, posted_by=world.user.id)
    with pytest.raises(PostingError, match="posted already"):
        post(db_session, receipt(world, 2), posting_date=DAY, posted_by=world.user.id)


def test_reverse_cancels_and_links(db_session: Session, world: LedgerWorld) -> None:
    post(db_session, receipt(world, 3), posting_date=DAY, posted_by=world.user.id)
    with pytest.raises(PostingError, match="reason"):
        reverse(db_session, "test_voucher", 3, posting_date=DAY, posted_by=world.user.id, reason="no")
    rev = reverse(db_session, "test_voucher", 3, posting_date=DAY, posted_by=world.user.id, reason="Wrong supplier")
    assert rev.is_reversal
    assert account_balance(db_session, "T-INV") == 0
    assert stock_on_hand(db_session, world.variant_id) == 0
    original = entry_for(db_session, "test_voucher", 3)
    assert original is not None
    link = db_session.execute(
        text("SELECT reverses_entry_id FROM led_journal_entries WHERE id = :id"), {"id": rev.entry_id}
    ).scalar()
    assert link == original.id
    with pytest.raises(PostingError, match="reversed already"):
        reverse(db_session, "test_voucher", 3, posting_date=DAY, posted_by=world.user.id, reason="Again please")
    with pytest.raises(PostingError, match="not posted"):
        reverse(db_session, "test_voucher", 999, posting_date=DAY, posted_by=world.user.id, reason="Nothing here")


def test_closed_period_and_missing_year_are_refused(db_session: Session, world: LedgerWorld) -> None:
    may = world.period_ids[1]
    close_period(db_session, world.user, may)
    with pytest.raises(PostingError, match="closed"):
        post(db_session, receipt(world, 4), posting_date=DAY, posted_by=world.user.id)
    with pytest.raises(PostingError, match="No financial year"):
        post(db_session, receipt(world, 4), posting_date=date(2031, 1, 1), posted_by=world.user.id)


def test_bad_accounts_are_refused(db_session: Session, world: LedgerWorld) -> None:
    def batch(code: str) -> PostingBatch:
        return PostingBatch(
            "test_voucher",
            next(source_ids),
            journal_lines=[JournalLineIn(code, debit=Decimal(1)), JournalLineIn("T-CASH", credit=Decimal(1))],
        )

    with pytest.raises(PostingError, match="group account"):
        post(db_session, batch("T-ASSETS"), posting_date=DAY, posted_by=world.user.id)
    with pytest.raises(PostingError, match="does not exist"):
        post(db_session, batch("NOPE"), posting_date=DAY, posted_by=world.user.id)
    update_account(db_session, world.user, account_by_code(db_session, "T-FRT").id, {"active": False})
    with pytest.raises(PostingError, match="not active"):
        post(db_session, batch("T-FRT"), posting_date=DAY, posted_by=world.user.id)


def test_ledger_rows_cannot_change(db_session: Session, world: LedgerWorld) -> None:
    post(db_session, receipt(world, 5), posting_date=DAY, posted_by=world.user.id)
    for sql in (
        "UPDATE led_journal_lines SET debit = debit + 1",
        "DELETE FROM led_journal_lines",
        "UPDATE led_journal_entries SET memo = 'x'",
        "DELETE FROM led_stock_movements",
        "UPDATE led_lots SET quantity = 1",
        "TRUNCATE led_journal_entries CASCADE",
    ):
        nested = db_session.begin_nested()
        with pytest.raises(DBAPIError, match=r"immutable|cannot TRUNCATE|permission denied"):
            db_session.execute(text(sql))
        nested.rollback()


def test_database_refuses_an_unbalanced_entry(db_session: Session, world: LedgerWorld) -> None:
    """The engine checks the balance. The database checks it again, for code that goes round the engine."""
    posted = post(db_session, receipt(world, 6), posting_date=DAY, posted_by=world.user.id)
    account = account_by_code(db_session, "T-INV")
    nested = db_session.begin_nested()
    db_session.execute(
        text("INSERT INTO led_journal_lines (entry_id, account_id, debit, credit) VALUES (:e, :a, 5, 0)"),
        {"e": posted.entry_id, "a": account.id},
    )
    with pytest.raises(DBAPIError, match="does not balance"):
        db_session.execute(text("SET CONSTRAINTS led_journal_lines_balance IMMEDIATE"))
    nested.rollback()


amounts = st.decimals(min_value=Decimal("0.01"), max_value=Decimal("10000000"), places=2)


@settings(max_examples=25, deadline=None, suppress_health_check=[HealthCheck.function_scoped_fixture])
@given(debits=st.lists(amounts, min_size=1, max_size=6), pieces=st.integers(min_value=1, max_value=100000))
def test_post_then_reverse_leaves_zero(
    db_session: Session, world: LedgerWorld, debits: list[Decimal], pieces: int
) -> None:
    source_id = next(source_ids)
    total = sum(debits, Decimal(0))
    batch = PostingBatch(
        "test_voucher",
        source_id,
        journal_lines=[*(JournalLineIn("T-INV", debit=d) for d in debits), JournalLineIn("T-SUP", credit=total)],
        stock_movements=[StockMovementIn(world.variant_id, world.location_id, Decimal(pieces), total)],
    )
    before_inv = account_balance(db_session, "T-INV")
    before_sup = account_balance(db_session, "T-SUP")
    before_value = stock_value(db_session)
    before_stock = stock_on_hand(db_session, world.variant_id)
    post(db_session, batch, posting_date=DAY, posted_by=world.user.id)
    assert account_balance(db_session, "T-INV") == before_inv + total
    assert stock_value(db_session) == before_value + total  # stock value agrees with the journal amount
    reverse(db_session, "test_voucher", source_id, posting_date=DAY, posted_by=world.user.id, reason="Test reversal")
    assert account_balance(db_session, "T-INV") == before_inv
    assert account_balance(db_session, "T-SUP") == before_sup
    assert stock_on_hand(db_session, world.variant_id) == before_stock
    assert stock_value(db_session) == before_value


def stock_value(session: Session) -> Decimal:
    return Decimal(session.scalar(text("SELECT COALESCE(SUM(value), 0) FROM led_stock_movements")) or 0)


def test_stock_value_is_kept_as_given(db_session: Session, world: LedgerWorld) -> None:
    """100.00 for 30000 pieces: the unit cost rounds, but the stock value stays 100.00 (review finding 1)."""
    post(db_session, receipt(world, 20, amount="100.00", pieces="30000"), posting_date=DAY, posted_by=world.user.id)
    assert stock_value(db_session) == Decimal("100.00") == account_balance(db_session, "T-INV")
    reverse(db_session, "test_voucher", 20, posting_date=DAY, posted_by=world.user.id, reason="Value test")
    assert stock_value(db_session) == 0


def test_pool_average_values_issues_and_sweeps_the_last_value(db_session: Session, world: LedgerWorld) -> None:
    post(db_session, receipt(world, 50, amount="1000.00", pieces="100"), posting_date=DAY, posted_by=world.user.id)
    post(db_session, receipt(world, 51, amount="2000.00", pieces="100"), posting_date=DAY, posted_by=world.user.id)

    def issue(source_id: int, pieces: str, journal_value: str) -> None:
        amount = Decimal(journal_value)
        post(
            db_session,
            PostingBatch(
                "test_voucher",
                source_id,
                journal_lines=[JournalLineIn("T-FRT", debit=amount), JournalLineIn("T-INV", credit=amount)],
                stock_movements=[StockMovementIn(world.variant_id, world.location_id, -Decimal(pieces), None)],
            ),
            posting_date=DAY,
            posted_by=world.user.id,
        )

    issue(52, "50", "750.00")
    assert stock_on_hand(db_session, world.variant_id, world.location_id) == 150
    assert stock_value(db_session) == Decimal("2250.00")
    issue(53, "150", "2250.00")
    assert stock_on_hand(db_session, world.variant_id, world.location_id) == 0
    assert stock_value(db_session) == 0


def test_pool_average_supplies_the_journal_amount(db_session: Session, world: LedgerWorld) -> None:
    post(db_session, receipt(world, 80, amount="100.00", pieces="3"), posting_date=DAY, posted_by=world.user.id)
    post(
        db_session,
        PostingBatch(
            "test_voucher",
            81,
            journal_lines=[
                JournalLineIn("T-FRT", stock_value_index=0, stock_value_side="debit"),
                JournalLineIn("T-INV", stock_value_index=0, stock_value_side="credit"),
            ],
            stock_movements=[StockMovementIn(world.variant_id, world.location_id, Decimal(-1), None)],
        ),
        posting_date=DAY,
        posted_by=world.user.id,
    )
    assert account_balance(db_session, "T-INV") == Decimal("66.67")
    assert stock_value(db_session) == Decimal("66.67")


def test_yard_issue_rejects_a_value_other_than_pool_average(db_session: Session, world: LedgerWorld) -> None:
    post(db_session, receipt(world, 82, amount="100.00", pieces="10"), posting_date=DAY, posted_by=world.user.id)
    with pytest.raises(PostingError, match="pool average"):
        post(
            db_session,
            PostingBatch(
                "test_voucher",
                83,
                journal_lines=[JournalLineIn("T-FRT", debit=Decimal(20)), JournalLineIn("T-INV", credit=Decimal(20))],
                stock_movements=[StockMovementIn(world.variant_id, world.location_id, Decimal(-1), Decimal(-20))],
            ),
            posting_date=DAY,
            posted_by=world.user.id,
        )


def test_transit_issue_checks_each_later_date(db_session: Session, world: LedgerWorld) -> None:
    transit = create_location(db_session, world.user, {"code": "TR1", "name": "Transit", "kind": "in_transit"})
    first = receipt(world, 84, amount="1000.00", pieces="100")
    first.stock_movements[0] = StockMovementIn(
        world.variant_id, transit.id, Decimal(100), Decimal(1000), new_lot=LotIn(DAY)
    )
    post(db_session, first, posting_date=DAY, posted_by=world.user.id)
    lot_id = db_session.scalars(select(Lot.id)).one()

    def movement(source_id: int, day: date, quantity: int) -> None:
        value = Decimal(quantity * 10)
        post(
            db_session,
            PostingBatch(
                "test_voucher",
                source_id,
                journal_lines=[
                    JournalLineIn("T-INV", debit=value) if quantity > 0 else JournalLineIn("T-FRT", debit=-value),
                    JournalLineIn("T-SUP", credit=value) if quantity > 0 else JournalLineIn("T-INV", credit=-value),
                ],
                stock_movements=[
                    StockMovementIn(world.variant_id, transit.id, Decimal(quantity), value, lot_id=lot_id)
                ],
            ),
            posting_date=day,
            posted_by=world.user.id,
        )

    movement(85, date(2026, 5, 12), -100)
    movement(86, date(2026, 5, 13), 100)
    with pytest.raises(PostingError, match="negative on"):
        movement(87, date(2026, 5, 11), -50)


def test_company_wide_average_uses_both_yards(db_session: Session, world: LedgerWorld) -> None:
    set_costing_pool(db_session, world.user, world.year_id, "company_wide")
    other = create_location(db_session, world.user, {"code": "Y2", "name": "Yard 2", "kind": "yard"})
    post(db_session, receipt(world, 54, amount="1000.00", pieces="100"), posting_date=DAY, posted_by=world.user.id)
    second = receipt(world, 55, amount="3000.00", pieces="100")
    second.stock_movements[0] = StockMovementIn(world.variant_id, other.id, Decimal(100), Decimal(3000))
    post(db_session, second, posting_date=DAY, posted_by=world.user.id)
    post(
        db_session,
        PostingBatch(
            "test_voucher",
            56,
            journal_lines=[JournalLineIn("T-FRT", debit=Decimal(1000)), JournalLineIn("T-INV", credit=Decimal(1000))],
            stock_movements=[StockMovementIn(world.variant_id, world.location_id, Decimal(-50), None)],
        ),
        posting_date=DAY,
        posted_by=world.user.id,
    )
    assert stock_value(db_session) == Decimal("3000.00")


def test_back_date_checks_later_company_wide_issue(db_session: Session, world: LedgerWorld) -> None:
    other = create_location(db_session, world.user, {"code": "Y3", "name": "Yard 3", "kind": "yard"})
    first = receipt(world, 88, amount="1000.00", pieces="100")
    first.stock_movements[0] = StockMovementIn(world.variant_id, other.id, Decimal(100), Decimal(1000))
    post(db_session, first, posting_date=DAY, posted_by=world.user.id)
    next_year = create_financial_year(db_session, world.user, 2027)
    set_costing_pool(db_session, world.user, next_year.id, "company_wide")
    post(
        db_session,
        PostingBatch(
            "test_voucher",
            89,
            journal_lines=[
                JournalLineIn("T-FRT", stock_value_index=0, stock_value_side="debit"),
                JournalLineIn("T-INV", stock_value_index=0, stock_value_side="credit"),
            ],
            stock_movements=[StockMovementIn(world.variant_id, other.id, Decimal(-10), None)],
        ),
        posting_date=date(2027, 4, 10),
        posted_by=world.user.id,
    )
    with pytest.raises(PostingError, match="cost-forward"):
        post(db_session, receipt(world, 90), posting_date=date(2026, 5, 11), posted_by=world.user.id)


def test_stock_issue_checks_posting_date_and_back_date(db_session: Session, world: LedgerWorld) -> None:
    later = date(2026, 5, 15)
    post(db_session, receipt(world, 57), posting_date=later, posted_by=world.user.id)
    with pytest.raises(PostingError, match="on hand"):
        post(
            db_session,
            PostingBatch(
                "test_voucher",
                58,
                journal_lines=[JournalLineIn("T-FRT", debit=Decimal(18)), JournalLineIn("T-INV", credit=Decimal(18))],
                stock_movements=[StockMovementIn(world.variant_id, world.location_id, Decimal(-1), None)],
            ),
            posting_date=DAY,
            posted_by=world.user.id,
        )
    post(db_session, receipt(world, 59), posting_date=DAY, posted_by=world.user.id)
    post(
        db_session,
        PostingBatch(
            "test_voucher",
            60,
            journal_lines=[JournalLineIn("T-FRT", debit=Decimal(18)), JournalLineIn("T-INV", credit=Decimal(18))],
            stock_movements=[StockMovementIn(world.variant_id, world.location_id, Decimal(-1), None)],
        ),
        posting_date=later,
        posted_by=world.user.id,
    )
    with pytest.raises(PostingError, match="later date"):
        post(db_session, receipt(world, 61), posting_date=date(2026, 5, 12), posted_by=world.user.id)


def test_reversal_works_after_master_data_is_inactive(db_session: Session, world: LedgerWorld) -> None:
    post(db_session, receipt(world, 21), posting_date=DAY, posted_by=world.user.id)
    update_account(db_session, world.user, account_by_code(db_session, "T-INV").id, {"active": False})
    db_session.execute(text("UPDATE cat_variants SET active = false WHERE id = :id"), {"id": world.variant_id})
    db_session.execute(text("UPDATE inv_locations SET active = false WHERE id = :id"), {"id": world.location_id})
    june = date(2026, 6, 2)  # a reversal can go into a later open period
    rev = reverse(db_session, "test_voucher", 21, posting_date=june, posted_by=world.user.id, reason="Wrong truck")
    assert rev.is_reversal and stock_on_hand(db_session, world.variant_id) == 0
    with pytest.raises(PostingError, match="not active"):
        post(db_session, receipt(world, 22), posting_date=DAY, posted_by=world.user.id)


def test_stock_and_lots_do_not_go_below_zero(db_session: Session, world: LedgerWorld) -> None:
    post(db_session, receipt(world, 23, amount="1000.00", pieces="100"), posting_date=DAY, posted_by=world.user.id)
    lot_id = db_session.scalars(select(Lot.id)).one()

    def issue(source_id: int, pieces: str) -> PostingBatch:
        value = Decimal(pieces) * 10
        return PostingBatch(
            "test_voucher",
            source_id,
            journal_lines=[JournalLineIn("T-FRT", debit=value), JournalLineIn("T-INV", credit=value)],
            stock_movements=[
                StockMovementIn(world.variant_id, world.location_id, -Decimal(pieces), -value, lot_id=lot_id)
            ],
        )

    with pytest.raises(PostingError, match="on hand"):
        post(db_session, issue(24, "101"), posting_date=DAY, posted_by=world.user.id)
    post(db_session, issue(25, "60"), posting_date=DAY, posted_by=world.user.id)
    # The receipt cannot be reversed now: 60 of its 100 pieces are issued.
    with pytest.raises(PostingError, match="later stock issue"):
        reverse(db_session, "test_voucher", 23, posting_date=DAY, posted_by=world.user.id, reason="Too late")


def test_unknown_source_type_and_ids_are_refused(db_session: Session, world: LedgerWorld) -> None:
    lines = [JournalLineIn("T-CASH", debit=Decimal(1)), JournalLineIn("T-SUP", credit=Decimal(1), party_id=999999)]
    with pytest.raises(PostingError, match="registered"):
        post(db_session, PostingBatch("nope", 1, journal_lines=lines), posting_date=DAY, posted_by=world.user.id)
    with pytest.raises(PostingError, match="Party 999999"):
        post(
            db_session, PostingBatch("test_voucher", 30, journal_lines=lines), posting_date=DAY, posted_by=world.user.id
        )


def test_costing_pool_is_fixed_after_the_first_posting(db_session: Session, world: LedgerWorld) -> None:
    post(db_session, receipt(world, 31), posting_date=DAY, posted_by=world.user.id)
    with pytest.raises(BusinessRuleError, match="has postings"):
        set_costing_pool(db_session, world.user, world.year_id, "company_wide")
    nested = db_session.begin_nested()
    with pytest.raises(DBAPIError, match="costing pool is fixed"):
        db_session.execute(
            text("UPDATE plat_financial_years SET costing_pool = 'company_wide' WHERE id = :id"), {"id": world.year_id}
        )
    nested.rollback()


def test_rows_cannot_be_added_to_another_entry(db_session: Session, world: LedgerWorld) -> None:
    """Only rows of an entry from the current transaction are accepted. Here: an entry that is not there."""
    account = account_by_code(db_session, "T-INV")
    nested = db_session.begin_nested()
    with pytest.raises(DBAPIError, match="posted already"):
        db_session.execute(
            text("INSERT INTO led_journal_lines (entry_id, account_id, debit, credit) VALUES (999999, :a, 5, 0)"),
            {"a": account.id},
        )
    nested.rollback()
