"""Purchase orders, supplier confirmation, GRN, landed costs, claims, supplier bills. Prefix: pur_"""

from app.modules.purchasing import bills as bills  # registers the supplier bill type and handler
from app.modules.purchasing import claims as claims  # registers the write-off type and handler
from app.modules.purchasing import permissions as permissions
from app.modules.purchasing import receipts as receipts  # registers the receipt type, handler, and trip guard
from app.modules.purchasing.constants import SUPPLIER_DOCUMENT_KINDS, SupplierDocumentKind
from app.modules.purchasing.models import PurchaseOrder, PurchaseOrderLine

__all__ = ["SUPPLIER_DOCUMENT_KINDS", "PurchaseOrder", "PurchaseOrderLine", "SupplierDocumentKind", "permissions"]
