import { X } from "lucide-react";

export type NoticeTone = "done" | "partial" | "error";

const tones: Record<NoticeTone, string> = {
  done: "border-done text-done",
  partial: "border-caution bg-caution-tint text-caution",
  error: "border-critical bg-critical-tint text-critical",
};

/** A result message (DESIGN.md: Notices). */
export function Notice({
  tone,
  children,
  onClose,
}: {
  tone: NoticeTone;
  children: React.ReactNode;
  onClose?: () => void;
}) {
  return (
    <div
      role={tone === "error" ? "alert" : "status"}
      className={`flex items-start justify-between gap-3 rounded-sm border px-4 py-3 text-sm ${tones[tone]}`}
    >
      <span className="font-[550]">{children}</span>
      {onClose && (
        <button aria-label="Close message" onClick={onClose} className="shrink-0">
          <X className="size-4" />
        </button>
      )}
    </div>
  );
}
