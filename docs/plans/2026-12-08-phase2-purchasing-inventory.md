# Plan: Phase 2 — Purchasing and Inventory

**Status:** Approved by the Product Owner on 8 December 2026. Reviewed by the Opus advisor.
**Date:** 8 December 2026
**Modules:** `purchasing` (`pur_`), `logistics` (`log_`), `inventory` (`inv_`), `catalog` (one new field), and the posting engine (`app/posting/`, the costing step). Labour charges are cost lines that name a labour contractor; the `labour` module (`lab_`) starts in Phase 4 with labour payments.
**Way of work:** An Opus advisor reviews each architectural decision. Sonnet executors build each work package from this plan. Each work package is one branch, `make check` green, and a fast-forward merge into `main`.

## 1. Goal

Bring goods into the business with exact quantities and exact cost:

- A purchase order to a supplier (bhatta, AAC or BJM supplier).
- The truck (trip) that carries the goods: transporter, vehicle, driver, freight.
- The goods receipt (GRN) at a yard, or a direct delivery through "in transit".
- Declared, received, and accepted quantities, kept separately.
- Landed cost: purchase rate, freight, unloading labour, trip charges, other direct costs.
- Normal loss inside the cost. Abnormal loss as a claim on the supplier or the transporter.
- The supplier bill, which can come after the goods and can cover more than one truck.
- Weighted-average stock cost for each costing pool, and the lot cost for direct deliveries (decision D4).
- Stock transfers between locations, and stock adjustments (damage, breakage, excess).
- Stock on hand by item, mark, quality, and location.

At the end of Phase 2, Scenario A steps 1–6 and Scenario B steps 1–2 pass as acceptance tests.

### Scope references

| Scope section | Phase 2 part |
|---|---|
| 4.2 Product and inventory | Stock by mark, quality, location. Weighted average. Lot cost for direct delivery. AAC pieces and CBM. Transfers, adjustments, warnings |
| 4.2 Common controls | Back-dated entries: the interim rule only (section 5). Full cost-forward is Phase 3 |
| 4.3 Purchase and receiving | All 9 steps. Cost components. AAC cost flags. Claims. Supplier document kind. Supplier bill |
| 4.5 Truck and transport | Trips for purchases and transfers: vehicle, driver, transporter, freight rate and basis, e-way bill number, quantities |
| 4.6 Labour and unloading | Labour charges on a receipt or a transfer (rate per unit or fixed). Not: labour payments (Phase 4) |
| 6 Scenario A | Steps 1–6 |
| 6 Scenario B | Steps 1–2 |

### Not in Phase 2

- Sales, deliveries, and the allocation of a direct-delivery truck to customers (Phase 3). Phase 2 puts direct-delivery goods into "in transit". Phase 3 takes them out.
- Cost-forward recalculation after a back-dated entry (posting rule 14). In Phase 2 the only issues are transfers and adjustments; most of the effect is on the cost of sales. It moves to Phase 3. Phase 2 uses the interim rule in section 5.
- Payments to suppliers, transporters, and labour (Phase 4). Phase 2 records what the company owes. It does not pay. Claim settlement documents (debit notes, deductions) are Phase 4.
- GST input tax credit registers and GST returns (Phase 4, after CA review). Phase 2 stores the GST amounts from the supplier bill. It does not calculate tax.
- PDFs, reports beyond stock on hand, and notifications.

## 2. The blocker and how this plan works around it

`docs/domain/posting-rules.md` has no rules. Phase 2 needs rules 1–6. The questions for the CA are in [`docs/domain/ca-questions-phase2.md`](../domain/ca-questions-phase2.md). Root rule 9 says: do not guess tax or accounting treatment.

**Fact from the Phase 1 code:** approval and posting are one step. `approvals.approve()` calls `handler.post()` in the same transaction, an approved request is final, and a document posts once. Thus a document cannot be "approved now, posted later" without new code.

**Decision (advisor H1):**

1. WP10–WP14 build the documents, the quantities, the landed-cost calculation, and the screens. Their approval handlers move the document to `approved`. They post nothing.
2. **No real transaction is entered before WP15 is merged.** This is a launch gate (section 10). The scope already says: no live cutover before the full core passes the launch gate. Data made before WP15 is test or demo data.
3. WP15 replaces the handlers with handlers that post. Before it merges, a migration deletes the test documents of these types (or the demo seed makes them again).
4. If the business wants to enter real purchases before the CA answers, we add then (not now): a status `awaiting_posting`, a service `post_approved(document)`, and a backfill command that only the director runs, in order of (document date, approval time), with an audit row for each run. While a document waits, the month cannot close.

