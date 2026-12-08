"""Fixed value lists for logistics."""

from typing import Literal, get_args

RateBasis = Literal["per_unit", "per_trip", "per_kg"]
RATE_BASES: tuple[str, ...] = get_args(RateBasis)

# "outbound" is used from Phase 3.
TripKind = Literal["purchase", "direct", "transfer", "outbound"]
TRIP_KINDS: tuple[str, ...] = get_args(TripKind)
