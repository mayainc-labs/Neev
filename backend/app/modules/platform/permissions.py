"""Permission codes, the permission registry, and the permission check for endpoints.

Clerk only authenticates. The ERP database decides what a user can do (ADR-0005).

Each module lists its codes in its own `permissions.py`. `app/api.py` registers them here at
start-up, so that this module does not import other modules (layer rule).
"""

from collections.abc import Callable
from dataclasses import dataclass
from typing import Annotated, Protocol

from fastapi import Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.db import get_session
from app.core.errors import PermissionDeniedError
from app.modules.platform.auth import CurrentUser, get_current_user
from app.modules.platform.models import Role, RolePermission, UserRole

COMPANY_EDIT = "platform.company.edit"
PERIOD_MANAGE = "platform.period.manage"
PERIOD_CLOSE = "platform.period.close"
PERIOD_REOPEN = "platform.period.reopen"  # director only (decision D2)
SETTINGS_EDIT = "platform.settings.edit"
USERS_MANAGE = "platform.users.manage"  # status, phone, and non-director roles of other users
ROLES_MANAGE = "platform.roles.manage"  # director only
APPROVAL_LIMITS_MANAGE = "platform.approval_limits.manage"  # director only
AUDIT_VIEW = "platform.audit.view"
APPROVALS_VIEW = "approvals.view"
APPROVALS_DECIDE = "approvals.decide"
APPROVALS_OVERRIDE = "approvals.override"

ALL = {
    COMPANY_EDIT: "Change the company details and GST registrations",
    PERIOD_MANAGE: "Create financial years",
    PERIOD_CLOSE: "Close a period",
    PERIOD_REOPEN: "Reopen a closed period",
    SETTINGS_EDIT: "Change company settings",
    USERS_MANAGE: "Activate and disable users, and give them roles (not the director role)",
    ROLES_MANAGE: "Create roles and change their permissions (director only)",
    APPROVAL_LIMITS_MANAGE: "Set approval limits (director only)",
    AUDIT_VIEW: "Read the audit trail",
    APPROVALS_VIEW: "See the approval queue",
    APPROVALS_DECIDE: "Approve, return, or reject documents, within the approval limit",
    APPROVALS_OVERRIDE: "Approve a document that has a warning flag, with a reason",
}

# These codes come only with a role that has all permissions (the director). They cannot be given
# to another role, so a non-director can never build a role with director power.
DIRECTOR_ONLY = frozenset({PERIOD_REOPEN, ROLES_MANAGE, APPROVAL_LIMITS_MANAGE})


@dataclass(frozen=True)
class DocumentType:
    """A business document type, for example GRN. `prefix` starts its numbers: GRN/26-27/0001."""

    label: str
    prefix: str


# code -> DocumentType. Modules register their types (approval limits, numbering, the queue).
DOCUMENT_TYPES: dict[str, DocumentType] = {}


def register_document_types(types: dict[str, DocumentType]) -> None:
    DOCUMENT_TYPES.update(types)


# code -> description. Filled at start-up by app/api.py.
REGISTRY: dict[str, str] = {}


def register(codes: dict[str, str]) -> None:
    REGISTRY.update(codes)


register(ALL)

ALL_CODES = "*"  # marker: the user has every permission (director)


def user_permissions(session: Session, user_id: int) -> set[str]:
    """The permission codes of a user. {"*"} for a role with all permissions."""
    rows = session.execute(
        select(Role.all_permissions, RolePermission.code)
        .join(UserRole, UserRole.role_id == Role.id)
        .outerjoin(RolePermission, RolePermission.role_id == Role.id)
        .where(UserRole.user_id == user_id)
    ).all()
    if any(all_perms for all_perms, _ in rows):
        return {ALL_CODES}
    return {code for _, code in rows if code}


class PermissionChecker(Protocol):
    def __call__(self, user: CurrentUser, code: str) -> bool: ...


def get_permission_checker(session: Annotated[Session, Depends(get_session)]) -> PermissionChecker:
    cache: dict[int, set[str]] = {}

    def check(user: CurrentUser, code: str) -> bool:
        if user.id not in cache:
            cache[user.id] = user_permissions(session, user.id)
        codes = cache[user.id]
        return ALL_CODES in codes or code in codes

    return check


def require_permission(code: str) -> Callable[..., CurrentUser]:
    """Endpoint dependency: the current user must have the permission `code`, else HTTP 403."""

    def dependency(
        user: Annotated[CurrentUser, Depends(get_current_user)],
        checker: Annotated[PermissionChecker, Depends(get_permission_checker)],
    ) -> CurrentUser:
        if not checker(user, code):
            raise PermissionDeniedError(f"You do not have the permission {code}")
        return user

    return dependency
