"""Fixed value lists for purchasing."""

from typing import Literal, get_args

# A GRN is never a replacement for a legally required supplier invoice (scope 4.3).
# "other_commercial_document" is a kacha bill. It is not automatically non-taxable (glossary).
SupplierDocumentKind = Literal["gst_invoice", "other_commercial_document", "none"]
SUPPLIER_DOCUMENT_KINDS: tuple[str, ...] = get_args(SupplierDocumentKind)
