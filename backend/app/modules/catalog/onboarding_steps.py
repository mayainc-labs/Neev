"""The catalog steps of the "Getting started" checklist."""

from app.modules.catalog import permissions as perm
from app.modules.platform import OnboardingStep, register_onboarding_step

for step in [OnboardingStep("items", 5, perm.EDIT, "SELECT 1 FROM cat_variants WHERE active LIMIT 1")]:
    register_onboarding_step(step)
