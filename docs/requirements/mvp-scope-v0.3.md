# BricksPrime Khushi Pvt Ltd --- ERP MVP Scope

**Document status:** Approved by BricksPrime Khushi Pvt Ltd (8 December 2026)\
**MVP strategy:** Option A --- Complete Core ERP Before Launch\
**Version:** 0.3\
**Date:** 8 December 2026

------------------------------------------------------------------------

## Change Log

**Version 0.3 (8 December 2026)**

-   Ownership: the Product Owner owns the source code and all project IP.
    BricksPrime receives a licence to use the software and owns its
    business data. Sections 3, 5, 6, 9, and 10 are changed.
-   Costing: direct deliveries use the consignment cost. Yard stock uses
    the weighted average. The costing pool is a company setting (4.2).
-   Back-dated entries and period closure (4.2).
-   Shortage and damage claims with a normal loss tolerance (4.3).
-   Shared truck cost allocation by weight (4.4).
-   Manual e-invoice and e-way bill fields. Portal API integration is
    excluded from the MVP (4.9, 7).
-   Commission is a company expense, not part of delivery profit (4.10,
    4.12).
-   Bulk approval (4.11).
-   Offline use is not required (5).
-   New open decisions (11).
-   Approved by the company. Legal check of the terms complete.

The reasons for these changes are in `open-decisions.md` (D1 to D10).

**Version 0.2 (4 December 2026)** --- Initial draft for requirements
approval.

------------------------------------------------------------------------

## 1. Decision

BricksPrime Khushi Pvt Ltd has selected **Option A: Complete Core ERP
Before Launch**.

The company will build and test the complete core business workflow
before the new ERP becomes the primary live system. The MVP will not be
released as a partial purchasing or sales tool that depends on
disconnected spreadsheets for the remaining accounting work.

"Complete core ERP" means that the system can manage the company's
essential business cycle from purchase planning through receiving,
inventory, delivery, invoicing, payments, accounting, GST records, and
management reporting.

The MVP does not mean that every possible future feature must be built
before launch. Advanced and non-essential features can follow after the
core system is stable.

## 2. Problem Statement

BricksPrime manages a multi-supplier, multi-product building-material
supply business. Its operations require truck-level traceability,
flexible delivery arrangements, variable purchase and selling rates,
multiple cost components, customer and supplier credit, and accurate
transaction-level profitability.

A basic accounting package or a collection of spreadsheets may not
provide the required operational detail in one connected workflow.

The ERP must provide one controlled source of business records. It must
connect each purchase, stock movement, truck, delivery, invoice,
payment, expense, and accounting entry. It must also preserve a clear
audit trail and support the company's GST and non-GST document
categories without treating cash payments or informal document labels as
automatic tax exemptions.

## 3. MVP Objectives

The MVP must:

1.  Record every purchase, sale, receipt, payment, and business expense.
2.  Track bricks by mark, quality, location, and purchase consignment.
3.  Track AAC blocks by brand and dimensions, with piece-to-CBM
    conversion.
4.  Track Block Jointing Mortar (BJM) as a separate stock item.
5.  Reconcile truck dispatch quantities with physically received and
    delivered quantities.
6.  Calculate weighted-average inventory cost and delivery-level profit.
7.  Support multiple deliveries against one sales order, with separate
    billing for each delivery.
8.  Support one truck carrying goods for multiple customers or delivery
    sites, subject to product-specific loading rules.
9.  Maintain customer, supplier, transporter, labour, employee, and
    other party ledgers.
10. Support advances, partial payments, credit, and payments allocated
    across multiple invoices or sites.
11. Maintain GST and other transaction/document registers with legally
    correct tax treatment.
12. Require approval before transactions post to stock, ledgers, and
    accounts.
13. Produce reliable financial, operational, stock, and profitability
    reports.
14. Protect company data. Give BricksPrime ownership of its business
    data and a licence to use the software. The Product Owner owns the
    source code and project IP.

## 4. MVP Functional Scope

### 4.1 Company, Users, and Master Data

-   Company details, GST registrations, financial years, branches, and
    stock locations.
