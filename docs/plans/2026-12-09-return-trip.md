# Return trip: goods that a customer refuses come back to a yard

**Status:** Draft for approval (9 December 2026)

## 1. The need

A customer orders 10,000 bricks at ₹10. The truck arrives at the customer's site. The customer refuses the full load. The driver must bring the load back to one of our yards. The trip screen must have a kind for this: **"Return to yard"**.

The form asks the same things as the other trip kinds:

- the kind ("Return to yard")
- the transporter
- the vehicle
- the driver
- the date
- the items and quantities in the load
- notes
- charges (freight, unloading labour, other), with the current charge list

It also asks for:

- the **trip that took the load** to the customer (the "first trip"), so the return links to it
- the **yard** that gets the load back
- the **reason** that the customer gave

## 2. What exists today

- Trip kinds: purchase, direct, transfer, and outbound (outbound is for Phase 3; it is not in the form yet).
- **Sales and delivery to customers are not built yet** (Phase 3). Today a load goes to a customer only on a **direct** trip: the supplier sends it to the customer's site. Its goods receipt puts the stock in the **"In transit"** location, as a lot at its landed cost (posting rule 2).
- A **stock transfer** can already move a lot from "In transit" to a yard at the lot cost (posting rule 5). It does not link to a trip.

So today a refused load is stock in "In transit". The return brings it to a yard.

## 3. Design

### 3.1 Backend

1. New trip kind `return` in `logistics/constants.py`, with a check constraint change in a new migration.
2. New columns on `log_trips` (null for other kinds):
   - `return_of_trip_id`: the first trip (must be kind `direct` now, or `outbound` from Phase 3).
   - `return_location_id`: the yard that gets the load (kind `yard`; the user must have that yard in scope).
   - `return_reason`: text, required for a return trip (at least 5 characters).
3. Rules in the trip service:
   - Each line item must be on the first trip. The return quantity of an item must not be more than the first trip's quantity, less the quantity on other return trips of that first trip that are not cancelled.
   - A partial return (the customer keeps some) is allowed. The quantity says how much comes back.
   - Charges use the current kinds and allocation methods.
4. Stock: a return trip writes **no stock by itself** (trips never post). When the load arrives, the yard makes a **stock transfer** from "In transit" to the return yard. The transfer gets a new optional `trip_id`, so the return trip and its transfer are linked, and the transfer form can fill the lines from the return trip. The transfer locks the return trip, as a goods receipt locks a purchase trip.
5. Permissions: the same as trips (`logistics.trips.edit`).

### 3.2 Screens

1. Trip form: "Return to yard" in the kind list. When it is chosen, the form shows "Trip that took the load" (open or locked direct trips), "Return to yard", and "Reason". The lines can be copied from the first trip with one button ("Same load") and then changed.
2. Trip panel: a return trip shows its first trip and the reason, with links. A first trip shows its return trips.
3. Transfer form: "From trip" picker for return trips that are open. It fills the from location ("In transit"), the to location (the return yard), the lots and the quantities.

### 3.3 Tests

- Make a return trip for a full load and for a part load. Refuse more than the first trip's quantity, an item that was not on the first trip, and a first trip of the wrong kind.
- Make the transfer from the return trip. Check the stock moves from "In transit" to the yard at the lot cost, and the trip is locked.
- `make check`.

## 4. Questions for you and the CA (rule 9: no guess on accounts)

1. **Return freight.** Who pays the freight back to the yard, and how is it recorded?
   - (a) It is added to the cost of the goods (the lot cost goes up).
   - (b) It is an expense of the company (a loss on the sale).
   - (c) It is charged to the customer (needs a debit note to the customer: Phase 3).
   `docs/domain/posting-rules.md` has no rule for this. Until the CA answers, the return trip records the charges, but **no charge posts**.
2. **GST and e-way bill.** Does a load that comes back need a new e-way bill or a delivery challan? The form keeps the e-way bill fields, but Neev makes no tax document for the return.
3. **After Phase 3.** When sales are built, a refused delivery that was already invoiced needs a **credit note** and a sales return. This plan covers only the load before any invoice. Is that correct for now?
4. **Damage on the way back.** If some bricks break on the return, is that a claim on the transporter (as in goods receipts) or a stock adjustment? This plan uses a stock adjustment for now.

## 5. Not in this plan

- Sales orders, deliveries, invoices, credit notes (Phase 3).
- Any posting of the return charges (question 1).

## Note from the build

The provisional (local and demo only) transfer posting moved yard to yard stock only. To let the return transfer post in the demo, it now also moves a lot from "In transit" to a yard: the lot gives its stock at its landed unit cost, and the yard pool takes the same value. There is no journal entry. This rule stays behind the same CA gate as the other provisional rules.
