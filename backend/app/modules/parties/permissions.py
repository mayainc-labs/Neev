"""Permission codes of the parties module."""

from app.modules.platform import register_permissions

VIEW = "parties.view"
EDIT = "parties.edit"

register_permissions(
    {
        VIEW: "See parties, sites, vehicles, and drivers",
        EDIT: "Add and change parties, GSTINs, sites, vehicles, and drivers",
    }
)
