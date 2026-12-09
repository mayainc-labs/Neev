"""Vehicles, drivers, trips, load lines, freight rates, loading rules, reconciliation. Prefix: log_

Public interface for other modules.
"""

from app.modules.logistics import permissions as permissions
from app.modules.logistics.constants import RATE_BASES, TRIP_KINDS, RateBasis, TripKind
from app.modules.logistics.models import Trip, TripCharge, TripLine
from app.modules.logistics.service import (
    ReturnLocationCheck,
    TripGuard,
    get_trip,
    lock_trip,
    register_return_location_check,
    register_trip_guard,
    unlock_trip,
)

__all__ = [
    "RATE_BASES",
    "TRIP_KINDS",
    "RateBasis",
    "ReturnLocationCheck",
    "Trip",
    "TripCharge",
    "TripGuard",
    "TripKind",
    "TripLine",
    "get_trip",
    "lock_trip",
    "permissions",
    "register_return_location_check",
    "register_trip_guard",
    "unlock_trip",
]
