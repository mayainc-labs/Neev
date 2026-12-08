# Plan: Phase 1 — Foundation

**Status:** Draft. Waits for approval by the Product Owner.
**Date:** 8 December 2026
**Modules:** `platform`, `parties`, `catalog`, `inventory` (locations only), `accounting` (chart of accounts only), and the posting engine (`app/posting/`).

## 1. Goal

Build the base that every later phase uses:

- The company, its GST registrations, financial years, and periods.
- Users, roles, and permissions in the ERP database.
- Master data: parties, products, units, and locations.
- Document numbering, the audit trail, and the approval workflow.
- The posting engine that writes the stock ledger and the journal.

At the end of Phase 1, a test document can go through the full lifecycle: draft, submit, approve (one or bulk), post, and reverse. The approval queue page shows real data from the API.

Phase 1 posts **no real business document**. The posting rules are not written yet (see section 8). The tests use a test-only document type and test-only accounts.

### Scope references

| Scope section | Phase 1 part |
|---|---|
| 4.1 Company, users, and master data | All |
| 4.2 Product and inventory | Product masters, units, locations. Not: stock movements of real documents |
| 4.2 Common controls | Period lock, back-dated entry check |
| 4.11 Approvals, permissions, audit | All, except the credit-limit warning (Phase 3) |
| 5 Non-functional | Role-based access, audit logs, duplicate-submit protection |
| 6 Scenario E | Steps 1–7, with the test document type |

### Not in Phase 1

- Purchase, receiving, sales, payment, and expense documents.
- Weighted-average cost calculation and cost-forward recalculation. Phase 1 creates the tables that they use. Phase 2 adds the calculation.
- GST calculation and tax registers.
- PDFs, notifications, reports, and data import.

## 2. Work packages and order

Each work package is one branch and one pull request. Each one ends with `make check` green.

| # | Work package | Depends on |
|---|---|---|
| WP1 | Company, financial years, periods | — |
| WP2 | Users, roles, permissions | WP1 |
| WP3 | Audit trail and document numbering | WP2 |
| WP4 | Parties | WP3 |
| WP5 | Catalog: products, variants, units | WP3 |
| WP6 | Locations and the chart of accounts structure | WP1 |
| WP7 | Posting engine: ledger tables and the write step | WP3, WP5, WP6 |
| WP8 | Approval workflow and the approvals API | WP3, WP7 |
| WP9 | Screens: queue on real data, master data screens | WP4, WP5, WP8 |

WP4, WP5, and WP6 do not touch the same files. They can run at the same time.

## 3. Tables and migrations

All money columns are `NUMERIC(18,2)`. All quantity and rate columns are `NUMERIC(18,4)` (backend rule 4). Conversion factors are `NUMERIC(18,6)`. All tables have `created_at`, `updated_at`, `created_by`. Master records are never deleted: they have `status` (`active` or `inactive`).

### WP1 — `plat_`

| Table | Main columns |
|---|---|
| `plat_company` | legal name, trade name, PAN, address, costing pool setting (`per_location` or `company_wide`, decision D1) |
| `plat_gst_registrations` | company, GSTIN, state code, address, active from and to |
| `plat_financial_years` | code (`2026-27`), start date, end date, costing pool for the year |
| `plat_periods` | financial year, month, status (`open` or `closed`), closed by, closed at, reopen reason |
| `plat_settings` | key, value, changed by. For example: back-dated days limit (D14, default 7) |

Rules:

- The costing pool setting can change only before the first posting in a financial year (D1).
- Only the director can reopen a closed period. The reason is mandatory and goes to the audit trail (D2).

### WP2 — `plat_`

| Table | Main columns |
|---|---|
| `plat_users` | exists. Add: phone, default location |
| `plat_roles` | code, name. Seed: `director`, `accountant`, `manager`, `yard_staff`, `viewer` |
| `plat_role_permissions` | role, permission |
| `plat_user_roles` | user, role, location (null = all locations) |
| `plat_approval_limits` | role, document type, maximum amount. Null = no limit |

Rules:

