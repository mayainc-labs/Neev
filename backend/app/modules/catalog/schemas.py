from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

ProductKind = Literal["brick", "aac", "bjm"]


class _Out(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class UnitIn(BaseModel):
    code: str = Field(pattern=r"^[a-z][a-z0-9_]{0,15}$")
    name: str = Field(min_length=1, max_length=64)


class UnitOut(UnitIn, _Out):
    id: int


class ProductIn(BaseModel):
    kind: ProductKind
    name: str = Field(min_length=2, max_length=200)
    hsn_code: str = Field(pattern=r"^([0-9]{4}|[0-9]{6}|[0-9]{8})$")
    base_unit: str = Field(description="Unit code, for example piece or bag")


class ProductPatch(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=200)
    hsn_code: str | None = Field(default=None, pattern=r"^([0-9]{4}|[0-9]{6}|[0-9]{8})$")
    active: bool | None = None


class ProductOut(_Out):
    id: int
    kind: ProductKind
    name: str
    hsn_code: str
    base_unit_id: int
    active: bool


class BrickMarkIn(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    supplier_party_id: int | None = None


class BrickMarkOut(BrickMarkIn, _Out):
    id: int
    active: bool


class BrickQualityIn(BaseModel):
    code: str = Field(min_length=1, max_length=16)
    sort_order: int = 0


class BrickQualityOut(BrickQualityIn, _Out):
    id: int


class BrandIn(BaseModel):
    name: str = Field(min_length=1, max_length=200)


class BrandOut(BrandIn, _Out):
    id: int
    active: bool


class VariantIn(BaseModel):
    """Brick: mark and quality. AAC: brand and L x W x H in mm. BJM: brand and kg per bag."""

    product_id: int
    brick_mark_id: int | None = None
    brick_quality_id: int | None = None
    brand_id: int | None = None
    length_mm: int | None = Field(default=None, gt=0, le=5000)
    width_mm: int | None = Field(default=None, gt=0, le=5000)
    height_mm: int | None = Field(default=None, gt=0, le=5000)
    kg_per_bag: Decimal | None = Field(default=None, gt=0, max_digits=18, decimal_places=4)
    standard_weight_kg: Decimal = Field(gt=0, max_digits=18, decimal_places=4, description="Weight of one base unit")
    loss_tolerance_pct: Decimal = Field(
        default=Decimal("0"), ge=0, le=100, max_digits=7, decimal_places=4, description="Normal loss in percent"
    )


class VariantPatch(BaseModel):
    standard_weight_kg: Decimal | None = Field(default=None, gt=0, max_digits=18, decimal_places=4)
    loss_tolerance_pct: Decimal | None = Field(default=None, ge=0, le=100, max_digits=7, decimal_places=4)
    active: bool | None = None


class ConversionIn(BaseModel):
    from_unit: str
    to_unit: str
    factor: Decimal = Field(gt=0, max_digits=18, decimal_places=6)


class ConversionOut(_Out):
    id: int
    from_unit_id: int
    to_unit_id: int
    factor: Decimal


class VariantOut(_Out):
    id: int
    product_id: int
    kind: ProductKind
    name: str
    brick_mark_id: int | None
    brick_quality_id: int | None
    brand_id: int | None
    length_mm: int | None
    width_mm: int | None
    height_mm: int | None
    cbm_per_piece: Decimal | None
    kg_per_bag: Decimal | None
    standard_weight_kg: Decimal
    loss_tolerance_pct: Decimal
    active: bool


class VariantDetailOut(VariantOut):
    conversions: list[ConversionOut]


class ConvertOut(BaseModel):
    quantity: Decimal
    from_unit: str
    to_unit: str
    result: Decimal
