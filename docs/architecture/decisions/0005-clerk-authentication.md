# ADR-0005: Clerk for authentication, ERP database for authorisation

**Status:** Accepted (8 December 2026)

**Decision:** Clerk handles sign-in, MFA, and sessions. FastAPI verifies the Clerk session token (JWKS, expiry, `azp`). Roles, permissions, and approval limits are in the ERP database. Users are never deleted; they become disabled.

**Consequences:** No passwords in the ERP. Sign-in depends on Clerk availability. Tests use a fake verifier.
