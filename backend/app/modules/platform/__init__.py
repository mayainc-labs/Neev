"""Platform: company, users, roles, approvals, audit, numbering, periods.

Public interface for other modules.
"""

from app.modules.platform.access import approval_limit
from app.modules.platform.approvals import (
    ApprovalHandler,
    Decision,
    DocumentState,
    Submission,
    latest_request,
    register_approval_handler,
)
from app.modules.platform.approvals import submit as submit_for_approval
from app.modules.platform.audit import record as record_audit
from app.modules.platform.audit import snapshot
from app.modules.platform.auth import CurrentUser, get_current_user
from app.modules.platform.idempotency import IdempotencyHeader, run_once
from app.modules.platform.models import Audited, GstRegistration
from app.modules.platform.numbering import next_number
from app.modules.platform.onboarding import OnboardingStep, register_onboarding_step
from app.modules.platform.permissions import DocumentType, register_document_types, require_permission
from app.modules.platform.permissions import register as register_permissions
from app.modules.platform.provisioning import register_org_seed
from app.modules.platform.service import check_posting_date, needs_director_for_backdate

__all__ = [
    "ApprovalHandler",
    "Audited",
    "CurrentUser",
    "Decision",
    "DocumentState",
    "DocumentType",
    "GstRegistration",
    "IdempotencyHeader",
    "OnboardingStep",
    "Submission",
    "approval_limit",
    "check_posting_date",
    "get_current_user",
    "latest_request",
    "needs_director_for_backdate",
    "next_number",
    "record_audit",
    "register_approval_handler",
    "register_document_types",
    "register_onboarding_step",
    "register_org_seed",
    "register_permissions",
    "require_permission",
    "run_once",
    "snapshot",
    "submit_for_approval",
]