- Permission codes are not a table. Each module declares its codes (`<module>.<action>`) in `permissions.py`, and `app/api.py` registers them at start-up. `GET /platform/permissions` lists them. (Changed during WP2: a table could drift from the code.)
- Escalation rules (WP2 security review): only a director gives or removes the director role, or changes a director user. A non-director cannot change their own roles. `platform.period.reopen`, `platform.roles.manage`, and `platform.approval_limits.manage` belong only to the director and cannot be given to another role.
- Approval limits fail closed: no limit row for a document type = the role cannot approve it. Document types are registered in code, like permission codes.
- Read endpoints for the company, GST registrations, financial years, and settings are open to every active user: forms need the dates and periods. Write endpoints need a permission.
- The location scope is on the user, not on each role (changed in WP6). Table `inv_user_locations`: a user with no row works at all locations. Reason: the inventory module owns locations, so the platform module does not depend on it. A user with two roles at two different locations is not possible; if this is necessary later, add a location to `plat_user_roles`.
- The `director` role has every permission. A new user starts disabled. `uv run python -m app.cli make-director <email>` makes the first director.
- Clerk only authenticates. The API reads roles and permissions from these tables (rule 5, ADR-0005).
- Each endpoint checks one permission with one dependency: `require("purchasing.create")`.
- A user with status `disabled` gets HTTP 403 on every endpoint.

### WP3 — `plat_`

| Table | Main columns |
|---|---|
| `plat_audit_log` | time, user, action, entity type, entity id, before (JSONB), after (JSONB), reason, request id. Insert only |
| `plat_number_series` | document type, financial year, prefix (`GRN/26-27/`), next number, padding |
| `plat_idempotency_keys` | key, user, endpoint, response hash, created at |

Rules:

- Audit these events (from the WP2 security review): user status change, user roles set, role created, role permissions set (before and after lists), approval limit set (old and new amount), `make-director` from the CLI, and user creation or disable by the Clerk webhook.
- The database user of the application has no `UPDATE` or `DELETE` right on `plat_audit_log`.
- A number is taken with `SELECT … FOR UPDATE` in the same transaction as the document. A number is never reused, also when the document is rejected.
- Every create and submit endpoint accepts an `Idempotency-Key` header. A second request with the same key returns the first response (duplicate-submit protection).

### WP4 — `pty_`

| Table | Main columns |
|---|---|
| `pty_business_groups` | name. For consolidated views only |
| `pty_parties` | legal name, kind (customer, supplier, transporter, labour contractor, employee, associate; more than one is permitted), business group, PAN, credit limit, payment term |
| `pty_party_gstins` | party, GSTIN, state code, billing address |
| `pty_sites` | party, name, address, contact. Delivery sites |
| `pty_vehicles` | owner party, registration number, capacity (kg) |
| `pty_drivers` | name, phone, licence number |

### WP5 — `cat_`

| Table | Main columns |
|---|---|
| `cat_units` | code (`piece`, `bag`, `cbm`, `kg`), name |
| `cat_products` | kind (`brick`, `aac`, `bjm`), name, HSN code, base unit |
| `cat_brick_marks` | name (bhatta brand), supplier |
| `cat_brick_qualities` | code (`1N`, `2N`, `3N`, more), sort order |
| `cat_aac_brands` | name |
| `cat_variants` | product, brick mark + quality, or AAC brand + length × width × height (mm), or BJM brand + kg per bag. Standard weight per base unit (D3, D12). CBM per piece is calculated and stored |
| `cat_unit_conversions` | variant, from unit, to unit, factor |

Rules:

- Stock is kept in the base unit only. CBM and kg are views (scope 4.2).
- The GST rate is **not** in Phase 1. The CA gives the rates (rule 9).

### WP6 — `inv_` and `acc_`

| Table | Main columns |
|---|---|
| `inv_locations` | code, name, kind (`yard`, `in_transit`, `site`), address, GST registration |
| `acc_accounts` | code, name, type (asset, liability, equity, income, expense), parent, is posting account, status |

Rules:

- A branch (scope 4.1) is a location of kind `yard` with its own GST registration. There is no separate branch table.
- Phase 1 creates the account **structure** and a test seed only. The real chart of accounts comes from the CA (section 8).
- Read endpoints for locations and accounts are open to every active user. Edits need `inventory.locations.edit` (director) or `accounting.accounts.edit` (director, accountant).
- AAC and BJM brands share one table, `cat_brands` (changed in WP5).

### WP7 — `led_`

| Table | Main columns |
|---|---|
| `led_journal_entries` | source type, source id, posting date, period, posted by, posted at, reverses entry id |
| `led_journal_lines` | entry, account, party, debit, credit, memo |
| `led_stock_movements` | source type, source id, posting date, variant, location, lot, quantity (base unit, signed), unit cost, value |
| `led_lots` | variant, supplier, receipt date, truck, quantity, landed unit cost (consignment traceability) |

Rules:

- Only `app/posting/` writes `led_` tables (rule 2). The boundary test and the import-linter contract enforce this.
- The application database user has no `UPDATE` or `DELETE` right on `led_` tables (rule 3).
- A database check makes sure that each journal entry balances (deferred constraint trigger).
- A unique key on (source type, source id, is reversal) stops a second posting of the same document.

