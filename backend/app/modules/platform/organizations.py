"""Organisations and memberships (plan docs/plans/2026-12-09-client-onboarding.md, phase 1)."""

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.tenancy import set_org
from app.modules.platform.models import Membership, Organization


class OrganisationChoiceError(RuntimeError):
    """The tool must know the organisation, and there is not exactly one."""


def only_org_id(session: Session) -> int:
    """The id of the one organisation. For tools that ran before multi-tenancy (CLI, seeds)."""
    ids = list(session.scalars(select(Organization.id).order_by(Organization.id).limit(2)))
    if len(ids) != 1:
        raise OrganisationChoiceError("There is not exactly one organisation. Give the organisation id.")
    return ids[0]


def use_only_org(session: Session) -> int:
    org_id = only_org_id(session)
    set_org(session, org_id)
    return org_id


def organisation_count(session: Session) -> int:
    return session.scalar(select(func.count()).select_from(Organization)) or 0


def ensure_membership(session: Session, org_id: int, user_id: int, status: str = "disabled") -> Membership:
    """The membership of the user in the organisation. A new one gets `status`; an old one is not changed."""
    member = session.scalar(select(Membership).where(Membership.org_id == org_id, Membership.user_id == user_id))
    if member is None:
        member = Membership(org_id=org_id, user_id=user_id, status=status)
        session.add(member)
        session.flush()
    return member
