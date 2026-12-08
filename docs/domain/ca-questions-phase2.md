# Questions for the CA — Phase 2 (purchasing and inventory)

**Status:** Open. Waits for the CA.
**Date:** 8 December 2026
**Purpose:** Each answer fills one rule in `posting-rules.md`, in its format: Trigger / Stock movements / Journal lines / Reversal. The ERP does not post purchases, receipts, transfers, or adjustments until these rules are written.

Where a question shows a **Suggestion**, it is common practice, given only to help. It is **not decided**. Please confirm, change, or replace it.

Background decisions that the CA must also confirm: D1 (costing pool per location by default; a change only at the start of a year), D4 (direct delivery uses the lot cost; yard stock uses the weighted average), D6 (normal loss in cost; abnormal loss to a claim). See `docs/requirements/open-decisions.md`.

## Rule 1 — Goods receipt at a yard

1.1 Trigger: does the goods receipt (GRN) post when it is approved, or only when the supplier bill is entered?
*Suggestion:* the GRN posts on approval: Dr Inventory / Cr Goods Received Not Invoiced (GRNI).

1.2 Stock value: is it the landed value (rate + freight + unloading + trip charge + other direct costs)? Is normal loss inside the cost, as in D6?

1.3 Credit side: which accounts are credited for the supplier, the transporter, and the labour contractor? Is each one a party ledger?

1.4 When is GST not creditable, so that it becomes part of the stock cost? For example: the brick scheme without input credit, a composition supplier, a kacha bill (other commercial document).

1.5 Freight from a goods transport agency (GTA): does reverse charge apply? Which accounts hold the tax liability and the input credit?

1.6 Excess quantity (accepted more than declared): at what value, and which account is credited?

1.7 Reversal: the same lines with opposite signs? On which date: the original date or the reversal date?

## Rule 2 — Direct delivery through "in transit"

2.1 Is it correct to take the goods into an "in transit" stock location at the lot cost (D4, option C)?

2.2 Is a separate "goods in transit" account needed, or is the normal inventory account enough?

2.3 If part of the load later goes to a yard, is the transfer value the lot cost?

## Rule 3 — Supplier bill and landed costs

3.1 Journal: Dr GRNI, Dr Input GST / Cr Supplier? What if one bill covers several receipts?

3.2 If the bill rate differs from the GRN rate, where does the difference go: inventory, cost of sales, or a price-difference account?

3.3 Freight and labour bills: separate documents? Which accounts?

3.4 TDS on freight and labour, and section 194Q on purchases: in scope now, or in Phase 4?

3.5 Which date does a bill post on: the date on the supplier's invoice, or the date we enter it? (The ERP stores both.)

3.6 A supplier invoice can show freight next to the goods. What GST treatment applies to that freight, and does it follow the goods?

3.7 GST that cannot be claimed becomes stock cost. Today the user types it on the GRN line, before the bill exists. Should it come from the bill instead?

3.8 Our company can have one GSTIN per state. Must every purchase bill name the GSTIN it is addressed to? (The ERP asks for it on a GST invoice.)

## Rule 4 — Claim and settlement

4.1 Is the claim value the goods value plus a share of freight? Dr Claims Receivable (party) / Cr which account?

4.2 A claim against the supplier: is it part of the bill, our debit note, or a later credit note from the supplier? What happens to the input GST on the short quantity?

4.3 A claim against the transporter, deducted from freight: what is the journal?

4.2a Abnormal-loss value: the ERP values the lost units at cost per good unit = total cost ÷ (declared − normal loss), so lost and accepted units carry the same unit cost. Is this method right?

4.2b When the supplier bills only the quantity we accepted, the short quantity is not billed. Is the claim against the supplier then closed, or does it stay open? The ERP shows both and changes neither.

4.4 A write-off of an unrecoverable claim: Dr Abnormal Loss / Cr Claims Receivable? What is the reversal?

## Rule 5 — Stock transfer between locations

5.1 Between yards with the same GSTIN: stock movements only, at the pool average, with no journal (or Dr/Cr the same inventory account)?

5.2 Between yards with different GSTINs: is it a taxable supply? Is an invoice or an e-way bill needed? Which accounts?

5.3 Freight and labour on a transfer: add to the stock value at the destination, or book as an expense?

## Rule 6 — Stock adjustment

6.1 Damage, breakage, shortage: Dr which expense account (normal or abnormal loss) / Cr Inventory, at the pool average?

6.2 Excess or a count correction: Cr which account? At what value: the pool average or the last cost?

6.3 Must input GST be reversed on goods that are lost or destroyed?

## Rule 14 — Cost adjustment after a back-dated entry (Phase 3, but please answer now)

14.1 Can the difference be posted in the period of the back-dated document, linked to each affected issue? Or must it go in the current period?

14.2 Which accounts: Inventory against Cost of Sales, or a stock-adjustment account?

14.3 Is this interim rule acceptable for Phase 2: the system refuses a back-dated stock entry dated before the latest issue in the same pool?

14.4 Is the costing pool right: per location by default, company-wide as an option, a change only at the start of a financial year?
