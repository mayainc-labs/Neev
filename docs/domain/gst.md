# GST Rules

**Status:** Empty. The company's CA must provide and approve these rules.

Do not write tax logic that is not in this file.

Known decisions:

- Payment method is separate from tax classification. Cash sales and "kacha bill" documents are not automatically non-taxable.
- E-invoice and e-way bill apply. The MVP stores IRN, acknowledgement, QR code, and e-way bill numbers manually (decision D5).
- After the IRN cancellation time limit, an invoice cannot be cancelled. Only a credit note or a debit note is permitted.
