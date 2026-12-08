"""The landed-cost function. Pure: no database, no clock, only `Decimal`.

It takes the lines of a goods receipt, the trip charges, and the costs of single lines. It returns
the cost of every line, split into stock (landed value) and abnormal loss (a claim). All money
adds up exactly: the sum of the landed values and the abnormal values is the sum of all inputs.

Rounding order (design 4):

1. Goods value of a line = money(Q x rate).
2. Each charge is split over the lines. Share = money(amount x base / total base). The remainder
   goes to the line with the largest base (tie: lowest line number).
3. Total cost = goods value + non-creditable tax + charge shares + line costs.
4. Abnormal value = money(abnormal quantity x total cost / (accepted + abnormal quantity)).
   When nothing is accepted, all the cost is abnormal value.
5. Landed value = total cost - abnormal value. Landed unit cost = rate4(landed value / accepted).

Q is the declared quantity. For a line with excess (accepted more than declared), Q is the
accepted quantity. Normal loss stays in the stock cost (decision D6).

Open point P8 (the CA must confirm): the abnormal-loss value uses the cost per good unit,
total cost / (declared - normal loss).
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from decimal import Decimal

from app.core.errors import BusinessRuleError
from app.core.money import money, qty, rate

ZERO = Decimal(0)

# The kind of a charge or of a line cost, and the inclusion flag of the order line that governs it.
# `other` has no flag: it is always allocated. Note: the order line column `other_inclusion`
# governs the kind `trip_charge`, not the kind `other`.
KIND_FLAG = {"freight": "freight", "unloading_labour": "unloading", "trip_charge": "other"}

# An order line says that a cost is part of the supplier's rate (`included`) or does not apply.
# Then no separate charge of that kind may fall on the line.
EXCLUDING_FLAGS = ("included", "not_applicable")

METHODS = ("weight", "quantity", "value", "manual")


@dataclass(frozen=True)
class LineInput:
    id: int
    line_no: int
    weight_per_unit: Decimal
    declared: Decimal
    accepted: Decimal
    rate: Decimal
    tolerance_pct: Decimal = ZERO
    non_creditable_tax: Decimal = ZERO
    # The inclusion flags of the order line: freight, unloading, other. None = not an AAC line.
    # The value `separate` (or `extra`) means: the cost is billed apart, so it is allocated.
    freight_flag: str | None = None
    unloading_flag: str | None = None
    other_flag: str | None = None


@dataclass(frozen=True)
class ChargeInput:
    id: int
    kind: str
    amount: Decimal
    method: str = "weight"
    # For `manual`: the share of each line (line id to amount). The shares must add up to the amount.
    manual_shares: Mapping[int, Decimal] = field(default_factory=dict)


@dataclass(frozen=True)
class LineCostInput:
    line_id: int
    kind: str
    amount: Decimal


@dataclass(frozen=True)
class LineResult:
    id: int
    line_no: int
    base_quantity: Decimal  # Q
    normal_loss_qty: Decimal
    abnormal_loss_qty: Decimal
    excess: bool
    weight_per_unit: Decimal
    tolerance_pct: Decimal
    rate: Decimal
    goods_value: Decimal
    non_creditable_tax: Decimal
    line_costs: Decimal
    charge_share: Decimal
    total_cost: Decimal
    abnormal_value: Decimal
    landed_value: Decimal
    landed_unit_cost: Decimal | None  # None when nothing is accepted


@dataclass(frozen=True)
class ChargeResult:
    id: int
    kind: str
    amount: Decimal
    method: str
    shares: Mapping[int, Decimal]  # line id to share, for every line (0 for a removed line)
    removed_line_ids: tuple[int, ...]


@dataclass(frozen=True)
class Totals:
    goods_value: Decimal
    non_creditable_tax: Decimal
    line_costs: Decimal
    charge_share: Decimal
    total_cost: Decimal
    abnormal_value: Decimal
    landed_value: Decimal


@dataclass(frozen=True)
class CostResult:
    lines: tuple[LineResult, ...]
    charges: tuple[ChargeResult, ...]
    totals: Totals


def _flag_of(line: LineInput, kind: str) -> str | None:
    name = KIND_FLAG.get(kind)
    if name is None:
        return None
    return {"freight": line.freight_flag, "unloading": line.unloading_flag, "other": line.other_flag}[name]


def _is_removed(line: LineInput, kind: str) -> bool:
    return _flag_of(line, kind) in EXCLUDING_FLAGS


def _losses(line: LineInput) -> tuple[Decimal, Decimal, Decimal, bool]:
    """Return Q, normal loss, abnormal loss, and the excess flag."""
    if line.declared <= 0:
        raise BusinessRuleError("declared_quantity", f"Line {line.line_no}: the declared quantity must be above zero")
    if line.accepted < 0:
        raise BusinessRuleError("accepted_quantity", f"Line {line.line_no}: the accepted quantity is below zero")
    loss = line.declared - line.accepted
    if line.accepted == 0:  # a fully lost line: all of it goes to the claim, also at 100% tolerance
        return line.declared, ZERO, line.declared, False
    if loss < 0:  # excess: no loss, and the line is valued on the accepted quantity
        return line.accepted, ZERO, ZERO, True
    normal = qty(min(loss, line.declared * line.tolerance_pct / 100))
    return line.declared, normal, loss - normal, False


def _split(amount: Decimal, bases: Mapping[int, Decimal], line_numbers: Mapping[int, int]) -> dict[int, Decimal]:
    """Split an amount in proportion to the bases. The remainder goes to the largest base."""
    total = sum(bases.values(), ZERO)
    shares = {line_id: money(amount * base / total) for line_id, base in bases.items()}
    remainder = amount - sum(shares.values(), ZERO)
    if remainder != 0:
        # Largest base first; for equal bases, the lowest line number.
        target = min(bases, key=lambda line_id: (-bases[line_id], line_numbers[line_id]))
        shares[target] += remainder
    return shares


def _allocate(
    charge: ChargeInput,
    lines: Sequence[LineInput],
    base_quantity: Mapping[int, Decimal],
    goods_value: Mapping[int, Decimal],
) -> ChargeResult:
    removed = tuple(line.id for line in lines if _is_removed(line, charge.kind))
    kept = [line for line in lines if line.id not in removed]
    if charge.method not in METHODS:
        raise BusinessRuleError("allocation_method", f"Unknown allocation method {charge.method}")
    if charge.amount < 0:
        raise BusinessRuleError("charge_amount", "A charge amount cannot be below zero")
    if not kept:
        raise BusinessRuleError(
            "included_cost",
            f"The {charge.kind} charge of {charge.amount} has no line to fall on: "
            "every line has this cost inside its rate, or it does not apply",
        )
    shares: dict[int, Decimal] = {line.id: ZERO for line in lines}

    if charge.method == "manual":
        known = {line.id for line in lines}
        for line_id, value in charge.manual_shares.items():
            if line_id not in known:
                raise BusinessRuleError(
                    "manual_share", f"A manual share names line {line_id}, which is not on the receipt"
                )
            if value < 0:
                raise BusinessRuleError("manual_share", "A manual share cannot be below zero")
            if value > 0 and line_id in removed:
                raise BusinessRuleError(
                    "included_cost",
                    f"A manual share of the {charge.kind} charge falls on a line that has this cost inside its rate",
                )
            shares[line_id] = money(value)
        if sum(shares.values(), ZERO) != charge.amount:
            raise BusinessRuleError(
                "manual_share", f"The manual shares of the {charge.kind} charge must add up to {charge.amount}"
            )
        return ChargeResult(charge.id, charge.kind, charge.amount, charge.method, shares, removed)

    if charge.method == "weight":
        bases = {line.id: base_quantity[line.id] * line.weight_per_unit for line in kept}
    elif charge.method == "quantity":
        bases = {line.id: base_quantity[line.id] for line in kept}
    else:
        bases = {line.id: goods_value[line.id] for line in kept}
    if sum(bases.values(), ZERO) <= 0:
        if charge.amount == 0:
            return ChargeResult(charge.id, charge.kind, charge.amount, charge.method, shares, removed)
        raise BusinessRuleError(
            "zero_base", f"The {charge.kind} charge cannot be split by {charge.method}: the base adds up to zero"
        )
    shares.update(_split(charge.amount, bases, {line.id: line.line_no for line in kept}))
    return ChargeResult(charge.id, charge.kind, charge.amount, charge.method, shares, removed)


def compute(
    lines: Sequence[LineInput], charges: Sequence[ChargeInput], line_costs: Sequence[LineCostInput] = ()
) -> CostResult:
    """Work out the landed cost of a goods receipt. Raise BusinessRuleError when the input is not usable."""
    by_id = {line.id: line for line in lines}
    if len(by_id) != len(lines):
        raise BusinessRuleError("line_id", "Two lines have the same id")
    losses = {line.id: _losses(line) for line in lines}
    base_quantity = {line_id: loss[0] for line_id, loss in losses.items()}
    goods_value = {line.id: money(base_quantity[line.id] * line.rate) for line in lines}

    charge_results = tuple(_allocate(charge, lines, base_quantity, goods_value) for charge in charges)

    own_costs = {line.id: ZERO for line in lines}
    for cost in line_costs:
        line = by_id.get(cost.line_id)
        if line is None:
            raise BusinessRuleError("line_cost", f"A line cost names line {cost.line_id}, which is not on the receipt")
        if cost.amount < 0:
            raise BusinessRuleError("line_cost", "A line cost cannot be below zero")
        if _is_removed(line, cost.kind):
            raise BusinessRuleError(
                "included_cost",
                f"Line {line.line_no}: a {cost.kind} cost is refused, because the order line has it "
                "inside its rate or it does not apply",
            )
        own_costs[line.id] += money(cost.amount)

    results = []
    for line in lines:
        q, normal, abnormal, excess = losses[line.id]
        share = sum((c.shares[line.id] for c in charge_results), ZERO)
        total = goods_value[line.id] + money(line.non_creditable_tax) + share + own_costs[line.id]
        if abnormal == 0:
            abnormal_value = ZERO
        elif line.accepted == 0:
            abnormal_value = total
        else:
            abnormal_value = money(abnormal * total / (line.accepted + abnormal))
        landed = total - abnormal_value
        results.append(
            LineResult(
                id=line.id,
                line_no=line.line_no,
                base_quantity=q,
                normal_loss_qty=normal,
                abnormal_loss_qty=abnormal,
                excess=excess,
                weight_per_unit=line.weight_per_unit,
                tolerance_pct=line.tolerance_pct,
                rate=line.rate,
                goods_value=goods_value[line.id],
                non_creditable_tax=money(line.non_creditable_tax),
                line_costs=own_costs[line.id],
                charge_share=share,
                total_cost=total,
                abnormal_value=abnormal_value,
                landed_value=landed,
                landed_unit_cost=rate(landed / line.accepted) if line.accepted > 0 else None,
            )
        )
    totals = Totals(
        goods_value=sum((r.goods_value for r in results), ZERO),
        non_creditable_tax=sum((r.non_creditable_tax for r in results), ZERO),
        line_costs=sum((r.line_costs for r in results), ZERO),
        charge_share=sum((r.charge_share for r in results), ZERO),
        total_cost=sum((r.total_cost for r in results), ZERO),
        abnormal_value=sum((r.abnormal_value for r in results), ZERO),
        landed_value=sum((r.landed_value for r in results), ZERO),
    )
    return CostResult(tuple(results), charge_results, totals)
