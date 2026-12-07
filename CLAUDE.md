# BricksPrime ERP

An ERP for BricksPrime Khushi Pvt Ltd, a building-material supply business (bricks, AAC blocks, BJM). It controls purchase, truck receiving, stock, delivery, invoices, payments, accounting, GST records, and reports.

## Read first

| Need | File |
|---|---|
| What to build | `docs/requirements/mvp-scope-v0.3.md` (approved) |
| Decisions and their reasons | `docs/requirements/open-decisions.md` |
| Architecture and stack | `docs/analysis/01-erp-analysis.md`, `docs/architecture/` |
| Business words (bhatta, mark, 1N, GRN, CBM, BJM …) | `docs/domain/glossary.md` |
| Accounting and stock entries for each document | `docs/domain/posting-rules.md` |

Before a feature, write a plan in `docs/plans/` and get approval.

## Repository map

```
backend/    FastAPI + SQLAlchemy + Alembic (Python, uv)   → read backend/CLAUDE.md
frontend/   Next.js + TypeScript + Clerk                   → read frontend/CLAUDE.md
docs/       Requirements, domain rules, architecture, plans
infra/      Docker, deploy, backup
scripts/    gen-client.sh and other tools
```

The same module name is used in every layer. Example: `purchasing` is
`backend/app/modules/purchasing/`, `frontend/src/app/(erp)/purchasing/`,
`frontend/src/features/purchasing/`, and the table prefix `pur_`.

## Commands

| Action | Command |
|---|---|
| All checks (run at the end of every task) | `make check` |
| Backend tests only | `make test-backend` |
| One module's tests | `cd backend && uv run pytest app/modules/<module>` |
| Start PostgreSQL | `make db-up` |
| Apply migrations | `make migrate` |
| New migration | `make migration m="description"` |
| Generate the frontend API client | `make gen-client` |

## Rules that apply everywhere

1. **Business rules live only in FastAPI.** Next.js shows data and collects input. No business logic in Next.js server actions or route handlers.
2. **Only the posting engine** (`backend/app/posting/`) writes stock movements and journal entries.
3. **Posted records are immutable.** A correction is a new document (reversal, credit note, debit note, adjustment).
4. **No `float` for money or quantity.** Use `Decimal` in Python and `NUMERIC` in PostgreSQL.
5. **Authentication is Clerk. Authorisation is the ERP database.** Do not put roles or approval limits in Clerk.
6. **Do not edit generated code** in `frontend/src/lib/api/generated/`. Run `make gen-client`.
7. **Do not edit a migration that is merged.** Make a new migration.
8. **Never commit secrets.** Use `.env` (ignored) and update `.env.example`.
9. When a GST or accounting rule is not in `docs/domain/`, stop and ask. Do not guess tax treatment.

## Writing style

Write documentation, comments, commit messages, and PR text in ASD-STE100 Simplified Technical English.
