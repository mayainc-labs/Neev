# Product

<!-- impeccable:product-schema 1 -->

## Platform

web

## Users

- **Director (owner and approver).** Approves or returns every transaction before it posts to stock and accounts. Uses a desktop in the office and a phone away from it. Needs to clear the approval queue fast (bulk approval) and to see profit, outstanding balances, and stock at a glance.
- **Accountants and managers.** Enter purchases, receipts, invoices, payments, expenses, and vouchers within their permissions. Work on desktops for long periods. Need dense tables, fast keyboard entry, and exact figures.
- **Yard and site staff.** Record truck receiving (declared, received, accepted quantities), deliveries, and acknowledgements, and print approved slips. Use low-cost Android phones, often outdoors in bright sun.

## Product Purpose

An internal ERP for Neev Khushi Pvt Ltd, a building-material supply business (bricks, AAC blocks, Block Jointing Mortar). It connects purchase planning, truck dispatch and receiving, stock, deliveries, invoices, payments, accounting, GST records, and management reports in one controlled record. Success: every truck, stock movement, delivery, invoice, and payment reconciles, and the director trusts the figures without a spreadsheet.

Full scope: `docs/requirements/mvp-scope-v0.3.md`. Decisions: `docs/requirements/open-decisions.md`.

## Positioning

Not a generic accounting package. The ERP follows the truck: one trip can carry goods for several customers and sites, and the system reconciles dispatched, received, delivered, damaged, and short quantities for each trip. Profit is calculated per delivery (consignment cost for direct deliveries, weighted average for yard stock). Nothing affects stock or accounts until the director approves it, and posted records are never edited.

## Operating Context

- Documents: purchase orders, GRNs, delivery slips, invoices, credit and debit notes, receipts, payment and expense vouchers, pickup receipts. All are branded PDFs with numbered series per financial year.
- Lifecycle on every transaction: draft → pending approval → approved → posted; returned, rejected, and reversed are visible states.
- Products: bricks by mark (bhatta brand) and quality (1N, 2N, 3N); AAC blocks by brand and dimensions, in pieces and CBM; BJM in bags.
- Figures in Indian format: ₹1,23,45,678.00. Dates: DD-MM-YYYY. Financial year: April to March. Time zone: Asia/Kolkata.
- E-invoice IRN and e-way bill numbers are entered manually from the government portal in the MVP.
- Notifications (WhatsApp/SMS) are always previewed and approved before they are sent.

## Capabilities and Constraints

- Stack: Next.js 16 (App Router), Tailwind CSS v4, shadcn/ui (to be installed), Clerk for sign-in. FastAPI holds every business rule; the frontend shows data and collects input.
- Responsive browser use on desktop, laptop, Android, and iPhone. No native apps and no offline mode in the MVP.
- Sign-up is by invitation only.
- Language: English in the MVP. Hindi is planned later, so layouts must allow longer labels and Devanagari text without redesign.
- Terminology is fixed in `docs/domain/glossary.md` (bhatta, mark, GRN, lot, trip, load line, CBM, kacha bill, and others).
- Undecided: final report list, approval limits by role, WhatsApp/SMS provider.

## Brand Commitments

The approved logo mark is `frontend/public/assets/logo.svg`. Show it beside the `logo-text.svg` wordmark on the desktop rail. Show only the mark on phones.

## Evidence on Hand

No real transaction data, screenshots, or customer material in the repository yet. Do not fabricate customer names, figures, or testimonials outside clearly marked sample data.

## Product Principles

1. **The figure must be trusted.** Exact numbers, clear status, and a visible audit trail outrank decoration.
2. **Status before detail.** A user must see at once whether a record is draft, pending, approved, posted, or reversed.
3. **Fast for daily volume.** The director's approval queue and the accountant's entry screens are used every day, many times; keyboard and bulk actions matter.
4. **Works in the yard.** Receiving and delivery screens must work on a cheap phone in sunlight.
5. **Never silently change the books.** Corrections are visible new documents, never hidden edits.

## Accessibility & Inclusion

- WCAG 2.2 AA contrast at minimum. Yard screens need higher contrast and large touch targets for outdoor use on low-cost Android phones.
- Do not rely on colour alone for status; always pair it with a text label.
- Layouts must accept Hindi (Devanagari) text later.
