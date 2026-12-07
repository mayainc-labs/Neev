# Open Decisions and Answers

**Last update:** 8 December 2026
**Related:** [Analysis section 5](../analysis/01-erp-analysis.md#5-gaps-and-questions-before-the-build-starts), [MVP Scope v0.3](mvp-scope-v0.3.md) (current), [MVP Scope v0.2](mvp-scope-v0.2.md) (old)

Status values:

- **Decided** — the company gave an answer.
- **Recommended** — a recommendation exists. The company must confirm it.
- **Open** — no answer yet.
- **Conflict** — the answer conflicts with another requirement. The company must select one option.

---

## Summary

| # | Question | Status |
|---|---|---|
| D1 | Weighted-average cost pool | Recommended (configurable, default per location) |
| D2 | Back-dated entries and period closure | Decided (both allowed) — design below |
| D3 | Shared truck cost allocation method | Decided (by weight, manual override) |
| D4 | Consignment (lot) level cost | Decided (option C). CA must confirm |
| D5 | E-way bills and GST e-invoices | Decided (both apply). API integration is **not** in the MVP. Manual IRN and e-way bill fields are in the MVP |
| D6 | Supplier and transporter claims | Decided (tolerance + claim document). CA must confirm GST effect |
| D7 | Bulk approval | Decided (yes). Daily volume: Open |
| D8 | Mobile internet at yards and sites | Decided (reliable). No offline mode |
| D9 | Commission treatment | Decided (company expense, not delivery cost) |
| D10 | Ownership of IP and accounts | Decided (you). Scope v0.3 agrees. Legal check done. Company approved |

---

## D1 — Weighted-average cost pool

**Answer:** Per location, but company-wide must also be possible.

**Recommendation:**

- Store every stock movement at the lowest level: product variant + location + lot.
- With this data, the system can calculate the average at any level.
- Make the **costing pool** one company setting with 2 values: `per_location` or `company_wide`. Default: `per_location`.
- The posting engine uses only the configured pool to calculate the cost of sales.
- Reports can show the average at both levels, independent of the setting.
- Allow a change of the setting only at the start of a financial year. Accounting standards require one consistent method in a period. The CA must confirm this rule.

## D2 — Back-dated entries and period closure

**Answer:** Back-dated entries are allowed. Period closure is used.

**Design:**

1. A user can post a back-dated document only into an **open** period.
2. A back-dated stock entry changes the average cost of all later movements in the same pool. The system then recalculates the cost forward from that date.
3. Posted journal entries are immutable. Thus, the system does not edit the cost of sales of later invoices. It posts one **cost adjustment** entry for the difference, linked to the back-dated document and to each affected sale.
4. A closed period is locked. Only the director can reopen it. The system records the reason in the audit trail.
5. A back-dated entry that is more than a configured number of days old needs director approval. (Proposed default: 7 days. Confirm the value.)
6. Note: e-invoice and e-way bill documents have time limits on the government portals. A back-dated sales invoice can fail these limits. The CA must give the rule.

## D3 — Shared truck cost allocation

**Question:** By quantity, value, weight, or distance?

**Decision (confirmed 8 December 2026): by weight, with a manual override.**

| Method | Advantage | Problem |
|---|---|---|
| Quantity | Simple | Bricks (pieces), AAC (CBM), and BJM (bags) have no common unit |
| Value | Simple | High-price goods get more freight, but they do not use more truck capacity |
| **Weight** | One common unit for all products. Truck capacity and freight depend on load | Each variant needs a standard weight per unit |
| Distance | Correct for long multi-drop routes | Difficult to measure. Too much data entry |

Rules:

1. Each product variant has a **standard weight per base unit** (for example, kg per brick, kg per AAC piece, kg per BJM bag).
2. The system divides the shared trip cost in proportion to the weight of each load line.
3. For a truck with only one product type, weight allocation gives the same result as quantity allocation. Thus, simple trucks show the expected numbers.
4. An authorised user can select a different method for one trip (quantity, value, or manual amounts) with a recorded reason.
5. A cost that belongs to one drop only (for example, an extra unloading charge at one site) goes directly to that delivery. It is not shared.

## D4 — Consignment (lot) level cost — CONFLICT

**Decision (8 December 2026):** Option C. Direct deliveries use the cost of that consignment. Yard stock uses the weighted average of the pool. The CA must confirm.

**Answer:** The lot cost is used for cost, not only for traceability.

**Conflict:** The MVP Scope (4.2) says: use weighted-average cost, with a combined stock pool. Lot-level cost is a different method (specific identification). One sale cannot use both methods.

**Options:**

| Option | Description | Effect |
|---|---|---|
| A | Weighted average only. Lots are for traceability | Simplest. Matches the scope. Profit per truck is approximate |
| B | Lot cost only (specific identification) | Exact profit per consignment. Each sale must name the lot. More data entry in the yard |
| **C (recommended)** | **Direct delivery** (supplier truck to customer) uses the cost of that consignment. **Yard stock** uses the weighted average of the pool | Exact profit for direct deliveries. Simple yard sales |

**Why C:** In a direct delivery, the system knows the exact consignment, because the same truck carries it from the supplier to the customer. In the yard, stock from different consignments mixes physically, so a lot cost is not reliable there.

**Condition:** The CA must confirm that option C is acceptable. Accounting standards permit specific identification for goods that are not interchangeable and require a consistent method for similar goods. The CA must confirm how this applies to direct and yard stock.

## D5 — E-way bills and GST e-invoices

**Answer:** Both apply.

**Decision (8 December 2026):** The GSP API integration is **not** in the MVP. It stays "future integration", as in the scope (4.9). Staff make e-invoices and e-way bills on the government portal manually.

**Decision for the MVP (confirmed 8 December 2026):** Keep a small manual part in the MVP, so that the future integration is easy and the records are complete:

- Fields on the invoice, credit note, and debit note for the IRN, acknowledgement number, acknowledgement date, and QR code data. The user types or pastes these values from the portal.
- The PDF invoice shows the IRN and the QR code when the fields have values.
- A field on the truck trip and the delivery for the e-way bill number and its validity date.
- After the IRN cancellation time limit, the system does not permit cancellation of the invoice. It permits only a credit note or a debit note. This rule applies also to manual e-invoices.

**Design for the future integration (not in the MVP):**

- Add a `gst_einvoice` submodule in the `tax` module.
- Connect through a GST Suvidha Provider (GSP) API. Select the provider as a new open decision (D11).
- E-invoice: after approval, the system sends the invoice to the Invoice Registration Portal (IRP). It stores the IRN, the acknowledgement number, the date, and the signed QR code. The PDF invoice shows the QR code.
- E-way bill: generate it from the truck trip and the delivery. Part B (vehicle details) comes from the trip record. A vehicle change on a trip updates Part B.
- Cancellation: the IRP permits IRN cancellation only for a short time after generation. After that time, the system must use a credit note. The posting rules must follow this.
- Store every request and response from the portal for audit.
- Keep a manual entry option (IRN and e-way bill number) for portal downtime.

**CA questions:** Which transaction types need an e-invoice? What are the e-way bill rules for direct deliveries and stock transfers between company locations? How do the "other commercial documents" registers relate to these rules?

## D6 — Supplier and transporter claims (shortage and damage)

**Decision (confirmed 8 December 2026):**

1. Each product variant has a **normal loss tolerance** (for example, a breakage percentage for bricks). Confirm the values for each product.
2. **Loss within the tolerance (normal loss):** no claim. The full consignment cost is divided over the accepted quantity. The unit cost increases a little.
3. **Loss above the tolerance (abnormal loss):** the user creates a **claim document**. The claim names the responsible party: supplier or transporter.
4. Posting of an abnormal loss:
   - Stock receives only the accepted quantity.
   - The cost of the missing or damaged quantity goes to a **Claims Receivable** account for the responsible party. It does not go to stock.
5. Settlement of a claim:
   - Supplier: a debit note, or a deduction from the next supplier payment. GST credit adjusts through the supplier's credit note. The CA must confirm.
   - Transporter: a deduction from the freight payable.
6. The part of a claim that the company cannot recover goes to an **Abnormal Loss** expense account. This needs director approval.
7. Reports show open claims by party and age.

## D7 — Bulk approval

**Answer:** Yes.

**Design:**

- The approval queue allows multi-select and one approve action.
- The system checks and posts each document separately. If one document fails, the others continue. The screen shows a result for each document.
- The audit trail records one approval for each document, not one for the batch.

**Open:** The expected number of approvals each day. This number decides the screen design and the approval limits (scope open decision 6).

## D8 — Mobile internet

**Answer:** Reliable.

**Decision:** No offline mode. The system saves drafts on the server. This satisfies "autosave or draft recovery" (scope section 5).

## D9 — Commission

**Answer:** Commission is an expense of the company.

**Decision:**

- The system calculates commission for each delivery, from the delivered quantity (scope 4.10).
- The posting goes to a **Commission Expense** account. It is not part of the cost of the delivery.
- Delivery-level and order-level profit do **not** include commission.
- The profit and loss statement shows commission as an operating expense.
- An optional report column can show "profit after commission" for each delivery for management analysis. This column does not change the accounts.

## D10 — Ownership of accounts and intellectual property

**Decision (8 December 2026):** Prashant Soni (the Product Owner) owns all intellectual property (IP) of this product: the source code, the database schema, the documentation, and the other deliverables. You also own the GitHub account or organisation, the cloud account, and the domain.

**Conflict with the MVP Scope v0.2:** The scope gives this ownership to BricksPrime Khushi Pvt Ltd in these sections:

| Section | Text in the scope (summary) |
|---|---|
| 3, objective 14 | BricksPrime gets ownership of the source code and project deliverables |
| 5 | BricksPrime owns the source code, database schema, documentation, and deliverables |
| 6, Launch Gate | Source code, credentials, and documentation are handed over to BricksPrime |
| 9, Vendor dependency | The control is source-code ownership and complete handover |
| 10 | BricksPrime owns the source code and IP. BricksPrime can appoint another developer |

**Necessary actions:**

1. ~~Change the scope document so that these sections agree with this decision.~~ Done in [MVP Scope v0.3](mvp-scope-v0.3.md).
2. ~~Write the IP ownership and the rights of BricksPrime in the development contract.~~ Done.
3. ~~Get legal advice for the contract.~~ Done: a lawyer checked the terms (8 December 2026).
4. BricksPrime Khushi Pvt Ltd approved MVP Scope v0.3 (8 December 2026).

**Account recommendations:**

- Use a GitHub **organisation** that you own, not a personal repository. You can then add other developers with limited access.
- Use multi-factor authentication on the GitHub, cloud, and domain accounts.
- Add a second administrator that you trust, so that access does not depend on one login.
- The business data (customers, transactions, ledgers) belongs to the company that enters it. Keep the data export function (scope section 5) in the MVP.

---

## New open decisions

| # | Question |
|---|---|
| D11 | Which GSP provider for e-invoice and e-way bill APIs? (Not necessary for the MVP) |
| D12 | Standard weight per unit for each product variant (for D3) |
| D13 | Normal loss tolerance for each product (for D6) |
| D14 | Maximum age of a back-dated entry without director approval (for D2) |
| D16 | Expected number of approvals each day (for D7) |

---

## Technical decisions

| # | Decision | Date | Detail |
|---|---|---|---|
| T1 | Core stack: Next.js (frontend), FastAPI (backend), PostgreSQL (database) | 8 December 2026 | [Analysis section 3](../analysis/01-erp-analysis.md#3-recommended-technical-stack) |
| T2 | Authentication with Clerk. Roles, permissions, and approval limits stay in the ERP database | 8 December 2026 | [Analysis section 3.3](../analysis/01-erp-analysis.md#33-authentication-with-clerk) |
| T3 | Frontend design with the impeccable skill (install at the start of the frontend work) | 8 December 2026 | — |
