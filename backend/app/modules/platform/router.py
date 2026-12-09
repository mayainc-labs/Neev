from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.db import get_session
from app.modules.platform import onboarding
from app.modules.platform import onboarding_steps as _onboarding_steps  # noqa: F401  register the checklist steps
from app.modules.platform.access import role_codes
from app.modules.platform.access_router import router as access_router
from app.modules.platform.approvals_router import router as approvals_router
from app.modules.platform.audit_router import router as audit_router
from app.modules.platform.auth import CurrentUser, get_current_user
from app.modules.platform.company_router import router as company_router
from app.modules.platform.permissions import PermissionChecker, get_permission_checker, user_permissions
from app.modules.platform.schemas import MeOut, OnboardingOut, OnboardingStepOut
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


@router.get("/onboarding", response_model=OnboardingOut)
def get_onboarding(
    user: Annotated[CurrentUser, Depends(get_current_user)],
    session: Annotated[Session, Depends(get_session)],
    checker: Annotated[PermissionChecker, Depends(get_permission_checker)],
) -> OnboardingOut:
    """The "Getting started" checklist: only the steps that the user has the permission to do."""
    steps = onboarding.checklist(session, lambda code: checker(user, code))
    hidden = onboarding.CHECKLIST_HIDDEN in onboarding.seen_guides(session, user.id)
    return OnboardingOut(steps=[OnboardingStepOut(key=s.key, order=s.order, done=s.done) for s in steps], hidden=hidden)


@router.get("/me/guides", response_model=list[str])
def get_my_guides(
    user: Annotated[CurrentUser, Depends(get_current_user)],
    session: Annotated[Session, Depends(get_session)],
) -> list[str]:
    """The guides (tours, the hidden checklist) that the user has seen."""
    return onboarding.seen_guides(session, user.id)


@router.post("/me/guides/{guide_key}", status_code=204)
def mark_guide_seen(
    guide_key: str,
    user: Annotated[CurrentUser, Depends(get_current_user)],
    session: Annotated[Session, Depends(get_session)],
) -> None:
    onboarding.mark_seen(session, user.id, guide_key)


@router.delete("/me/guides/{guide_key}", status_code=204)
def forget_guide(
    guide_key: str,
    user: Annotated[CurrentUser, Depends(get_current_user)],
    session: Annotated[Session, Depends(get_session)],
) -> None:
    onboarding.forget(session, user.id, guide_key)


@router.delete("/me/guides", status_code=204)
def forget_all_guides(
    user: Annotated[CurrentUser, Depends(get_current_user)],
    session: Annotated[Session, Depends(get_session)],
) -> None:
    """Show every tour and the checklist again."""
    onboarding.forget(session, user.id, None)
