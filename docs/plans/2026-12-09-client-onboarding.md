# Plan: multi-tenant platform and organisation onboarding

Status: draft, waiting for approval.
Date: 2026-12-09.
Replaces: the earlier draft of this file ("one installation for each client").

## Goal

Neev becomes one platform for many businesses that trade in construction material and equipment in India: brick kilns and brick traders, AAC block and cement-block dealers, cement dealers, sand and aggregate suppliers, steel and metal traders, and equipment sellers or renters. One code base and one deployment serve all of them, as Khatabook and Petpooja do.

A business can sign up by itself, choose its trade, invite its team, and start work on the same day. A user can work for more than one business (for example an accountant who keeps the books of three dealers).

## What the code assumes now

- One installation is for one company: one `plat_company` row, 53 tables, no tenant column.
- 52 unique constraints (document numbers, codes, names) are unique in the whole database. In a shared database they must be unique **in one organisation**.
- `get_current_user` (`platform/auth.py`) finds the user from the Clerk token. There is no "current organisation".
- Settings, number series, financial years, GST registrations, approval limits, roles, and the posting engine all assume one company.
- The catalog stores stock in one base unit per product (piece for bricks, bag for BJM). Sand (brass, CFT, tonne) and steel (kg, tonne, by weight with a different billed weight) need more unit rules.
- New Clerk users start disabled, and a director enables them by hand.

## Main decisions

### D1. One database, shared tables, `org_id` on each tenant row

| Option | Isolation | Cost for 10,000 small businesses | Migrations | Choice |
|---|---|---|---|---|
| One installation for each client | strongest | too high | one for each client | no |
| One PostgreSQL schema for each organisation | strong | medium | 10,000 schemas for each migration | no |
| Shared tables with `org_id` and Row-Level Security | strong when RLS is on | low | one | **yes** |

- Each tenant table gets `org_id BIGINT NOT NULL REFERENCES plat_organizations`.
- Each tenant unique constraint gets `org_id` as its first column (`UNIQUE (org_id, number)`).
- Each tenant index starts with `org_id`.
- Global tables have no `org_id`: users, organisations, memberships, invitations, permissions list, industry templates, platform audit.

### D2. Two locks on the data: the application filter and PostgreSQL RLS

1. **Application:** a request dependency `get_org_context` reads the active organisation, checks the user's active membership, and gives `OrgContext(org_id, user, membership)`. Repositories and queries filter by it.
2. **Database:** PostgreSQL Row-Level Security on every tenant table, with the policy `org_id = current_setting('app.org_id')::bigint`. Each request transaction runs `SET LOCAL app.org_id = …`. The app connects as a role that is **not** the table owner and has no `BYPASSRLS`, so a missing filter in the code returns no rows from a different organisation. It cannot leak them.
3. Migrations and platform-admin jobs use a separate database role.

A query that forgets the filter is a bug, but it cannot show the data of a different business. This is the main protection.

### D3. Identity in Clerk, organisations and roles in the ERP database

- Clerk keeps only the person: sign-in, phone or email, MFA. One Clerk user can be a member of many organisations.
- The ERP database keeps organisations, memberships, roles, approval limits, and invitations (rule 5 in CLAUDE.md stays true).
- We do not use Clerk Organizations for authorisation. It would copy membership data into a second system, and the roles and approval limits must stay in the ERP.
- Sign-in by **phone OTP** is on, in addition to email. Many sand, cement, and kiln owners use a phone and no email.

### D4. The active organisation in each request

- The frontend sends the header `X-Org-Id` on each API call. The organisation switcher (top of the app rail) sets it and keeps the last choice.
- The backend never trusts the header alone: it checks an active membership for that user and organisation on each request (cached for a short time).
- No subdomain for each organisation now. A custom domain is a later, paid option.

### D5. Industry templates, not separate products

At sign-up, the owner chooses one or more trades. A trade is a template, kept in the code as data:

| Trade | Units | Typical items | Special rules |
|---|---|---|---|
| Bricks and kiln | piece, 1000 | grade, mark, size | breakage on receipt, kiln brand (bhatta) |
| AAC and cement blocks | piece, CBM | size, density | breakage, CBM per piece |
| Cement | bag (50 kg), tonne | brand, grade (OPC/PPC) | HSN 2523, 28% GST |
| Sand and aggregate | brass, CFT, tonne, trip | river sand, M-sand, gravel sizes | sold by truck load; royalty / mining pass number |
| Steel and metal | kg, tonne, piece | TMT bar dia, length, brand | weight conversion; billed weight can differ from actual weight |
| Equipment | piece, hour, day | machines, tools | sale and **rental** (rental is not in scope now) |