-   Customer and supplier master records.
-   Separate legal party records for separate companies or GST
    registrations.
-   Parent business-group relationships for management-level
    consolidated views.
-   Multiple billing entities and delivery sites for a customer group.
-   Transporter, vehicle, driver, labour contractor, employee, and
    associate records.
-   Configurable product, unit, tax, payment-term, and document masters.
-   Role-based access and approval permissions.

### 4.2 Product and Inventory Management

#### Bricks

-   Track brick mark or bhatta brand separately.
-   Track quality as 1N, 2N, and 3N, with the ability to add more
    values.
-   Track stock by mark, quality, and location.
-   Preserve each purchase consignment's original supplier, date, truck,
    quantity, rate, and cost history.
-   Allow compatible stock to appear in a combined stock pool while
    retaining consignment-level traceability.
-   Use weighted-average costing for stock valuation and for the cost
    of sales from yard stock.
-   For a direct delivery (supplier truck to customer), use the cost of
    that consignment. The company's CA must confirm this method.
-   The weighted-average costing pool is a company setting: per location
    (default) or company-wide. A change is permitted only at the start
    of a financial year.

#### AAC Blocks

-   Track brand and dimensions as separate product variants.
-   Support configurable dimensions and piece-to-CBM conversion.
-   Maintain one physical stock quantity with accurate alternate-unit
    conversion. Do not create duplicate stock for pieces and CBM.
-   Allow multiple AAC sizes on one truck where permitted.
-   Enforce the agreed loading rule that one truck carries only one AAC
    brand.

#### Block Jointing Mortar (BJM)

-   Track BJM by brand or variant, bag quantity, location, and
    weighted-average cost.
-   Allow BJM to be sold independently of AAC blocks.
-   Allow BJM and AAC blocks to be recorded on the same truck where
    applicable.

#### Common Inventory Controls

-   Support multiple company stock locations.
-   Record stock transfers between locations.
-   Record damage, breakage, shortage, excess, returns, and stock
    adjustments.
-   Require physical receiving verification before received goods become
    available stock.
-   Keep declared, physically received, and accepted quantities as
    separate values.
-   Warn about negative stock and unusual adjustments.
-   Require approval for stock-affecting transactions.
-   Allow back-dated entries in an open period. Recalculate the cost
    forward and post cost-adjustment entries. Do not edit posted
    entries.
-   Require director approval for a back-dated entry older than a
    configured number of days.
-   Lock closed periods. Only the director can reopen a period, with a
    recorded reason.

### 4.3 Purchase and Receiving

The purchase workflow must support:

1.  Purchase order creation.
2.  Supplier confirmation.
3.  Truck and transporter dispatch details.
4.  Purchase document or invoice capture.
5.  Goods receipt note (GRN).
6.  Physical quantity verification.
7.  Recording of shortage, excess, damage, and claims.
8.  Allocation of direct purchase costs.
9.  Approval and posting to inventory and supplier accounts.

Purchase costs must support:

-   Product purchase rate.
-   Freight or transport cost.
-   Unloading labour.
-   Labour travel or fixed trip charges.
-   Other directly attributable costs.

For AAC purchases, the entry must identify whether transport, labour,
unloading, or other costs are included in the supplier rate, charged
separately, or not applicable. This control must prevent duplicate cost
allocation.

Shortage and damage claims:

-   Each product has a configured normal loss tolerance.
-   A loss within the tolerance is included in the cost of the accepted
    quantity. No claim is made.
-   A loss above the tolerance creates a claim against the supplier or
    the transporter. The claim amount goes to a claims-receivable
    account, not to stock.
-   A claim is settled by a supplier debit note, a deduction from a
    supplier payment, or a deduction from freight payable.
-   An amount that cannot be recovered goes to an abnormal-loss expense
    account. This requires director approval.

The system must record whether a supplier provided a GST invoice,
another document, or no formal document. A GRN must not be treated as a
replacement for a legally required supplier invoice.

### 4.4 Sales Orders, Dispatch, Delivery, and Billing

-   Create a quotation and convert it to a sales order.
-   Allow a sales order to be created without a quotation.
-   Allow multiple deliveries against one sales order.
-   Allow the rate and quantity to vary by delivery.
-   Generate a separate delivery record and separate billing document
    for each delivery.
