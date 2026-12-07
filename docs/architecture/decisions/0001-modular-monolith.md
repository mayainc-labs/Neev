# ADR-0001: Modular monolith in one repository

**Status:** Accepted (8 December 2026)

**Context:** One approved document must update stock and accounts in one database transaction.

**Decision:** One FastAPI application with internal modules, in one repository with the Next.js frontend. import-linter enforces the module boundaries.

**Consequences:** Simple transactions and deployment. Module discipline depends on import-linter and review.