Done in WP7 (after the ledger review):

- A stock movement keeps the money value that the posting rule gives. The unit cost is only for information. Thus the stock value always agrees with the journal amount.
- The database refuses UPDATE, DELETE, and TRUNCATE on all `led_` tables. It refuses a row that is added to an entry of an earlier transaction. It checks the balance of each entry at commit. After the first posting of a year, it refuses a change of the costing pool (D1).
- A reversal copies the stored rows. Inactive accounts, variants, or locations do not stop it.
- Stock and lot balances cannot go below zero. Advisory locks on (variant, location) and on the lot serialise the check. **Open question for the director:** is negative stock ever permitted (for example, a sale before the GRN is entered)? Until there is an answer, the ledger refuses it.
- The ledger accepts only registered source types (`register_source_types`).
- **Deploy task (not done in code):** use a separate database role for migrations. Give the application role only `SELECT, INSERT` on `led_*` and on `plat_audit_log`. The triggers protect the data now, but the owner role can disable a trigger.

### WP8 — `plat_`

| Table | Main columns |
|---|---|
| `plat_approval_requests` | document type, document id, number, amount, party, submitted by, submitted at, status, flag, decided by, decided at, reason |

This table is the queue. Each document module writes a row when a document is submitted. The queue does not read the module tables.

Done in WP8 (after the security review):

- A user decides a document type only with a limit row for that type (also for amount 0). A director has no limit.
- At approval, the module handler reads the document again (`validate` returns the amount and the flag). A document that changed after submit is refused.
- A user cannot approve, return, or reject a document that they submitted. **Exception:** a director can approve their own document; the audit row shows `self_approved`. Ask the director if this is correct.
- A rejection is final, so it needs the same limit as an approval. A return does not.
- Bulk approval catches every error for each document, so one failure never stops the others.
- A document dated after today is refused (fail closed; no rule permits it).
- The queue and each request follow the location scope of the user.
- The database permits one change of a request (pending to a decision, only the decision columns), and refuses DELETE and TRUNCATE.
- Only a returned document can be submitted again. Approved and rejected are final.

## 4. Endpoints and schemas

All paths are under `/api/v1`. The frontend client is generated from the OpenAPI schema (`make gen-client`).

| Method and path | Permission | Purpose |
|---|---|---|
| `GET /platform/me` | signed in | exists. Add roles, permissions, locations |
| `GET, PATCH /platform/company` | `platform.company.edit` | company details and settings |
| `GET, POST /platform/financial-years` | `platform.period.manage` | years |
| `POST /platform/periods/{id}/close` | `platform.period.close` | close a period |
| `POST /platform/periods/{id}/reopen` | `platform.period.reopen` (director) | reopen with a reason |
| `GET, POST, PATCH /platform/users`, `/roles` | `platform.users.manage` | users and roles |
| `GET /platform/audit` | `platform.audit.view` | filter by entity, user, date |
| `GET, POST, PATCH /parties/...` | `parties.view`, `parties.edit` | parties, GSTINs, sites, vehicles, drivers |
| `GET, POST, PATCH /catalog/...` | `catalog.view`, `catalog.edit` | products, variants, units |
| `GET, POST, PATCH /inventory/locations` | `inventory.locations.edit` | locations |
| `GET, POST, PATCH /accounting/accounts` | `accounting.accounts.edit` | chart of accounts |
| `GET /approvals` | `approvals.view` | the queue: filter by type, sort by amount or waiting time |
| `POST /approvals/{id}/approve` | `approvals.decide` + limit | approve one; optional override reason |
| `POST /approvals/{id}/return` | `approvals.decide` | return with a reason (min. 5 characters) |
| `POST /approvals/{id}/reject` | `approvals.decide` | reject with a reason |
| `POST /approvals/bulk-approve` | `approvals.decide` + limit | approve many. Result for each document |

Rules for the approval endpoints:

- Bulk approval validates and posts each document in **its own** database transaction. One failure does not stop the others (D7). The response lists each document as `posted` or `failed` with a reason.
- A document with a flag (for example a shortage over tolerance) is approved only with an override reason. The API checks that the user has the override permission.
- The approval limit of the role is checked. Over the limit gives HTTP 403 with a clear message.
- A back-dated document older than the D14 limit needs a user with the `director` role.
- A document dated in a closed period cannot be submitted or posted.

Errors use one format (`app/core/errors.py`): code, message, field.

## 5. Posting rules used

None from `docs/domain/posting-rules.md`. That file has no approved rules yet.

