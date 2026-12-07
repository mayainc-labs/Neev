import { formatMoney } from "@/lib/format";
import { weightForAmount } from "@/lib/weight";

/** An amount whose weight is its value (fixed log scale, see lib/weight.ts). */
export function Amount({ value, className = "" }: { value: string; className?: string }) {
  return (
    <span
      className={`tabular-nums transition-[font-variation-settings,font-weight] duration-300 ${className}`}
      style={{ fontWeight: weightForAmount(value) }}
    >
      {formatMoney(value)}
    </span>
  );
}
