"""The logistics steps of the "Getting started" checklist."""

from app.modules.logistics import permissions as perm
from app.modules.platform import OnboardingStep, register_onboarding_step

for step in [OnboardingStep("first_trip", 8, perm.TRIPS_EDIT, "SELECT 1 FROM log_trips LIMIT 1")]:
    register_onboarding_step(step)