Phase 1 adds a test-only document type `test_voucher` in the test folder only. Its posting rule is a fixed balanced batch against test accounts. It proves the engine, not an accounting treatment.

## 6. Screens

The design system is `DESIGN.md`. Use the impeccable skill for each new screen.

| Screen | Path | Users |
|---|---|---|
| Approval queue (on API data) | `/approvals` | director, and users with `approvals.view` |
| Parties: list, form, GSTINs, sites | `/parties` | accountant, manager |
| Catalog: items, products, marks and brands | `/catalog` | accountant, manager |
| Settings: company, periods, users, locations, audit trail | `/settings` (tabs) | director; each tab shows by permission |

Tasks:

- Replace the sample data in the approval queue with `useApi()` and TanStack Query. Use the loading and error states that exist.
- Remove `features/approvals/sample-data.ts` and the "Sample data" label when the API is connected.
- The rail shows only the modules that the user has permission for.

### WP9 decisions (as built)

- Settings is one page with tabs, not five pages. Each tab shows only when the user has its permission.
- Company details are read-only on the screen in Phase 1. The `make-director` and setup commands write them.
- Local demo without Clerk: `DEV_AUTH_USER` (backend) and `NEXT_PUBLIC_DEV_AUTH_USER` (frontend) with the same email. The backend accepts the `X-Dev-User` header only when `APP_ENV=local`, the email matches, and the request comes from a loopback address. The backend refuses to start when `DEV_AUTH_USER` is set outside local. `seed-demo <email>` makes demo data and 5 documents in the queue (APP_ENV=local only).
- `.claude/launch.json` has `backend-demo` (port 8010) and `frontend-demo` (port 3000).
- The FY label reads the clock, so it is in `<Suspense>` (Next.js 16 prerender rule).

## 7. Tests

### Backend

| Area | Tests |
|---|---|
| Permissions | Each endpoint returns 401 without a token, 403 without the permission, 403 for a disabled user |
| Periods | No posting into a closed period. Reopen needs the director and a reason |
| Numbering | 50 concurrent requests get 50 different numbers with no gap from a lost transaction |
| Idempotency | The same `Idempotency-Key` twice creates one document |
| Audit | Each create, update, and status change writes one audit row. The application user cannot update or delete an audit row |
| Posting engine | Property tests (Hypothesis): every posted batch balances; post and reverse gives a zero balance; a second post of the same source fails |
| Ledger immutability | An `UPDATE` or `DELETE` on a `led_` table fails for the application user |
| Bulk approval | 10 documents, 2 fail validation: 8 post, 2 stay pending with reasons |
| Catalog | AAC CBM per piece = L × W × H (in metres), stored with 6 decimal places |
| Boundaries | Only `app/posting/` imports `led_` models (exists; extend) |

### Acceptance — Scenario E (with `test_voucher`)

1. A user with `test_voucher.create` creates a draft.
2. The user submits it. It appears in `GET /approvals`.
3. The director approves one, returns one, and rejects one.
4. The approved one posts once. The journal and stock rows exist.
5. The returned and rejected ones have no ledger rows.
6. `GET /platform/audit` shows every change with user, time, and reason.
7. An attempt to change the posted document gives an error. A reversal creates a new entry that links to the original.

### Frontend

- Unit tests for the queue on API data (Vitest with a mocked client).
- `make build-frontend` passes (Suspense rules for Clerk).

## 8. Open questions

| # | Question | Who | Blocks |
|---|---|---|---|
| Q1 | The chart of accounts: list of accounts and codes | CA | Real seed in WP6. Not the structure |
| Q2 | Posting rules 1–14 in `docs/domain/posting-rules.md` | CA | Phase 2. Not Phase 1 |
| Q3 | GST rates and HSN codes for each product | CA | Phase 4. WP5 keeps only the HSN field |
| Q4 | D12: standard weight for each variant | Company | Real data in WP5. Not the field |
| Q5 | D14: back-dated days limit (proposed 7) | Director | The default value in WP1 |
| Q6 | D16: approvals each day | Director | The queue page size and limits. Not the build |
| Q7 | The starting list of roles and what each role can do | Director | The seed in WP2 |
| Q8 | Should approval limits apply in Phase 1, or does the director approve all documents? | Director | WP2 and WP8 |

Phase 1 can start before these answers. Each answer changes seed data or a default value only, not the design.

## 9. Done when

- All work packages are merged, and `make check` and `make build-frontend` pass.
- Scenario E passes with `test_voucher`.
- The ledger-reviewer and security-reviewer agents report no open problem on WP2, WP3, WP7, and WP8.
- The approval queue page shows real data from a local database.
