"""Catalog tables. Prefix: cat_.

Stock is kept in the base unit of the product only (piece for bricks and AAC, bag for BJM).
CBM and kg are views, calculated with the conversions of the variant (scope 4.2).
The GST rate is not here: the CA gives the rates (rule 9).
"""

from decimal import Decimal

from sqlalchemy import Boolean, CheckConstraint, ForeignKey, Integer, Numeric, String, UniqueConstraint, text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.db import Base
from app.core.tenancy import TenantMixin
from app.modules.platform import Audited

PRODUCT_KINDS = ("brick", "aac", "bjm")


class Unit(TenantMixin, Audited, Base):
    __tablename__ = "cat_units"
    __table_args__ = (UniqueConstraint("org_id", "code", name="uq_cat_units_org_code"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(16))
    name: Mapped[str] = mapped_column(String(64))


class Product(TenantMixin, Audited, Base):
    __tablename__ = "cat_products"
    __table_args__ = (
        UniqueConstraint("org_id", "name", name="uq_cat_products_org_name"),
        CheckConstraint("kind IN ('brick', 'aac', 'bjm')", name="kind"),
        CheckConstraint("hsn_code ~ '^([0-9]{4}|[0-9]{6}|[0-9]{8})$'", name="hsn_code"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    kind: Mapped[str] = mapped_column(String(8))
    name: Mapped[str] = mapped_column(String(200))
    hsn_code: Mapped[str] = mapped_column(String(8))
    base_unit_id: Mapped[int] = mapped_column(ForeignKey("cat_units.id"))
    active: Mapped[bool] = mapped_column(Boolean, server_default=text("true"))


class BrickMark(TenantMixin, Audited, Base):
    """The brand of a bhatta's bricks."""

    __tablename__ = "cat_brick_marks"
    __table_args__ = (UniqueConstraint("org_id", "name", name="uq_cat_brick_marks_org_name"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(200))
    supplier_party_id: Mapped[int | None] = mapped_column(ForeignKey("pty_parties.id"))
    active: Mapped[bool] = mapped_column(Boolean, server_default=text("true"))


class BrickQuality(TenantMixin, Audited, Base):
    __tablename__ = "cat_brick_qualities"
    __table_args__ = (UniqueConstraint("org_id", "code", name="uq_cat_brick_qualities_org_code"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(16))
    sort_order: Mapped[int] = mapped_column(Integer, server_default="0")


class Brand(TenantMixin, Audited, Base):
    """A brand of AAC blocks or of BJM."""

    __tablename__ = "cat_brands"
    __table_args__ = (UniqueConstraint("org_id", "name", name="uq_cat_brands_org_name"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(200))
    active: Mapped[bool] = mapped_column(Boolean, server_default=text("true"))


class Variant(TenantMixin, Audited, Base):
    """One saleable item. The columns that apply depend on the kind of the product."""

    __tablename__ = "cat_variants"
    __table_args__ = (
        UniqueConstraint("product_id", "spec_key", name="uq_cat_variants_product_spec"),
        CheckConstraint("standard_weight_kg > 0", name="standard_weight_kg"),
        CheckConstraint("loss_tolerance_pct >= 0 AND loss_tolerance_pct <= 100", name="loss_tolerance_pct"),
        CheckConstraint(
            "(kind = 'brick' AND brick_mark_id IS NOT NULL AND brick_quality_id IS NOT NULL AND brand_id IS NULL"
            " AND ((length_mm IS NULL AND width_mm IS NULL AND height_mm IS NULL AND cbm_per_piece IS NULL)"
            " OR (length_mm > 0 AND width_mm > 0 AND height_mm > 0 AND cbm_per_piece > 0)))"
            " OR (kind = 'aac' AND brand_id IS NOT NULL AND length_mm > 0 AND width_mm > 0 AND height_mm > 0"
            " AND cbm_per_piece > 0)"
            " OR (kind = 'bjm' AND brand_id IS NOT NULL AND kg_per_bag > 0)",
            name="kind_columns",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    product_id: Mapped[int] = mapped_column(ForeignKey("cat_products.id"), index=True)
    kind: Mapped[str] = mapped_column(String(8))
    name: Mapped[str] = mapped_column(String(300))
    spec_key: Mapped[str] = mapped_column(String(100))
    brick_mark_id: Mapped[int | None] = mapped_column(ForeignKey("cat_brick_marks.id"))
    brick_quality_id: Mapped[int | None] = mapped_column(ForeignKey("cat_brick_qualities.id"))
    brand_id: Mapped[int | None] = mapped_column(ForeignKey("cat_brands.id"))
    length_mm: Mapped[int | None] = mapped_column(Integer)
    width_mm: Mapped[int | None] = mapped_column(Integer)
    height_mm: Mapped[int | None] = mapped_column(Integer)
    # L x W x H in metres. Calculated by the service, never typed in.
    cbm_per_piece: Mapped[Decimal | None] = mapped_column(Numeric(18, 6))
    kg_per_bag: Mapped[Decimal | None] = mapped_column(Numeric(18, 4))
    # Standard weight of one base unit (D12). Used to share truck cost by weight (D3).
    standard_weight_kg: Mapped[Decimal] = mapped_column(Numeric(18, 4))
    # Normal loss in percent of the declared quantity (decision D6). Real values are open decision D13.
    loss_tolerance_pct: Mapped[Decimal] = mapped_column(Numeric(7, 4), server_default=text("0"))
    active: Mapped[bool] = mapped_column(Boolean, server_default=text("true"))

    conversions: Mapped[list["UnitConversion"]] = relationship(order_by="UnitConversion.id")


class UnitConversion(TenantMixin, Audited, Base):
    """1 from_unit = factor to_unit, for one variant."""

    __tablename__ = "cat_unit_conversions"
    __table_args__ = (
        UniqueConstraint("variant_id", "from_unit_id", "to_unit_id", name="uq_cat_unit_conversions"),
        CheckConstraint("factor > 0", name="factor"),
        CheckConstraint("from_unit_id <> to_unit_id", name="units_differ"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    variant_id: Mapped[int] = mapped_column(ForeignKey("cat_variants.id"), index=True)
    from_unit_id: Mapped[int] = mapped_column(ForeignKey("cat_units.id"))
    to_unit_id: Mapped[int] = mapped_column(ForeignKey("cat_units.id"))
    factor: Mapped[Decimal] = mapped_column(Numeric(18, 6))
