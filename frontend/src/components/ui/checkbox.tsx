import type { ComponentProps } from "react";

/** Native checkbox in the world's palette: square, ink border, accent when checked. */
export function Checkbox(props: Omit<ComponentProps<"input">, "type">) {
  return (
    <input
      type="checkbox"
      className="erp-check size-4 shrink-0 cursor-pointer appearance-none rounded-xs border border-ink-2 bg-leaf bg-center bg-no-repeat checked:border-accent checked:bg-accent indeterminate:border-accent indeterminate:bg-accent disabled:cursor-not-allowed disabled:opacity-45"
      {...props}
    />
  );
}
