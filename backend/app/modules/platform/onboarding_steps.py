"""The platform steps of the "Getting started" checklist."""

from app.modules.platform import permissions as perm
from app.modules.platform.onboarding import OnboardingStep, register_onboarding_step

register_onboarding_step(
    OnboardingStep(
        "company",
        1,
        perm.COMPANY_EDIT,
        "SELECT 1 FROM plat_company c JOIN plat_gst_registrations g ON true LIMIT 1",
    )
)
register_onboarding_step(
    OnboardingStep("financial_year", 2, perm.PERIOD_MANAGE, "SELECT 1 FROM plat_financial_years LIMIT 1")
)
register_onboarding_step(
    OnboardingStep("users", 4, perm.USERS_MANAGE, "SELECT 1 FROM plat_users WHERE status = 'active' OFFSET 1 LIMIT 1")
)
register_onboarding_step(
    OnboardingStep(
        "first_approval",
        10,
        perm.APPROVALS_DECIDE,
        "SELECT 1 FROM plat_approval_requests WHERE status <> 'pending' LIMIT 1",
    )
)
