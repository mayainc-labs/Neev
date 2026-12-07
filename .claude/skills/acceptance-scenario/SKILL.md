---
name: acceptance-scenario
description: Write or update an end-to-end acceptance test for MVP scenarios A to E. Use when a phase must show that a scope scenario works.
---

# Acceptance scenario test

1. Read the scenario in `docs/requirements/mvp-scope-v0.3.md` section 6 and the data in `docs/acceptance/scenario-<x>-*.md`.
2. Write the test in `backend/tests/acceptance/test_scenario_<x>.py`. Use only the HTTP API, not internal functions.
3. Use the factories in `backend/tests/factories/`.
4. Check the final stock, journal balances, party balances, and report figures against the expected values in the scenario file.
5. Later, add the same flow in `frontend/e2e/` with Playwright.
