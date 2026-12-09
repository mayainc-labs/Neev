"""Write and read the ledger. The only writer of led_ tables (rule 2).

This package must not import app.modules (layer rule). It reads the tables of other modules
(periods, accounts, variants, locations) with plain SQL, and it never writes them, except
plat_financial_years.first_posting_at (decision D1: the costing pool is fixed after the first posting).
"""

from dataclasses import dataclass, replace
from datetime import date
from decimal import Decimal

from sqlalchemy import func, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.errors import BusinessRuleError
from app.core.money import money
from app.posting.engine import JournalLineIn, PostingBatch, StockMovementIn
from app.posting.models import JournalEntry, JournalLine, Lot, StockMovement


class PostingError(BusinessRuleError):
    """The ledger refuses a batch. Nothing of the batch is written."""


SOURCE_TYPES: set[str] = set()


def register_source_types(*names: str) -> None:
    """A module registers the document types that it posts. The ledger refuses other source types."""
    SOURCE_TYPES.update(names)


@dataclass(frozen=True)
class PostedEntry:
    entry_id: int
    is_reversal: bool
    journal_line_count: int
    stock_movement_count: int


@dataclass(frozen=True)
class StockBalance:
    variant_id: int
    location_id: int
    quantity: Decimal


@dataclass(frozen=True)
class TransitLotBalance:
    lot_id: int
    variant_id: int
    location_id: int
    quantity: Decimal
    landed_unit_cost: Decimal


def _open_period(session: Session, day: date) -> tuple[int, int]:
    """Lock the period of `day` for share, so a close waits for this posting. Return (period id, year id)."""
    row = session.execute(
        text(
            "SELECT id, financial_year_id, status FROM plat_periods WHERE start_date <= :d AND end_date >= :d FOR SHARE"
        ),
        {"d": day},
    ).first()
    if row is None:
        raise PostingError("no_financial_year", f"No financial year includes {day:%d-%m-%Y}")
    if row.status != "open":
        raise PostingError("period_closed", f"The period of {day:%d-%m-%Y} is closed")
    return row.id, row.financial_year_id


def _ids(session: Session, table: str, ids: set[int], *, active_only: bool) -> set[int]:
    if not ids:
        return set()
    where = " AND active" if active_only else ""
    sql = f"SELECT id FROM {table} WHERE id = ANY(:ids){where}"  # noqa: S608 - table is a constant of this module
    return set(session.scalars(text(sql), {"ids": sorted(ids)}))


def _require(session: Session, table: str, ids: set[int], what: str, *, active_only: bool) -> None:
    missing = ids - _ids(session, table, ids, active_only=active_only)
    if missing:
        state = "does not exist or is not active" if active_only else "does not exist"
        raise PostingError(f"{what.lower()}_invalid", f"{what} {min(missing)} {state}")


def _account_ids(session: Session, lines: list[JournalLineIn], *, reversal: bool) -> dict[str, int]:
    codes = sorted({line.account_code for line in lines})
    if not codes:
        return {}
    rows = session.execute(
        text("SELECT id, code, is_posting, active FROM acc_accounts WHERE code = ANY(:codes)"), {"codes": codes}
    ).all()
    found = {r.code: r for r in rows}
    for code in codes:
        account = found.get(code)
        if account is None:
            raise PostingError("unknown_account", f"Account {code} does not exist")
        if not account.is_posting:
            raise PostingError("not_posting_account", f"{code} is a group account")
        # A reversal must stay possible after an account is made inactive (rule 3).
        if not account.active and not reversal:
            raise PostingError("account_inactive", f"{code} is not active")
    return {code: found[code].id for code in codes}


