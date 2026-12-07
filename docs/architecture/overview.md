# Architecture Overview

The full reasons are in [../analysis/01-erp-analysis.md](../analysis/01-erp-analysis.md).

```
Browser ──► Next.js (Clerk sign-in, UI only)
               │  Authorization: Bearer <Clerk token>
               ▼
           FastAPI (modular monolith: all business rules)
               │  one transaction for each posting
               ▼
           PostgreSQL (stock ledger, journal, documents, audit)
```

- Backend modules: `backend/app/modules/<module>/`. Other modules import only from a module's `__init__.py`.
- The posting engine: `backend/app/posting/`. It is the only writer of stock movements and journal lines.
- Table names start with the module prefix (see `backend/CLAUDE.md`).