If the CA answers early, WP15 starts right after WP13.

## 3. Work packages and order

| # | Work package | Depends on | Posts? |
|---|---|---|---|
| WP10 | Catalog and enums: loss tolerance, supplier document kinds, rate basis, trip kinds | — | No |
| WP11 | Purchase orders: draft, approval, supplier confirmation, close, cancel | WP10 | No |
| WP12 | Trips: kind, vehicle, driver, transporter, freight and other charges, load lines | WP10 | No |
| WP13 | Goods receipt: quantities, charges from the trip, labour lines, loss and claim split, landed-cost function | WP11, WP12 | No |
| WP13b | Supplier bill: header and lines linked to GRN lines; rate difference shown | WP13 | No |
| WP14 | Stock transfers and adjustments: documents and their life cycle only | WP10, WP12 | No |
| WP15 | Posting rules 1–6: pool average in the engine, lots, claims, stock queries, the interim back-date rule | WP13, WP13b, WP14, **CA answers** | Yes |
| WP16 | Screens: orders, trips, receipts (phone first), bills, transfers, adjustments, claims, stock on hand | WP11–WP14 (stock and post after WP15) | — |
| WP17 | Acceptance: Scenario A 1–6, Scenario B 1–2 | WP15, WP16 | — |

WP11, WP12, and WP14 do not touch the same files. They can run at the same time. WP16 screens can follow each document package.

## 4. Tables

All quantities `Numeric(18, 4)` in the base unit. All money `Numeric(18, 2)`. Rates `Numeric(18, 4)`. Every document table uses `Audited`, a number from `next_number`, a `status`, and the approval workflow from Phase 1. Status changes go through the service only.

### WP10 — additions

- `cat_variants.loss_tolerance_pct Numeric(7, 4) NOT NULL DEFAULT 0` with a check `>= 0` (decision D6; real values: open decision D13). `standard_weight_kg > 0` is already a database check.
- Enums (in code and as database checks): supplier document kind `gst_invoice`, `other_commercial_document`, `none`; rate basis `per_unit`, `per_trip`, `per_kg`; trip kind `purchase`, `direct`, `transfer`, `outbound` (`outbound` is used from Phase 3).

### WP11 — purchase orders (`pur_`)

- `pur_orders`: number, supplier party, order date, expected date, destination kind (`yard` or `direct_delivery`), yard location (for `yard`), customer site (for `direct_delivery`, optional; used in Phase 3), status (`draft`, `submitted`, `returned`, `approved`, `confirmed`, `closed`, `cancelled`), supplier confirmation reference and date, notes.
- `pur_order_lines`: variant, ordered quantity, rate, AAC cost-inclusion flags (`freight`, `unloading`, `other`: each `included`, `separate`, or `not_applicable`).
- The received quantity of a line is a query (sum of accepted quantity on posted receipts). It is not stored (advisor L1). "Partly received" and "received" are shown from it.

### WP12 — trips (`log_`)

The trip owns its charges, so freight is entered once (advisor M3).

- `log_trips`: number, kind, transporter party, vehicle, driver, dispatch date, e-way bill number and validity date, status.
- `log_trip_charges`: charge kind (`freight`, `trip_charge`, `unloading_labour`, `other`), payee party (transporter, labour contractor, or other), basis, rate, amount (calculated from basis and quantity or weight, or typed for `per_trip`), allocation method (`weight` default; `quantity`, `value`, `manual` with a reason — decision D3).
- `log_trip_lines`: variant, dispatched quantity, link to a purchase order line (for `purchase` and `direct`), link to a receipt line (set by WP13), link to a transfer line (set by WP14). Phase 3 adds the delivery link (advisor M4).
- Rule from scope 4.2: one truck carries only one AAC brand. The service checks it. AAC and BJM can share a truck.

### WP13 — goods receipt (`pur_`)

**One purchase trip = one GRN.** GRN lines can link to lines of more than one purchase order of the same supplier (for example AAC and BJM on one truck).

