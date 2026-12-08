# WP13 detailed design — goods receipt and landed cost

**Status:** Built (8 December 2026). The advisor check (H1–H5, M1–M6) is in this version.
**Date:** 8 December 2026
**Parent:** Phase 2 plan, section 4 WP13 and the section 11 must-dos.

## 1. Links between trips, orders, and receipts

- **One purchase trip = one GRN.** A partial unique index on `pur_goods_receipts(trip_id)` where status is not `cancelled` or `rejected`.
- Each GRN line links to **one trip line** (`trip_line_id`) and **one purchase order line** (`order_line_id`). UNIQUE(receipt_id, trip_line_id), and an index on `trip_line_id`. The service checks that `trip_line.trip_id = receipt.trip_id`, that the variant is the same on the trip line, the order line, and the GRN line, and that every trip line has exactly one GRN line. It does these checks at create, put, submit, and in `validate()`.
- **Change from the plan:** links are on the GRN line only, not on `log_trip_lines`. Pattern: documents point to trip lines; the trip never points out. This keeps the dependency one way (purchasing → logistics) and fits WP14 transfers and Phase 3 deliveries.
- All order lines on one GRN belong to orders of the same supplier, with status `approved` or `confirmed`, and the same destination (the same yard, or all direct). Trip kind `purchase` goes with yard orders, `direct` with direct-delivery orders. Trip kinds `transfer` and `outbound` are refused.
- `qty_declared` defaults from the trip line's dispatched quantity when the user does not give it. A difference gives no error (the supplier document can differ).

## 2. Trip edits and the trip lock

**2.1 Trip edits keep ids (advisor H1).** `update_trip` now updates in place: trip lines match by `line_no` (update, add, or delete), charges match by `id` (update, add, or delete; a charge without an id is new). A trip line or charge that a GRN line or a stored share points to cannot be deleted (the foreign key refuses; the service gives a clear 409 message first).

**2.2 Generic lock (advisor M5).** Logistics exports:

- `lock_trip(session, actor, trip_id, *, by_type, by_id)`: open → `locked`; stores `locked_by_type` and `locked_by_id` on the trip.
- `unlock_trip(session, actor, trip_id, *, by_type, by_id)`: `locked` → open; only the same document can unlock it.
- Each function locks the trip row (`get_trip(lock=True)`), checks the state it starts from, writes audit, and accepts `CurrentUser | str` as actor (approval decisions run as `"approval"`).
- New trip status `locked` (a new migration changes the status check and adds the two columns). Phase 3 can add a later status (for example delivered) without a change to this rule.
- A trip that is not `open` cannot be edited or cancelled (existing rule).

**2.3 Guards for draft GRNs (advisor H2).** Logistics exports `register_trip_guard(fn)`. `update_trip` and `cancel_trip` call every guard with the trip and the action (`update` or `cancel`). Purchasing registers a guard that refuses a cancel while a live GRN (not cancelled or rejected) exists for the trip. Edits of an open trip are allowed while the GRN is draft or returned (the GRN checks again at put and submit, see 1).

**2.4 GRN flow and the lock.** GRN submit calls `lock_trip`. GRN return and reject call `unlock_trip`. GRN cancel needs no call (the trip is open then). Lock order: approval request → GRN → trip. `validate()` locks the trip and checks that it is `locked` by this GRN.

## 3. Quantities on a GRN line

- `qty_declared` (> 0), `qty_received`, `qty_accepted`, `qty_damaged`, all ≥ 0. Rule: `qty_received = qty_accepted + qty_damaged`.
- Loss = `qty_declared − qty_accepted` (per line, against the declared quantity; P8 proposed).
- If loss > 0: normal loss = min(loss, declared × tolerance ÷ 100); abnormal loss = loss − normal loss.
- If loss < 0 (excess): normal and abnormal loss are 0, the line gets the flag `excess` (P6 proposed: allowed, valued at the order rate; WP13b shows a bill difference).
- Add a check `loss_tolerance_pct <= 100` on `cat_variants` (it exists from WP10; check that it is there).
- Damaged-but-usable goods as another quality (P7) are not in WP13.
- Claim party for abnormal loss, per line: `supplier` or `transporter` (P9 proposed: one party). Required when abnormal loss > 0. `transporter` is refused when the trip has no transporter.

## 4. Landed-cost function (`purchasing/costing.py`, pure)

**Inputs.** Per line: id, line_no, weight per unit (`standard_weight_kg`), declared, accepted, rate, tolerance %, non-creditable tax (default 0), and the order line inclusion flags (freight, unloading labour, trip charge; values `extra`, `included`, `not_applicable`). Per charge: id, kind, amount, allocation method, and for `manual` the share for each line. Line-only costs (`pur_receipt_costs`): line, kind, amount.

**Charge kind → inclusion flag.** `freight` → freight flag; `unloading_labour` → unloading-labour flag; `trip_charge` → trip-charge flag; `other` → no flag (always allocated).

**Excluded lines (advisor H4).** For a charge, a line whose flag for that charge kind is `included` or `not_applicable` is removed from the base. The charge is split over the other lines by the chosen method. The output lists the removed lines for each charge. Refuse (`included_cost`) when no line is left, or when a manual share gives a removed line more than 0. A line-only cost of a kind that the line's flag marks `included` or `not_applicable` is refused.

