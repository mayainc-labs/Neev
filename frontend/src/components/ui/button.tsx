import type { ButtonHTMLAttributes } from "react";

type Variant = "primary" | "secondary" | "quiet" | "danger";

const styles: Record<Variant, string> = {
  primary: "bg-accent text-white border-accent hover:bg-accent-strong hover:border-accent-strong",
  secondary: "bg-leaf text-ink border-ink hover:bg-paper",
  quiet: "bg-transparent text-ink border-transparent hover:border-rule",
  danger: "bg-leaf text-critical border-critical hover:bg-critical-tint",
};

/** `pending` shows that the action runs: the button is busy and disabled, and `pendingLabel` replaces the text. */
export function Button({
  variant = "secondary",
  size = "md",
  className = "",
  pending = false,
  pendingLabel,
  children,
  disabled,
  ...props
}: ButtonHTMLAttributes<HTMLButtonElement> & {
  variant?: Variant;
  size?: "sm" | "md";
  pending?: boolean;
  pendingLabel?: string;
}) {
  const sz = size === "sm" ? "h-8 px-3 text-[13px]" : "h-10 px-4 text-sm";
  return (
    <button
      type="button"
      className={`inline-flex items-center justify-center gap-2 rounded-sm border font-[650] transition-colors duration-150 disabled:cursor-not-allowed disabled:opacity-45 ${sz} ${styles[variant]} ${className}`}
      aria-busy={pending || undefined}
      disabled={disabled || pending}
      {...props}
    >
      {pending && pendingLabel ? pendingLabel : children}
    </button>
  );
}
