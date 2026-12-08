# Posting Rules

**Status:** Draft. The CA must review each rule before production use.

This file is the source of truth for the posting engine. For each document type, it lists the stock movements and the journal lines. An agent must not invent a rule that is not in this file.

## Format of a rule

```
### <Document type>
Trigger: <status change that posts>
Stock movements: <product, location, quantity sign, cost source>
Journal lines:   Dr <account> / Cr <account> — <amount source>
Reversal:        <how a reversal posts>
Notes:           <open questions>
```

## Rules

The product owner chose the proposals below for a local demo on 9 December 2026. These rules are provisional. The CA must review the accounts, GST treatment, and reversal before production use. The local demo uses accounts with `DEMO-` codes. Production approval must refuse these provisional rules.

### 1. Goods receipt at a yard

Trigger: Approval of the goods receipt.
Stock movements: Add each accepted quantity at its stored landed value. Make a receipt lot for history.
Journal lines: Debit stock for the landed value. Debit claims receivable for abnormal loss. Credit GRNI for goods value and non-creditable tax. Credit each charge payee for the charge amount.
Reversal: Write the opposite stock movements and journal lines on the reversal date. Refuse a reversal that makes stock negative or changes the cost of a later issue.
Notes: The CA must confirm the GRNI split, claim recognition, tax treatment, and reversal.

### 2. Direct receipt through in transit

Trigger: Approval of the direct goods receipt.
Stock movements: Add each accepted quantity to the in-transit location at its landed value. Make a lot at that cost.
Journal lines: Use the same accounts as rule 1. The stock account covers in-transit stock in the local demo.
Reversal: Use the same rule as rule 1.
Notes: Phase 3 delivers from the lot. The CA must confirm the inventory account.

### 3. Supplier bill and direct costs

Trigger: Approval of the supplier bill.
Stock movements: None for a bill that agrees with its receipts.
Journal lines: Debit GRNI and GST suspense. Credit the supplier for the bill total. The suspense account does not claim GST input credit.
Reversal: Write opposite journal lines on the reversal date.
Notes: The CA must confirm tax eligibility, freight tax, and the split between stock and cost of sales. Do not post a bill difference before these rules are complete.

### 4. Claim and write-off

Trigger: The goods receipt creates a claim for abnormal loss. Approval of a write-off closes all or part of it.
Stock movements: The goods receipt excludes abnormal loss from stock. A claim write-off has no stock movement.
Journal lines: The receipt debits claims receivable. A write-off debits abnormal loss and credits claims receivable.
Reversal: Write opposite journal lines on the reversal date.
Notes: A supplier credit note, a freight deduction, and GST changes need CA rules before use.

### 5. Stock transfer

Trigger: Approval of a transfer between locations under one GST registration.
Stock movements: Issue at pool average from a yard or at lot cost from in transit. Receive the same value at the destination.
Journal lines: None when both locations use one stock account and one GST registration.
Reversal: Write opposite stock movements on the reversal date.
Notes: Refuse a transfer between different GST registrations until the CA defines its tax document and accounts.

### 6. Stock adjustment

Trigger: Approval of an adjustment.
Stock movements: Issue a shortage at pool average. Add an excess at a documented cost.
Journal lines: Debit the loss account and credit stock for a shortage. Debit stock and credit the stock difference account for an excess.
Reversal: Write opposite stock movements and journal lines on the reversal date.
Notes: The CA must confirm the GST credit rule for lost or destroyed goods. The excess cost input needs a document field.

Planned list:

1. Goods receipt (yard)
2. Goods receipt (direct delivery, through "in transit")
3. Purchase bill and landed costs
4. Supplier claim and settlement
5. Stock transfer between locations
6. Stock adjustment (damage, breakage, excess)
7. Delivery and cost of sales (yard: pool average; direct: lot cost — decision D4)
8. Sales invoice
9. Credit note and debit note
10. Customer receipt and allocation (including advance)
11. Supplier payment and allocation
12. Expense voucher (company, director, or employee paid)
13. Commission accrual and payment (company expense — decision D9)
14. Cost adjustment after a back-dated entry (decision D2)
