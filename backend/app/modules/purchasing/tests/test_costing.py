"""Work package 13: the landed-cost function (pure, no database)."""

from collections.abc import Mapping, Sequence
from decimal import Decimal as D

import pytest

from app.core.errors import BusinessRuleError
from app.modules.purchasing.costing import ChargeInput, CostResult, LineCostInput, LineInput, compute


def line(
    i: int, declared: str, accepted: str, rate: str = "10", wpu: str = "2", tol: str = "0", **kw: object
) -> LineInput:
    return LineInput(
        id=i,
        line_no=i,
        weight_per_unit=D(wpu),
        declared=D(declared),
        accepted=D(accepted),
        rate=D(rate),
        tolerance_pct=D(tol),
        **kw,  # type: ignore[arg-type]
    )


def check_exact(
    result: CostResult, lines: list[LineInput], charges: list[ChargeInput], costs: Sequence[LineCostInput] = ()
) -> None:
    """Landed values plus abnormal values equal every input, to the paisa."""
    goods = sum((r.goods_value for r in result.lines), D(0))
    inputs = goods + sum((c.amount for c in charges), D(0)) + sum((c.amount for c in costs), D(0))
    inputs += sum((x.non_creditable_tax for x in lines), D(0))
    outputs = sum((r.landed_value + r.abnormal_value for r in result.lines), D(0))
    assert outputs == inputs
    assert result.totals.total_cost == inputs
    for c in result.charges:
        assert sum(c.shares.values(), D(0)) == c.amount


def test_no_loss() -> None:
    lines = [line(1, "100", "100")]
    r = compute(lines, [])
    x = r.lines[0]
    assert (x.goods_value, x.total_cost, x.abnormal_value, x.landed_value) == (D("1000.00"),) * 2 + (
        D("0.00"),
        D("1000.00"),
    )
    assert x.landed_unit_cost == D("10.0000")
    assert not x.excess


def test_normal_loss_only_stays_in_cost() -> None:
    lines = [line(1, "100", "98", tol="3")]  # loss 2, tolerance 3
    x = compute(lines, []).lines[0]
    assert x.normal_loss_qty == D("2.0000") and x.abnormal_loss_qty == 0
    assert x.abnormal_value == 0
    assert x.landed_value == D("1000.00")
    assert x.landed_unit_cost == D("10.2041")  # 1000 / 98


def test_abnormal_loss_goes_to_the_claim() -> None:
    lines = [line(1, "100", "90", tol="2")]  # loss 10, normal 2, abnormal 8
    charges = [ChargeInput(1, "freight", D("500"))]
    r = compute(lines, charges)
    x = r.lines[0]
    assert x.normal_loss_qty == D("2.0000") and x.abnormal_loss_qty == D("8.0000")
    assert x.total_cost == D("1500.00")
    assert x.abnormal_value == D("122.45")  # 8 x 1500 / 98
    assert x.landed_value == D("1377.55")
    check_exact(r, lines, charges)


def test_fully_lost_line_sends_all_cost_to_the_claim() -> None:
    lines = [line(1, "50", "0"), line(2, "50", "50")]
    charges = [ChargeInput(1, "freight", D("100"), "quantity")]
    r = compute(lines, charges)
    lost = r.lines[0]
    assert lost.total_cost == D("550.00") and lost.abnormal_value == D("550.00") and lost.landed_value == 0
    assert lost.landed_unit_cost is None
    check_exact(r, lines, charges)


def test_excess_is_valued_on_accepted_with_no_loss() -> None:
    lines = [line(1, "100", "104", tol="5")]
    x = compute(lines, []).lines[0]
    assert x.excess and x.normal_loss_qty == 0 and x.abnormal_loss_qty == 0
    assert x.base_quantity == D("104") and x.goods_value == D("1040.00")
    assert x.landed_unit_cost == D("10.0000")


def test_split_by_weight_quantity_and_value() -> None:
    lines = [line(1, "100", "100", rate="10", wpu="1"), line(2, "100", "100", rate="30", wpu="3")]

    def by(method: str) -> Mapping[int, D]:
        return compute(lines, [ChargeInput(1, "other", D("400"), method)]).charges[0].shares

    assert by("weight") == {1: D("100.00"), 2: D("300.00")}
    assert by("quantity") == {1: D("200.00"), 2: D("200.00")}
    assert by("value") == {1: D("100.00"), 2: D("300.00")}


def test_manual_shares() -> None:
    lines = [line(1, "10", "10"), line(2, "10", "10")]
    ok = ChargeInput(1, "other", D("100"), "manual", {1: D("30"), 2: D("70")})
    assert compute(lines, [ok]).charges[0].shares == {1: D("30.00"), 2: D("70.00")}
    bad = ChargeInput(1, "other", D("100"), "manual", {1: D("30"), 2: D("60")})
    with pytest.raises(BusinessRuleError) as e:
        compute(lines, [bad])
    assert e.value.code == "manual_share"
    with pytest.raises(BusinessRuleError):
        compute(lines, [ChargeInput(1, "other", D("100"), "manual", {9: D("100")})])


