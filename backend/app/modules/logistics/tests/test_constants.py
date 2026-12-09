from typing import get_args

from app.modules.logistics import RATE_BASES, TRIP_KINDS, RateBasis, TripKind


def test_rate_bases_match_the_literal() -> None:
    assert RATE_BASES == get_args(RateBasis)
    assert set(RATE_BASES) == {"per_unit", "per_trip", "per_kg"}


def test_trip_kinds_match_the_literal() -> None:
    assert TRIP_KINDS == get_args(TripKind)
    assert set(TRIP_KINDS) == {"purchase", "direct", "transfer", "outbound", "return"}
