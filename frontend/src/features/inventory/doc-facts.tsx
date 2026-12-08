import type { ReactNode } from "react";

/** One fact of a document panel: a mono label and a value. `wide` takes the full row. */
export function Fact({ label, wide, children }: { label: string; wide?: boolean; children: ReactNode }) {
  return (
    <div className={wide ? "col-span-2" : ""}>
      <dt className="label-mono text-muted">{label}</dt>
      <dd className="mt-0.5">{children}</dd>
    </div>
  );
}

/** The reason that an approver gave when a document came back. */
export function ReturnedNote({ reason }: { reason: string }) {
  return (
    <p className="rounded-sm border border-caution bg-caution-tint px-3 py-2 text-sm text-caution">
      <b className="font-[700]">Returned:</b> {reason}
    </p>
  );
}
