---
version: 1
slug: "frontend-src-app-erp-approvals-page-tsx"
primary_target: "frontend/src/app/(erp)/approvals/page.tsx"
related_targets: ["frontend/src/app/(erp)/layout.tsx"]
---

# Surface: Approval queue

**Mode:** Operate. **Route:** `/approvals` (`frontend/src/app/(erp)/approvals/`). Also sets the shell (rail, header) for every ERP screen.

**Audience and job:** the director clears pending documents (GRN, invoice, delivery, payment, receipt, expense) many times a day on desktop and phone. Accountants see the same queue for their own submissions. Task: scan, open one, check the figures, approve, return with a reason, or reject; bulk-approve routine items.

**Content:** document number, type, party and site, amount (₹, Indian groups), submitted by, time waiting, status, flags (shortage, over credit limit). Detail: lines, landed cost, truck, declared vs accepted quantity.

**States:** loading, empty queue ("nothing waits"), filtered empty, selection, bulk result with partial failure, returned, flagged, approve in progress, error.

**Constraints:** WCAG 2.2 AA; status never by colour alone; phone layout for the director; English now, Hindi later.

## Direction contract

THESIS: Weight is value. The queue is a type specimen of money: each amount is set in one variable grotesk whose weight axis is bound to its size on a fixed scale, so the largest commitments find the eye before any badge does. It refuses the category default of equal-weight rows with coloured status pills.

OWN-WORLD: Paper ground #FAF9F6, ink #111 shell rail, one ultramarine accent #2B3AE0 for selection and the primary action only, hairline 1px rules, radius 2px or less, flat fills, no gradients or soft shadows. Roboto Flex for everything that is read; Roboto Mono in small tracked caps for labels and the "wght" readout. Status is a hairline-boxed word, never a pill.

STORY: The director sees how much money waits (the huge total), sees which documents carry the most (heaviest figures) and which waited longest (longest bars), opens one, checks landed cost per unit, and approves, returns, or rejects; or selects routine items and approves them together.

FIRST VIEWPORT: Ink rail left (232px) with module names and the Approvals count. Header: mono label "WAITING FOR YOUR APPROVAL · FY 2026-27", the total ₹14,84,630 at 64px weight 900, document count beside it; type tabs under it. Work area: dense table (50px rows) left; detail panel 380px right for the selected row with the primary Approve button. Bulk bar fixed at the foot with selection count and total. Selected row lifts (white, ink outline); other rows dim slightly while a row is open.

FORM: Variable-font specimen fused with the ERP shell (bolder register, the dealt lead). seed:91c0e5669716bd02. Signature interaction: the amount weight is computed from value on a log scale (wght 320 to 900), and the waiting time is an exact-length bar; both update in place without reflow.

FINISH: unreviewed and undocumented is unfinished; this build ends with the finish review, the verdict, DESIGN.md, and every shipping raster carrying its provenance

## Unresolved

- Real API endpoints for the queue do not exist yet; the build uses labelled sample data behind one data function.
- Approval limits by role (scope open decision 6).
