"""Permission codes of the inventory module."""

from app.modules.platform import register_permissions

VIEW = "inventory.view"
LOCATIONS_EDIT = "inventory.locations.edit"
TRANSFERS_EDIT = "inventory.transfers.edit"
ADJUSTMENTS_EDIT = "inventory.adjustments.edit"

register_permissions(
    {
        VIEW: "See stock transfers and stock adjustments",
        LOCATIONS_EDIT: "Add and change stock locations",
        TRANSFERS_EDIT: "Create, change, submit, and cancel stock transfers",
        ADJUSTMENTS_EDIT: "Create, change, submit, and cancel stock adjustments",
    }
)