def _check_refs(session: Session, batch: PostingBatch, *, reversal: bool) -> None:
    """Every id in the batch exists. A new posting also needs active variants and locations."""
    movements = batch.stock_movements
    active = not reversal
    _require(session, "cat_variants", {m.product_variant_id for m in movements}, "Variant", active_only=active)
    _require(session, "inv_locations", {m.location_id for m in movements}, "Location", active_only=active)
    parties = {ln.party_id for ln in batch.journal_lines if ln.party_id is not None}
    parties |= {m.new_lot.supplier_party_id for m in movements if m.new_lot and m.new_lot.supplier_party_id}
    _require(session, "pty_parties", parties, "Party", active_only=False)
    vehicles = {m.new_lot.vehicle_id for m in movements if m.new_lot and m.new_lot.vehicle_id}
    _require(session, "pty_vehicles", vehicles, "Vehicle", active_only=False)
    for m in movements:
        if m.lot_id is not None:
            lot = session.get(Lot, m.lot_id)
            if lot is None or lot.variant_id != m.product_variant_id:
                raise PostingError("lot", f"Lot {m.lot_id} is not a lot of variant {m.product_variant_id}")


def _location_kinds(session: Session, movements: list[StockMovementIn]) -> dict[int, str]:
    ids = sorted({m.location_id for m in movements})
    if not ids:
        return {}
    rows = session.execute(text("SELECT id, kind FROM inv_locations WHERE id = ANY(:ids)"), {"ids": ids})
    return {row.id: row.kind for row in rows}


def _costing_pool(session: Session, year_id: int) -> str:
    # Lock the year before its first posting. A concurrent pool change waits for this transaction.
    row = session.execute(
        text("SELECT start_date, costing_pool FROM plat_financial_years WHERE id = :id FOR UPDATE"), {"id": year_id}
    ).one()
    pool = row.costing_pool
    if pool not in ("per_location", "company_wide"):
        raise PostingError("costing_pool", "The financial year has no valid costing pool")
    previous = session.scalar(
        text(
            "SELECT costing_pool FROM plat_financial_years WHERE start_date < :start ORDER BY start_date DESC LIMIT 1"
        ),
        {"start": row.start_date},
    )
    if previous == "company_wide" and pool == "per_location":
        stock_left = session.scalar(
            text(
                "SELECT EXISTS (SELECT 1 FROM led_stock_movements AS m "
                "JOIN inv_locations AS l ON l.id = m.location_id "
                "WHERE l.kind = 'yard' AND m.posting_date < :start "
                "GROUP BY m.variant_id, m.location_id HAVING SUM(m.quantity) <> 0)"
            ),
            {"start": row.start_date},
        )
        if stock_left:
            raise PostingError(
                "costing_pool_rebase", "Stock remains from a company-wide pool. A per-location pool needs a rebase"
            )
    return str(pool)


def _pool_key(movement: StockMovementIn, kinds: dict[int, str], costing_pool: str) -> tuple[int, int] | None:
    if kinds[movement.location_id] != "yard":
        return None
    return (movement.product_variant_id, movement.location_id if costing_pool == "per_location" else 0)


def _lock_stock_keys(
    session: Session, movements: list[StockMovementIn], kinds: dict[int, str], costing_pool: str
) -> None:
    """Lock every touched physical location, costing pool, and lot in one fixed order."""
    keys = {(m.product_variant_id, m.location_id) for m in movements}
    keys.update(key for m in movements if (key := _pool_key(m, kinds, costing_pool)) is not None)
    keys.update((m.product_variant_id, 0) for m in movements if kinds[m.location_id] == "yard")
    keys.update((-1, m.lot_id) for m in movements if m.lot_id is not None)
    for first, second in sorted(keys):
        session.execute(text("SELECT pg_advisory_xact_lock(:a, :b)"), {"a": first, "b": second})


def _pool_balance(session: Session, key: tuple[int, int], day: date) -> tuple[Decimal, Decimal]:
    variant_id, location_id = key
    row = session.execute(
        text(
            "SELECT COALESCE(SUM(m.quantity), 0) AS quantity, COALESCE(SUM(m.value), 0) AS value "
            "FROM led_stock_movements AS m JOIN inv_locations AS l ON l.id = m.location_id "
            "WHERE m.variant_id = :variant AND l.kind = 'yard' AND m.posting_date <= :day "
            "AND (:location = 0 OR m.location_id = :location)"
        ),
        {"variant": variant_id, "location": location_id, "day": day},
    ).one()
    return Decimal(row.quantity), Decimal(row.value)


