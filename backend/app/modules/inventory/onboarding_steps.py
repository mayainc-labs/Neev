"""The inventory steps of the "Getting started" checklist."""

from app.modules.inventory import permissions as perm
from app.modules.platform import OnboardingStep, register_onboarding_step

for step in [
    OnboardingStep(
        "yards", 3, perm.LOCATIONS_EDIT, "SELECT 1 FROM inv_locations WHERE kind = 'yard' AND active LIMIT 1"
    )
]:
    register_onboarding_step(step)
