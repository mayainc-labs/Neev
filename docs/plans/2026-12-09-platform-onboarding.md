# Plan: platform onboarding — super admin, directors, organisations, and teams

Status: approved by the user on 2026-12-09 ("devise a complete thorough plan and run this in a loop").
Date: 2026-12-09.
Builds on: `2026-12-09-client-onboarding.md` phase 1 (organisations, memberships, Row-Level Security, PR #7).
Replaces: phases 2 and 3 of that plan, with the flow that the user asked for.

## The flow

```
Super admin (platform)          Director (for example Pankaj Nehra)             Team member
──────────────────────          ───────────────────────────────────             ───────────
Invite a director by email ──►  Signs in with that email
                                  │
                                  ├─ Member of an organisation? ──► open it
                                  ├─ Invited to an organisation? ──► accept ──► open it
                                  └─ Invited by the super admin? ──► "Register your business"
                                        name, legal name, address, state, GSTIN, PAN
                                        │
                                        ▼
                                  "Invite your team": email + role, one row each ──►  Signs in with that email
                                        │                                               accepts ──► sees only
                                        ▼                                               what the role allows
                                  Dashboard + "Getting started" checklist
```

1. **The super admin** is the owner of the platform. The emails in the setting `PLATFORM_ADMIN_EMAILS` (dev: `iamprashant220502@gmail.com`) are super admins. A super admin has a separate **Platform** screen (`/admin`). There, the super admin:
   - invites a director by email;
   - sees each organisation, its director, the number of members, and when it was made;
   - sees the director invitations, and revokes one.
2. **A director** signs in with the invited email. The **welcome screen** (`/welcome`) decides:
   - a member of one or more organisations → the app opens (the switcher shows all of them);
   - an invitation to an organisation → "Join BricksPrime as Accountant" → accept;
   - a director invitation from the super admin → **"Register your business"**;
   - none of these → "You have no access yet. Ask your director or the platform administrator for an invitation."
3. **Register your business** asks for the organisation profile:
   - business name (trade name) and legal name;
   - address, city, PIN code, and state;
   - GSTIN (optional for a small business). When given, it is checked (format and check digit), and the state and PAN come from it;
   - PAN (required when there is no GSTIN).

   Neev then makes, in one transaction: the organisation, the company profile, the GST registration, the standard roles and their permissions, the units (piece, bag, CBM, kg), and the brick qualities. The person becomes an active member with the **Director** role. The trades are bricks, AAC blocks, and block-joining mortar (BJM), which is what Neev sells in the first version. Other trades come later.
4. **Invite your team** (the next step of the same screen, and later in Settings → Team): one row for each person, with an email and a role. "Skip for now" is allowed.
5. **A team member** signs in with the invited email, accepts, and sees only the menus and actions that the role allows. This uses the role-based access control that exists now.

## Roles

| Role | Who | What the role can do |
|---|---|---|
| Director | the owner; one or more | everything, including approvals, roles, and approval limits |
| Accountant | many | purchase, bills, receipts, stock, parties, accounts, close a period, see approvals |
| Manager | many | purchase, receipts, trips, stock, parties, see approvals |
| Yard staff ("yard boy") | employees | receive goods, record trips and transfers, see stock |
| Driver | employees | see trips, the vehicles, and the parties |
| Labour | employees | see stock and items |
| Viewer | auditors, partners | read only |

Driver and Labour are new. The director can still change the permissions of a role in Settings → Roles. A person can have more than one role.

## Rules

- **An invitation is for one email.** The person must sign in with that email (Clerk verifies it). There is no secret link. The invitation cannot be given to a different person.
- One pending invitation for each email in each organisation. Inviting again replaces the roles.
- An invitation expires after 14 days. It can be revoked.
- Only a director can invite with the Director role (the same rule as for roles today).
- A user with `platform.users.manage` (director, or a role that has it) can invite.
- A person who is already a member cannot be invited to the same organisation.
- Only a super admin can invite a director to register a new business. A person without that invitation cannot make an organisation.
- The super admin does not see the business data of an organisation. The Platform screen shows only the organisation list and the invitations. Support access is a later, audited feature.
- Each action writes an audit record.

## Email

Neev has no email service yet. When the setting `CLERK_SECRET_KEY` is present, the backend asks Clerk to send its sign-up invitation email to a new address. In all cases, the screen shows the link to Neev, so that the inviter can also send it by WhatsApp. A person who has a Clerk account already sees the invitation when they sign in.

## Local development

`DEV_AUTH_USERS` (a list of emails, local only) lets a developer act as several people without Clerk. A small "Act as" list on the welcome screen and the rail changes the person. These users are made at the first request. This is how the flow is checked in the browser.

## Parts and their order

| # | Part | Tests |
|---|---|---|
| 1 | Organisation provisioning: seeds for each module (registry), the new roles | a new organisation gets roles, permissions, units, and qualities; the first one does not change |
| 2 | Invitations: table, service, team endpoints, accept | invite, replace, revoke, expire, accept, wrong email, escalation, duplicate member |
| 3 | Super admin: setting, admin endpoints, director invitations | only a super admin; no business data |
| 4 | Register your business: endpoint and checks (GSTIN, PAN, state) | needs the invitation; makes everything in one transaction |
| 5 | Frontend: welcome, register, invite team, Settings → Team, Platform screen, gate | unit tests; browser check of the full flow |
| 6 | `make check`, browser check of the flow with three people, pull request | |

## What is ready for a real deployment after this, and what is not

Ready:
- one deployment for many businesses, with data kept apart by two locks (phase 1);
- a controlled sign-up: only invited people get in;
- roles and permissions for each business.

Not ready yet (each is a later task):
- email from Neev's own domain (Amazon SES and a domain);
- a production stack with a managed database (RDS) and backups that can restore one business;
- billing and plans;
- support access with audit, and suspend or close an organisation from the Platform screen;
- phone (OTP) sign-in for staff without email;
- a load test with many organisations.
- a foreign key does not check the organisation (RLS does not apply to foreign keys). Composite keys
  `(org_id, id)` close this gap;
- `plat_users.phone` is global, not per organisation;
- a fresh database has an empty "Organisation 1" from the phase 1 migration. On the dev server it holds the
  existing data, so it stays. A new production database must not make it.

## Before the deploy to dev

Add these SSM parameters (the backend reads every `/neev/dev/*` parameter):

| Parameter | Value |
|---|---|
| `/neev/dev/PLATFORM_ADMIN_EMAILS` | the super admin emails |
| `/neev/dev/APP_URL` | `https://52-62-5-124.sslip.io` |

The frontend image sets the Clerk sign-in and sign-up paths at build time (Dockerfile).

In the Clerk dashboard, set sign-up to "Restricted", so that only an invitation lets a person sign up.

## Result of the check (2026-12-09)

Checked in the browser with four people: the super admin invited a director; the director registered
"BricksPrime Khushi" (a wrong GSTIN check character was refused under the field; the state and the PAN came
from the GSTIN) and invited an accountant and a driver; both accepted. The accountant saw the accountant's
work; the driver saw only Parties, Catalog, and Logistics; the director saw all three people in Settings → Users.

Two problems were found and fixed: a platform event (no organisation) could not be written because
`INSERT ... RETURNING` also applies the read policy; and the local sign-in made the same person twice when the
first page sent requests at the same time.
