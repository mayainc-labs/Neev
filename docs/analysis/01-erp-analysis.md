# BricksPrime ERP — Requirements, Architecture, and Repository Analysis

**Status:** Analysis, version 0.1 (8 December 2026)
**Source:** [MVP Scope v0.2](../requirements/mvp-scope-v0.2.md). The current scope is [v0.3](../requirements/mvp-scope-v0.3.md).
**Core stack (given):** Next.js (frontend), FastAPI (backend), PostgreSQL (database)

This document has 5 parts:

1. Requirements analysis
2. Architecture decisions that the requirements force
3. Recommended technical stack
4. Recommended folder structure for agentic work
5. Gaps and questions to close before the build starts

---

## 1. Requirements Analysis

### 1.1 What type of system this is

This ERP is an **accounting and inventory system with logistics in the middle**. The screens are not the difficult part. The difficult part is the correctness of 3 records:

| Record | Question that it answers | Failure if it is wrong |
|---|---|---|
| Stock ledger | How much of which product is where, and at what cost? | Wrong stock and wrong profit |
| General ledger (double entry) | Who owes what, and what is the profit? | Wrong balances, wrong statements |
| Truck trip record | Where did each truck load go? | Quantities do not reconcile |

Every business document (purchase order, GRN, delivery, invoice, payment, expense) must change these 3 records only through one controlled step: **posting**. Posting occurs only after approval. This one rule controls most of the design.

### 1.2 Domain modules

The scope contains 15 business areas. Each area becomes one module in the backend and one feature area in the frontend.

| # | Module | Main content | Scope section |
|---|---|---|---|
| 1 | `platform` | Company, GSTINs, financial years, users, roles, approvals, audit, numbering, attachments, period lock | 4.1, 4.11, 4.13 |
| 2 | `parties` | Customers, suppliers, transporters, labour contractors, employees, associates, business groups, sites | 4.1 |
| 3 | `catalog` | Products, brick marks and qualities, AAC brands and dimensions, BJM, units, unit conversion, HSN | 4.1, 4.2 |
| 4 | `inventory` | Stock ledger, locations, consignments (lots), weighted-average cost, transfers, adjustments | 4.2 |
| 5 | `purchasing` | Purchase orders, supplier confirmation, GRN, receipt verification, landed costs, claims | 4.3 |
| 6 | `logistics` | Vehicles, drivers, trips, freight rates, truck loads, load allocation, loading rules, reconciliation | 4.5 |
| 7 | `labour` | Labour teams, labour rates, trip charges, labour cost allocation | 4.6 |
| 8 | `sales` | Quotations, sales orders, deliveries, invoices, credit and debit notes, acknowledgements | 4.4 |
| 9 | `accounting` | Chart of accounts, journal, vouchers, receipts, payments, allocations, cheques, bank reconciliation | 4.7 |
| 10 | `expenses` | Expense vouchers, director-paid expenses, reimbursements | 4.8 |
| 11 | `tax` | GST configuration, tax calculation, place of supply, document registers, manual IRN and e-way bill fields (GSP API integration after the MVP) | 4.9 |
| 12 | `commission_payroll` | Commission rules and accruals, basic salary | 4.10 |
| 13 | `reporting` | Reports, dashboard widgets, drill-down, exports | 4.12 |
| 14 | `documents_notifications` | PDF templates, document series, WhatsApp/SMS with preview | 4.13 |
| 15 | `migration` | Imports, validation, opening balances, reconciliation | 4.14 |

There is also one central component that is not a business area: the **posting engine**. It converts one approved document into stock movements and journal lines in one database transaction.

### 1.3 Requirement categories by risk

**High risk (correctness of money and stock):**

- Weighted-average cost with consignment traceability (4.2).
- One physical stock for AAC, with pieces and CBM as two views of the same quantity (4.2).
- Landed cost allocation without duplicate cost, especially for AAC "included in rate" costs (4.3).
- Shared truck cost allocation across customers and sites (4.4, 4.5).
- Payment allocation across invoices, legal entities, and sites, with unallocated balances (4.7).
- Approval before posting, and reversal instead of edit (4.11).
- Gapless and unique document numbers under concurrent use (4.13).

