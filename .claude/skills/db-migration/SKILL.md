---
name: db-migration
description: Create or check a database migration for the BricksPrime ERP with Alembic. Use when a SQLAlchemy model changes.
---

# Database migration

1. Change the SQLAlchemy model in `backend/app/modules/<module>/models.py`.
2. Run `make migration m="<module>: short description"`.
3. Read the generated file. Check:
   - Money columns are `Numeric(18, 2)`. Quantities are `Numeric(18, 4)` or more. No `Float`.
   - Table names start with the module prefix.
   - Foreign keys and unique constraints are present.
   - Ledger tables have no update or delete path.
4. Never edit a migration that is committed. Make a new one.
5. Check that there is only one head: `cd backend && uv run alembic heads`.
6. Run `make migrate` and `make check`.