A template gives:

- the units and the conversion factors;
- starter products and item fields (the owner can delete them);
- suggested HSN codes and GST rates, **only after you confirm them** (rule 9);
- which modules and screens are on (for example the breakage claim only for bricks and blocks);
- the "Getting started" checklist text.

A template only seeds data and settings. All organisations run the same code. A business that has more than one trade gets the union of the templates.

### D6. Plans and limits

- Each organisation has a plan: `solo` (one person, no approvals), `team`, `business`. The plan sets limits (users, yards, documents each month) and turns some modules on.
- Billing is not in this plan. The plan field exists so that we do not need to change the data later.

### D7. Platform administration apart from the ERP roles

- A small "platform admin" area for Mayainc staff: list organisations, suspend one, see usage, and **support access** to one organisation.
- Support access needs a reason, expires after a time, and is shown to the organisation owner in its audit log.
- Platform admins are a separate list (not an ERP role), so a role in one organisation can never give access to the platform.

## Data model (new global tables)

```
plat_organizations   id, name, legal_name, slug, trades[], plan, state_code,
                     status (active | suspended | closed), created_by, created_at
plat_memberships     id, org_id, user_id, status (active | disabled), joined_at
                     UNIQUE (org_id, user_id)
plat_membership_roles membership_id, role_id
plat_invitations     id, org_id, contact (email or phone), contact_kind,
                     role_ids, invited_by, token_hash, status
                     (pending | accepted | revoked | expired), expires_at,
                     accepted_by, accepted_at
plat_platform_admins user_id
plat_support_access  id, org_id, admin_user_id, reason, starts_at, ends_at
```

- `plat_users` stays global. `plat_users.status` becomes the platform status (for example a banned person). The status in each organisation moves to `plat_memberships.status`.
- `plat_company` becomes the company profile of one organisation (`org_id` primary key), with its GST registrations.
- `plat_roles` get `org_id`. Each new organisation gets copies of the standard roles (Owner, Manager, Accountant, Yard staff, Site staff), which it can change.
- Number series, settings, financial years, periods, approval limits, idempotency keys, audit log, user guides: all get `org_id`.

## Invitations (the part that you approved)

### Flow

1. An owner or a user with `USERS_MANAGE` opens Settings → Team → "Invite".
2. The owner enters an **email or an Indian mobile number**, and chooses the roles (and the yards, when per-yard access exists).
3. The backend makes `plat_invitations` with a random token (only its hash is stored), valid for 7 days, and sends the link:
   - email through Amazon SES;
   - SMS / WhatsApp through a provider (later step; the link can be copied and shared by WhatsApp from the first version).
4. The person opens `https://<host>/invite/<token>`. The page shows the organisation name, who invited, and the roles.
5. The person signs in or signs up with Clerk (phone OTP or email).
6. `POST /platform/invitations/{token}/accept`: the backend checks the token, expiry, and status, and that the signed-in contact matches the invited contact (verified email or verified phone in Clerk). Then, in one transaction, it makes the membership with the roles, marks the invitation accepted, and writes an audit record.
7. The app opens in the new organisation. The person sees the tours for their screens.

### Rules

- An invitation is for one organisation. A person can accept invitations from many organisations.
- An invitation to a person who is already a member is refused.
- A second invitation to the same contact replaces the pending one (the old token stops working).
- Revoke, resend, and expiry are on the pending-invitations list.
- A user cannot give a role with more permissions than the user has (no privilege escalation).
- The token is single-use, at least 128 bits, compared in constant time, and rate-limited.
- The Clerk webhook no longer makes users "disabled in the company". It only keeps the person record up to date. Access comes only from a membership.
- Removing a person from an organisation disables the membership. The user is never deleted, because the audit trail refers to the user.

## Organisation sign-up (self-service onboarding)

1. The person signs up with Clerk (phone OTP or email).
2. If the person has no membership and no pending invitation, the app shows "Create your business":
   - business name;
   - trades (one or more, from D5);
   - state (for GST place of supply);
   - GSTIN (optional; a small dealer can add it later);
   - "Just me" or "With a team" (sets the plan and whether approvals are on).
