const LABEL: Record<string, string> = {
  draft: "Draft",
  pending: "Pending",
  returned: "Returned",
  rejected: "Rejected",
  approved: "Approved",
  confirmed: "Confirmed",
  closed: "Closed",
  cancelled: "Cancelled",
  open: "Open",
  locked: "Locked",
  partly_written_off: "Partly written off",
  written_off: "Written off",
  settled: "Settled",
};

const INK = "border-ink text-ink";
const MUTED = "border-muted text-muted";
const TONE: Record<string, string> = {
  draft: MUTED,
  pending: INK,
  returned: "border-caution text-caution",
  rejected: "border-critical text-critical",
  approved: INK,
  confirmed: "border-ink bg-ink text-white",
  closed: MUTED,
  cancelled: `${MUTED} line-through`,
  open: INK,
  locked: MUTED,
  partly_written_off: "border-caution text-caution",
  written_off: MUTED,
  settled: "border-done text-done",
};

/**
 * The status of a purchasing, logistics, or inventory document, keyed by the API status string.
 * A boxed word, same shape as the approvals StatusMark (which stays as it is, for the queue).
 * An unknown status shows as its raw text, so a new API status never breaks a screen.
 */
export function DocStatusMark({ status }: { status: string }) {
  return (
    <span
      className={`inline-flex h-6 items-center rounded-xs border px-2 text-xs font-[700] whitespace-nowrap ${
        TONE[status] ?? MUTED
      }`}
    >
      {LABEL[status] ?? status}
    </span>
  );
}
