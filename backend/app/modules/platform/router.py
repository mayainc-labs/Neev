from typing import Annotated

from fastapi import APIRouter, Depends

from app.modules.platform.auth import CurrentUser, get_current_user
from app.modules.platform.company_router import router as company_router
from app.modules.platform.schemas import MeOut
from app.modules.platform.webhooks import router as webhook_router

router = APIRouter(prefix="/platform", tags=["platform"])
router.include_router(webhook_router)
router.include_router(company_router)


@router.get("/me", response_model=MeOut)
def me(user: Annotated[CurrentUser, Depends(get_current_user)]) -> MeOut:
    return MeOut(id=user.id, email=user.email, full_name=user.full_name)
