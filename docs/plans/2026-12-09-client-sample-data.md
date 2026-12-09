# Client sample data plan

## Goal and scope

Create a repeatable data script for a fictional BricksPrime demonstration. Use the business terms and document flows in `docs/requirements/mvp-scope-v0.3.md` and `docs/domain/glossary.md`.

The data must tell one consistent business story. Parties, products, sites, trucks, orders, receipts, bills, claims, transfers, stock, and approvals must refer to the same events. The script must use the application services so that validation and posting rules apply.

## Data source

Create fictional data for BricksPrime. Use a 90 day period that ends on the selected reference date. Include plausible busy and quiet weeks, partial deliveries, supplier delays, loss claims, rate changes, returns for correction, and pending approvals. Label the data as sample data.

Use a fixed reference date and fixed input records. This makes each run repeatable. Record the counts in the command result. Use the current `seed-showcase` script as the service and data pattern.

Target at least 12 suppliers and transporters, 20 customers and sites, 3 yards, 8 product variants, 35 purchase orders, 28 trips, 24 receipts, 18 supplier bills, 6 claims, 8 transfers, and 5 adjustments. Make document numbers, dates, quantities, and rates consistent across each chain.

## Tables and migrations

Use the current ERP tables in the database from `backend/.env`. The user confirmed this database as the staging target. It uses `APP_ENV=local`. Do not add a table or migration. Preserve the current Clerk user, name, and director role. Stop before a write if the target database already has company or transaction data. Do not remove existing data.

## Endpoints and schemas

Add a `seed-bricksprime <director-email> --date YYYY-MM-DD` command to `backend/app/cli.py`. Put the data script in `backend/app/devtools/`. Use the current service inputs and schemas. Do not add an API endpoint. Require `APP_ENV=local` and `PROVISIONAL_POSTING_ENABLED=true`.

## Posting rules

Use `docs/domain/posting-rules.md` and the current approval handlers. Do not write ledger tables from the script. Use `Decimal` for quantities and money. Include stock and journal checks in the run report.

## Screens

Add no screen. The data must appear in the current approval queue, parties, catalog, purchasing, logistics, inventory, and settings screens. The dashboard has no data view yet. Leave modules that are not built without sample transactions.

## Tests and checks

Test a full run in a transaction that rolls back. Check references, dates, quantities, totals, stock balances, and the approval queue. Test a second run to confirm that it refuses a database with business data. Run `make check`.

## Open questions

No open questions remain. The user selected fictional BricksPrime data and the database in `backend/.env`.