-   Record the actual product, mark, quality, brand, size, quantity,
    rate, destination, and customer site for each delivery.
-   Support a truck carrying goods for multiple customers or sites.
-   Allocate shared truck costs by the weight of each load line. Use
    the standard weight per unit of each product variant.
-   Allow an authorised user to select another method (quantity, value,
    or manual amounts) for one trip, with a recorded reason.
-   Assign a cost that applies to one drop only directly to that
    delivery.
-   Record customer delivery acknowledgement.
-   Support draft, approval, correction, rejection, cancellation, and
    controlled amendment workflows.
-   Do not silently edit posted invoices. Use approved reversal,
    credit-note, debit-note, or amendment processes as applicable.

An order must not reduce stock merely because it has been created. Stock
must change only through the approved dispatch or delivery workflow
defined by the accounting and inventory design.

### 4.5 Truck and Transport Management

-   Maintain transporter, vehicle, driver, and trip records.
-   Store negotiated freight rates by trip.
-   Support per-brick freight and other agreed rate bases.
-   Allow rates to vary by supplier, destination, route, transporter, or
    vehicle.
-   Record dispatched, received, delivered, returned, damaged, and
    shortage quantities.
-   Reconcile total truck quantity with all customer/site allocations.
-   Record transport claims and recoveries.
-   Maintain separate transporter and labour ledgers.

### 4.6 Labour and Unloading

-   Maintain labour contractor and team details.
-   Support per-brick or other configurable labour rates.
-   Support fixed travel or trip charges.
-   Allocate labour costs to the correct truck, purchase, transfer, or
    delivery.
-   Record payments, advances, balances, shortages, and damage
    adjustments.

### 4.7 Accounting, Payments, and Party Ledgers

The MVP must include a connected accounting function. It must not rely
on a separate, manually reconciled spreadsheet for the core financial
records.

Required functions:

-   Customer and supplier ledgers.
-   Transporter, labour, employee, and other party ledgers.
-   Cash and bank accounts.
-   Receipts and payment vouchers.
-   Customer and supplier advances.
-   Partial and full payments.
-   Credit transactions.
-   One payment allocated across multiple invoices, orders, legal
    entities, or sites where authorised.
-   Unallocated payment balances.
-   Cheque issue, receipt, and clearance status.
-   Bank reconciliation.
-   Receivable and payable ageing.
-   Trial balance, profit and loss, and balance sheet.
-   Opening balances and controlled migration of existing records.

Customer advances must not be recorded as sales revenue until they are
adjusted according to the approved accounting treatment.

### 4.8 Expenses and Director-Paid Expenses

-   Record small cash expenses as well as large expenses.
-   Use configurable expense categories and subcategories.
-   Record date, amount, payment method, payee, voucher number,
    supporting document, and approver.
-   Link expenses to a truck, order, delivery, site, or party when
    relevant.
-   Record whether the company, director, or employee paid the expense.
-   Track reimbursement due to directors or employees.
-   Distinguish reimbursement, director loan, and capital contribution
    using the approved accounting treatment.
-   Report expenses by category, date, month, year, and linked
    operation.

### 4.9 GST and Transaction Documents

-   Maintain the company's GST registration and tax configuration.
-   Support applicable tax rates, HSN/SAC, place-of-supply rules, and
    CGST/SGST/IGST treatment.
-   Maintain separate operational registers for GST invoices and other
    permitted commercial documents.
-   Record every business transaction in the central books.
-   Keep payment method separate from tax classification.
-   Do not automatically classify cash sales or documents labelled
    "kacha bill" as non-taxable.
-   Restrict tax configuration changes to authorised users.
-   Store the IRN, acknowledgement number, acknowledgement date, and QR
    code of each e-invoice, credit note, and debit note. Show the IRN
    and QR code on the PDF. In the MVP, users enter these values
    manually from the government portal.
-   Store the e-way bill number and validity date on the truck trip and
    the delivery. In the MVP, users enter these values manually.
