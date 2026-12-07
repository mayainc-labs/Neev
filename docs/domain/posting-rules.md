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

(No rules are written yet. Write them with the CA before the posting engine is built.)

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
