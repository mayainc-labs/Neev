---
name: new-document-type
description: Add a transaction document type (for example GRN, delivery, invoice, voucher) with lifecycle, numbering, approval, audit, and PDF. Use when the scope needs a new business document.
---

# Add a document type

1. Read `docs/domain/document-lifecycle.md`.
2. The model uses the shared document base from `backend/app/modules/platform/` (status, number, approvals, audit).
3. Register a document series (prefix and financial year) for numbering.
4. Define the permissions: create, submit, approve, post, reverse, print.
5. Add the posting rule with the `posting-rule` skill.
6. Add the PDF template in `backend/app/modules/documents/templates/`.
7. Add screens: list, form (draft), detail with status actions.
8. Run `make check`.
