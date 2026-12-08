# WP16 detailed design — Phase 2 screens

**Status:** Approved for build, after the advisor check (items 1–16 are in this version).
**Date:** 8 December 2026
**Parent:** Phase 2 plan, section 7. Backend: WP11–WP14 and WP13b (merged).

## 1. Scope

| Screen | Path | Main users | Device |
|---|---|---|---|
| Purchase orders | `/purchasing/orders` | manager, accountant | desktop |
| Goods receipts (GRN) | `/purchasing/receipts` | yard staff, manager | **phone first** |
| Supplier bills | `/purchasing/bills` | accountant | desktop |
| Claims | `/purchasing/claims` | accountant, director | desktop |
| Trips | `/logistics/trips` | manager, yard staff | phone and desktop |
| Transfers | `/inventory/transfers` | manager, yard staff | phone and desktop |
| Adjustments | `/inventory/adjustments` | manager | desktop |

**Not in WP16:** stock on hand. Nothing posts before WP15. `/inventory` shows the document tabs and one quiet line: "Stock on hand comes when posting starts."

**No business rule in the frontend** (frontend/CLAUDE.md rule 1). Totals, landed cost, flags, limits, and which line needs a claim party come from the API. The API refusal is final; client filters are only for convenience.

## 2. Backend additions (Executor A, before any screen; then one `make gen-client`)

1. `GET /purchasing/order-lines?open=true&supplier_party_id=&variant_id=&destination_kind=&location_id=` (permission `purchasing.view`, location scope as orders): order line id, order id and number, supplier id and name, destination kind, location id, customer site id, variant id and name, quantity, `received_quantity`, rate, inclusion flags. `open` = order status approved or confirmed.
2. `GET /logistics/trips?receivable=true`: kind purchase or direct, status open, no live GRN (not cancelled or rejected). Purchasing owns the GRN table, so logistics must not import it: use the guard pattern in reverse — logistics exports `register_trip_filter(fn)` or the purchasing module adds the endpoint `GET /purchasing/receivable-trips` that reads trips through the logistics package. **Choose the purchasing endpoint** (keeps the dependency one way). Rows: trip id, number, kind, vehicle, driver, dispatch date, line count.
3. `ClaimOut` gets `party_name`, `receipt_number`, `receipt_line_no`, `variant_name`, and `write_offs[]` (id, amount, reason, status, created_at, decided_at).
4. `GET /purchasing/receipts?trip_id=` filter (for "Locked by GRN-…").
5. Approval type labels in plural: "Stock transfers", "Stock adjustments" (check the others too).
6. Demo seed (`app/devtools/demo.py`): remove the fake approval rows that look like real document types (or give them a clearly fake type), and add: one approved purchase order (AAC + BJM lines), one open purchase trip with two lines and a freight charge, one draft receipt on a **second** open trip, one approved GRN with an abnormal loss (so a claim exists), and one approved supplier bill. Every row through the real services.

## 3. Shared frontend parts (Executor A)

- **`apiError()` keeps the error `code`** (and the field when given) as well as the message. Screens use the code to move to a line (for example `claim_party_required`).
- **`DocStatusMark`**: a new mark keyed by the API status strings (draft, pending, returned, rejected, approved, confirmed, closed, cancelled, open, locked, partly_written_off, written_off, settled). The approvals `StatusMark` stays as it is.
- **`LineGrid`**: editable lines; dense table from 768px, stacked cards with 44px targets below. Columns from the caller; no business rules.
- **`MoneyInput`, `QtyInput`**: `inputMode="decimal"`, right-aligned tabular numerals, digits and one point only, value kept as a string, formatted on blur.
- **`ReasonForm`**: inline form for actions with a reason (minimum 5 characters shown).
- **`DocumentActions`**: action row at the bottom of a detail panel, sticky on phones.
- **Pickers**: `PartyPicker` (by kind), `VariantPicker`, `LocationPicker` (yards from `/inventory/my-locations` for scoped users; in-transit for direct receipts), `GstRegistrationPicker` (`/platform/gst-registrations`), supplier GSTIN and customer sites from `PartyDetailOut`.
- **Deep links:** the open document is `?id=<id>` in the URL on every screen (and `?new=1` for a new form). Links from "Locked by GRN-…", "Waits for approval", and the approval queue use it.
- **Lists:** the document list endpoints take one status and no search text. Load with `limit=500`; group (Open / Done / All) and search on the client. Say so in a code comment.
- `nav-items.ts`: Purchasing, Logistics, Inventory `ready: true` with `purchasing.view`, `logistics.view`, `inventory.view`. `/purchasing` and `/inventory` redirect to their first tab. Tabs follow `useMe().can()`.
- Edit permissions: `purchasing.orders.edit`, `purchasing.receipts.edit`, `purchasing.bills.edit`, `logistics.trips.edit`, `inventory.transfers.edit`, `inventory.adjustments.edit`.
- Create calls send an `Idempotency-Key` (`crypto.randomUUID()` when the form opens; kept across retries of that form).

