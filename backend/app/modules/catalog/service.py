"""Catalog rules. Every change writes an audit row in the same transaction."""

from collections.abc import Sequence
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

from sqlalchemy import or_, select
from sqlalchemy.orm import Session, selectinload

from app.core.errors import BusinessRuleError, NotFoundError
from app.core.money import qty
from app.modules.catalog.models import (
    Brand,
    BrickMark,
    BrickQuality,
    Product,
    Unit,
    UnitConversion,
    Variant,
)
from app.modules.parties import Party
from app.modules.platform import CurrentUser, record_audit, snapshot

CBM_PLACES = Decimal("0.000001")
MM3_PER_M3 = Decimal(1_000_000_000)


def _get[T](session: Session, model: type[T], key: int, what: str) -> T:
    row = session.get(model, key)
    if row is None:
        raise NotFoundError(what, key)
    return row


def _create(session: Session, user: CurrentUser, row: Any, entity: str) -> Any:
    row.created_by = user.id
    session.add(row)
    session.flush()
    record_audit(session, user, f"{entity}.create", entity, row.id, after=snapshot(row))
    return row


def _update(session: Session, user: CurrentUser, row: Any, entity: str, changes: dict[str, Any]) -> Any:
    before = snapshot(row)
    for name, value in changes.items():
        setattr(row, name, value)
    session.flush()
    after = snapshot(row)
    if after != before:
        record_audit(session, user, f"{entity}.update", entity, row.id, before=before, after=after)
    return row


def _unique_name(session: Session, model: Any, column: Any, value: str, what: str) -> None:
    if session.scalar(select(model).where(column.ilike(value.strip()))) is not None:
        raise BusinessRuleError("duplicate", f"{what} {value} exists already")


def unit_by_code(session: Session, code: str) -> Unit:
    unit = session.scalar(select(Unit).where(Unit.code == code))
    if unit is None:
        raise BusinessRuleError("unknown_unit", f"Unit {code} does not exist")
    return unit


# --- Simple lists ---------------------------------------------------------------------------


def list_units(session: Session) -> Sequence[Unit]:
    return session.scalars(select(Unit).order_by(Unit.code)).all()


def create_unit(session: Session, user: CurrentUser, code: str, name: str) -> Unit:
    _unique_name(session, Unit, Unit.code, code, "Unit")
    return _create(session, user, Unit(code=code, name=name), "unit")  # type: ignore[no-any-return]


def list_marks(session: Session) -> Sequence[BrickMark]:
    return session.scalars(select(BrickMark).order_by(BrickMark.name)).all()


def create_mark(session: Session, user: CurrentUser, name: str, supplier_party_id: int | None) -> BrickMark:
    _unique_name(session, BrickMark, BrickMark.name, name, "Mark")
    if supplier_party_id is not None:
        party = _get(session, Party, supplier_party_id, "Party")
        if "supplier" not in party.kinds:
            raise BusinessRuleError("not_supplier", f"{party.legal_name} is not a supplier")
    mark = BrickMark(name=name.strip(), supplier_party_id=supplier_party_id)
    return _create(session, user, mark, "brick_mark")  # type: ignore[no-any-return]


def list_qualities(session: Session) -> Sequence[BrickQuality]:
    return session.scalars(select(BrickQuality).order_by(BrickQuality.sort_order, BrickQuality.code)).all()


def create_quality(session: Session, user: CurrentUser, code: str, sort_order: int) -> BrickQuality:
    code = code.strip().upper()
    _unique_name(session, BrickQuality, BrickQuality.code, code, "Quality")
    return _create(session, user, BrickQuality(code=code, sort_order=sort_order), "brick_quality")  # type: ignore[no-any-return]


def list_brands(session: Session) -> Sequence[Brand]:
    return session.scalars(select(Brand).order_by(Brand.name)).all()


def create_brand(session: Session, user: CurrentUser, name: str) -> Brand:
    _unique_name(session, Brand, Brand.name, name, "Brand")
    return _create(session, user, Brand(name=name.strip()), "brand")  # type: ignore[no-any-return]


# --- Products -------------------------------------------------------------------------------


def list_products(session: Session, kind: str | None, active: bool | None) -> Sequence[Product]:
    stmt = select(Product).order_by(Product.kind, Product.name)
    if kind:
        stmt = stmt.where(Product.kind == kind)
    if active is not None:
        stmt = stmt.where(Product.active == active)
    return session.scalars(stmt).all()


