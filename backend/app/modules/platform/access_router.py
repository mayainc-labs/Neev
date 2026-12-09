"""Endpoints for users, roles, permissions, and approval limits (work package 2)."""

from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.db import get_session
from app.modules.platform import access
from app.modules.platform import permissions as perm
from app.modules.platform.auth import CurrentUser
from app.modules.platform.models import ApprovalLimit, Role, User
from app.modules.platform.permissions import REGISTRY, require_permission
from app.modules.platform.schemas import (
    ApprovalLimitIn,
    ApprovalLimitOut,
    PermissionOut,
    RoleIn,
    RoleOut,
    RolePermissionsIn,
    UserOut,
    UserPatch,
    UserRolesIn,
)

router = APIRouter()
SessionDep = Annotated[Session, Depends(get_session)]
Manager = Annotated[CurrentUser, Depends(require_permission(perm.USERS_MANAGE))]
RoleAdmin = Annotated[CurrentUser, Depends(require_permission(perm.ROLES_MANAGE))]
LimitAdmin = Annotated[CurrentUser, Depends(require_permission(perm.APPROVAL_LIMITS_MANAGE))]


def _user_out(session: Session, user: User) -> UserOut:
    member = access.get_membership(session, user.id)
    return UserOut(
        id=user.id,
        email=user.email,
        full_name=user.full_name,
        phone=user.phone,
        status="active" if member.status == "active" else "disabled",  # the status in this organisation
        roles=access.role_codes(session, user.id),
    )


def _role_out(session: Session, role: Role) -> RoleOut:
    return RoleOut(
        code=role.code,
        name=role.name,
        all_permissions=role.all_permissions,
        is_system=role.is_system,
        permissions=access.role_permissions(session, role),
    )


@router.get("/users", response_model=list[UserOut])
def list_users(_: Manager, session: SessionDep) -> list[UserOut]:
    return [_user_out(session, u) for u, _m in access.org_members(session)]


@router.patch("/users/{user_id}", response_model=UserOut)
def update_user(user_id: int, body: UserPatch, actor: Manager, session: SessionDep) -> UserOut:
    user = access.get_user(session, user_id)
    if body.status is not None:
        access.set_user_status(session, actor, user_id, body.status)
    if body.phone is not None:
        user.phone = body.phone
    session.commit()
    return _user_out(session, user)


@router.put("/users/{user_id}/roles", response_model=UserOut)
def set_user_roles(user_id: int, body: UserRolesIn, actor: Manager, session: SessionDep) -> UserOut:
    access.set_user_roles(session, actor, user_id, body.roles)
    session.commit()
    return _user_out(session, access.get_user(session, user_id))


@router.get("/roles", response_model=list[RoleOut])
def list_roles(_: Manager, session: SessionDep) -> list[RoleOut]:
    return [_role_out(session, r) for r in session.scalars(select(Role).order_by(Role.id))]


@router.post("/roles", response_model=RoleOut, status_code=201)
def create_role(body: RoleIn, actor: RoleAdmin, session: SessionDep) -> RoleOut:
    role = access.create_role(session, actor, body.code, body.name)
    session.commit()
    return _role_out(session, role)


@router.put("/roles/{code}/permissions", response_model=RoleOut)
def set_role_permissions(code: str, body: RolePermissionsIn, actor: RoleAdmin, session: SessionDep) -> RoleOut:
    access.set_role_permissions(session, actor, code, body.permissions)
    session.commit()
    return _role_out(session, access.get_role(session, code))


@router.get("/permissions", response_model=list[PermissionOut])
def list_permissions(_: Manager) -> list[PermissionOut]:
    return [PermissionOut(code=c, description=d) for c, d in sorted(REGISTRY.items())]


@router.get("/approval-limits", response_model=list[ApprovalLimitOut])
def list_approval_limits(_: Manager, session: SessionDep) -> list[ApprovalLimitOut]:
    rows = session.execute(
        select(Role.code, ApprovalLimit.document_type, ApprovalLimit.max_amount)
        .join(Role, Role.id == ApprovalLimit.role_id)
        .order_by(Role.code, ApprovalLimit.document_type)
    )
    return [ApprovalLimitOut(role=r, document_type=t, max_amount=m) for r, t, m in rows]


@router.put("/approval-limits/{role}/{document_type}", response_model=ApprovalLimitOut)
def set_approval_limit(
    role: str, document_type: str, body: ApprovalLimitIn, actor: LimitAdmin, session: SessionDep
) -> ApprovalLimitOut:
    row = access.set_approval_limit(session, actor, role, document_type, body.max_amount, body.reason)
    session.commit()
    return ApprovalLimitOut(role=role, document_type=row.document_type, max_amount=row.max_amount)
