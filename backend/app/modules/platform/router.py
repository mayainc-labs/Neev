from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.db import get_session
from app.modules.platform import onboarding
from app.modules.platform import onboarding_steps as _onboarding_steps  # noqa: F401  register the checklist steps
from app.modules.platform.access import role_codes
from app.modules.platform.access_router import router as access_router
from app.modules.platform.approvals_router import router as approvals_router
from app.modules.platform.audit_router import router as audit_router
from app.modules.platform.auth import CurrentUser, SignedInUser, active_org_ids, get_current_user, get_signed_in_user
from app.modules.platform.company_router import router as company_router
from app.modules.platform.invitations_router import admin_router
from app.modules.platform.invitations_router import router as invitations_router
from app.modules.platform.models import Organization
from app.modules.platform.permissions import PermissionChecker, get_permission_checker, user_permissions
from app.modules.platform.schemas import MeOut, OnboardingOut, OnboardingStepOut, OrganizationOut
from app.modules.platform.webhooks import router as webhook_router

router = APIRouter(prefix="/platform", tags=["platform"])
router.include_router(webhook_router)
router.include_router(company_router)
router.include_router(access_router)
router.include_router(audit_router)
router.include_router(invitations_router)

__all__ = ["admin_router", "approvals_router", "router"]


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


@router.get("/me/organizations", response_model=list[OrganizationOut])
def my_organizations(
    user: Annotated[SignedInUser, Depends(get_signed_in_user)], session: Annotated[Session, Depends(get_session)]
) -> list[OrganizationOut]:
    """The organisations where the signed-in user is an active member. Not in one organisation."""
    ids = active_org_ids(session, user.id)
    orgs = session.scalars(select(Organization).where(Organization.id.in_(ids)).order_by(Organization.name))
    return [OrganizationOut(id=o.id, name=o.name, trades=list(o.trades), plan=o.plan) for o in orgs]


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
