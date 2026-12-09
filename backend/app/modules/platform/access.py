"""Users, roles, and approval limits (work package 2).

Rules against privilege escalation (security review of WP2):

- Director power comes from a role with all_permissions. Only a director can give or take such a
  role, or change the status of a user who holds one.
- A non-director cannot change their own roles.
- Director-only permission codes (permissions.DIRECTOR_ONLY) cannot be given to any role.
- Approval limits fail closed: no limit row means the role cannot approve that document type.
- At least one active director always exists. A database lock serialises the changes that can
  remove a director.
"""

from decimal import Decimal

from sqlalchemy import delete, func, select, text
from sqlalchemy.orm import Session

from app.core.errors import BusinessRuleError, PermissionDeniedError
from app.core.tenancy import current_org
from app.modules.platform import audit
from app.modules.platform.auth import CurrentUser
from app.modules.platform.models import ApprovalLimit, Membership, Role, RolePermission, User, UserRole
from app.modules.platform.permissions import ALL_CODES, DIRECTOR_ONLY, DOCUMENT_TYPES, REGISTRY, user_permissions

USER_STATUSES = ("active", "disabled")
_DIRECTOR_LOCK = 7_301_001  # pg_advisory_xact_lock key for director changes


def role_codes(session: Session, user_id: int) -> list[str]:
    return list(
        session.scalars(
            select(Role.code)
            .join(UserRole, UserRole.role_id == Role.id)
            .where(UserRole.user_id == user_id)
            .order_by(Role.code)
        )
    )


def get_role(session: Session, code: str) -> Role:
    role = session.scalar(select(Role).where(Role.code == code))
    if role is None:
        raise BusinessRuleError("not_found", f"Role {code} not found")
    return role


def _org(session: Session) -> int:
    org_id = current_org(session)
    if org_id is None:
        raise RuntimeError("No organisation on the session")
    return org_id


def get_membership(session: Session, user_id: int) -> Membership:
    """The membership of a user in the current organisation. A user of another organisation is not found."""
    member = session.scalar(select(Membership).where(Membership.org_id == _org(session), Membership.user_id == user_id))
    if member is None:
        raise BusinessRuleError("not_found", "User not found")
    return member


def get_user(session: Session, user_id: int) -> User:
    get_membership(session, user_id)
    user = session.get(User, user_id)
    if user is None:
        raise BusinessRuleError("not_found", "User not found")
    return user


def org_members(session: Session) -> list[tuple[User, Membership]]:
    rows = session.execute(
        select(User, Membership)
        .join(Membership, Membership.user_id == User.id)
        .where(Membership.org_id == _org(session))
        .order_by(User.full_name, User.email)
    )
    return [(u, m) for u, m in rows]


def is_director(session: Session, user_id: int) -> bool:
    return ALL_CODES in user_permissions(session, user_id)


def _lock_directors(session: Session) -> None:
    session.execute(text("SELECT pg_advisory_xact_lock(:key, :org)"), {"key": _DIRECTOR_LOCK, "org": _org(session)})


def _active_directors(session: Session) -> int:
    return (
        session.scalar(
            select(func.count(func.distinct(Membership.user_id)))
            .join(UserRole, UserRole.user_id == Membership.user_id)
            .join(Role, Role.id == UserRole.role_id)
            .where(Role.all_permissions.is_(True), Membership.status == "active", Membership.org_id == _org(session))
        )
        or 0
    )


def _require_director(session: Session, actor: CurrentUser, message: str) -> None:
    if not is_director(session, actor.id):
        raise PermissionDeniedError(message)


def set_user_status(session: Session, actor: CurrentUser, user_id: int, status: str) -> Membership:
    """Activate or disable the user in the current organisation (the membership)."""
    if status not in USER_STATUSES:
        raise BusinessRuleError("status", "The status is 'active' or 'disabled'")
    _lock_directors(session)
    user = get_membership(session, user_id)
    if is_director(session, user.user_id):
        _require_director(session, actor, "Only a director can change the status of a director")
    if status == "disabled":
        if user.user_id == actor.id:
            raise BusinessRuleError("self_disable", "You cannot disable your own user")
        if is_director(session, user.user_id) and user.status == "active" and _active_directors(session) <= 1:
            raise BusinessRuleError("last_director", "There must be at least one active director")
    before = {"status": user.status}
    user.status = status
    session.flush()
    audit.record(session, actor, "user.status", "user", user.user_id, before=before, after={"status": status})
    return user