def _latest_pool_issue(
    session: Session, key: tuple[int, int], *, after_date: date, after_entry_id: int | None = None
) -> bool:
    variant_id, location_id = key
    return bool(
        session.scalar(
            text(
                "SELECT EXISTS (SELECT 1 FROM led_stock_movements AS m "
                "JOIN inv_locations AS l ON l.id = m.location_id "
                "JOIN plat_periods AS p ON m.posting_date BETWEEN p.start_date AND p.end_date "
                "JOIN plat_financial_years AS y ON y.id = p.financial_year_id "
                "WHERE m.variant_id = :variant AND l.kind = 'yard' AND m.quantity < 0 "
                "AND (:location = 0 OR m.location_id = :location OR y.costing_pool = 'company_wide') "
                "AND (m.posting_date > :day OR "
                "(CAST(:entry_id AS BIGINT) IS NOT NULL AND m.posting_date = :day "
                "AND m.entry_id > CAST(:entry_id AS BIGINT))))"
            ),
            {"variant": variant_id, "location": location_id, "day": after_date, "entry_id": after_entry_id},
        )
    )


def _check_pool_dates(
    session: Session,
    movements: list[StockMovementIn],
    kinds: dict[int, str],
    costing_pool: str,
    posting_date: date,
    reverses: JournalEntry | None,
) -> None:
    keys = {_pool_key(m, kinds, costing_pool) for m in movements}
    for key in sorted(k for k in keys if k is not None):
        if _latest_pool_issue(session, key, after_date=posting_date):
            raise PostingError("back_dated_stock", "Post on a later date, or wait for cost-forward in Phase 3")
    if reverses is not None:
        receipt_keys = {_pool_key(m, kinds, costing_pool) for m in movements if m.quantity < 0}
        for key in sorted(k for k in receipt_keys if k is not None):
            if _latest_pool_issue(session, key, after_date=reverses.posting_date, after_entry_id=reverses.id):
                raise PostingError("later_pool_issue", "This receipt has a later stock issue in its costing pool")


def _check_stock_levels(session: Session, movements: list[StockMovementIn], posting_date: date) -> None:
    """No stock or lot goes below zero on the posting date or with all current entries."""
    out: dict[tuple[int, int], Decimal] = {}
    lots: dict[int, Decimal] = {}
    for m in movements:
        key = (m.product_variant_id, m.location_id)
        out[key] = out.get(key, Decimal(0)) + m.quantity
        if m.lot_id is not None:
            lots[m.lot_id] = lots.get(m.lot_id, Decimal(0)) + m.quantity
    for (variant_id, location_id), change in sorted(out.items()):
        if change >= 0:
            continue
        for on_hand in (
            stock_on_hand(session, variant_id, location_id),
            stock_on_hand_at(session, variant_id, location_id, posting_date),
        ):
            if on_hand + change < 0:
                raise PostingError(
                    "negative_stock",
                    f"Variant {variant_id} at location {location_id}: {on_hand} on hand, {-change} needed",
                )
        future = session.execute(
            text(
                "SELECT posting_date, SUM(quantity) AS quantity FROM led_stock_movements "
                "WHERE variant_id = :variant AND location_id = :location AND posting_date > :day "
                "GROUP BY posting_date ORDER BY posting_date"
            ),
            {"variant": variant_id, "location": location_id, "day": posting_date},
        )
        balance = stock_on_hand_at(session, variant_id, location_id, posting_date) + change
        for row in future:
            balance += Decimal(row.quantity)
            if balance < 0:
                raise PostingError(
                    "negative_stock", f"Variant {variant_id} at location {location_id}: negative on {row.posting_date}"
                )
    for lot_id, change in sorted(lots.items()):
        if change >= 0:
            continue
        for cutoff in (None, posting_date):
            stmt = select(func.coalesce(func.sum(StockMovement.quantity), 0)).where(StockMovement.lot_id == lot_id)
            if cutoff is not None:
                stmt = stmt.where(StockMovement.posting_date <= cutoff)
            left = Decimal(session.scalar(stmt) or 0)
            if left + change < 0:
                raise PostingError("negative_lot", f"Lot {lot_id}: {left} left, {-change} needed")
        future_lot = session.execute(
            select(StockMovement.posting_date, func.sum(StockMovement.quantity))
            .where(StockMovement.lot_id == lot_id, StockMovement.posting_date > posting_date)
            .group_by(StockMovement.posting_date)
            .order_by(StockMovement.posting_date)
        )
        balance = (
            Decimal(
                session.scalar(
                    select(func.coalesce(func.sum(StockMovement.quantity), 0)).where(
                        StockMovement.lot_id == lot_id, StockMovement.posting_date <= posting_date
                    )
                )
                or 0
            )
            + change
        )
        for future_date, future_change in future_lot:
            balance += Decimal(future_change)
            if balance < 0:
                raise PostingError("negative_lot", f"Lot {lot_id}: negative on {future_date}")