def create_product(session: Session, user: CurrentUser, data: dict[str, Any]) -> Product:
    _unique_name(session, Product, Product.name, data["name"], "Product")
    unit = unit_by_code(session, data.pop("base_unit"))
    product = Product(**data, base_unit_id=unit.id)
    return _create(session, user, product, "product")  # type: ignore[no-any-return]


def update_product(session: Session, user: CurrentUser, product_id: int, changes: dict[str, Any]) -> Product:
    product = _get(session, Product, product_id, "Product")
    if changes.get("name") and changes["name"].strip().lower() != product.name.lower():
        _unique_name(session, Product, Product.name, changes["name"], "Product")
    return _update(session, user, product, "product", changes)  # type: ignore[no-any-return]


# --- Variants -------------------------------------------------------------------------------


def cbm_per_piece(length_mm: int, width_mm: int, height_mm: int) -> Decimal:
    """L x W x H in mm, as cubic metres with 6 decimal places. 600 x 200 x 150 gives 0.018000."""
    volume = Decimal(length_mm) * Decimal(width_mm) * Decimal(height_mm) / MM3_PER_M3
    return volume.quantize(CBM_PLACES, rounding=ROUND_HALF_UP)


def _weight_text(value: Decimal) -> str:
    return format(value.normalize(), "f")


def _describe(session: Session, product: Product, data: dict[str, Any]) -> tuple[str, str, dict[str, Any]]:
    """Check the columns for the kind. Return the name, the spec key, and the clean columns."""
    kind = product.kind
    fields = {"brick": {"brick_mark_id", "brick_quality_id"}, "aac": {"brand_id", "length_mm", "width_mm", "height_mm"}}
    needed = fields.get(kind, {"brand_id", "kg_per_bag"})
    size_fields = {"length_mm", "width_mm", "height_mm"}
    if kind == "brick" and any(data.get(f) is not None for f in size_fields):
        needed = needed | size_fields  # A brick size is optional, but it needs all three numbers.
    all_spec = {"brick_mark_id", "brick_quality_id", "brand_id", "length_mm", "width_mm", "height_mm", "kg_per_bag"}
    missing = sorted(f for f in needed if data.get(f) is None)
    extra = sorted(f for f in all_spec - needed if data.get(f) is not None)
    if missing:
        raise BusinessRuleError("variant_fields", f"A {kind} variant needs: {', '.join(missing)}")
    if extra:
        raise BusinessRuleError("variant_fields", f"A {kind} variant does not use: {', '.join(extra)}")
    clean = {f: data[f] for f in needed}
    if kind == "brick":
        mark = _get(session, BrickMark, data["brick_mark_id"], "Mark")
        quality = _get(session, BrickQuality, data["brick_quality_id"], "Quality")
        name, key = f"{product.name} - {mark.name} {quality.code}", f"m{mark.id}-q{quality.id}"
        if "length_mm" in clean:
            size = f"{data['length_mm']}x{data['width_mm']}x{data['height_mm']}"
            clean["cbm_per_piece"] = cbm_per_piece(data["length_mm"], data["width_mm"], data["height_mm"])
            name, key = f"{name} {size} mm", f"{key}-{size}"
        return name, key, clean
    brand = _get(session, Brand, data["brand_id"], "Brand")
    if kind == "aac":
        size = f"{data['length_mm']}x{data['width_mm']}x{data['height_mm']}"
        clean["cbm_per_piece"] = cbm_per_piece(data["length_mm"], data["width_mm"], data["height_mm"])
        key = f"b{brand.id}-{data['length_mm']}x{data['width_mm']}x{data['height_mm']}"
        return f"{product.name} - {brand.name} {size} mm", key, clean
    kg = _weight_text(Decimal(data["kg_per_bag"]))
    return f"{product.name} - {brand.name} {kg} kg", f"b{brand.id}-{kg}", clean


def list_variants(
    session: Session, product_id: int | None, kind: str | None, q: str | None, active: bool | None
) -> Sequence[Variant]:
    stmt = select(Variant).order_by(Variant.name)
    if product_id:
        stmt = stmt.where(Variant.product_id == product_id)
    if kind:
        stmt = stmt.where(Variant.kind == kind)
    if q:
        stmt = stmt.where(or_(*[Variant.name.ilike(f"%{word}%") for word in q.split()]))
    if active is not None:
        stmt = stmt.where(Variant.active == active)
    return session.scalars(stmt).all()


def get_variant(session: Session, variant_id: int) -> Variant:
    variant = session.scalar(select(Variant).where(Variant.id == variant_id).options(selectinload(Variant.conversions)))
    if variant is None:
        raise NotFoundError("Variant", variant_id)
    return variant