-   After the IRN cancellation time limit, do not permit cancellation of
    an invoice. Permit only a credit note or a debit note.
-   Support applicable statutory reports and future integration
    requirements, subject to professional GST review.

The final tax rules, document types, and statutory workflows must be
validated by the company's GST practitioner or chartered accountant
before production use.

### 4.10 Commission and Basic Payroll

-   Support commission based on actual delivered quantity.
-   Support per-brick, per-piece, per-CBM, or other configured bases.
-   Support more than one commission recipient on an order or delivery.
-   Support both rate-difference commission and separately defined
    commission rates.
-   Track earned, payable, paid, outstanding, and reversed commission.
-   Include basic salary records, salary advances, deductions, bonuses,
    and salary payments if confirmed in the final payroll requirements.
-   Keep commission and salary separate from inventory cost unless an
    approved accounting policy requires otherwise.
-   Post commission as a company operating expense. Do not include it
    in order-level or delivery-level profit.

### 4.11 Approvals, Permissions, and Audit Trail

-   Owner/director approval for transactions before posting.
-   Employees can have restricted access to print or generate approved
    delivery slips, receipts, and vouchers.
-   Accountants or managers can enter transactions only within assigned
    permissions.
-   Support pending, approved, rejected, and returned-for-correction
    statuses.
-   Allow the director to approve multiple documents in one action. The
    system validates, posts, and audits each document separately. A
    failure of one document does not stop the others.
-   Record creator, approver, date/time, changes, and reasons.
-   Prevent silent deletion or alteration of posted transactions.
-   Require a controlled reversal or adjustment for posted records.
-   Warn about credit-limit or overdue exposure, but allow an authorised
    user to proceed with a recorded override where permitted.

### 4.12 Reports and Dashboard

The MVP must include:

-   Sales, purchases, expenses, receipts, and payments.
-   Customer and supplier statements with running balances.
-   Site-wise and consolidated party statements.
-   Receivable and payable ageing.
-   Stock by product, mark, quality, brand, dimension, location, and
    consignment.
-   Truck-wise purchase, delivery, cost, shortage, and profit.
-   Order-wise and delivery-wise profitability. Commission is not part
    of this profit.
-   Customer, supplier, product, quality, and site profitability.
-   Transporter and labour cost reports.
-   Commission and salary reports.
-   Cash and bank reports.
-   GST and other document registers.
-   Profit and loss, balance sheet, and trial balance.
-   Drill-down from dashboard figures to the source transaction.
-   PDF and spreadsheet export.

The director dashboard should be configurable. Users with permission
should be able to add, remove, rearrange, and filter widgets.

### 4.13 Documents and Notifications

-   Branded quotations, purchase orders, GRNs, invoices, delivery slips,
    receipts, payment vouchers, expense vouchers, and pickup receipts.
-   Configurable document series by financial year and document type.
-   Unique numbering under concurrent use.
-   Never reuse a cancelled document number.
-   PDF download and print layouts.
-   Customer and company copies where required.
-   Preview and approval before WhatsApp or SMS messages are sent.
-   Allow the authorised user to edit, send, or skip each message.
-   Keep sent, failed, pending, and skipped notification history.

### 4.14 Data Migration

-   Import approved opening balances, party masters, stock, and
    transaction history from existing Excel or accounting records.
-   Validate imported data before posting.
-   Provide import error reports and duplicate checks.
-   Reconcile opening stock and party balances against signed-off source
    records.
-   Preserve source references for migrated records.

## 5. Non-Functional Requirements

-   Web-based cloud application.
-   Responsive use on desktop, laptop, Android, and iPhone browsers.
-   Secure multi-user login.
-   Role-based access control.
-   Reliable central database.
-   Automated backup and tested restore process.
-   Audit logs for financial and stock changes.
-   Duplicate-submit protection and safe retry handling.
-   Autosave or draft recovery where appropriate.
-   Offline use is not required. Users have reliable mobile internet.
-   Performance suitable for the expected business volume.
-   Export of company data in usable formats.
-   Documented APIs and integration points where required.
-   Product Owner ownership of the source code, database schema,
    documentation, and project IP.
