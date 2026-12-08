"""Provisional stock document posting for a sample-data demo."""

from decimal import Decimal

from app.core.config import get_settings
from app.core.errors import BusinessRuleError
from app.core.money import money
from app.modules.inventory.models import Adjustment, Location, Transfer
from app.posting import JournalLineIn, PostingBatch, StockMovementIn, register_source_types

TRANSFER = "stock_transfer"
ADJUSTMENT = "stock_adjustment"
register_source_types(TRANSFER, ADJUSTMENT)


def _local_demo_only() -> None:
    settings = get_settings()
    if not settings.allows_provisional_posting:
        raise BusinessRuleError("ca_review", "The CA must approve the stock posting rules before production use")


def transfer_batch(transfer: Transfer, source: Location, target: Location) -> PostingBatch:
    """Move one yard's stock to another yard at the source pool cost."""
    _local_demo_only()
    if source.kind != "yard" or target.kind != "yard":
        raise BusinessRuleError("transfer_rule", "The local demo supports yard to yard transfers only")
    if source.gst_registration_id != target.gst_registration_id:
        raise BusinessRuleError("gst_transfer", "The CA must define the rule for separate GST registrations")
    movements: list[StockMovementIn] = []
    for line in transfer.lines:
        if line.lot_id is not None:
            raise BusinessRuleError("transfer_lot", "A yard transfer does not name a lot")
        source_index = len(movements)
        movements.append(StockMovementIn(line.variant_id, source.id, -line.quantity, None))
        movements.append(
            StockMovementIn(line.variant_id, target.id, line.quantity, None, value_from_index=source_index)
        )
    return PostingBatch(TRANSFER, transfer.id, stock_movements=movements)


def adjustment_batch(adjustment: Adjustment, location: Location) -> PostingBatch:
    """Use the pool cost for a loss and the documented cost for an excess."""
    _local_demo_only()
    if location.kind != "yard":
        raise BusinessRuleError("adjustment_rule", "The local demo adjusts yard stock only")
    movements: list[StockMovementIn] = []
    journal: list[JournalLineIn] = []
    for line in adjustment.lines:
        index = len(movements)
        if line.quantity < 0:
            movements.append(StockMovementIn(line.variant_id, location.id, line.quantity, None))
            journal.extend(
                (
                    JournalLineIn("DEMO-LOSS", stock_value_index=index, stock_value_side="debit"),
                    JournalLineIn("DEMO-STOCK", stock_value_index=index, stock_value_side="credit"),
                )
            )
        else:
            if line.unit_cost is None:
                raise BusinessRuleError("unit_cost", "Stock that goes in needs a documented unit cost")
            value = money(line.quantity * line.unit_cost)
            movements.append(StockMovementIn(line.variant_id, location.id, line.quantity, value))
            if value > Decimal(0):
                journal.extend(
                    (
                        JournalLineIn("DEMO-STOCK", debit=value),
                        JournalLineIn("DEMO-STOCK-DIFF", credit=value),
                    )
                )
    return PostingBatch(ADJUSTMENT, adjustment.id, journal, movements)
