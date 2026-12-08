"""Permission codes and document types of the logistics module."""

from app.modules.platform import DocumentType, register_document_types, register_permissions

VIEW = "logistics.view"
TRIPS_EDIT = "logistics.trips.edit"

register_permissions(
    {
        VIEW: "See trips and their charges",
        TRIPS_EDIT: "Add, change, and cancel trips and their charges",
    }
)
register_document_types({"trip": DocumentType("Trips", "TRP")})