def _valued_movements(
    session: Session,
    movements: list[StockMovementIn],
    kinds: dict[int, str],
    costing_pool: str,
    posting_date: date,
    is_reversal: bool,
) -> list[StockMovementIn]:
    balances: dict[tuple[int, int], tuple[Decimal, Decimal]] = {}
    valued: list[StockMovementIn] = []
    for movement in movements:
        key = _pool_key(movement, kinds, costing_pool)
        if movement.value is None:
            if movement.value_from_index is not None:
                index = movement.value_from_index
                if index >= len(valued):
                    raise PostingError("value_reference", "The source stock issue must come before the receipt")
                source = valued[index]
                if (
                    source.quantity >= 0
                    or source.product_variant_id != movement.product_variant_id
                    or -source.quantity != movement.quantity
                    or source.value is None
                ):
                    raise PostingError("value_reference", "The source stock issue does not match the receipt")
                movement = replace(movement, value=-source.value, value_from_index=None)
            else:
                if key is None:
                    raise PostingError("pool_value", "Only a yard stock issue can use the pool average")
                if key not in balances:
                    balances[key] = _pool_balance(session, key, posting_date)
                balance_qty, balance_value = balances[key]
                needed = -movement.quantity
                if balance_qty < needed or balance_value < 0:
                    raise PostingError("pool_balance", "The costing pool has insufficient quantity or value")
                value = (
                    -balance_value if balance_qty == needed else money(balance_value * movement.quantity / balance_qty)
                )
                movement = replace(movement, value=value)
        if key is not None:
            if key not in balances:
                balances[key] = _pool_balance(session, key, posting_date)
            balance_qty, balance_value = balances[key]
            assert movement.value is not None
            if movement.quantity < 0 and movement.value < -balance_value:
                raise PostingError("pool_value", "A yard issue exceeds the value in its costing pool")
            if movement.quantity < 0 and not is_reversal:
                expected = (
                    -balance_value
                    if balance_qty == -movement.quantity
                    else money(balance_value * movement.quantity / balance_qty)
                )
                if movement.value != expected:
                    raise PostingError("pool_value", "A yard issue must use the pool average")
            balances[key] = (balance_qty + movement.quantity, balance_value + movement.value)
        valued.append(movement)
    return valued


