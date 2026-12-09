# Backend — FastAPI

Read the root `CLAUDE.md` first.

## Layout

```
app/main.py          App factory
app/api.py           Router registration (one line for each module)
app/core/            Config, database, money helpers, errors. Imports nothing from modules
app/posting/         Posting engine. Only writer of ledger tables (led_*). Read posting/CLAUDE.md
app/modules/<name>/  One business module (copy modules/_template)
alembic/             Migrations
tests/               Cross-module tests, acceptance tests (A–E), factories
```

Module files: `models.py`, `schemas.py`, `service.py`, `posting.py`, `router.py`, `permissions.py`, `tests/`.

## Rules

1. **Layers** (import-linter): `main > api > modules > posting > core`. A lower layer never imports a higher layer.
2. **Module boundaries:** import another module only from its package: `from app.modules.inventory import x`. Never from `app.modules.inventory.service`. A test enforces this.
3. **Routers are thin:** authenticate, check permission, call the service, return a schema.
4. **Money and quantity:** `Decimal` + `app.core.money`. Columns: `Numeric(18, 2)` for money, `Numeric(18, 4)` for quantity and rate. Never `float`.
5. **Time:** store `DateTime(timezone=True)` in UTC. Show in Asia/Kolkata. Business dates (invoice date) are `Date`.
6. **Auth:** every endpoint depends on `get_current_user` (from `app.modules.platform`), except health and the Clerk webhook.
7. **New model:** import its module in `alembic/env.py`, then run `make migration`.
8. **Tests:** put module tests in `app/modules/<name>/tests/`. No test calls Clerk or another external service.
9. **Multi-tenancy** (`app/core/tenancy.py`): each business is an organisation.
   - A new business table uses `TenantMixin` (column `org_id`). Only `GLOBAL_TABLES` have no `org_id`.
   - A unique business key includes `org_id`: `UniqueConstraint("org_id", "number")`.
   - The migration of a new tenant table runs `rls_sql(table)` (Row-Level Security). `tests/test_tenancy.py` fails without it.
   - `get_current_user` puts the organisation on the session. Queries then filter by it, and new rows get it. Do not filter by `org_id` by hand, and do not take `org_id` from the request body.
   - A script or job without a request must call `set_org(session, org_id)` first. Without it, tenant tables show no rows.
   - The app works as the database role `neev_app`. Migrations work as the table owner.

## Table prefixes

| Module | Prefix |
|---|---|
| platform | `plat_` |
| posting (ledger) | `led_` |
| parties | `pty_` |
| catalog | `cat_` |
| inventory | `inv_` |
| purchasing | `pur_` |
| logistics | `log_` |
| labour | `lab_` |
| sales | `sal_` |
| accounting | `acc_` |
| expenses | `exp_` |
| tax | `tax_` |
| commission_payroll | `com_` |
| reporting | `rpt_` |
| documents | `doc_` |
| notifications | `ntf_` |
| migration | `mig_` |

## Commands

```bash
uv run pytest                         # all backend tests
uv run pytest app/modules/<name>      # one module
uv run ruff check . && uv run ruff format .
uv run mypy app
uv run lint-imports
```
