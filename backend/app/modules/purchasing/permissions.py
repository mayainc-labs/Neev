"""Permission codes of the purchasing module."""

from app.modules.platform import register_permissions

VIEW = "purchasing.view"
ORDERS_EDIT = "purchasing.orders.edit"
RECEIPTS_EDIT = "purchasing.receipts.edit"
BILLS_EDIT = "purchasing.bills.edit"

register_permissions(
    {
        VIEW: "See purchase orders and other purchase documents",
        ORDERS_EDIT: "Add, change, submit, confirm, close, and cancel purchase orders",
        RECEIPTS_EDIT: "Add, change, submit, and cancel goods receipts; ask to write off a claim",
        BILLS_EDIT: "Add, change, submit, and cancel supplier bills",
    }
)