**Medium risk (legal and external):**

- GST treatment, the separation of payment method from tax treatment, and "kacha bill" documents (4.9). A chartered accountant (CA) must approve these rules.
- Data migration and opening balance reconciliation (4.14).

**Low risk (standard work):**

- Master data screens, reports, PDFs, dashboard, and exports. This work is large in volume, but each part is simple.

### 1.4 Volume of work

The high-risk items are approximately 20% of the screens but most of the design effort. Thus, build and test the posting engine, the stock ledger, and the general ledger first. Build the screens on top of them after.

---

## 2. Architecture Decisions That the Requirements Force

These decisions come directly from the scope. Record each one as an Architecture Decision Record (ADR) in `docs/architecture/decisions/`.

### ADR-1: One modular monolith in one repository

Use one FastAPI application with clear internal modules. Do not use microservices. One approved document must update stock and accounts in **one** database transaction. Microservices make this difficult and give no benefit at this business size.

### ADR-2: A custom double-entry ledger in PostgreSQL

The scope requires a connected accounting function (4.7) and lists "accounting engine" as open decision 2. Recommendation: build a double-entry ledger inside the ERP.

- Each journal entry has 2 or more lines. The total debit must equal the total credit.
- The database enforces this rule with a deferred constraint trigger. The application code is not the only check.
- Party ledgers are not separate tables. They are journal lines filtered by `party_id`. Thus, the party balance and the general ledger always agree.
- Give the CA a Tally-compatible export if the CA uses Tally. Do not make Tally the source of truth.

### ADR-3: Document lifecycle and posting

Every transaction document uses the same status flow:

```
draft → pending_approval → approved → posted
            ↓                              ↓
   returned / rejected              reversed (by a new document)
```

- Only the posting engine writes to the stock ledger and the journal.
- A posted document is immutable. The database removes UPDATE and DELETE rights on posted ledger rows.
- A correction is a new document (reversal, credit note, debit note, or adjustment) that links to the original.

### ADR-4: Append-only stock ledger and weighted-average cost

