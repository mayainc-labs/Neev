import { formatWait, waitBarWidth, WAIT_MAX_HOURS } from "@/lib/weight";

/** Time waiting as an exact-length bar: 3 px per hour, capped at 48 h with an open end. */
export function WaitBar({ hours }: { hours: number }) {
  const capped = hours > WAIT_MAX_HOURS;
  return (
    <span className="inline-flex items-center gap-2 text-[13px] text-ink-2">
      <span className="flex items-center" aria-hidden>
        <span className="block h-1.5 bg-ink" style={{ width: Math.max(2, waitBarWidth(hours)) }} />
        {capped && <span className="ml-0.5 block h-1.5 w-1 bg-ink" />}
      </span>
      <span>{formatWait(hours)}</span>
    </span>
  );
}
