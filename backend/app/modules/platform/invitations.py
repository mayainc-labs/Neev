"""Invitations and the registration of a new organisation (plan 2026-12-09-platform-onboarding.md).

- A super admin invites a director (org_id NULL). Only that person can then register an organisation.
- A member with platform.users.manage invites a person to the organisation, with roles.
- An invitation is for one email. The person accepts it only when signed in with that email.
"""

import json
import logging
import re
import urllib.request
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import business_today, get_settings
from app.core.errors import BusinessRuleError, NotFoundError, PermissionDeniedError
from app.core.gstin import gstin_problem
from app.core.tenancy import current_org, set_org
from app.modules.platform import audit, provisioning
from app.modules.platform.access import get_role, is_director
from app.modules.platform.auth import CurrentUser, SignedInUser, active_org_ids, is_platform_admin
from app.modules.platform.models import Invitation, Membership, Organization, Role, User, UserRole
from app.modules.platform.organizations import ensure_membership
from app.modules.platform.service import add_gst_registration, save_company

log = logging.getLogger(__name__)

VALID_DAYS = 14
EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
PAN = re.compile(r"^[A-Z]{5}[0-9]{4}[A-Z]$")
STATE = re.compile(r"^[0-9]{2}$")
FIRST_TRADES = ["bricks", "aac_blocks", "bjm"]  # the products of the first version


def _now() -> datetime:
    return datetime.now(UTC)


def normalise_email(email: str) -> str:
    email = email.strip().lower()
    if not EMAIL.match(email):
        raise BusinessRuleError("email", "Enter a valid email address")
    return email


def is_open(inv: Invitation) -> bool:
    return inv.status == "pending" and inv.expires_at > _now()


def _pending(session: Session, org_id: int | None, email: str) -> Invitation | None:
    org_match = Invitation.org_id.is_(None) if org_id is None else Invitation.org_id == org_id
    return session.scalar(
        select(Invitation).where(org_match, Invitation.email == email, Invitation.status == "pending")
    )


def _put(session: Session, actor: SignedInUser, org_id: int | None, email: str, roles: list[str]) -> Invitation:
    """Make the invitation, or renew the pending one (new roles, new expiry)."""
    inv = _pending(session, org_id, email)
    if inv is None:
        inv = Invitation(org_id=org_id, email=email, invited_by=actor.id)
        session.add(inv)
    inv.role_codes = roles
    inv.invited_by = actor.id
    inv.expires_at = _now() + timedelta(days=VALID_DAYS)
    session.flush()
    send_email(email)
    return inv


def send_email(email: str) -> None:
    """Ask Clerk to send its sign-up invitation, when Clerk is configured. A failure is only logged:
    the inviter can send the link in another way, and a person with an account sees the invitation."""
    s = get_settings()
    if not s.clerk_secret_key:
        return
    body = json.dumps({"email_address": email, "redirect_url": f"{s.app_url}/sign-up", "notify": True}).encode()
    request = urllib.request.Request(
        "https://api.clerk.com/v1/invitations",
        data=body,
        headers={"Authorization": f"Bearer {s.clerk_secret_key}", "Content-Type": "application/json"},
        method="POST",
    )
    try:
        urllib.request.urlopen(request, timeout=10).close()  # noqa: S310
    except Exception as exc:
        log.info("Clerk did not send the invitation to %s: %s", email, exc)


def invite_link() -> str:
    return f"{get_settings().app_url}/welcome"


# --- Team invitations (in one organisation) ----------------------------------------------------


def invite_member(session: Session, actor: CurrentUser, email: str, role_codes: list[str]) -> Invitation:
    email = normalise_email(email)
    codes = list(dict.fromkeys(role_codes))
    if not codes:
        raise BusinessRuleError("roles", "Choose at least one role")
    roles = [get_role(session, code) for code in codes]
    if any(r.all_permissions for r in roles) and not is_director(session, actor.id):
        raise PermissionDeniedError("Only a director can invite a director")
    member = session.scalar(
        select(Membership)
        .join(User, User.id == Membership.user_id)
        .where(Membership.org_id == actor.org_id, func.lower(User.email) == email)
    )
    if member is not None:
        raise BusinessRuleError("already_member", f"{email} is already a member. Change the roles in the team list.")
    inv = _put(session, actor, actor.org_id, email, codes)
    audit.record(session, actor, "invitation.create", "invitation", inv.id, after={"email": email, "roles": codes})
    return inv


def org_invitations(session: Session, org_id: int) -> list[Invitation]:
    rows = session.scalars(
        select(Invitation).where(Invitation.org_id == org_id, Invitation.status == "pending").order_by(Invitation.id)
    )
    return [i for i in rows if is_open(i)]


def revoke(session: Session, actor: SignedInUser, inv: Invitation) -> None:
    if inv.status != "pending":
        raise BusinessRuleError("not_pending", "The invitation is not pending")
    inv.status = "revoked"
    session.flush()
    audit.record(session, actor, "invitation.revoke", "invitation", inv.id, before={"status": "pending"})


def org_invitation(session: Session, org_id: int, invitation_id: int) -> Invitation:
    inv = session.get(Invitation, invitation_id)
    if inv is None or inv.org_id != org_id:
        raise NotFoundError("Invitation", invitation_id)
    return inv


# --- Director invitations (super admin) --------------------------------------------------------


def require_platform_admin(user: SignedInUser) -> None:
    if not is_platform_admin(user):
        raise PermissionDeniedError("Only a platform administrator can do this")


