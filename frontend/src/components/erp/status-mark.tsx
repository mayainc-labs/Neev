import type { DocumentStatus } from "@/features/approvals/types";

const LABEL: Record<DocumentStatus, string> = {
  pending_approval: "Pending",
  returned: "Returned",
  rejected: "Rejected",
  approved: "Approved",
  posted: "Posted",
  reversed: "Reversed",
};

const TONE: Record<DocumentStatus, string> = {
  pending_approval: "border-ink text-ink",
  returned: "border-caution text-caution",
  rejected: "border-critical text-critical",
  approved: "border-ink text-ink",
  posted: "border-ink bg-ink text-white",
  reversed: "border-muted text-muted line-through",
};

/** Status is a hairline-boxed word, never a colour alone. */
export function StatusMark({ status, flag }: { status: DocumentStatus; flag?: string }) {
  if (flag && status === "pending_approval") {
    return (
      <span className="inline-flex h-6 items-center rounded-xs border whitespace-nowrap border-critical px-2 text-xs font-[700] text-critical">
        {flag}
      </span>
    );
  }
  return (
    <span
      className={`inline-flex h-6 items-center rounded-xs border whitespace-nowrap px-2 text-xs font-[700] ${TONE[status]}`}
    >
      {LABEL[status]}
    </span>
  );
}

/** A boxed word for master data: a kind, or "Inactive" (muted). Same shape as the status mark. */
export function WordMark({ children, muted = false }: { children: React.ReactNode; muted?: boolean }) {
  return (
    <span
      className={`inline-flex h-6 items-center rounded-xs border whitespace-nowrap px-2 text-xs font-[700] ${
        muted ? "border-muted text-muted" : "border-ink text-ink"
      }`}
    >
      {children}
    </span>
  );
}
