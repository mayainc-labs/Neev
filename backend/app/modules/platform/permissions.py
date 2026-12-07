"""Permission codes of the platform module, and the permission check for endpoints.

Clerk only authenticates. The ERP database decides what a user can do (ADR-0005).
"""

from collections.abc import Callable
from typing import Annotated, Protocol

from fastapi import Depends

from app.core.errors import PermissionDeniedError
from app.modules.platform.auth import CurrentUser, get_current_user

COMPANY_EDIT = "platform.company.edit"
PERIOD_MANAGE = "platform.period.manage"
PERIOD_CLOSE = "platform.period.close"
PERIOD_REOPEN = "platform.period.reopen"  # director only (decision D2)
SETTINGS_EDIT = "platform.settings.edit"

ALL = [COMPANY_EDIT, PERIOD_MANAGE, PERIOD_CLOSE, PERIOD_REOPEN, SETTINGS_EDIT]


class PermissionChecker(Protocol):
    def __call__(self, user: CurrentUser, code: str) -> bool: ...


def deny_all(user: CurrentUser, code: str) -> bool:
    """Until roles exist (work package 2), no user has a permission. The check fails closed."""
    return False


def get_permission_checker() -> PermissionChecker:
    return deny_all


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
