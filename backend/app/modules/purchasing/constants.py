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
