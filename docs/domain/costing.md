# Costing

Decisions: D1, D2, D3, D4, D6 in `docs/requirements/open-decisions.md`.

- **Cost of sales, yard stock:** weighted-average cost of the costing pool.
- **Cost of sales, direct delivery:** the landed cost of that consignment (CA must confirm).
- **Costing pool:** company setting, `per_location` (default) or `company_wide`. Changed only at the start of a financial year.
- **Landed cost:** purchase rate + freight + unloading labour + trip charges + other direct costs. For AAC, each cost is marked "included in rate", "separate", or "not applicable" to prevent duplicate cost.
- **Shared truck cost:** divided by weight of each load line. Manual override with a reason.
- **Normal loss:** included in the cost of the accepted quantity.
- **Abnormal loss:** goes to Claims Receivable, not to stock.
- **Back-dated entry:** recalculate the pool cost forward; post cost-adjustment entries. Never edit posted entries.
