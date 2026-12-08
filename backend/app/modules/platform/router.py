from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.db import get_session
from app.modules.platform.access import role_codes
from app.modules.platform.access_router import router as access_router
from app.modules.platform.approvals_router import router as approvals_router
from app.modules.platform.audit_router import router as audit_router
from app.modules.platform.auth import CurrentUser, get_current_user
from app.modules.platform.company_router import router as company_router
from app.modules.platform.permissions import user_permissions
from app.modules.platform.schemas import MeOut
from app.modules.platform.webhooks import router as webhook_router

router = APIRouter(prefix="/platform", tags=["platform"])
router.include_router(webhook_router)
router.include_router(company_router)
router.include_router(access_router)
router.include_router(audit_router)

__all__ = ["approvals_router", "router"]


@router.get("/me", response_model=MeOut)
def me(
    user: Annotated[CurrentUser, Depends(get_current_user)],
    session: Annotated[Session, Depends(get_session)],
) -> MeOut:
    return MeOut(
        id=user.id,
        email=user.email,
        full_name=user.full_name,
        roles=role_codes(session, user.id),
        permissions=sorted(user_permissions(session, user.id)),
    )
