import type { InputHTMLAttributes, ReactNode, SelectHTMLAttributes, TextareaHTMLAttributes } from "react";
import { useId } from "react";

const control =
  "w-full rounded-sm border bg-leaf px-3 py-2 text-sm text-ink placeholder:text-faint disabled:opacity-45";

/** A labelled control. The label is a mono label (DESIGN.md: Inputs / Fields). An error turns the border red. */
export function Field({
  label,
  error,
  hint,
  children,
  className = "",
}: {
  label: string;
  error?: string;
  hint?: string;
  children: (props: {
    id: string;
    "aria-invalid"?: boolean;
    "aria-describedby"?: string;
    className: string;
  }) => ReactNode;
  className?: string;
}) {
  const id = useId();
  const noteId = `${id}-note`;
  return (
    <div className={`flex flex-col gap-1.5 ${className}`}>
      <label htmlFor={id} className="label-mono text-muted">
        {label}
      </label>
      {children({
        id,
        "aria-invalid": error ? true : undefined,
        "aria-describedby": error || hint ? noteId : undefined,
        className: `${control} ${error ? "border-critical" : "border-ink-2"}`,
      })}
      {error ? (
        <p id={noteId} className="text-[13px] text-critical">
          {error}
        </p>
      ) : hint ? (
        <p id={noteId} className="text-[13px] text-muted">
          {hint}
        </p>
      ) : null}
    </div>
  );
}

export function TextInput(props: InputHTMLAttributes<HTMLInputElement>) {
  return <input {...props} />;
}

export function TextArea(props: TextareaHTMLAttributes<HTMLTextAreaElement>) {
  return <textarea rows={3} {...props} />;
}

export function SelectInput(props: SelectHTMLAttributes<HTMLSelectElement>) {
  return <select {...props} />;
}

/** A small select for filters (32px, hairline). */
export function FilterSelect({
  label,
  className = "",
  ...props
}: SelectHTMLAttributes<HTMLSelectElement> & { label: string }) {
  return (
    <label className="flex items-center gap-2 text-[13px] text-ink-2">
      <span className="sr-only">{label}</span>
      <select
        {...props}
        className={`h-8 rounded-sm border border-rule bg-leaf px-2 text-[13px] ${className}`}
      />
    </label>
  );
}
