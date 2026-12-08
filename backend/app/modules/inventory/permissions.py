"""Permission codes of the inventory module."""

from app.modules.platform import register_permissions

LOCATIONS_EDIT = "inventory.locations.edit"

register_permissions({LOCATIONS_EDIT: "Add and change stock locations"})