def _write(
    session: Session,
    batch: PostingBatch,
    *,
    posting_date: date,
    posted_by: int,
    memo: str,
    reverses: JournalEntry | None,
) -> PostedEntry:
    batch.validate()
    is_reversal = reverses is not None
    if batch.source_type not in SOURCE_TYPES:
        raise PostingError("unknown_source_type", f"{batch.source_type} is not a registered document type")
    period_id, year_id = _open_period(session, posting_date)
    account_ids = _account_ids(session, batch.journal_lines, reversal=is_reversal)
    _check_refs(session, batch, reversal=is_reversal)
    what = "reversed" if is_reversal else "posted"
    exists = session.scalar(
        select(JournalEntry.id).where(
            JournalEntry.source_type == batch.source_type,
            JournalEntry.source_id == batch.source_id,
            JournalEntry.is_reversal.is_(is_reversal),
        )
    )
    if exists is not None:
        raise PostingError("posted_already", f"{batch.source_type} {batch.source_id} is {what} already")
    costing_pool = _costing_pool(session, year_id)
    kinds = _location_kinds(session, batch.stock_movements)
    _lock_stock_keys(session, batch.stock_movements, kinds, costing_pool)
    _check_pool_dates(session, batch.stock_movements, kinds, costing_pool, posting_date, reverses)
    _check_stock_levels(session, batch.stock_movements, posting_date)
    movements = _valued_movements(session, batch.stock_movements, kinds, costing_pool, posting_date, is_reversal)
    batch = batch.with_stock_values(movements)

    entry = JournalEntry(
        source_type=batch.source_type,
        source_id=batch.source_id,
        is_reversal=is_reversal,
        reverses_entry_id=reverses.id if reverses else None,
        posting_date=posting_date,
        period_id=period_id,
        posted_by=posted_by,
        memo=memo,
    )
    try:
        with session.begin_nested():  # a concurrent post of the same document fails here, not with a 500
            session.add(entry)
            session.flush()
    except IntegrityError as exc:
        if "uq_led_journal_entries_source" in str(exc.orig) or "reverses_entry_id" in str(exc.orig):
            raise PostingError("posted_already", f"{batch.source_type} {batch.source_id} is {what} already") from exc
        raise
    session.add_all(
        JournalLine(
            entry_id=entry.id,
            account_id=account_ids[line.account_code],
            party_id=line.party_id,
            debit=line.debit,
            credit=line.credit,
            memo=line.memo,
        )
        for line in batch.journal_lines
    )
    for m in movements:
        assert m.value is not None
        lot_id = m.lot_id
        if m.new_lot is not None:
            lot = Lot(
                entry_id=entry.id,
                variant_id=m.product_variant_id,
                supplier_party_id=m.new_lot.supplier_party_id,
                vehicle_id=m.new_lot.vehicle_id,
                receipt_date=m.new_lot.receipt_date,
                quantity=m.quantity,
                value=m.value,
                landed_unit_cost=m.unit_cost,
            )
            session.add(lot)
            session.flush()
            lot_id = lot.id
        session.add(
            StockMovement(
                entry_id=entry.id,
                source_type=batch.source_type,
                source_id=batch.source_id,
                posting_date=posting_date,
                variant_id=m.product_variant_id,
                location_id=m.location_id,
                lot_id=lot_id,
                quantity=m.quantity,
                unit_cost=m.unit_cost,
                value=m.value,
            )
        )
    # D1: the first posting fixes the costing pool of the year. The UPDATE locks the year row, so a
    # concurrent set_costing_pool (SELECT ... FOR UPDATE) waits and then sees the new value.
    session.execute(
        text(
            "UPDATE plat_financial_years SET first_posting_at = now(), updated_at = now() "
            "WHERE id = :id AND first_posting_at IS NULL"
        ),
        {"id": year_id},
    )
    session.flush()
    return PostedEntry(entry.id, is_reversal, len(batch.journal_lines), len(movements))


def post(session: Session, batch: PostingBatch, *, posting_date: date, posted_by: int, memo: str = "") -> PostedEntry:
    """Write one batch in the caller's transaction. The caller commits. On an error, roll back."""
    return _write(session, batch, posting_date=posting_date, posted_by=posted_by, memo=memo, reverses=None)


def reverse(
    session: Session, source_type: str, source_id: int, *, posting_date: date, posted_by: int, reason: str
) -> PostedEntry:
    """Write the reversal of a posted document: the stored rows with opposite signs, linked to the original.

    The values are copied, not calculated again. Inactive accounts, variants and locations do not stop
    a reversal. The stock and lot checks still apply: a receipt whose stock is sold cannot be reversed.
    """
    if len(reason.strip()) < 5:
        raise PostingError("reason", "A reversal needs a reason of at least 5 characters")
    original = entry_for(session, source_type, source_id)
    if original is None:
        raise PostingError("not_posted", f"{source_type} {source_id} is not posted")
    codes: dict[int, str] = {r.id: r.code for r in session.execute(text("SELECT id, code FROM acc_accounts"))}
    lines = session.scalars(select(JournalLine).where(JournalLine.entry_id == original.id).order_by(JournalLine.id))
    movements = session.scalars(
        select(StockMovement).where(StockMovement.entry_id == original.id).order_by(StockMovement.id)
    )
    batch = PostingBatch(
        source_type=source_type,
        source_id=source_id,
        journal_lines=[
            JournalLineIn(codes[ln.account_id], debit=ln.debit, credit=ln.credit, party_id=ln.party_id, memo=ln.memo)
            for ln in lines
        ],
        stock_movements=[
            StockMovementIn(m.variant_id, m.location_id, m.quantity, m.value, lot_id=m.lot_id) for m in movements
        ],
    ).reversed()
    return _write(session, batch, posting_date=posting_date, posted_by=posted_by, memo=reason, reverses=original)


