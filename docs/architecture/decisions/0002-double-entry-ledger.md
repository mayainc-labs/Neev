# ADR-0002: Custom double-entry ledger in PostgreSQL

**Status:** Proposed (scope open decision 2)

**Decision:** The ERP has its own double-entry journal. Party ledgers are journal lines filtered by party. A deferred constraint trigger enforces total debit = total credit for each entry.

**Consequences:** One source of truth for accounts. The ledger needs strong tests (property tests with Hypothesis).
