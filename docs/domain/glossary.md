# Glossary

Use these terms in code, screens, and documents. Use one term for one meaning.

| Term | Code name | Meaning |
|---|---|---|
| Bhatta | `kiln` | A brick kiln. The source of bricks |
| Mark | `brick_mark` | The brand of a bhatta's bricks |
| Quality 1N / 2N / 3N | `brick_quality` | The grade of a brick. More values can be added |
| AAC block | `aac_block` | Autoclaved aerated concrete block. Variant = brand + dimensions |
| BJM | `bjm` | Block Jointing Mortar. Sold in bags |
| CBM | `cbm` | Cubic metre. An alternate unit for AAC blocks. Calculated from pieces and dimensions |
| Base unit | `base_unit` | The unit in which stock is stored: piece (bricks, AAC), bag (BJM) |
| Consignment / lot | `lot` | One purchase load: one supplier, one date, one truck, one rate |
| Costing pool | `cost_pool` | The group of stock that shares one weighted-average cost (per location or company-wide) |
| Direct delivery | `direct_delivery` | The supplier truck goes to the customer. Stock passes through the virtual "in transit" location |
| Yard | `location` (type `yard`) | A company stock location |
| Trip | `trip` | One truck journey. It has one or more load lines |
| Load line | `trip_load_line` | One product quantity on a trip, linked to a lot and a delivery or location |
| GRN | `goods_receipt` | Goods receipt note. Records declared, received, and accepted quantities |
| Declared / received / accepted quantity | `qty_declared`, `qty_received`, `qty_accepted` | Supplier quantity; counted quantity; quantity taken into stock |
| Normal loss tolerance | `loss_tolerance_pct` | Loss that is included in cost without a claim |
| Claim | `claim` | A demand against a supplier or transporter for loss above tolerance |
| Landed cost | `landed_cost` | Purchase rate + freight + unloading labour + other direct costs |
| Kacha bill | `other_commercial_document` | An informal document. It is **not** automatically non-taxable |
| Posting | `post` | The step that writes approved documents to the stock ledger and the journal |
| Reversal | `reversal` | A new document that cancels the effect of a posted document |
| IRN | `irn` | Invoice Reference Number from the GST Invoice Registration Portal |
| E-way bill | `eway_bill` | An electronic permit for goods transport. Part A = goods; Part B = vehicle |
| Party | `party` | Any customer, supplier, transporter, labour contractor, employee, or associate |
| Site | `site` | A customer delivery address |
| Business group | `business_group` | A parent group of related legal parties, for consolidated views |