def invite_director(session: Session, admin: SignedInUser, email: str) -> Invitation:
    require_platform_admin(admin)
    email = normalise_email(email)
    inv = _put(session, admin, None, email, ["director"])
    audit.record(session, admin, "invitation.director", "invitation", inv.id, after={"email": email})
    return inv


def director_invitations(session: Session) -> list[Invitation]:
    return list(
        session.scalars(select(Invitation).where(Invitation.org_id.is_(None)).order_by(Invitation.id.desc()).limit(200))
    )


# --- The person who signs in -------------------------------------------------------------------


def invitations_for(session: Session, user: SignedInUser) -> list[Invitation]:
    rows = session.scalars(
        select(Invitation)
        .where(Invitation.email == user.email.lower(), Invitation.status == "pending")
        .order_by(Invitation.id)
    )
    return [i for i in rows if is_open(i)]


def can_register(session: Session, user: SignedInUser) -> bool:
    return is_platform_admin(user) or any(i.org_id is None for i in invitations_for(session, user))


def accept(session: Session, user: SignedInUser, invitation_id: int) -> int:
    """Join the organisation of the invitation with its roles. Returns the organisation id."""
    inv = session.get(Invitation, invitation_id)
    if inv is None or inv.email != user.email.lower() or not is_open(inv) or inv.org_id is None:
        raise NotFoundError("Invitation", invitation_id)
    org_id = inv.org_id
    set_org(session, org_id)
    member = ensure_membership(session, org_id, user.id, status="active")
    member.status = "active"
    have = set(session.scalars(select(UserRole.role_id).where(UserRole.user_id == user.id)))
    for code in inv.role_codes:
        role = session.scalar(select(Role).where(Role.code == code))
        if role is not None and role.id not in have:
            session.add(UserRole(user_id=user.id, role_id=role.id))
    inv.status = "accepted"
    inv.accepted_by = user.id
    inv.accepted_at = _now()
    session.flush()
    actor = CurrentUser(user.id, user.clerk_user_id, user.email, user.full_name, org_id)
    audit.record(session, actor, "invitation.accept", "invitation", inv.id, after={"roles": inv.role_codes})
    return org_id


# --- Register an organisation ------------------------------------------------------------------


@dataclass(frozen=True)
class OrganisationForm:
    name: str
    legal_name: str
    address: str
    city: str
    pincode: str
    state_code: str
    gstin: str = ""
    pan: str = ""


def _slug(session: Session, name: str) -> str:
    base = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")[:48] or "business"
    slug, n = base, 1
    while session.scalar(select(Organization.id).where(Organization.slug == slug)) is not None:
        n += 1
        slug = f"{base}-{n}"
    return slug


def _check(form: OrganisationForm) -> tuple[str, str, str]:
    """The GSTIN, PAN, and state code after the checks. The GSTIN gives the state and the PAN."""
    if len(form.name.strip()) < 2 or len(form.legal_name.strip()) < 2:
        raise BusinessRuleError("name", "Enter the business name and the legal name")
    if not form.address.strip() or not form.city.strip():
        raise BusinessRuleError("address", "Enter the address and the city")
    if not re.fullmatch(r"[1-9][0-9]{5}", form.pincode.strip()):
        raise BusinessRuleError("pincode", "The PIN code has 6 digits")
    gstin = form.gstin.strip().upper()
    pan = form.pan.strip().upper()
    state = form.state_code.strip()
    if gstin:
        problem = gstin_problem(gstin)
        if problem:
            raise BusinessRuleError("gstin", problem)
        state, pan = gstin[:2], gstin[2:12]
    if not PAN.match(pan):
        raise BusinessRuleError("pan", "Enter the PAN (10 characters), or a GSTIN")
    if not STATE.match(state):
        raise BusinessRuleError("state_code", "Choose the state")
    return gstin, pan, state


def register_organisation(session: Session, user: SignedInUser, form: OrganisationForm) -> Organization:
    """Make the organisation with its start data, and make the person its director. One transaction."""
    gstin, pan, state = _check(form)
    invitation = next((i for i in invitations_for(session, user) if i.org_id is None), None)
    if invitation is None and not is_platform_admin(user):
        raise PermissionDeniedError("You need an invitation from the platform administrator to register a business")
    org = Organization(name=form.name.strip(), slug=_slug(session, form.name), trades=FIRST_TRADES, created_by=user.id)
    session.add(org)
    session.flush()
    set_org(session, org.id)
    provisioning.provision(session)
    ensure_membership(session, org.id, user.id, status="active").status = "active"
    director = session.scalar(select(Role).where(Role.code == "director"))
    assert director is not None
    session.add(UserRole(user_id=user.id, role_id=director.id))
    session.flush()
    actor = CurrentUser(user.id, user.clerk_user_id, user.email, user.full_name, org.id)
    address = f"{form.address.strip()}, {form.city.strip()} {form.pincode.strip()}"
    save_company(
        session,
        actor,
        {
            "legal_name": form.legal_name.strip(),
            "trade_name": form.name.strip(),
            "pan": pan,
            "address": address,
            "state_code": state,
        },
    )
    if gstin:
        add_gst_registration(session, actor, gstin, address, business_today())
    if invitation is not None:
        invitation.status = "accepted"
        invitation.accepted_by = user.id
        invitation.accepted_at = _now()
    audit.record(session, actor, "organization.create", "organization", org.id, after={"name": org.name})
    session.flush()
    return org


def welcome_state(session: Session, user: SignedInUser) -> dict[str, object]:
    return {
        "organization_ids": active_org_ids(session, user.id),
        "invitations": invitations_for(session, user),
        "can_register": can_register(session, user),
        "is_platform_admin": is_platform_admin(user),
        "current_org": current_org(session),
    }
