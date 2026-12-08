"""Permission codes of the catalog module."""

from app.modules.platform import register_permissions

VIEW = "catalog.view"
EDIT = "catalog.edit"

register_permissions(
    {
        VIEW: "See products, variants, and units",
        EDIT: "Add and change products, variants, units, and conversions",
    }
)
