"""Locations, lots, stock reports, transfers, adjustments, costing pools.

Prefix: inv_ (ledger rows are in app.posting).

Public interface for other modules.
"""

from app.modules.inventory import documents as documents  # registers the document types and handlers
from app.modules.inventory import permissions as permissions
from app.modules.inventory.models import Location
from app.modules.inventory.service import can_use_location, user_location_ids

__all__ = ["Location", "can_use_location", "permissions", "user_location_ids"]