def test_included_and_not_applicable_lines_are_removed_from_the_base() -> None:
    # AAC freight included, BJM freight extra: the freight falls on the BJM line only (design H4).
    aac = line(1, "100", "100", freight_flag="included", unloading_flag="separate", other_flag="not_applicable")
    bjm = line(2, "10", "10")
    r = compute(
        [aac, bjm], [ChargeInput(1, "freight", D("300")), ChargeInput(2, "unloading_labour", D("90"), "quantity")]
    )
    freight, unloading = r.charges
    assert freight.shares == {1: D("0"), 2: D("300.00")} and freight.removed_line_ids == (1,)
    assert unloading.shares[1] == D("81.82") and unloading.shares[2] == D("8.18")  # AAC unloading is separate
    # trip_charge uses the "other" flag: not_applicable on the AAC line removes it.
    t = compute([aac, bjm], [ChargeInput(3, "trip_charge", D("50"))]).charges[0]
    assert t.shares == {1: D("0"), 2: D("50.00")}
    # `other` has no flag: it is always allocated.
    o = compute([aac, bjm], [ChargeInput(4, "other", D("50"), "quantity")]).charges[0]
    assert o.removed_line_ids == () and o.shares[1] > 0


def test_refused_when_no_line_is_left() -> None:
    aac = line(1, "100", "100", freight_flag="included", unloading_flag="separate", other_flag="separate")
    with pytest.raises(BusinessRuleError) as e:
        compute([aac], [ChargeInput(1, "freight", D("300"))])
    assert e.value.code == "included_cost"


def test_manual_share_on_removed_line_and_line_cost_of_included_kind_are_refused() -> None:
    aac = line(1, "100", "100", freight_flag="included", unloading_flag="separate", other_flag="separate")
    bjm = line(2, "10", "10")
    with pytest.raises(BusinessRuleError) as e:
        compute([aac, bjm], [ChargeInput(1, "freight", D("100"), "manual", {1: D("10"), 2: D("90")})])
    assert e.value.code == "included_cost"
    with pytest.raises(BusinessRuleError) as e:
        compute([aac, bjm], [], [LineCostInput(1, "freight", D("10"))])
    assert e.value.code == "included_cost"
    ok = compute([aac, bjm], [], [LineCostInput(1, "unloading_labour", D("10")), LineCostInput(2, "freight", D("5"))])
    assert ok.lines[0].line_costs == D("10.00") and ok.lines[1].line_costs == D("5.00")


def test_zero_base_is_refused() -> None:
    free = line(1, "10", "10", rate="0")
    with pytest.raises(BusinessRuleError) as e:
        compute([free], [ChargeInput(1, "freight", D("10"), "value")])
    assert e.value.code == "zero_base"
    no_weight = line(1, "10", "10", wpu="0")
    with pytest.raises(BusinessRuleError):
        compute([no_weight], [ChargeInput(1, "freight", D("10"), "weight")])


def test_rounding_remainder_goes_to_the_largest_base_then_lowest_line_no() -> None:
    lines = [line(i, "1", "1", rate="1") for i in (1, 2, 3)]
    shares = compute(lines, [ChargeInput(1, "other", D("100"), "quantity")]).charges[0].shares
    assert shares == {1: D("33.34"), 2: D("33.33"), 3: D("33.33")}  # equal bases: lowest line_no
    lines = [line(1, "1", "1"), line(2, "2", "2"), line(3, "1", "1")]
    shares = compute(lines, [ChargeInput(1, "other", D("100"), "quantity")]).charges[0].shares
    assert shares == {1: D("25.00"), 2: D("50.00"), 3: D("25.00")}
    lines = [line(1, "1", "1"), line(2, "1", "1"), line(3, "1", "1"), line(4, "3", "3")]
    shares = compute(lines, [ChargeInput(1, "other", D("10"), "quantity")]).charges[0].shares
    assert sum(shares.values(), D(0)) == D("10")
    assert shares == {
        1: D("1.67"),
        2: D("1.67"),
        3: D("1.67"),
        4: D("4.99"),
    }  # 3 x 1.67 = 5.01, so the remainder -0.01 goes to line 4


def test_everything_adds_up_to_the_paisa() -> None:
    lines = [
        line(1, "333", "320", rate="7.3333", wpu="3.2", tol="1", non_creditable_tax=D("12.34")),
        line(
            2,
            "17",
            "17",
            rate="123.4567",
            wpu="40",
            freight_flag="included",
            unloading_flag="separate",
            other_flag="separate",
        ),
        line(3, "1001", "0", rate="0.99", wpu="9.7"),
        line(4, "50", "55", rate="3.1415", wpu="10"),
    ]
    charges = [
        ChargeInput(1, "freight", D("1234.57"), "weight"),
        ChargeInput(2, "unloading_labour", D("777.77"), "quantity"),
        ChargeInput(3, "trip_charge", D("99.99"), "value"),
        ChargeInput(4, "other", D("10.01"), "manual", {1: D("3.33"), 2: D("3.33"), 3: D("0.01"), 4: D("3.34")}),
    ]
    costs = [LineCostInput(1, "other", D("5.55")), LineCostInput(4, "unloading_labour", D("1.11"))]
    r = compute(lines, charges, costs)
    check_exact(r, lines, charges, costs)
    assert r.totals.landed_value + r.totals.abnormal_value == r.totals.total_cost


def test_fully_lost_line_goes_to_the_claim_also_at_full_tolerance() -> None:
    lines = [line(1, "10", "0", tol="100")]
    x = compute(lines, []).lines[0]
    assert (x.normal_loss_qty, x.abnormal_loss_qty) == (D("0"), D("10"))
    assert x.abnormal_value == x.total_cost
    assert x.landed_value == D("0.00")
    assert x.landed_unit_cost is None
