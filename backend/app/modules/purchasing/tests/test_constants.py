from typing import get_args

from app.modules.purchasing import SUPPLIER_DOCUMENT_KINDS, SupplierDocumentKind


def test_supplier_document_kinds_match_the_literal() -> None:
    assert SUPPLIER_DOCUMENT_KINDS == get_args(SupplierDocumentKind)
    assert set(SUPPLIER_DOCUMENT_KINDS) == {"gst_invoice", "other_commercial_document", "none"}