-   BricksPrime ownership of its business data, with a complete export
    in usable formats.

## 6. MVP Acceptance Criteria

The MVP is ready for launch only when the company can complete and
verify the following end-to-end scenarios.

### Scenario A --- Brick Purchase and Direct Delivery

1.  Create a purchase order for a defined brick mark and quality.
2.  Record the supplier, rate, transporter, truck, and dispatched
    quantity.
3.  Record freight and labour costs.
4.  Record declared, physically received, and accepted quantities.
5.  Reconcile any shortage or damage.
6.  Approve the receipt and post the correct stock/accounting entries.
7.  Allocate the goods to one or more customer deliveries.
8.  Generate a separate delivery document and bill for each delivery.
9.  Calculate the correct weighted-average cost and delivery-level
    profit.
10. Record customer payments and outstanding balances.
11. Reconcile the truck quantity and stock balance.

### Scenario B --- Stock Purchase and Later Pickup Sale

1.  Receive and approve stock into a selected yard.
2.  Verify stock by mark, quality, and location.
3.  Create a later stock delivery using a pickup vehicle.
4.  Apply pickup cost only to the quantity actually delivered.
5.  Generate the delivery document and invoice.
6.  Update stock, party ledger, and profitability reports.

### Scenario C --- AAC Blocks and BJM

1.  Purchase AAC blocks by brand and dimensions.
2.  Record quantities in pieces and CBM without duplicate stock.
3.  Record whether freight and labour are included or separate.
4.  Receive and verify the goods.
5.  Sell multiple AAC sizes under the permitted truck loading rule.
6.  Record BJM on the same truck or as an independent sale.
7.  Verify stock conversion, cost, billing, and profit.

### Scenario D --- Payments and Accounting

1.  Record an advance before delivery.
2.  Record a partial payment after delivery.
3.  Allocate one receipt across multiple invoices or sites.
4.  Record a director-paid company expense.
5.  Record a supplier payment and allocate it to bills.
6.  Verify cash/bank balances, party ledgers, outstanding balances, and
    financial reports.

### Scenario E --- Approval and Audit

1.  An employee creates a permitted draft.
2.  The draft appears in the director's approval queue.
3.  The director approves, rejects, or returns it.
4.  Approved transactions post once to the correct records.
5.  Rejected or returned transactions do not post.
6.  Every change and approval is visible in the audit trail.
7.  A posted transaction cannot be silently deleted or edited.

### Launch Gate

The ERP must not go live until:

-   All critical acceptance tests pass.
-   Opening stock and party balances are reconciled and signed off.
-   GST and accounting treatment is reviewed by the company's
    professional adviser.
-   User roles and approval permissions are tested.
-   Backup restoration is tested.
-   Document numbering and concurrent-user controls are tested.
-   Staff training and operating instructions are complete.
-   The software licence for BricksPrime is signed.
-   BricksPrime user credentials, the data export function, and user
    documentation are handed over to BricksPrime.
-   The hosting and support agreement is signed.

## 7. Excluded from the Initial MVP

These features can be considered after the core ERP is stable:

-   Advanced HR and recruitment.
-   AI assistant, unless a secure and suitable option is available at no
    material additional cost.
-   Predictive analytics and automated forecasting.
-   Advanced CRM and marketing automation.
-   Automated supplier scoring.
-   Native Android and iOS applications.
-   Advanced barcode or RFID workflows.
-   Automated WhatsApp reminders without user approval.
-   Direct API integration with the GST e-invoice and e-way bill portals
    (through a GST Suvidha Provider). The MVP keeps manual fields
    (section 4.9).
-   Advanced budgeting and incentive planning.

Basic payroll and commission requirements must be confirmed before the
MVP scope is frozen.

## 8. Recommended Delivery Sequence

The company has selected a complete core ERP before launch. The sequence
below is a build and test sequence, not a partial-production launch
plan.

1.  **Foundation:** company setup, users, roles, master data, numbering,
    audit, and approval framework.
2.  **Purchasing and inventory:** purchase orders, truck receiving, GRN,
    costs, weighted-average stock, transfers, and reconciliation.
