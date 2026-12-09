"""All API routers. Register each module's router here."""

from fastapi import APIRouter

from app.modules.accounting.router import router as accounting_router
from app.modules.catalog.router import router as catalog_router
from app.modules.inventory.router import router as inventory_router
from app.modules.logistics.router import router as logistics_router
from app.modules.parties.router import router as parties_router
from app.modules.platform.router import admin_router, approvals_router
from app.modules.platform.router import router as platform_router
from app.modules.purchasing.router import router as purchasing_router

api_router = APIRouter(prefix="/api/v1")
api_router.include_router(platform_router)
api_router.include_router(approvals_router)
api_router.include_router(admin_router)
api_router.include_router(parties_router)
api_router.include_router(catalog_router)
api_router.include_router(inventory_router)
api_router.include_router(purchasing_router)
api_router.include_router(accounting_router)
api_router.include_router(logistics_router)


@api_router.get("/health", tags=["system"])
def health() -> dict[str, str]:
    return {"status": "ok"}
