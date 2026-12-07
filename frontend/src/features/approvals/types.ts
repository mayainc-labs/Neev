// Shapes follow the planned API: money and quantities arrive as decimal strings.

export type DocumentStatus =
  "pending_approval" | "returned" | "rejected" | "approved" | "posted" | "reversed";

export type DocumentType = "goods_receipt" | "sales_invoice" | "delivery" | "payment" | "receipt" | "expense";

export type DocumentLine = { label: string; amount: string };

export type PendingDocument = {
  id: string;
  number: string;
  type: DocumentType;
  typeNote: string;
  party: string;
  partyNote: string;
  amount: string;
  submittedBy: string;
  waitingHours: number;
  status: DocumentStatus;
  /** A problem that blocks approval until it is decided, for example a shortage claim. */
  flag?: string;
  facts: { label: string; value: string }[];
  lines: DocumentLine[];
  unitCost?: { label: string; value: string };
  returnReason?: string;
};

export const TYPE_LABEL: Record<DocumentType, string> = {
  goods_receipt: "Goods receipts",
  sales_invoice: "Invoices",
  delivery: "Deliveries",
  payment: "Payments",
  receipt: "Receipts",
  expense: "Expenses",
};
