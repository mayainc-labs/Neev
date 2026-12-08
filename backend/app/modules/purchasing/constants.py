"""Fixed value lists for purchasing."""

from typing import Literal, get_args

# A GRN is never a replacement for a legally required supplier invoice (scope 4.3).
# "other_commercial_document" is a kacha bill. It is not automatically non-taxable (glossary).
SupplierDocumentKind = Literal["gst_invoice", "other_commercial_document", "none"]
SUPPLIER_DOCUMENT_KINDS: tuple[str, ...] = get_args(SupplierDocumentKind)

# Status of a purchase order. `pending` means it waits in the approval queue.
OrderStatus = Literal["draft", "pending", "returned", "rejected", "approved", "confirmed", "closed", "cancelled"]
ORDER_STATUSES: tuple[str, ...] = get_args(OrderStatus)

DestinationKind = Literal["yard", "direct_delivery"]
DESTINATION_KINDS: tuple[str, ...] = get_args(DestinationKind)

# For an AAC line: is a cost part of the rate (included) or billed apart (separate)?
Inclusion = Literal["included", "separate", "not_applicable"]
INCLUSIONS: tuple[str, ...] = get_args(Inclusion)

ReceiptStatus = Literal["draft", "pending", "returned", "rejected", "approved", "cancelled"]
RECEIPT_STATUSES: tuple[str, ...] = get_args(ReceiptStatus)

ClaimParty = Literal["supplier", "transporter"]
CLAIM_PARTIES: tuple[str, ...] = get_args(ClaimParty)

ClaimStatus = Literal["open", "partly_written_off", "written_off", "settled"]
CLAIM_STATUSES: tuple[str, ...] = get_args(ClaimStatus)

# A cost of one receipt line has the same kinds as a trip charge.
CostKind = Literal["freight", "trip_charge", "unloading_labour", "other"]

WriteOffStatus = Literal["pending", "approved", "rejected", "returned"]

BillStatus = Literal["draft", "pending", "returned", "rejected", "approved", "cancelled"]
BILL_STATUSES: tuple[str, ...] = get_args(BillStatus)

# A bill is always a document of the supplier. `none` is for a receipt only.
BillDocumentKind = Literal["gst_invoice", "other_commercial_document"]

BillLineKind = Literal["goods", "charge"]

# How much of a receipt is billed by approved bills.
BillStatusOfReceipt = Literal["unbilled", "part_billed", "billed"]
