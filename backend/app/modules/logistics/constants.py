"""Fixed value lists for logistics."""

from typing import Literal, get_args

RateBasis = Literal["per_unit", "per_trip", "per_kg"]
RATE_BASES: tuple[str, ...] = get_args(RateBasis)

# "outbound" is used from Phase 3.
TripKind = Literal["purchase", "direct", "transfer", "outbound"]
TRIP_KINDS: tuple[str, ...] = get_args(TripKind)

# A trip is open until another document locks it (a goods receipt that waits for approval, or is
# approved) or the trip is cancelled. Only the document that locked a trip can unlock it.
TripStatus = Literal["open", "locked", "cancelled"]
TRIP_STATUSES: tuple[str, ...] = get_args(TripStatus)

ChargeKind = Literal["freight", "trip_charge", "unloading_labour", "other"]
CHARGE_KINDS: tuple[str, ...] = get_args(ChargeKind)

AllocationMethod = Literal["weight", "quantity", "value", "manual"]
ALLOCATION_METHODS: tuple[str, ...] = get_args(AllocationMethod)
