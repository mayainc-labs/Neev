"""Endpoints for invitations, the welcome screen, registration, and the platform administrator."""

from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.db import get_session
from app.core.errors import NotFoundError
from app.modules.platform import invitations as inv
from app.modules.platform import permissions as perm
from app.modules.platform.auth import CurrentUser, SignedInUser, get_signed_in_user
from app.modules.platform.models import Invitation, Membership, Organization, User
from app.modules.platform.permissions import require_permission
from app.modules.platform.schemas import (
    AdminOrganizationOut,
    DirectorInvitationIn,
    InvitationIn,
    InvitationOut,
    OrganisationIn,
    OrganizationOut,
    WelcomeInvitationOut,
    WelcomeOut,
)

router = APIRouter()
admin_router = APIRouter(prefix="/admin", tags=["platform admin"])

SessionDep = Annotated[Session, Depends(get_session)]
SignedIn = Annotated[SignedInUser, Depends(get_signed_in_user)]
Manager = Annotated[CurrentUser, Depends(require_permission(perm.USERS_MANAGE))]


def _out(i: Invitation) -> InvitationOut:
    status = i.status if i.status != "pending" or inv.is_open(i) else "expired"
    return InvitationOut(
        id=i.id,
        email=i.email,
        roles=list(i.role_codes),
        status=status,
        expires_at=i.expires_at,
        created_at=i.created_at,
        link=inv.invite_link(),
        email_status=i.email_status,  # type: ignore[arg-type]
        email_at=i.email_at,
        email_error=i.email_error,
    )


def _org_out(o: Organization) -> OrganizationOut:
    return OrganizationOut(id=o.id, name=o.name, trades=list(o.trades), plan=o.plan)


# --- Team (one organisation) ------------------------------------------------------------------


@router.get("/invitations", response_model=list[InvitationOut])
def list_invitations(user: Manager, session: SessionDep) -> list[InvitationOut]:
    return [_out(i) for i in inv.org_invitations(session, user.org_id)]


@router.post("/invitations", response_model=InvitationOut, status_code=201)
def invite(body: InvitationIn, user: Manager, session: SessionDep) -> InvitationOut:
    row = inv.invite_member(session, user, body.email, body.roles)
    session.commit()
    inv.deliver(session, row)  # after the commit: no email for an invitation that is not saved
    session.commit()
    return _out(row)


@router.post("/invitations/{invitation_id}/send", response_model=InvitationOut)
def send_invitation(invitation_id: int, user: Manager, session: SessionDep) -> InvitationOut:
    """Send the invitation email again (at most once a minute)."""
    row = inv.org_invitation(session, user.org_id, invitation_id)
    inv.resend(session, row)
    session.commit()
    return _out(row)


@router.delete("/invitations/{invitation_id}", status_code=204)
def revoke_invitation(invitation_id: int, user: Manager, session: SessionDep) -> None:
    inv.revoke(session, user, inv.org_invitation(session, user.org_id, invitation_id))
    session.commit()


# --- The signed-in person (no organisation yet) -----------------------------------------------


@router.get("/me/welcome", response_model=WelcomeOut)
def welcome(user: SignedIn, session: SessionDep) -> WelcomeOut:
    state = inv.welcome_state(session, user)
    org_ids: list[int] = state["organization_ids"]  # type: ignore[assignment]
    orgs = session.scalars(select(Organization).where(Organization.id.in_(org_ids)).order_by(Organization.name))
    rows: list[Invitation] = state["invitations"]  # type: ignore[assignment]
    names = dict(session.execute(select(Organization.id, Organization.name)).all()) if rows else {}
    inviters = (
        dict(session.execute(select(User.id, User.full_name).where(User.id.in_([r.invited_by for r in rows]))).all())
        if rows
        else {}
    )
    return WelcomeOut(
        email=user.email,
        full_name=user.full_name,
        organizations=[_org_out(o) for o in orgs],
        invitations=[
            WelcomeInvitationOut(
                id=r.id,
                kind="register" if r.org_id is None else "join",
                organization_name=names.get(r.org_id) if r.org_id else None,
                roles=list(r.role_codes),
                invited_by=inviters.get(r.invited_by, ""),
                expires_at=r.expires_at,
            )
            for r in rows
        ],
        can_register=bool(state["can_register"]),
        is_platform_admin=bool(state["is_platform_admin"]),
    )


@router.post("/me/invitations/{invitation_id}/accept", response_model=OrganizationOut)
def accept_invitation(invitation_id: int, user: SignedIn, session: SessionDep) -> OrganizationOut:
    org_id = inv.accept(session, user, invitation_id)
    session.commit()
    org = session.get(Organization, org_id)
    assert org is not None
    return _org_out(org)


@router.post("/organizations", response_model=OrganizationOut, status_code=201)
def register_organisation(body: OrganisationIn, user: SignedIn, session: SessionDep) -> OrganizationOut:
    org = inv.register_organisation(session, user, inv.OrganisationForm(**body.model_dump()))
    session.commit()
    return _org_out(org)


# --- Platform administrator --------------------------------------------------------------------


def _admin(user: SignedIn) -> SignedInUser:
    inv.require_platform_admin(user)
    return user


Admin = Annotated[SignedInUser, Depends(_admin)]


@admin_router.get("/organizations", response_model=list[AdminOrganizationOut])
def admin_organizations(_: Admin, session: SessionDep) -> list[AdminOrganizationOut]:
    """The organisations, without any business data."""
    members = dict(
        session.execute(
            select(Membership.org_id, func.count()).where(Membership.status == "active").group_by(Membership.org_id)
        ).all()
    )
    rows = session.execute(
        select(Organization, User.email).outerjoin(User, User.id == Organization.created_by).order_by(Organization.id)
    )
    return [
        AdminOrganizationOut(
            id=o.id,
            name=o.name,
            status=o.status,
            created_at=o.created_at,
            registered_by=email or "",
            members=members.get(o.id, 0),
        )
        for o, email in rows
    ]


@admin_router.get("/invitations", response_model=list[InvitationOut])
def admin_invitations(_: Admin, session: SessionDep) -> list[InvitationOut]:
    return [_out(i) for i in inv.director_invitations(session)]


@admin_router.post("/invitations", response_model=InvitationOut, status_code=201)
def admin_invite(body: DirectorInvitationIn, user: Admin, session: SessionDep) -> InvitationOut:
    row = inv.invite_director(session, user, body.email)
    session.commit()
    inv.deliver(session, row)
    session.commit()
    return _out(row)


def _director_invitation(session: Session, invitation_id: int) -> Invitation:
    row = session.get(Invitation, invitation_id)
    if row is None or row.org_id is not None:
        raise NotFoundError("Invitation", invitation_id)
    return row


@admin_router.post("/invitations/{invitation_id}/send", response_model=InvitationOut)
def admin_send(invitation_id: int, _: Admin, session: SessionDep) -> InvitationOut:
    row = _director_invitation(session, invitation_id)
    inv.resend(session, row)
    session.commit()
    return _out(row)


@admin_router.delete("/invitations/{invitation_id}", status_code=204)
def admin_revoke(invitation_id: int, user: Admin, session: SessionDep) -> None:
    inv.revoke(session, user, _director_invitation(session, invitation_id))
    session.commit()