- Each stock change is one row in `stock_movements`: product, location, lot (consignment), quantity in base unit, unit cost, and source document.
- The current stock is a summary of these rows. A summary table can store it for speed, but the movements are the source of truth.
- The **costing pool** is a company setting: `per_location` (default) or `company_wide`. See [D1](../requirements/open-decisions.md#d1--weighted-average-cost-pool).
- Back-dated entries are allowed in open periods. The system recalculates cost forward and posts cost adjustment entries. Closed periods are locked. See [D2](../requirements/open-decisions.md#d2--back-dated-entries-and-period-closure).
- Lot-level cost conflicts with weighted-average cost. The recommended option uses lot cost for direct deliveries and the pool average for yard stock. See [D4](../requirements/open-decisions.md#d4--consignment-lot-level-cost--conflict).

### ADR-5: One base unit for each product

- Bricks: base unit is the piece.
- AAC blocks: base unit is the piece. CBM is calculated from the dimensions of the variant (length × width × height). Store the conversion factor on the variant with enough decimal places, and record the rounding rule.
- BJM: base unit is the bag.
- Stock is stored only in the base unit. Other units are display and entry units. This satisfies the "no duplicate stock for pieces and CBM" rule.

### ADR-6: Exact numbers

- Money: PostgreSQL `NUMERIC(18,2)` and Python `Decimal`. Never use `float`.
- Quantities and rates: `NUMERIC(18,4)` or more where the conversion needs it.
- Show amounts in the Indian format (₹ 1,23,45,678.00) in the frontend.

### ADR-7: Truck trip as a central record

- A trip has one vehicle, one transporter, and one or more **load lines**.
- Each load line connects a product quantity to a purchase consignment and to a delivery (customer and site), or to a stock location.
- Reconciliation rule: dispatched = received + delivered + returned + damaged + shortage. The system shows the difference for each trip.
- A **direct delivery** (supplier to customer, Scenario A) goes through a virtual "in transit" location. Thus, the stock ledger stays correct and the trip stays traceable.
- Loading rules (one AAC brand on each truck) are validations in the logistics module.
- Shared trip cost is divided by weight, with a manual override. See [D3](../requirements/open-decisions.md#d3--shared-truck-cost-allocation).
- The trip record stores the e-way bill number in the MVP. After the MVP, it becomes the source for e-way bill Part B (vehicle details). See [D5](../requirements/open-decisions.md#d5--e-way-bills-and-gst-e-invoices).

### ADR-8: Document numbering

- One `document_series` row for each document type and financial year.
- Number allocation uses `SELECT … FOR UPDATE` on that row in the same transaction as the document insert.
- A cancelled document keeps its number. The system never reuses it.

### ADR-9: Safe retry and audit

- Each create or post request from the frontend sends an **idempotency key**. The backend stores the key and returns the first result for a duplicate request.
- An audit table records the user, time, action, reason, and before and after values for each change to financial and stock records.

### ADR-10: Approval rules as data

The approval limits (open decision 6) are not known now. Store the approval rules as configuration (document type, amount limit, role). Do not write them in code.

---

## 3. Recommended Technical Stack

### 3.1 Backend

| Concern | Recommendation | Reason |
|---|---|---|
| Language | Python 3.12 or later | Mature support for typed code and `Decimal` |
| Package manager | `uv` | Fast and reproducible environments |
| Web framework | FastAPI | Given. Gives an OpenAPI schema automatically |
| Validation | Pydantic v2 | Strict request and response models |
| ORM | SQLAlchemy 2.0 (typed models) | Full control of transactions and row locks |
| Migrations | Alembic | Standard for SQLAlchemy |
| Database driver | psycopg 3 | Current PostgreSQL driver |
| Background jobs | Procrastinate (a PostgreSQL-based job queue) | No Redis server is necessary. Jobs: PDF generation, imports, notifications, report exports |
| PDF | Jinja2 HTML templates + WeasyPrint | Branded documents from HTML and CSS |
| Excel import and export | openpyxl | Migration files and report exports |
| Authentication | **Clerk** (decided 8 December 2026). FastAPI verifies the Clerk session token (JWT) on each request with the Clerk public keys (JWKS) | No password storage in the ERP. MFA and session control come from Clerk. See section 3.3 |
| Authorisation | Role-based permissions in the ERP database, one dependency check for each endpoint. **Not** in Clerk | Approval limits and audit must stay with the ledger data (4.11) |
| Lint and format | Ruff | One fast tool |
| Type check | Pyright or mypy (strict) | Catches errors that an agent makes |
| Tests | pytest, Hypothesis (property tests), a real PostgreSQL in Docker | Ledger rules need real database behaviour. Do not use SQLite for tests |
| Module boundaries | import-linter | Stops one module from importing another module's internal code |

### 3.2 Frontend

| Concern | Recommendation | Reason |
|---|---|---|
| Framework | Next.js (App Router) with TypeScript in strict mode | Given |
| UI components | Tailwind CSS + shadcn/ui | Works well with the impeccable design skill |
| Data access | TanStack Query | Cache, retry, and invalidation for ERP data |
| API client | Generated from the FastAPI OpenAPI schema (for example, `openapi-typescript` + `openapi-fetch`) | Frontend types always match the backend |
| Tables | TanStack Table | Large ledgers and registers with sort, filter, and column control |
| Forms | React Hook Form + Zod | Complex documents with many lines |
| Charts | Recharts | Dashboard widgets |
| Dashboard layout | dnd-kit | Add, remove, and move widgets (4.12) |
| Authentication | Clerk (`@clerk/nextjs`): sign-in pages, middleware for protected routes, `getToken()` for API calls | Decided. See section 3.3 |
| Unit tests | Vitest + Testing Library | Fast component tests |
| End-to-end tests | Playwright | Executes acceptance scenarios A to E in a browser |

**Rule:** Next.js shows data and collects input. FastAPI holds **all** business rules. Do not put business logic in Next.js server actions or route handlers. This gives one place for the rules and one place for the agent to look.

### 3.3 Authentication with Clerk

**Rule:** Clerk answers "who is this user?". The ERP database answers "what can this user do?".

| Concern | Owner | Detail |
|---|---|---|
| Sign-in, password, MFA, session | Clerk | Use Clerk MFA for the director and for users who approve or post |
| User identity in the ERP | ERP database | Table `platform_users` with the `clerk_user_id`, status, and link to an employee party |
| Roles, permissions, approval limits | ERP database | Not in Clerk metadata. The audit trail and the approval rules use these records |
| Sign-up | Clerk, **invitation only** | Disable public sign-up. An admin invites each user |

**Request flow:**

1. The user signs in on a Clerk page in Next.js.
2. Next.js gets a short-life session token with `getToken()` and sends it to FastAPI as `Authorization: Bearer <token>`.
3. FastAPI verifies the token signature with the Clerk JWKS, the expiry, and the `azp` (authorised party) claim against the ERP domains.
4. FastAPI finds the user in `platform_users` by `clerk_user_id`. If the user is not found or is disabled, FastAPI refuses the request.
5. FastAPI checks the permission for the endpoint from the ERP database.

**User synchronisation:** Clerk sends webhooks (`user.created`, `user.updated`, `user.deleted`) to a FastAPI endpoint. FastAPI verifies the webhook signature before it uses the data. A deleted or banned Clerk user becomes `disabled` in the ERP. The ERP never deletes the user record, because the audit trail refers to it.

**Points to note:**

- Clerk stores user names, email addresses, and phone numbers on its own servers. Include this in the hosting region decision (scope open decision 7).
- If Clerk is not available, users cannot sign in. Accept this risk, or ask Clerk for its service level terms.
- Tests use a fake token verifier in FastAPI. They do not call Clerk.

### 3.4 Database

- PostgreSQL 16 or later.
- One schema. Each table name starts with the module name (for example, `inv_stock_movements`, `acc_journal_lines`). The agent can then find the owner of a table from its name.
- Use database constraints for the important rules: balanced journals, positive quantities where necessary, unique document numbers, and foreign keys.

### 3.5 Infrastructure

| Concern | Recommendation |
|---|---|
| Local development | Docker Compose: PostgreSQL, backend, frontend, job worker |
| Hosting | A cloud region in India (for example, AWS Mumbai `ap-south-1`). Confirm this in open decision 7 |
| Database hosting | Managed PostgreSQL with point-in-time recovery and automatic backups |
| File storage | S3-compatible object storage for attachments and PDFs |
| CI | GitHub Actions: lint, type check, tests, API client freshness check, migration check |
| Monitoring | Sentry for errors, structured JSON logs |

### 3.6 Items that are not necessary for the MVP

- Redis, Kafka, or any message broker.
- Microservices or Kubernetes.
- GraphQL.
- A separate search engine.

Add these only when a measured need occurs.

---

## 4. Recommended Folder Structure for Agentic Work

### 4.1 Principles

1. **One repository (monorepo).** The agent sees the backend, the frontend, and the documents together. One change can update the API and the screen in one commit.
2. **The same module names everywhere.** `purchasing` is a backend folder, a frontend folder, a URL path, a table prefix, and a test folder.
3. **Each module folder contains its code, its tests, and its rules.** The agent reads one folder for one task.
4. **Instruction files at 3 levels:** the root, each application, and each high-risk module.
5. **One command for each action:** `make dev`, `make test`, `make check`, `make gen-client`.
6. **Domain knowledge in `docs/`.** The agent reads the posting rules and the glossary before it writes code.

### 4.2 The structure

```
BricksPrime/
├── CLAUDE.md                       # Project map, commands, global rules (read first)
├── AGENTS.md                       # Link to CLAUDE.md for other agent tools
├── README.md                       # Human introduction
├── Makefile                        # dev, test, check, gen-client, migrate, seed
├── docker-compose.yml
├── .env.example
│
├── .claude/
│   ├── settings.json               # Permissions and hooks
│   ├── skills/
│   │   ├── new-module/SKILL.md          # How to add a backend + frontend module
│   │   ├── new-document-type/SKILL.md   # Lifecycle, numbering, approval, PDF
│   │   ├── posting-rule/SKILL.md        # How to add or change a posting rule
│   │   ├── db-migration/SKILL.md        # Migration rules and checks
│   │   └── acceptance-scenario/SKILL.md # How to write an end-to-end scenario test
│   └── agents/
│       ├── ledger-reviewer.md      # Reviews changes for double-entry and stock rules
│       └── security-reviewer.md    # Reviews permissions, approval, and audit
│
├── docs/
│   ├── requirements/
│   │   ├── mvp-scope-v0.2.md
│   │   └── open-decisions.md
│   ├── domain/
│   │   ├── glossary.md             # Bhatta, mark, 1N/2N/3N, AAC, BJM, CBM, GRN, kacha bill
│   │   ├── document-lifecycle.md   # Status flow and approval rules
│   │   ├── posting-rules.md        # For each document: journal lines and stock movements
│   │   ├── costing.md              # Weighted average, landed cost, truck cost allocation
│   │   ├── units.md                # Base units and conversions
│   │   └── gst.md                  # Rules approved by the CA (blank until review)
│   ├── architecture/
│   │   ├── overview.md
│   │   ├── data-model.md           # Main tables and relations
│   │   └── decisions/              # ADR-0001 … one file for each decision
│   ├── acceptance/
│   │   └── scenario-a … scenario-e.md   # Each scenario links to its test
│   ├── analysis/
│   │   └── 01-erp-analysis.md      # This document
│   └── plans/                      # One plan file for each feature, written before code
│
├── backend/
│   ├── CLAUDE.md                   # Backend rules (Decimal only, posting engine only, …)
│   ├── pyproject.toml
│   ├── alembic/
│   │   └── versions/
│   ├── app/
│   │   ├── main.py                 # App factory, router registration
│   │   ├── core/                   # Config, database session, errors, money, units, idempotency
│   │   ├── posting/                # The posting engine
│   │   │   ├── CLAUDE.md           # Invariants that must never break
│   │   │   ├── engine.py
│   │   │   ├── journal.py
│   │   │   ├── stock.py
│   │   │   └── tests/
│   │   └── modules/
│   │       ├── platform/           # Company, users, roles, approvals, audit, numbering, periods
│   │       ├── parties/
│   │       ├── catalog/
│   │       ├── inventory/
│   │       ├── purchasing/
│   │       ├── logistics/
│   │       ├── labour/
│   │       ├── sales/
│   │       ├── accounting/
│   │       ├── expenses/
│   │       ├── tax/
│   │       ├── commission_payroll/
│   │       ├── reporting/
│   │       ├── documents/
│   │       ├── notifications/
│   │       └── migration/
│   └── tests/
│       ├── conftest.py             # Test database, factories
│       ├── factories/              # Test data builders (party, product, truck, …)
│       └── acceptance/             # Scenario A to E as API-level tests
│
├── frontend/
│   ├── CLAUDE.md                   # UI rules, design system, generated client only, en-IN format
│   ├── package.json
│   ├── src/
│   │   ├── app/
│   │   │   ├── (auth)/login/
│   │   │   └── (erp)/
│   │   │       ├── dashboard/
│   │   │       ├── approvals/
│   │   │       ├── purchasing/     # Same names as the backend modules
│   │   │       ├── inventory/
│   │   │       ├── logistics/
│   │   │       ├── sales/
│   │   │       ├── accounting/
│   │   │       └── …
│   │   ├── features/               # Components, hooks, and forms for each module
│   │   │   ├── purchasing/
│   │   │   ├── sales/
│   │   │   └── …
│   │   ├── components/
│   │   │   ├── ui/                 # shadcn/ui base components
│   │   │   └── erp/                # Shared ERP parts: document header, line grid, status badge, money input
│   │   ├── lib/
│   │   │   ├── api/                # GENERATED client — do not edit by hand
│   │   │   ├── format.ts           # Indian money, quantity, and date formats
│   │   │   └── permissions.ts
│   │   └── styles/
│   └── e2e/                        # Playwright: scenario A to E in the browser
│
├── infra/
│   ├── docker/
│   ├── deploy/
│   └── backup/                     # Backup and restore scripts + restore test
│
└── scripts/
    ├── gen-client.sh               # OpenAPI → TypeScript client
    └── seed.py                     # Realistic test data: marks, trucks, parties
```

### 4.3 Layout inside one backend module

All modules use the same layout. The agent learns it once and uses it everywhere.

```
backend/app/modules/purchasing/
├── CLAUDE.md          # Module rules (only for high-risk modules)
├── __init__.py        # Public interface: the only imports that other modules can use
├── models.py          # SQLAlchemy tables
├── schemas.py         # Pydantic request and response models
├── service.py         # Business logic
├── posting.py         # Posting rules for this module's documents
├── router.py          # FastAPI endpoints (thin: call the service only)
├── permissions.py     # Permission names for this module
└── tests/
    ├── test_service.py
    └── test_posting.py
```

### 4.4 Why this structure helps the agent

| Feature of the structure | Effect on agent work |
|---|---|
| Same module name in all layers | One search (`purchasing`) finds the endpoint, the screen, the table, and the tests |
| Tests in the module folder | The agent runs `pytest app/modules/purchasing` and gets a fast result |
| `CLAUDE.md` in `posting/` and high-risk modules | The agent sees the invariants when it opens that folder |
| `docs/domain/posting-rules.md` | The agent does not guess accounting entries |
| Generated API client | A backend change that breaks the frontend fails at TypeScript compile time |
| import-linter boundaries | The agent cannot create hidden links between modules |
| Acceptance tests A to E | The agent has a clear "done" signal for each phase |
| `docs/plans/` | Each feature starts with a written plan that you approve |
| Module separation | Two agent sessions can work on 2 modules at the same time with few conflicts |

### 4.5 Agent guardrails to configure

- **Hooks** in `.claude/settings.json`:
  - After each file edit, run Ruff (Python) or Prettier (TypeScript) on that file.
  - Block edits to `.env` files.
  - Block edits to migration files that are already merged.
  - Block edits to `frontend/src/lib/api/` (generated code).
- **One check command:** `make check` runs lint, type check, unit tests, the import-linter, and the API client freshness check. Every agent task ends with this command.
- **Migration conflicts:** parallel sessions can create 2 Alembic heads. Add a CI check for a single head. Let only one session create migrations at a time, or merge the heads before you merge the branch.
- **Ledger reviewer subagent:** run it on every change in `posting/`, `inventory/`, or `accounting/`.

---

## 5. Gaps and Questions Before the Build Starts

> **Update 8 December 2026:** The answers and recommendations for these questions are in [open-decisions.md](../requirements/open-decisions.md). That file is now the source of truth. The table below is the original list.

The scope lists 10 open decisions (section 11). This analysis adds these questions:

| # | Question | Why it is important |
|---|---|---|
| 1 | Is the weighted-average pool per location or across all locations? | Changes stock value and profit |
| 2 | What is the policy for back-dated entries and period closure? | Changes the cost of later sales |
| 3 | Which method allocates shared truck cost: by quantity, by value, by weight, or by distance? | Changes delivery-level profit |
| 4 | Is the cost of a brick consignment kept at lot level for traceability only, or also for cost? | The scope requires a combined pool **and** consignment traceability |
| 5 | Do e-way bills and GST e-invoices apply to BricksPrime transactions? | The CA must confirm. They can need integration with government portals |
| 6 | What is the accounting treatment for supplier claims (shortage, damage)? | Each claim needs a posting rule |
| 7 | Can the director approve in bulk? What is the expected daily number of approvals? | Approval of every transaction can stop work |
| 8 | Do yard and site users have reliable mobile internet? | Decides how much draft autosave and offline support is necessary |
| 9 | Is commission an expense of the delivery (and part of delivery profit) or a separate expense? | Changes the profit reports |
| 10 | Who owns the GitHub organisation, the cloud account, and the domain? | Section 10 requires company ownership from day 1 |

---

## 6. Recommended Next Steps

1. Answer the questions in section 5 and the open decisions in the scope.
2. Write `docs/domain/glossary.md` and `docs/domain/posting-rules.md` with the CA. These 2 files are the most important input for the agent.
3. Create the repository skeleton from section 4.2, with the root `CLAUDE.md`, the `Makefile`, and Docker Compose.
4. Build phase 1 (foundation) and the posting engine with property tests.
5. Install the impeccable skill and define the design system before you build the first screen.
