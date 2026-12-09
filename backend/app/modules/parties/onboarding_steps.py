"""The parties steps of the "Getting started" checklist."""

from app.modules.parties import permissions as perm
from app.modules.platform import OnboardingStep, register_onboarding_step

for step in [
    OnboardingStep("parties", 6, perm.EDIT, "SELECT 1 FROM pty_parties WHERE 'supplier' = ANY(kinds) LIMIT 1")
]:
    register_onboarding_step(step)