# --- Reads ----------------------------------------------------------------------------------


def account_balance(session: Session, account_code: str, party_id: int | None = None) -> Decimal:
    """Debit minus credit of one account, for one party when given."""
    account_id = session.scalar(text("SELECT id FROM acc_accounts WHERE code = :code"), {"code": account_code})
    if account_id is None:
        raise PostingError("unknown_account", f"Account {account_code} does not exist")
    stmt = select(func.coalesce(func.sum(JournalLine.debit - JournalLine.credit), 0)).where(
        JournalLine.account_id == account_id
    )
    if party_id is not None:
        stmt = stmt.where(JournalLine.party_id == party_id)
    return Decimal(session.scalar(stmt) or 0)


def stock_on_hand(session: Session, variant_id: int, location_id: int | None = None) -> Decimal:
    """Quantity in the base unit, at one location or at all locations."""
    stmt = select(func.coalesce(func.sum(StockMovement.quantity), 0)).where(StockMovement.variant_id == variant_id)
    if location_id is not None:
        stmt = stmt.where(StockMovement.location_id == location_id)
    return Decimal(session.scalar(stmt) or 0)


def stock_on_hand_at(session: Session, variant_id: int, location_id: int, day: date) -> Decimal:
    """Quantity at one location through the given posting date."""
    stmt = select(func.coalesce(func.sum(StockMovement.quantity), 0)).where(
        StockMovement.variant_id == variant_id,
        StockMovement.location_id == location_id,
        StockMovement.posting_date <= day,
    )
    return Decimal(session.scalar(stmt) or 0)


def stock_balances(session: Session, location_ids: set[int] | None = None) -> list[StockBalance]:
    """Return non-zero yard stock at each permitted location."""
    rows = session.execute(
        text(
            "SELECT m.variant_id, m.location_id, SUM(m.quantity) AS quantity "
            "FROM led_stock_movements AS m JOIN inv_locations AS l ON l.id = m.location_id "
            "WHERE l.kind = 'yard' AND (:all_locations OR l.id = ANY(:location_ids)) "
            "GROUP BY m.variant_id, m.location_id HAVING SUM(m.quantity) <> 0 "
            "ORDER BY m.variant_id, m.location_id"
        ),
        {"all_locations": location_ids is None, "location_ids": sorted(location_ids or [])},
    )
    return [StockBalance(r.variant_id, r.location_id, Decimal(r.quantity)) for r in rows]


def transit_lot_balances(session: Session, location_ids: set[int] | None = None) -> list[TransitLotBalance]:
    """Return the open lots in each permitted in-transit location."""
    rows = session.execute(
        text(
            "SELECT m.lot_id, m.variant_id, m.location_id, SUM(m.quantity) AS quantity, "
            "l.landed_unit_cost FROM led_stock_movements AS m "
            "JOIN inv_locations AS loc ON loc.id = m.location_id "
            "JOIN led_lots AS l ON l.id = m.lot_id "
            "WHERE loc.kind = 'in_transit' AND (:all_locations OR loc.id = ANY(:location_ids)) "
            "GROUP BY m.lot_id, m.variant_id, m.location_id, l.landed_unit_cost "
            "HAVING SUM(m.quantity) > 0 ORDER BY m.lot_id, m.location_id"
        ),
        {"all_locations": location_ids is None, "location_ids": sorted(location_ids or [])},
    )
    return [
        TransitLotBalance(r.lot_id, r.variant_id, r.location_id, Decimal(r.quantity), Decimal(r.landed_unit_cost))
        for r in rows
    ]


def entry_for(session: Session, source_type: str, source_id: int) -> JournalEntry | None:
    return session.scalar(
        select(JournalEntry).where(
            JournalEntry.source_type == source_type,
            JournalEntry.source_id == source_id,
            JournalEntry.is_reversal.is_(False),
        )
    )
