/**
 * Where each approval document type opens, so the queue can link to the document.
 * A claim write-off has no entry: its document id is the write-off, and the claims screen opens by claim.
 */
const PATHS: Record<string, string> = {
  purchase_order: "/purchasing/orders",
  goods_receipt: "/purchasing/receipts",
  supplier_bill: "/purchasing/bills",
  stock_transfer: "/inventory/transfers",
  stock_adjustment: "/inventory/adjustments",
};

/** The link of a document, for example `/purchasing/orders?id=12`. Null when the type has no screen yet. */
export function documentHref(documentType: string, documentId: number): string | null {
  const path = PATHS[documentType];
  return path ? `${path}?id=${documentId}` : null;
}
