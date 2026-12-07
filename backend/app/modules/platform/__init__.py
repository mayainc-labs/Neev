"""Platform: company, users, roles, approvals, audit, numbering, periods.

Public interface for other modules.
"""

from app.modules.platform.access import approval_limit
from app.modules.platform.auth import CurrentUser, get_current_user
from app.modules.platform.models import Audited
from app.modules.platform.permissions import DocumentType, register_document_types, require_permission
from app.modules.platform.permissions import register as register_permissions
from app.modules.platform.service import check_posting_date, needs_director_for_backdate

__all__ = [
    "Audited",
    "CurrentUser",
    "DocumentType",
    "approval_limit",
    "check_posting_date",
    "get_current_user",
    "needs_director_for_backdate",
    "register_document_types",
    "register_permissions",
    "require_permission",
]
