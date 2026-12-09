"""Catalog API."""

from decimal import Decimal
from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.db import get_session
from app.modules.catalog import onboarding_steps as _onboarding_steps  # noqa: F401  register the checklist steps
from app.modules.catalog import org_seed as _org_seed  # noqa: F401  register the start data of a new organisation
from app.modules.catalog import permissions as perm
from app.modules.catalog import service
from app.modules.catalog.schemas import (
    BrandIn,
    BrandOut,
    BrickMarkIn,
    BrickMarkOut,
    BrickQualityIn,
    BrickQualityOut,
    ConversionIn,
    ConversionOut,
    ConvertOut,
    ProductIn,
    ProductKind,
    ProductOut,
    ProductPatch,
    UnitIn,
    UnitOut,
    VariantDetailOut,
    VariantIn,
    VariantOut,
    VariantPatch,
)
from app.modules.platform import CurrentUser, require_permission

router = APIRouter(prefix="/catalog", tags=["catalog"])

SessionDep = Annotated[Session, Depends(get_session)]
Viewer = Annotated[CurrentUser, Depends(require_permission(perm.VIEW))]
Editor = Annotated[CurrentUser, Depends(require_permission(perm.EDIT))]


@router.get("/units", response_model=list[UnitOut])
def list_units(_: Viewer, session: SessionDep) -> list[UnitOut]:
    return [UnitOut.model_validate(u) for u in service.list_units(session)]


@router.post("/units", response_model=UnitOut, status_code=201)
def create_unit(body: UnitIn, user: Editor, session: SessionDep) -> UnitOut:
    unit = service.create_unit(session, user, body.code, body.name)
    session.commit()
    return UnitOut.model_validate(unit)


@router.get("/brick-marks", response_model=list[BrickMarkOut])
def list_marks(_: Viewer, session: SessionDep) -> list[BrickMarkOut]:
    return [BrickMarkOut.model_validate(m) for m in service.list_marks(session)]


@router.post("/brick-marks", response_model=BrickMarkOut, status_code=201)
def create_mark(body: BrickMarkIn, user: Editor, session: SessionDep) -> BrickMarkOut:
    mark = service.create_mark(session, user, body.name, body.supplier_party_id)
    session.commit()
    return BrickMarkOut.model_validate(mark)


@router.get("/brick-qualities", response_model=list[BrickQualityOut])
def list_qualities(_: Viewer, session: SessionDep) -> list[BrickQualityOut]:
    return [BrickQualityOut.model_validate(q) for q in service.list_qualities(session)]


@router.post("/brick-qualities", response_model=BrickQualityOut, status_code=201)
def create_quality(body: BrickQualityIn, user: Editor, session: SessionDep) -> BrickQualityOut:
    quality = service.create_quality(session, user, body.code, body.sort_order)
    session.commit()
    return BrickQualityOut.model_validate(quality)


@router.get("/brands", response_model=list[BrandOut])
def list_brands(_: Viewer, session: SessionDep) -> list[BrandOut]:
    return [BrandOut.model_validate(b) for b in service.list_brands(session)]


@router.post("/brands", response_model=BrandOut, status_code=201)
def create_brand(body: BrandIn, user: Editor, session: SessionDep) -> BrandOut:
    brand = service.create_brand(session, user, body.name)
    session.commit()
    return BrandOut.model_validate(brand)


@router.get("/products", response_model=list[ProductOut])
def list_products(
    _: Viewer, session: SessionDep, kind: ProductKind | None = None, active: bool | None = None
) -> list[ProductOut]:
    return [ProductOut.model_validate(p) for p in service.list_products(session, kind, active)]


@router.post("/products", response_model=ProductOut, status_code=201)
def create_product(body: ProductIn, user: Editor, session: SessionDep) -> ProductOut:
    product = service.create_product(session, user, body.model_dump())
    session.commit()
    return ProductOut.model_validate(product)


@router.patch("/products/{product_id}", response_model=ProductOut)
def update_product(product_id: int, body: ProductPatch, user: Editor, session: SessionDep) -> ProductOut:
    product = service.update_product(session, user, product_id, body.model_dump(exclude_unset=True))
    session.commit()
    return ProductOut.model_validate(product)


@router.get("/variants", response_model=list[VariantOut])
def list_variants(
    _: Viewer,
    session: SessionDep,
    product_id: int | None = None,
    kind: ProductKind | None = None,
    q: str | None = None,
    active: bool | None = None,
) -> list[VariantOut]:
    return [VariantOut.model_validate(v) for v in service.list_variants(session, product_id, kind, q, active)]


@router.post("/variants", response_model=VariantDetailOut, status_code=201)
def create_variant(body: VariantIn, user: Editor, session: SessionDep) -> VariantDetailOut:
    variant = service.create_variant(session, user, body.model_dump())
    session.commit()
    return VariantDetailOut.model_validate(variant)


@router.get("/variants/{variant_id}", response_model=VariantDetailOut)
def get_variant(variant_id: int, _: Viewer, session: SessionDep) -> VariantDetailOut:
    return VariantDetailOut.model_validate(service.get_variant(session, variant_id))


@router.patch("/variants/{variant_id}", response_model=VariantDetailOut)
def update_variant(variant_id: int, body: VariantPatch, user: Editor, session: SessionDep) -> VariantDetailOut:
    variant = service.update_variant(session, user, variant_id, body.model_dump(exclude_unset=True))
    session.commit()
    return VariantDetailOut.model_validate(variant)


@router.post("/variants/{variant_id}/conversions", response_model=ConversionOut, status_code=201)
def add_conversion(variant_id: int, body: ConversionIn, user: Editor, session: SessionDep) -> ConversionOut:
    row = service.add_conversion(session, user, variant_id, body.from_unit, body.to_unit, body.factor)
    session.commit()
    return ConversionOut.model_validate(row)


@router.get("/variants/{variant_id}/convert", response_model=ConvertOut)
def convert(
    variant_id: int,
    _: Viewer,
    session: SessionDep,
    quantity: Annotated[Decimal, Query(max_digits=18, decimal_places=4)],
    from_unit: str,
    to_unit: str,
) -> ConvertOut:
    result = service.convert(session, variant_id, quantity, from_unit, to_unit)
    return ConvertOut(quantity=quantity, from_unit=from_unit, to_unit=to_unit, result=result)
