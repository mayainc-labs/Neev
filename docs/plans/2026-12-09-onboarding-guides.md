# Plan: onboarding — setup checklist, teaching empty states, and Driver.js tours

Status: approved by the user on 2026-12-09. Open questions use the defaults: the 10 steps as written, English only, tours start automatically on desktop.

## Goal

A new user learns Neev by doing real work in the correct order. Three parts:

1. A **"Getting started" checklist** on the dashboard. It shows the setup steps, ticks each step when the data exists, and links to the screen.
2. **Empty states that teach.** Each empty list says in one sentence what the record is and when it is needed (it builds on PR #5, the centre create button).
3. **Short guided tours with Driver.js** on the 4 complex screens. Each tour starts one time and can be opened again from a "?" button.

## Why Driver.js

- MIT licence, about 5 KB, no dependencies.
- It does not depend on React, so a new React or Next.js version does not break it (Neev uses React 19 and Next.js 16).
- It highlights an element and shows a popover with Next, Back, and Close. Keyboard control works.
- Not chosen: Intro.js (AGPL or paid licence), hosted tools such as Userflow or Appcues (monthly cost, and a third-party script in an accounting app).

## 1. Getting started checklist

### Steps

| # | Key | Step | Done when | Screen | Permission to see it |
|---|---|---|---|---|---|
| 1 | `company` | Enter the company and its GSTIN | the company and 1 GST registration exist | Settings | settings edit |
| 2 | `financial_year` | Open the financial year | 1 financial year exists | Settings | settings edit |
| 3 | `yards` | Add your yards | 1 active yard exists | Settings / Locations | settings edit |
| 4 | `users` | Invite your team and give roles | 2 active users exist | Settings / Users | user admin |
| 5 | `items` | Add the items you buy and sell | 1 active variant exists | Catalog | catalog edit |
| 6 | `parties` | Add suppliers, customers, and transporters | 1 supplier exists | Parties | parties edit |
| 7 | `first_order` | Make your first purchase order | 1 purchase order exists | Purchasing / Orders | orders edit |
| 8 | `first_trip` | Record the truck trip | 1 trip exists | Logistics / Trips | trips edit |
| 9 | `first_receipt` | Receive the goods | 1 goods receipt exists | Purchasing / Receipts | receipts edit |
| 10 | `first_approval` | Approve a document | 1 approval is decided | Approvals | approve |

The exact permission codes are taken from each module's `permissions.py` during the build.

### Behaviour

- The checklist shows only the steps that the user has the permission to do. A user with no step does not see the checklist.
- It shows "3 of 10 done" and a progress bar. The first step that is not done is highlighted, with a "Start" button that opens its screen.
- The steps are in the recommended order, but the user can do them in any order.
- "Hide for now" removes the checklist for this user. A "Getting started" link in the user menu shows it again.
- When all steps are done, the checklist shows a short message one time and then goes away.

### Backend (business rules stay in FastAPI)

- The platform module cannot import the other modules (they import platform). So each module registers its steps, in the same way as `register_trip_guard`:

  ```python
  register_onboarding_step(OnboardingStep(key="first_order", order=7, permission=perm.ORDERS_EDIT, done=lambda s: ...))
  ```

- New endpoint `GET /api/v1/platform/onboarding` returns, for the current user: `[{key, order, done, href}]` and `hidden`. Each `done` check is one `EXISTS` query, so the endpoint stays fast.
- The step title and the screen link come from the frontend (text is presentation). The backend gives the key and `done`.

## 2. Empty states that teach

Each empty list gets one sentence under its title. Examples:

| Screen | Sentence |
|---|---|
| Parties | One record for each company or person you buy from, sell to, or pay for transport and labour. |
| Purchase orders | An order fixes the item, quantity, and rate with a supplier before the truck comes. |
| Trips | A trip is one truck run. Make it before the goods receipt, so its freight goes into the cost. |
| Goods receipts | Record what the truck brought: the counts, breakage, and the supplier's challan. |
| Transfers | Move stock between yards, or bring a load that came back into a yard. |
| Adjustments | Correct the stock for breakage, shortage, or a physical count. |

The final text is written in ASD-STE100 during the build, for all list screens.

## 3. Guided tours (Driver.js)

### Tours

| Tour key | Screen | Steps (4–6) |
|---|---|---|
| `tour.receipt` | New goods receipt | Trip → order lines → accepted and damaged counts → landed cost → submit for approval |
| `tour.trip` | New trip | Kind (purchase, direct, transfer, return) → vehicle and driver → lines → charges and "share by" → save |
| `tour.approvals` | Approvals | The queue → open a document → approve, return, or reject → approve several together |
| `tour.transfer` | New transfer | From and to → "From trip" for a load that came back → lines and lot → submit |

### Behaviour

- A tour starts automatically the first time a user opens its screen on a desktop screen (768 px and wider). On a phone it does not start by itself. The "?" button opens it on any screen size.
- Close, Escape, or "Done" marks the tour as seen for this user.
- The tour does not start when the screen shows an error or is still loading.
- Steps point at stable `data-tour="…"` attributes, not at CSS classes. If an element is not on the screen (for example a field that only a return trip has), the tour skips that step.
- The popover uses the DESIGN.md tokens (colours, type, radius), not the default Driver.js style. It respects `prefers-reduced-motion`.

### Storage

- New table `plat_user_guides`: `user_id`, `guide_key`, `seen_at`, primary key (`user_id`, `guide_key`). It also holds `checklist.hidden`.
- `GET /api/v1/platform/me/guides` → the keys that the user has seen.
- `POST /api/v1/platform/me/guides/{guide_key}` → mark as seen. `DELETE` → show again ("Restart tours" in the user menu).
- `guide_key` must be in a fixed list in the backend, so a client cannot write other keys.
- Storage on the server (not `localStorage`) keeps the state the same on the phone and the desktop.

### Frontend

- `frontend/src/features/onboarding/`:
  - `use-guides.ts` (TanStack Query, the seen keys and the mutations);
  - `tour.ts` (a thin wrapper around Driver.js: start, skip missing steps, mark as seen on close);
  - `tours.ts` (the step text and the `data-tour` targets, in one file, ready for a Hindi version);
  - `getting-started.tsx` (the checklist card on the dashboard);
  - `tour-button.tsx` (the "?" button in the page header).
- Driver.js loads only on the screens that have a tour (dynamic import), so other pages do not get bigger.

## Language

The app is English only now (`lang="en-IN"`, no translation library). Phase 1 writes the text in English, in one file for each part. Hindi needs a language choice for each user and a translation layer for the whole app, which is a separate decision (see the questions).

## Tests

- Backend: the step `done` checks (empty and with data), the permission filter, the guides endpoints (seen, reset, unknown key refused, another user's state not visible).
- Frontend unit: the checklist (progress, hidden, all done), the tour wrapper (skips missing targets, marks seen on close).
- Playwright (`frontend/e2e`): the first visit starts the receipt tour, Close marks it seen, a reload does not start it again, and "?" opens it again.
- `make check`, then a browser check on the dev site.

## Steps

1. Backend: the step registry, the `plat_user_guides` migration, the endpoints, and the tests.
2. `make gen-client`.
3. Frontend: the checklist card, the empty-state text, the Driver.js wrapper, and the 4 tours.
4. `make check`, browser check, and a pull request. The merge deploys to dev.

Estimate: about 4–5 days.

## Questions for the user

1. Do you approve the 10 checklist steps and their order? Must users of other roles (for example yard staff) get their own short checklist?
2. Do you want Hindi now? Then the build adds a language setting for each user and translates the onboarding text first. Otherwise Hindi is a later phase.
3. Must a tour start automatically on the first visit, or only from the "?" button?

## Notes from the build

- Each module registers its steps in `onboarding_steps.py`, imported by its router.
- The settings steps link to `/settings`. The step text names the section, because the settings screen does not take the section from the URL.
- The Playwright test is not written. The tour behaviour is covered by a unit test and was checked in the browser: it starts one time, does not start again after a reload, and opens again from "?".