3. `POST /platform/organizations` makes, in one transaction: the organisation, the company profile, the owner membership with the Owner role, the standard roles, the number series, the current financial year and periods, one default yard, and the template data.
4. The app opens the dashboard with the "Getting started" checklist, which now has the steps for that trade and plan.
5. A person who has pending invitations sees them first, with "Create a new business" below.

A "solo" organisation has no approval queue. A document posts when the user saves it. The approval engine treats the owner as the only approver and approves at once. The posting rules do not change.

## Existing data (Neev Khushi)

- One migration makes organisation 1, "Neev Khushi Pvt Ltd", trades bricks + AAC + BJM.
- All rows get `org_id = 1`. Then the column becomes `NOT NULL`, the unique constraints change to `(org_id, …)`, and RLS turns on.
- Each current user becomes a member of organisation 1 with their current roles and status.
- Dev is migrated first, then checked: same reports, same stock, same balances, before and after.

## Isolation tests

The most important tests in this plan:

- A test fixture makes two organisations, A and B, with data in each.
- For each API route (found from the FastAPI route list, so a new route cannot be forgotten): a user of A asks for each record of B and gets 404, and lists show only A's records.
- A database test: with `app.org_id` set to A, a raw `SELECT` on each tenant table returns no row of B (proves that RLS is on for each table).
- A schema test: each table is either in the global list or has `org_id NOT NULL` and an RLS policy. A new table without them fails `make check`.
- Posting tests run in two organisations at the same time and check that stock and ledgers stay apart.

## Other parts that change

- **Posting engine:** each stock movement and journal entry gets `org_id` from the source document. Ledgers, stock balances, and costing pools are for each organisation.
- **Reports and dashboard:** run in the organisation context only. Heavy reports get a statement timeout so one large business cannot slow down the others.
- **Files** (documents module): S3 key prefix `org/<org_id>/`, and the download checks the organisation.
- **Background jobs and notifications:** each job carries `org_id` and sets the context before it runs.
- **Audit log:** the organisation log for owners; the platform log for platform admins and support access.
- **Rate limits:** for each user and for each organisation.
- **Backups:** one database, so one backup. Restore of one organisation needs an export by `org_id`; we add an "Export my data" action for owners.
- **Infrastructure:** the production stack is one shared deployment. Before real customers, the database moves from the EC2 container to Amazon RDS for PostgreSQL (automatic backups, point-in-time restore). Dev stays as it is.
- **Domain docs:** `docs/domain/glossary.md` and `posting-rules.md` get the words and rules of the new trades, after you confirm them.

## Phases

Each phase is one or more pull requests with tests and `make check`. Each phase can be deployed alone.

| Phase | Content | Size | Needs from you |
|---|---|---|---|
| 0 | Decisions and the trade list; glossary for the new trades | small | answers to the questions below |
| 1 | Tenancy foundation: organisations, memberships, `org_id` on all tables, RLS, `get_org_context`, migration of Neev Khushi to org 1, isolation tests | large | nothing |
| 2 | **Invitations** (email first, copy-link for WhatsApp), team screen, membership roles | medium | Amazon SES sender address |
| 3 | Self-service sign-up, "Create your business", organisation switcher | medium | nothing |
| 4 | Trade templates: units (brass, CFT, tonne, kg), starter items, module switches, checklist per trade | medium–large | the unit and GST facts of each trade |
| 5 | Platform admin and support access, plans and limits | medium | the plan limits |
| 6 | RDS, production stack, phone OTP and SMS/WhatsApp invites | medium | provider choice |
| Later | Opening-data import, billing, equipment rental, custom domains | — | — |

Invitations come in phase 2 because they need memberships from phase 1. An invitation system on top of today's one-company model would be rewritten in phase 1.

## Not in this plan

- Billing and payments for the plans.
- Equipment rental (a new document flow).
- Import from Tally, Busy, or Excel formats of a client.
- A mobile app (the web app stays responsive for phones).
- Separate installations for very large clients. The same code can still run alone later, with one organisation.

## Open questions

1. Do you agree with one shared database with `org_id` and Row-Level Security (D1, D2)?
2. Do you agree that roles and memberships stay in the ERP and not in Clerk Organizations (D3)?
3. Which trades come first after bricks/AAC/BJM? My proposal: cement, then sand, then steel.
4. For sand and steel: which units do your target customers use (brass, CFT, tonne, kg), and are the royalty / mining pass number and the weighbridge slip needed on day one?
5. Must a "solo" business skip approvals completely, as proposed?
6. Which email sender (domain) can we use for invitation emails? A free domain cannot send email reliably.
7. Is the product name still "Neev" for all customers?
