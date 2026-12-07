---
name: posting-rule
description: Add or change how an approved BricksPrime document writes stock movements and journal entries. Use for any change in backend/app/posting/ or a module's posting.py.
---

# Add or change a posting rule

1. Find the rule in `docs/domain/posting-rules.md`. If it is not there, **stop** and ask the user. Do not invent accounting or GST treatment.
2. Write the rule in the module's `posting.py` as a function that returns a `PostingBatch` (stock movements + journal lines). It must not write to the database itself.
3. The posting engine (`backend/app/posting/engine.py`) writes the batch in one transaction.
4. Add tests:
   - The journal balances (debit = credit).
   - The stock quantity and value are correct.
   - A reversal returns stock and balances to the original values.
   - A property test with Hypothesis for amounts and quantities.
5. Run the `ledger-reviewer` agent on the change.
6. Run `make check`.
