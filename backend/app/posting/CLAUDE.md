# Posting engine — invariants

These rules must never break. Run the `ledger-reviewer` agent after each change here.

1. This package is the **only** writer of `led_stock_movements`, `led_journal_entries`, and `led_journal_lines`.
2. Each journal entry balances: total debit = total credit. The engine checks this, and the database checks it again with a deferred constraint trigger.
3. A journal line has a debit or a credit, never both, never negative.
4. Posted rows are never updated or deleted. A reversal is a new batch with opposite signs that links to the original document.
5. One batch is written in one database transaction. If one part fails, nothing is written.
6. Amounts are `Decimal` rounded with `app.core.money`. No `float`.
7. Every row links to its source document (`source_type`, `source_id`).
8. This package must not import from `app.modules` (import-linter layer rule). Modules call the engine.
