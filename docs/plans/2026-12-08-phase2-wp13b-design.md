# WP13b detailed design — supplier bill

**Status:** Built (8 December 2026). The advisor check (H1–H5, M1–M5) is in this version.
**Date:** 8 December 2026
**Parent:** Phase 2 plan, section 4 WP13b. Builds on WP13 (`2026-12-08-phase2-wp13-design.md`).

## 1. Purpose and limits

A supplier bill records the supplier's invoice (or other commercial document) for goods that approved GRNs took in. It can come after the goods, can cover several trucks, and its rate can differ from the order rate.

WP13b **does not calculate tax, does not decide tax treatment, and does not post** (plan sections 1 and 2; CLAUDE.md rule 9). GST fields are stored as typed. The only hard checks are arithmetic. Anything that looks like a tax rule is a **warning flag**, never a refusal.

## 2. Tables

**`pur_bills`** (Audited):

- number (own series, document type `supplier_bill`), status, created_by, notes.
- supplier party; supplier GSTIN (optional; a `pty_party_gstins` row of that supplier).
- **our GST registration** (`company_gst_registration_id`, FK to `plat_gst_registrations`; required when the kind is `gst_invoice`) — advisor H1.
- supplier document kind: `gst_invoice` or `other_commercial_document` (`none` is refused for a bill).
- supplier bill number (as typed) and `supplier_bill_number_norm` (trimmed, upper case, repeated spaces made one; `/` and `-` kept).
- **two dates** (advisor H2): `supplier_bill_date` (on the supplier document; no period check) and `bill_date` (our document date, default today; the approval engine checks its period). `fy_start` (a real column, the start of the financial year of `supplier_bill_date`) — advisor M2.
- `reverse_charge` (true/false, as typed), `place_of_supply_state` (optional state code, as typed), `supplier_irn` (optional) — advisor M3 and Low.
- `taxable_value` (stored = sum of the lines), `cgst`, `sgst`, `igst`, `cess` (typed, money ≥ 0), `round_off` (typed, −1.00 to +1.00), `bill_total` (typed).
- Hard check (service at save and submit, plus a database check): `bill_total = taxable_value + cgst + sgst + igst + cess + round_off` exactly.
- Duplicate guard: a partial unique index on (supplier_party_id, coalesce(supplier_gstin_id, 0), supplier_bill_number_norm, fy_start) where status is not `cancelled` or `rejected` — advisor Q4.

**`pur_bill_lines`**: bill, line_no, kind (`goods` or `charge`), amount (money), difference (money, stored), and:

- `goods`: GRN line, quantity billed (> 0), bill rate, amount = money(quantity × bill rate), GRN rate (copied from the stored GRN line), difference = amount − money(quantity × GRN rate).
- `charge`: a `pur_receipt_charges` row (stored snapshot of an approved GRN) whose payee is this supplier; amount billed (> 0); difference = amount − charge amount (shown; negative while only part is billed).

A database check makes the columns match the kind.

## 3. Rules

- Every line belongs to an **approved** GRN of the **same supplier**. A charge line's payee must be the bill's supplier.
- **Billable limit** per GRN line = its stored `base_quantity` (declared, or accepted for an excess line). A lower billed quantity is allowed.
- **Charge limit** per receipt charge = its amount.
- **Counting (advisor H4):** at save and submit, approved + pending bills + this bill ≤ the limit. In `validate()`, lock the GRN lines and receipt-charge rows (in id order), then check approved bills + this bill ≤ the limit. Lock order: approval request → bill → GRN lines → receipt charges.
- `billed_quantity` per GRN line (approved bills) is a query, shown on the receipt line response; the receipt response also shows `bill_status` (`unbilled`, `part_billed`, `billed`).
- A supplier bill date before the GRN dates is allowed.

## 4. Flags and approval

- Approval amount = `bill_total`.
- Flags (sorted, comma-joined; any flag needs the override reason):
  - `rate_difference` — a goods line rate differs from its GRN rate (P11).
  - `tax_split_check` — a warning only (advisor H3): IGST > 0 together with CGST or SGST > 0; or CGST ≠ SGST; or any GST > 0 on an `other_commercial_document`; or `gst_invoice` with no supplier GSTIN.
  - `possible_duplicate` — another live bill of the same supplier has the same `bill_total` and `supplier_bill_date`.
- **Not flags** (advisor H5), information in the bill response and the approval summary only:
  - quantity short: billed less than billable on a line;
  - open claim against the supplier on a GRN line of the bill: claim quantity and value (advisor M4). The bill never closes or reduces a claim (CA 4.2).
- `validate()`: lock as in section 3, check all rules again, return the state.
- `post()`: sets `approved`, writes audit. Nothing to the ledger.

## 5. Scope (advisor Q5 and M1)

- A user can see or change a bill only when every GRN location on it is in the user's scope (in-transit locations are open to all with the permission). The list filters the same way. A draft with no lines is visible to its creator and to users with no location limit.
- Approval request location: the single location when all GRNs are at one location. For GRNs of several locations the location is `None` and the request is marked `all_locations` (a new column on `plat_approval_requests`). The approval engine hides such a request from every approver with a location limit: the queue, the detail, approve, return, and reject (security review H1, M2). `post()` checks it again as a second guard.

## 6. Endpoints and permissions

- `/purchasing/bills`: list (supplier, status, date filters), create (Idempotency-Key), get, put (draft or returned), submit, cancel.
- `GET /purchasing/bills/billable?supplier_party_id=`: approved GRN lines of that supplier with billable − (approved + pending billed) > 0, and receipt charges with this supplier as payee and an unbilled amount > 0.
- Permission `purchasing.bills.edit`: manager, accountant. Not yard staff.

## 7. For WP15 and the CA

The stored data covers CA questions 3.1–3.3 and 4.2; the treatment is open. Add to the CA list (rule 3): which date posts (`supplier_bill_date` or `bill_date`); where the rate difference goes (3.2); how a short bill relates to a claim against the supplier (4.2); GST on supplier freight on a goods invoice (3.3); where non-creditable GST is typed (today on the GRN line, before the bill exists).

Add to plan section 11 (WP15): reversal of an approved bill; a GRN reversal must take the same GRN-line locks and refuse while a live bill uses the line.