- `pur_goods_receipts`: number, trip, supplier party, receipt date, location (a yard, or the "in transit" location for a direct delivery), supplier document kind, supplier document number and date (optional; the bill can come later), status.
- `pur_goods_receipt_lines`: order line, trip line, variant, `qty_declared`, `qty_received`, `qty_accepted`, `qty_damaged`, rate (from the order line), normal-loss quantity and abnormal-loss quantity (calculated), claim party (`supplier` or `transporter`, when there is abnormal loss).
- `pur_receipt_costs`: extra costs that are not on the trip, for one line only (for example, extra unloading of one item). Each names a payee party.
- `pur_claims`: receipt line, against party, quantity, amount, status (`open`, `settled`, `written_off`). A write-off is its own document type and needs the director (decision D6).

**Landed-cost function** (`purchasing/costing.py`, pure, no database, fully unit-tested):

Inputs: lines (variant, weight per unit, declared, accepted, damaged quantity, rate, tolerance, inclusion flags), trip charges and line costs, and `non_creditable_tax` per line (default 0; advisor H3 — GST that cannot be claimed becomes cost; the CA decides when).

1. Loss = declared − accepted. Normal loss = min(loss, declared × tolerance). Abnormal loss = the rest. (Open question P8 confirms the base.)
2. Goods value of a line = (accepted + normal loss) × rate + non-creditable tax. Normal loss stays in cost (decision D6).
3. Shared trip charges are split over the lines by their allocation method. Weight uses `standard_weight_kg` (decision D3).
4. A line-only cost goes to that line.
5. A charge of a kind that the order line marks `included` is **refused**, with a message (advisor M6). It is never dropped without a word, because it is also a payable.
6. Landed unit cost = (line goods value + line share of charges − abnormal-loss value) ÷ accepted quantity.
7. Abnormal-loss value = abnormal quantity × (rate + per-unit share of charges). It goes to the claim, not to stock.
8. Rounding: money to 2 places per line; the rounding difference goes to the largest line, so lines add up exactly to the document totals.

Approval flags (`DocumentState.flag`, advisor M9): excess (accepted > declared), abnormal loss, back-dated, rate different from the order.

### WP13b — supplier bill (`pur_`)

Advisor H2: a bill can come after the goods, can cover several trucks, and its rate can differ from the order.

- `pur_bills`: number, supplier party, bill number and date, supplier document kind, taxable value, GST amounts as typed, status.
- `pur_bill_lines`: GRN line, quantity, rate, amount. The screen shows the difference against the GRN value.
- Posting waits for the CA (rule 3). If the CA answers "the GRN is the bill", WP13b becomes a small change.

### WP14 — transfers and adjustments (`inv_`)

- `inv_transfers`: number, from location, to location, date, trip (optional, kind `transfer`; freight and labour are trip charges), status. Lines: variant, quantity, lot (only for stock that leaves "in transit").
- `inv_adjustments`: number, location, date, reason kind (`damage`, `breakage`, `shortage`, `excess`, `count_correction`), reason text, status. Lines: variant, quantity (signed).
- WP14 tests the document life cycle only (advisor M8). Stock checks and stock queries are in WP15, when stock exists.
- Flag: an adjustment over a set value or quantity (scope 4.2: warn about unusual adjustments).

### WP15 — posting and costing (`app/posting/`)

Decisions from the advisor (H4, H5, M1, M2, M7):