def _set_conversion(
    session: Session, user: CurrentUser, variant: Variant, from_unit: Unit, to_unit: Unit, factor: Decimal
) -> UnitConversion:
    if from_unit.id == to_unit.id:
        raise BusinessRuleError("same_unit", "A conversion needs two different units")
    row = session.scalar(
        select(UnitConversion).where(
            UnitConversion.variant_id == variant.id,
            UnitConversion.from_unit_id == from_unit.id,
            UnitConversion.to_unit_id == to_unit.id,
        )
    )
    if row is None:
        row = UnitConversion(variant_id=variant.id, from_unit_id=from_unit.id, to_unit_id=to_unit.id, factor=factor)
        result: UnitConversion = _create(session, user, row, "unit_conversion")
        return result
    updated: UnitConversion = _update(session, user, row, "unit_conversion", {"factor": factor})
    return updated


def create_variant(session: Session, user: CurrentUser, data: dict[str, Any]) -> Variant:
    product = _get(session, Product, data["product_id"], "Product")
    if not product.active:
        raise BusinessRuleError("product_inactive", f"{product.name} is not active")
    name, key, clean = _describe(session, product, data)
    clash = session.scalar(select(Variant).where(Variant.product_id == product.id, Variant.spec_key == key))
    if clash is not None:
        raise BusinessRuleError("duplicate_variant", f"The variant {clash.name} exists already")
    variant = Variant(
        product_id=product.id,
        kind=product.kind,
        name=name,
        spec_key=key,
        standard_weight_kg=data["standard_weight_kg"],
        loss_tolerance_pct=data.get("loss_tolerance_pct", Decimal("0")),
        **clean,
    )
    _create(session, user, variant, "variant")
    base = session.get(Unit, product.base_unit_id)
    assert base is not None
    kg = session.scalar(select(Unit).where(Unit.code == "kg"))
    if kg is not None and base.id != kg.id:
        _set_conversion(session, user, variant, base, kg, Decimal(data["standard_weight_kg"]))
    cbm = session.scalar(select(Unit).where(Unit.code == "cbm"))
    if variant.cbm_per_piece is not None and cbm is not None:
        _set_conversion(session, user, variant, base, cbm, variant.cbm_per_piece)
    session.expire(variant, ["conversions"])
    return get_variant(session, variant.id)


def update_variant(session: Session, user: CurrentUser, variant_id: int, changes: dict[str, Any]) -> Variant:
    variant = get_variant(session, variant_id)
    _update(session, user, variant, "variant", changes)
    if changes.get("standard_weight_kg") is not None:
        product = _get(session, Product, variant.product_id, "Product")
        base = session.get(Unit, product.base_unit_id)
        kg = session.scalar(select(Unit).where(Unit.code == "kg"))
        if base is not None and kg is not None and base.id != kg.id:
            _set_conversion(session, user, variant, base, kg, changes["standard_weight_kg"])
    session.expire(variant, ["conversions"])
    return get_variant(session, variant_id)


def add_conversion(
    session: Session, user: CurrentUser, variant_id: int, from_code: str, to_code: str, factor: Decimal
) -> UnitConversion:
    variant = get_variant(session, variant_id)
    return _set_conversion(
        session, user, variant, unit_by_code(session, from_code), unit_by_code(session, to_code), factor
    )


def _factor(session: Session, variant: Variant, from_id: int, to_id: int) -> Decimal | None:
    for c in variant.conversions:
        if c.from_unit_id == from_id and c.to_unit_id == to_id:
            return c.factor
        if c.from_unit_id == to_id and c.to_unit_id == from_id:
            return Decimal(1) / c.factor
    return None


def convert(session: Session, variant_id: int, quantity: Decimal, from_code: str, to_code: str) -> Decimal:
    """Convert a quantity of one variant. Uses a direct conversion, or goes through the base unit."""
    variant = get_variant(session, variant_id)
    src, dst = unit_by_code(session, from_code), unit_by_code(session, to_code)
    if src.id == dst.id:
        return qty(quantity)
    direct = _factor(session, variant, src.id, dst.id)
    if direct is not None:
        return qty(quantity * direct)
    product = _get(session, Product, variant.product_id, "Product")
    base = product.base_unit_id
    to_base = Decimal(1) if src.id == base else _factor(session, variant, src.id, base)
    from_base = Decimal(1) if dst.id == base else _factor(session, variant, base, dst.id)
    if to_base is None or from_base is None:
        raise BusinessRuleError("no_conversion", f"{variant.name} has no conversion from {from_code} to {to_code}")
    return qty(quantity * to_base * from_base)