3.  **Sales and logistics:** quotations, orders, truck loads, multi-site
    deliveries, delivery receipts, invoices, and commissions.
4.  **Accounting and GST:** party ledgers, payments, expenses,
    cash/bank, accounting reports, and reviewed tax workflows.
5.  **Reports and documents:** dashboards, statements, branded PDFs,
    notifications, and exports.
6.  **Migration and launch preparation:** data cleanup, import,
    reconciliation, user training, acceptance testing, backup/restore
    testing, and sign-off.

No live cutover should occur until the complete core workflow passes the
launch gate.

## 9. Key Risks and Controls

  -----------------------------------------------------------------------
  Risk                                Required control
  ----------------------------------- -----------------------------------
  Truck quantities do not reconcile   Dispatch-to-receipt-to-delivery
                                      reconciliation

  Incorrect cost or profit            Consignment traceability and
                                      weighted-average costing

  Duplicate stock in pieces and CBM   One stock quantity with controlled
                                      unit conversion

  GST misclassification               Separate payment and tax
                                      dimensions; professional tax review

  Unapproved transactions affect      Approval before posting
  accounts                            

  Posted records are changed without  Audit trail and controlled
  evidence                            reversals

  Duplicate document numbers          Central, atomic number allocation

  Incorrect opening balances          Import validation and signed
                                      reconciliation

  Vendor dependency                   Licence terms, support agreement,
                                      data export, and source code
                                      escrow if agreed in the contract

  Data loss                           Automated backups and tested
                                      restoration
  -----------------------------------------------------------------------

## 10. Project Governance and Ownership

-   The Product Owner (Prashant Soni) owns the source code,
    database schema, documentation, and all project intellectual
    property (IP).
-   BricksPrime Khushi Pvt Ltd receives a licence to use the software
    for its business. The contract defines the licence terms: scope of
    use, duration, fees, transfer, and termination.
-   BricksPrime Khushi Pvt Ltd owns its business data. It can export all
    of its data in usable formats at any time.
-   The contract must define deliverables, milestones, acceptance tests,
    payment conditions, warranty, maintenance, security
    responsibilities, and the licence.
-   Include an initial maintenance and bug-fix period.
-   Define optional paid support after the included period.
-   Do not impose a compulsory long-term maintenance subscription.
-   Provide user documentation and staff training.
-   The contract must define the protection for BricksPrime if support
    stops, for example source code escrow or a right to appoint another
    service provider under the licence.
-   A lawyer checked the ownership and licence terms (8 December 2026).

## 11. Open Decisions Before the PRD Is Frozen

The following items require confirmation or professional review:

1.  Final development budget and delivery milestones.
2.  Final accounting engine and architecture choice.
3.  Exact GST document and tax-treatment rules for each transaction
    category.
4.  Final basic payroll scope.
5.  Migration source files, opening date, and historical-data depth.
6.  Approval limits and delegated authority by user role.
7.  Backup retention, recovery objectives, and hosting region.
8.  WhatsApp/SMS provider and operating cost.
9.  Final list of reports and statutory outputs.
10. Final acceptance-test data and authorised sign-off persons.
11. Standard weight per unit of each product variant (for truck cost
    allocation).
12. Normal loss tolerance for each product (for claims).
13. Maximum age of a back-dated entry without director approval.
14. Expected number of approvals each day.
15. CA confirmation of the costing method (consignment cost for direct
    deliveries, weighted average for yard stock).
16. CA confirmation of e-invoice and e-way bill rules for each
    transaction type.
17. ~~Licence terms for BricksPrime in the development contract.~~
    Closed: a lawyer checked the terms (8 December 2026).

## 12. Status

**Decision recorded:** Option A --- Complete Core ERP Before Launch.

**Version 0.3:** Records decisions D1 to D10 from `open-decisions.md`,
which include the change of IP ownership to the Product Owner.

**Approval:** BricksPrime Khushi Pvt Ltd approved version 0.3 on 8
December 2026. A lawyer checked the ownership and licence terms.

**Important:** This document defines the MVP scope. It is not the final
approved PRD, technical architecture, GST opinion, or development
contract. Those documents must be completed and reviewed before
development begins.
