"""Permission codes of the purchasing module."""

from app.modules.platform import register_permissions

VIEW = "purchasing.view"
ORDERS_EDIT = "purchasing.orders.edit"

register_permissions(
    {
        VIEW: "See purchase orders and other purchase documents",
        ORDERS_EDIT: "Add, change, submit, confirm, close, and cancel purchase orders",
    }
)