def set_user_roles(session: Session, actor: CurrentUser, user_id: int, codes: list[str]) -> list[str]:
    _lock_directors(session)
    user = get_user(session, user_id)
    roles = [get_role(session, code) for code in dict.fromkeys(codes)]
    actor_is_director = is_director(session, actor.id)
    was_director = is_director(session, user.id)
    becomes_director = any(r.all_permissions for r in roles)

    if user.id == actor.id and not actor_is_director:
        raise PermissionDeniedError("You cannot change your own roles")
    if (was_director or becomes_director) and not actor_is_director:
        raise PermissionDeniedError("Only a director can give or remove the director role")
    member_active = get_membership(session, user.id).status == "active"
    if was_director and not becomes_director and member_active and _active_directors(session) <= 1:
        raise BusinessRuleError("last_director", "There must be at least one active director")

    before = {"roles": role_codes(session, user.id)}
    session.execute(delete(UserRole).where(UserRole.user_id == user.id))
    session.add_all(UserRole(user_id=user.id, role_id=r.id) for r in roles)
    session.flush()
    after = {"roles": role_codes(session, user.id)}
    audit.record(session, actor, "user.roles", "user", user.id, before=before, after=after)
    return after["roles"]


def create_role(session: Session, actor: CurrentUser, code: str, name: str) -> Role:
    if session.scalar(select(Role).where(Role.code == code)):
        raise BusinessRuleError("role_exists", f"The role {code} already exists")
    role = Role(code=code, name=name, created_by=actor.id)
    session.add(role)
    session.flush()
    audit.record(session, actor, "role.create", "role", role.code, after=audit.snapshot(role))
    return role


def set_role_permissions(session: Session, actor: CurrentUser, code: str, permissions: list[str]) -> list[str]:
    role = get_role(session, code)
    if role.all_permissions:
        raise BusinessRuleError("director_role", "The director role always has every permission")
    unknown = sorted(set(permissions) - set(REGISTRY))
    if unknown:
        raise BusinessRuleError("unknown_permission", f"Unknown permission: {', '.join(unknown)}")
    reserved = sorted(set(permissions) & DIRECTOR_ONLY)
    if reserved:
        raise BusinessRuleError("director_only", f"Only the director has: {', '.join(reserved)}")
    before = {"permissions": role_permissions(session, role)}
    session.execute(delete(RolePermission).where(RolePermission.role_id == role.id))
    session.add_all(RolePermission(role_id=role.id, code=c) for c in dict.fromkeys(permissions))
    session.flush()
    after = {"permissions": sorted(set(permissions))}
    audit.record(session, actor, "role.permissions", "role", role.code, before=before, after=after)
    return after["permissions"]


def role_permissions(session: Session, role: Role) -> list[str]:
    if role.all_permissions:
        return [ALL_CODES]
    return sorted(session.scalars(select(RolePermission.code).where(RolePermission.role_id == role.id)))


def set_approval_limit(
    session: Session,
    actor: CurrentUser,
    role_code: str,
    document_type: str,
    max_amount: Decimal | None,
    reason: str = "",
) -> ApprovalLimit:
    if document_type not in DOCUMENT_TYPES:
        raise BusinessRuleError("unknown_document_type", f"Unknown document type {document_type}")
    role = get_role(session, role_code)
    if role.all_permissions:
        raise BusinessRuleError("director_role", "The director has no approval limit")
    row = session.scalar(
        select(ApprovalLimit).where(ApprovalLimit.role_id == role.id, ApprovalLimit.document_type == document_type)
    )
    before = {"max_amount": row.max_amount} if row else None
    if row is None:
        row = ApprovalLimit(role_id=role.id, document_type=document_type, created_by=actor.id)
        session.add(row)
    row.max_amount = max_amount
    session.flush()
    audit.record(
        session,
        actor,
        "approval_limit.set",
        "approval_limit",
        f"{role.code}/{document_type}",
        before=before,
        after={"max_amount": max_amount},
        reason=reason,
    )
    return row


def approval_limit(session: Session, user_id: int, document_type: str) -> Decimal | None:
    """The highest amount that the user can approve for this document type. None = no limit.

    Fail closed: a director has no limit. Otherwise only the roles with a limit row for the type
    count. A row with max_amount NULL means no limit. No row in any role gives Decimal("0"):
    the user cannot approve. With more than one row, the highest limit applies.
    """
    if is_director(session, user_id):
        return None
    amounts = list(
        session.scalars(
            select(ApprovalLimit.max_amount)
            .join(UserRole, UserRole.role_id == ApprovalLimit.role_id)
            .where(UserRole.user_id == user_id, ApprovalLimit.document_type == document_type)
        )
    )
    if not amounts:
        return Decimal("0")
    if any(a is None for a in amounts):
        return None
    return max(a for a in amounts if a is not None)


def can_approve_amount(session: Session, user_id: int, document_type: str, amount: Decimal) -> bool:
    """True when the user may decide a document of this type and amount.

    Fail closed: a user with no limit row for the type cannot decide any document of the type,
    also one with amount 0. A director has no limit.
    """
    if is_director(session, user_id):
        return True
    has_row = session.scalar(
        select(func.count())
        .select_from(ApprovalLimit)
        .join(UserRole, UserRole.role_id == ApprovalLimit.role_id)
        .where(UserRole.user_id == user_id, ApprovalLimit.document_type == document_type)
    )
    if not has_row:
        return False
    limit = approval_limit(session, user_id, document_type)
    return limit is None or amount <= limit
