# ADR-0003: Approval before posting, and immutable posted records

**Status:** Accepted (8 December 2026)

**Decision:** See `docs/domain/document-lifecycle.md`. Only the posting engine writes the stock ledger and the journal. Posted rows are never updated or deleted. A correction is a new document.