## 4. Common screen pattern (copy the parties screen)

`PageHeader` (title, context line, primary action when allowed) → `StateTabs` (Open: draft, returned, pending; Done: approved, confirmed, closed; All) → search → `DataTable` → row click opens `PanelSlot` + `SidePanel` (width 480). Detail: facts, `DocStatusMark`, lines, actions by status and permission:

- draft or returned: Edit, Submit, Cancel (reason).
- pending: "Waits for approval" with a link to `/approvals`.
- returned: the return reason in a caution notice at the top.
- API errors in `Notice tone="error"`; a field error next to its field.

## 5. Screens

**Purchase orders.** Form: supplier, order date, expected date, destination kind (yard → yard picker; direct delivery → customer and `customer_site_id` from the customer's sites), lines (variant, quantity, rate; AAC lines also freight, unloading, other inclusion: included, separate, not applicable). Detail: ordered and received quantity per line. Actions on approved orders: **Confirm** (its own small form: `reference`, `confirmed_on`), Close (reason), Cancel (reason).

**Trips.** Not an approval document. Tabs: Open, Locked, Cancelled, All. Form: kind (purchase, direct, transfer), transporter (optional), vehicle, driver, dispatch date, e-way bill number and validity, lines (variant, dispatched quantity), charges (kind, payee party, **rate and basis**; the server works out the amount; allocation method). Actions: Edit (open only), Cancel (reason). A locked trip shows "Locked by GRN-…" (from `GET /receipts?trip_id=`) with a deep link.

**Goods receipt — phone first.**
1. "New receipt" → list of receivable trips (number, vehicle, driver, date). Tap one.
2. Header: receipt date (today), location only for a direct trip (in-transit picker), supplier document kind, number, date (optional).
3. One card per trip line: variant, dispatched; order line (select from the order-lines endpoint for that variant; chosen automatically when only one fits); declared (prefilled with dispatched); accepted (empty; an **"All received"** button copies dispatched into accepted on every line); damaged (0). Do not send `qty_received`.
4. **Save** (Idempotency-Key on the first create) → the panel loads `GET /receipts/{id}/landed-cost` and shows per line goods value, charge share, normal and abnormal loss, landed value and unit cost, and per charge the removed lines. Lines with `abnormal_loss_qty > 0` in that result show the **claim party** select inline.
5. **Save and submit**: PUT then submit. On `claim_party_required` (or any line error) scroll to the line.
6. Manual charge shares: only when a trip charge uses `manual`; a small grid per charge.
7. The half-filled new form is kept in `sessionStorage` until the first save.
Approved receipts show the stored values, `bill_status`, and billed quantity.

**Supplier bills.** Form: supplier, document kind, our GST registration (required for a GST invoice — the API says so), supplier GSTIN (from the supplier's GSTINs), supplier bill number and date, our bill date, reverse charge, place of supply, IRN. "Add lines" opens the billable list for the supplier: tick GRN lines and charges; quantity defaults to the unbilled quantity, rate to the GRN rate. Tax fields, round-off, typed bill total. While typing, show only "taxes + round-off" as a plain sum next to the typed total; the line amounts, taxable value, and the check come from the API after save. Detail: per line difference, quantity short and open claim information, flags.

**Claims.** List: party, GRN, item, quantity, amount, written off, open balance, status. Detail: the GRN link, write-off history. Action **"Ask to write off"** (amount, reason; permission `purchasing.receipts.edit`; goes to the director for approval).

**Transfers and adjustments.** Header and lines forms. Transfer: from, to, date, lines (variant, quantity). "In transit" is not offered as the from location in WP16 (lots come with WP15). Adjustment: location, date, reason kind, reason text, lines (variant, signed quantity).

## 6. Build split

- **Executor A:** section 2 (backend), `make gen-client`, section 3 (shared parts), purchase orders, trips, the demo seed. A commits nothing but leaves the tree passing `make check`.
- **Then B and C in parallel in the same checkout:**
  - **B:** goods receipts and claims (`features/purchasing/receipts*`, `claims*`, their pages).
  - **C:** supplier bills, transfers, adjustments (`features/purchasing/bills*`, `features/inventory/*`, their pages).
  - B and C must not edit shared parts, `nav-items`, `generated/`, the backend, or `demo.py`, and must not run `make gen-client` or whole-tree format or lint-fix. A needed shared change goes in their report. Each runs `npm run typecheck` and `npm run lint` and reports errors only in its own files.

## 7. Done when

- `make check` and `make build-frontend` pass.
- In the browser against the demo backend (port 8010), at 375px and 1280px: list, create, edit, submit for each screen, and the document appears in `/approvals`. The receipt flow is checked as the yard staff user at 375px.
