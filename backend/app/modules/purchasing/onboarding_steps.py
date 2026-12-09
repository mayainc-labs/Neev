"""The purchasing steps of the "Getting started" checklist."""

from app.modules.platform import OnboardingStep, register_onboarding_step
from app.modules.purchasing import permissions as perm

for step in [
    OnboardingStep("first_order", 7, perm.ORDERS_EDIT, "SELECT 1 FROM pur_orders LIMIT 1"),
    OnboardingStep("first_receipt", 9, perm.RECEIPTS_EDIT, "SELECT 1 FROM pur_goods_receipts LIMIT 1"),
]:
    register_onboarding_step(step)