- **The pool average is calculated inside the posting engine.** The caller gives the value for a receipt (the landed value). For an issue, the caller asks for "value at pool average" (`StockMovementIn.value = None`).
- **No running pool table.** The engine reads SUM(quantity) and SUM(value) from `led_stock_movements` for the pool, up to the posting date, in order (posting date, entry id). An index on (variant_id, location_id, posting_date) keeps it fast. A snapshot table comes only if a measurement shows a need.
- **Locks:** the engine takes `pg_advisory_xact_lock` on each pool key for every movement, in and out, in a fixed key order, before it reads the average. Key: (variant, location) for `per_location`, (variant, 0) for `company_wide`. This replaces the Phase 1 lock that applies only to stock going down.
- An issue that empties the pool takes all of the remaining value, so no rounding is left behind.
- "In transit" stock and lot-costed stock are not in any pool. A direct-delivery receipt makes a lot at its landed unit cost; Phase 3 delivers from that lot (decision D4).
- Lot balances show only for "in transit" stock. Yard lots show receipt history only, because yard issues do not name a lot.
- **Interim back-date rule (Phase 2 deliverable):** the engine refuses a stock posting dated before the latest issue in any pool that it touches. The same applies to the reversal of a receipt when the pool has later issues. (Today `reverse()` copies the old values at today's date; with later issues that could leave a wrong pool value.) The message tells the user to post on a later date, or to wait for cost-forward in Phase 3.
- Negative stock is checked on the posting date as well as now (advisor M2).
- Posting rules 1–6 exactly as the CA writes them in `posting-rules.md`. Run the `ledger-reviewer` agent.

## 5. Endpoints

One router per module, as in Phase 1: list with filters, get, create (with `Idempotency-Key`), update while `draft` or `returned`, submit, and the approval actions from the Phase 1 queue. Each new document type registers an approval handler.

| Module | Paths |
|---|---|
| purchasing | `/purchasing/orders` (+ `/confirm`, `/close`, `/cancel`); `/purchasing/receipts` (+ `/landed-cost` preview); `/purchasing/bills`; `/purchasing/claims` (+ `/write-off`) |
| logistics | `/logistics/trips` (+ charges and lines) |
| inventory | `/inventory/transfers`, `/inventory/adjustments`; after WP15: `/inventory/stock`, `/inventory/stock/in-transit` |

The landed-cost preview returns the calculation from WP13. The screen shows it; the API value is final (frontend rule 1).

## 6. Approval and permissions

New document types: `purchase_order`, `goods_receipt`, `supplier_bill`, `stock_transfer`, `stock_adjustment`, `claim_write_off`. Each has approval limits by role (Phase 1 tables). A claim write-off needs the director (decision D6). A back-dated stock document older than D14 days needs the director (decision D2).

New permissions: `purchasing.orders.edit`, `purchasing.receipts.edit`, `purchasing.bills.edit`, `logistics.trips.edit`, `inventory.transfers.edit`, `inventory.adjustments.edit`. Proposed seed: manager and accountant get all; yard staff get receipts, trips, and transfers edit (they record trucks on the phone); viewer gets view.

## 7. Screens

Design follows `DESIGN.md`. The receipt screen is phone first: yard staff count the truck at the yard.

| Screen | Path | Users |
|---|---|---|
| Purchase orders: list, form, confirm | `/purchasing/orders` | manager, accountant |
| Trips | `/logistics/trips` | manager, yard staff |
| Receipts: truck arrives, count, accept, damage, landed cost | `/purchasing/receipts` | yard staff (phone), manager |
| Supplier bills | `/purchasing/bills` | accountant |
| Transfers and adjustments | `/inventory/transfers`, `/inventory/adjustments` | manager, yard staff |
| Claims | `/purchasing/claims` | accountant, director |
| Stock on hand: by item, mark, quality, location; in transit by lot | `/inventory` | all |

The approval queue shows the new types with their key numbers (quantity, landed value, claim amount) and flags.

## 8. Tests

- Unit: landed-cost function (all charge kinds, all allocation methods, inclusion flags refuse, normal and abnormal loss, non-creditable tax, rounding adds up exactly).
- Unit and engine: pool average for both pool settings; an issue that empties the pool; two issues at the same time (locks); the interim back-date rule; negative stock on the posting date.
- Service: each document's status changes, approval rules and flags, one AAC brand per truck, one trip one GRN.
- Posting (WP15): each rule writes exactly what the rules file says; a reversal cancels it; the `ledger-reviewer` agent passes.
- Acceptance (WP17): Scenario A 1–6, Scenario B 1–2, over HTTP.
- Security: the `security-reviewer` agent on WP11, WP13, WP14, WP15.

## 9. Open questions

| # | Question | Who | Blocks |
|---|---|---|---|
| P1 | Posting rules 1–6 (questions in `docs/domain/ca-questions-phase2.md`) | CA | WP15 |
| P2 | D13: normal loss tolerance for each product | Company | Real values only. The field is in WP10 |
| P3 | D12: standard weight for each item (for the freight split) | Company | Real values only |
| P4 | Is negative stock ever allowed (a sale before the receipt is entered)? Phase 1 refuses it | Director | WP15 |
| P5 | Does a purchase order need approval, or only the receipt? Proposal: approval above a limit by role; below it, approved at submit | Director | WP11 default |
| P6 | Can a receipt accept more than the declared quantity (excess)? Proposal: yes, flagged, valued at the order rate | Director, CA | WP13 |
| P7 | Damaged but usable goods (for example 1N bricks that are now 3N): does the GRN take them in as another quality? At what cost? | Director, CA | WP13 |
| P8 | Is the loss tolerance for shortage plus damage, per line, against the declared quantity? | Director | WP13 |
| P9 | At the GRN, who decides if a claim is against the supplier or the transporter? Can one claim be split between them? | Director | WP13 |
| P10 | Direct delivery: who counts the goods at the customer site, and which date does the GRN use? | Director | WP13 |
| P11 | Can the supplier's bill rate differ from the order rate? Who approves the difference? | Director | WP13b |
| P12 | Do yards have different GST registrations? (Then a transfer can be a taxable supply — CA question 5.2) | Director | WP14, WP15 |
| P13 | D14: the age of a back-dated entry after which the director must approve (proposed 7 days) | Director | Default value |

## 10. Done when

- WP10–WP17 are merged, and `make check` and `make build-frontend` pass.
- Scenario A steps 1–6 and Scenario B steps 1–2 pass.
- The `ledger-reviewer` and `security-reviewer` agents report no open problem on WP13, WP14, and WP15.
- A yard user can record a truck receipt on a phone.
- **Launch gate:** no real purchase, receipt, transfer, or adjustment is entered before WP15 is merged (section 2).

## 11. Build notes (as built)

### WP10–WP14 (merged)

- Each document type is approved only by a director until the director sets approval limits for it (limits fail closed).
- `DocumentState` carries the amount and the flag. The date and the location come from the approval request.
- Flags in use: `back_dated`, `large_adjustment` (adjustment line above 500 units; a constant now, a company setting later).
- Trips are records, not approval documents. Trip edits and cancels take a row lock.

### Must do in later packages

| For | What |
|---|---|
| WP13 | Done. See `2026-12-08-phase2-wp13-design.md`. The links are on the GRN line, not on `log_trip_lines`; the trip status is `locked` (generic), not `received` |
| WP14 follow-up | Link `inv_transfers` to a trip of kind `transfer` |
| WP15 | Give transfers and adjustments a real approval amount (the pool value). Until then the amount is 0, so a role with any limit for these types could approve any size: do not set such limits before WP15. Replace the approval handlers' `post()`. Stock checks and stock queries |
| WP13 (security M2) | Done: GRN submit locks the trip |
| WP15 (from WP13) | Post the stored GRN values (stock value and quantity, payables by payee from `pur_receipt_charges`, claims). Post `claim_write_off` (Abnormal Loss expense). A GRN reversal must also unlock the trip and cancel open claims |
| WP15 (from WP13b) | Reversal of an approved supplier bill. A GRN reversal must lock the GRN lines (as bill approval does) and refuse while a live bill uses a line. The posting date of a bill (CA 3.5) |
| Later (WP13b review, Low) | Bill approval writes the line amounts again with no audit row; compare and refuse instead, before WP15 can change a GRN line. A charge billed in several lines shows a misleading difference per line, and the same short quantity shows on each line of one GRN line. A race test for two bills on one GRN line. The bill audit actor at a decision is "approval" (the user is only in the approval record). The billable endpoint checks scope one row at a time |
| WP15 or WP16 (WP13 review, Low) | Store or derive the removed lines per charge for approved GRNs (the stored landed-cost view shows none). A returned claim write-off has no resubmit or cancel endpoint. A write-off create has no Idempotency-Key. `qty_declared` is not checked again when the trip's dispatched quantity changes. The receipt scope check runs after the order checks, so error text can name orders of other yards. A property (Hypothesis) test for the costing function. The `back_dated` and `over_order` flags can change while a GRN waits; then the approver must return it |
| WP15 (security L1) | A transfer out of in transit checks that the lot is open and in that location |
| Phase 3 (security L8) | Trips have no location scope. Look again when outbound trips start |
| WP16 | Done (see `2026-12-08-phase2-wp16-design.md`). Stock on hand waits for WP15 |
| Later (WP16 review) | Trips and the receivable-trip list have no location scope (with L8): a yard user sees trucks of other yards. On a receipt error, focus goes to the order-line field, not the claim field. Approval summaries send plain numbers; the queue guesses money from the label (value, amount, cost, total) — send typed values from the backend instead. Write-off reasons show to every purchasing viewer |
