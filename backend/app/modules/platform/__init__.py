"""Platform: company, users, roles, approvals, audit, numbering, periods.

Public interface for other modules.
"""

from app.modules.platform.auth import CurrentUser, get_current_user

__all__ = ["CurrentUser", "get_current_user"]