**Bases.** For a normal or loss line, quantity Q = declared. For an excess line, Q = accepted. `weight` = Q × weight per unit; `quantity` = Q; `value` = money(Q × rate). Refuse a charge whose base adds up to 0 (for example `weight` with no standard weight, or `value` with rate 0). Manual shares must add up exactly to the charge amount.

**Rounding order (advisor M3), fixed:**

1. Goods value = money(Q × rate) per line.
2. Split each charge: share = money(amount × base ÷ total base); the remainder goes to the line with the largest base (tie: lowest line_no).
3. Total cost = goods value + non-creditable tax + charge shares + line-only costs.
4. Abnormal-loss value (advisor H3, cost-accounting method, the CA must confirm — added to P8): cost per good unit = total cost ÷ (Q − normal loss) = total cost ÷ (accepted + abnormal). Abnormal value = money(abnormal × total cost ÷ (accepted + abnormal)). If accepted = 0, abnormal value = total cost.
   A line with accepted = 0 is fully lost: all its loss is abnormal (normal loss 0), also at 100% tolerance. Normal loss is rounded to 4 places, half up.
5. Landed value = total cost − abnormal value. Landed unit cost = rate4(landed value ÷ accepted), or null when accepted = 0.

So normal loss stays in stock cost (D6), accepted and lost units carry the same unit cost, and a fully lost line sends all its cost to the claim. Sum of landed values + abnormal values = sum of all inputs, exactly.

**Output.** Per line: Q, normal qty, abnormal qty, weight per unit used, tolerance used, rate, goods value, non-creditable tax, line costs, charge share, total cost, abnormal value, landed value, landed unit cost. Per charge: the share per line, method, the removed lines. Document totals.

## 5. Stored results (advisor H5)

When the GRN is approved, `post()` runs the function one last time and **stores** the result; it is never computed again for an approved GRN.

- On each GRN line: the output fields above.
- `pur_receipt_charge_shares(receipt_id, trip_charge_id, receipt_line_id, amount)`: for `manual` it holds the user's input; at approval it holds the final share of every charge on every line, for all methods.
- `pur_receipt_charges` snapshot: trip_charge_id, kind, payee party id, amount, allocation method used.
- For draft and pending GRNs the landed-cost endpoint computes live.

WP15 posts these stored values (stock value and quantity, payables by payee, claims).

## 6. Claims

- When a GRN is approved, each line with abnormal loss makes one `pur_claims` row: party kind, party id (the GRN supplier, or the trip transporter), the GRN line, quantity, amount = stored abnormal value, `written_off_amount` = 0, status `open`.
- Write-off: document type `claim_write_off` (`pur_claim_write_offs`: claim, amount > 0 and ≤ open balance, reason). Needs approval; no limit is seeded, so only the director approves. Flag `write_off`. On approval the claim's written-off amount goes up; the claim is `written_off` when the balance is 0, or else `partly_written_off`. Settlement is Phase 4.
- WP15 must add posting to `claim_write_off` (Abnormal Loss expense). Add it to plan section 11.

## 7. Received quantity and order cancels

- `received_quantity(order_line)` = sum of `qty_accepted` on lines of approved GRNs. Shown per line on the order response.
- Flag `over_order` when the accepted total for an order line (approved GRNs plus this GRN) is above the ordered quantity. It can change between submit and approve (another GRN approved); then `approve()` refuses with "changed" and the user submits again. This is accepted.
- An order cannot be cancelled while a live GRN uses one of its lines (replaces the WP11 TODO).

## 8. GRN life cycle and approval

- Statuses: `draft`, `pending`, `returned`, `rejected`, `approved`, `cancelled`.
- Location: yard orders → the yard of the orders; direct orders → the user picks an active `in_transit` location.
- Receipt date: typed by the user (P10 open; no hard-coded rule).
- Approval amount: total cost of the truckload (sum of total cost). Flag: the set flags `abnormal_loss`, `back_dated`, `excess`, `over_order`, joined in sorted order with commas (advisor M1), so the "changed" check is stable.
- `post()`: sets `approved`, stores the results (section 5), makes the claims. It does not post to the ledger (launch gate). The trip stays `locked`.
- Location scope: as purchase orders (by the GRN location; in-transit GRNs are open to all with the permission).
- Supplier document kind, number, and date: optional (WP13b).
- An approved GRN cannot be undone in WP13. WP15 reversal must also unlock the trip and cancel open claims (plan section 11).

## 9. Endpoints

- `/purchasing/receipts`: list, create (Idempotency-Key), get, put (draft or returned), submit, cancel, `GET /{id}/landed-cost`.
- `/purchasing/claims`: list, get, `POST /{id}/write-offs` (create and submit a write-off).
- Order responses: `received_quantity` per line.

## 10. Permissions

`purchasing.receipts.edit`: manager, accountant, yard_staff. Claims: view with `purchasing.view`; write-off with `purchasing.receipts.edit`; approval by the director.

## 11. Open questions this design adds

- P8 (add): the abnormal-loss value uses cost per good unit = total cost ÷ (declared − normal loss). CA to confirm.
