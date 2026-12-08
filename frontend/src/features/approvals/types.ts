// Shapes follow the planned API: money and quantities arrive as decimal strings.

export type DocumentStatus =
  "pending_approval" | "returned" | "rejected" | "approved" | "posted" | "reversed";

/** A document type code from the API, for example "goods_receipt". */
export type DocumentType = string;

export type DocumentLine = { label: string; amount: string };

export type PendingDocument = {
  id: string;
  number: string;
  /** The id of the document in its own module. With `type`, it makes the link to the document. */
  documentId?: number;
  type: DocumentType;
  typeNote: string;
  /** The plural label of the type, for the tabs. */
  typeLabel?: string;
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

export const TYPE_LABEL: Record<string, string> = {
  goods_receipt: "Goods receipts",
  sales_invoice: "Invoices",
  delivery: "Deliveries",
  payment: "Payments",
  receipt: "Receipts",
  expense: "Expenses",
};

/** What the queue reports after an approval: the documents that posted and the ones that failed. */
export type ApproveResult = { posted: string[]; failed: { id: string; number: string; message: string }[] };

/** The API calls of the queue. Without them the queue changes only its local state (design preview). */
export type QueueActions = {
  approve: (ids: string[], overrideReason?: string) => Promise<ApproveResult>;
  decide: (id: string, decision: "return" | "reject", reason: string) => Promise<void>;
};
