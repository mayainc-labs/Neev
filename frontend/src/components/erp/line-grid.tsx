"use client";

import { Plus, X } from "lucide-react";
import type { CSSProperties, ReactNode } from "react";

import { Button } from "@/components/ui/button";

export type LineColumn<T> = {
  key: string;
  label: string;
  /** The cell: usually an input. `index` is the row number from 0. Return null for an empty cell. */
  cell: (row: T, index: number) => ReactNode;
  /** The column width from 768px, as a CSS grid track. Default "minmax(0, 1fr)". */
  width?: string;
};

/** The id of a row, so a screen can scroll to a line that the API refused. */
export function lineId(prefix: string, index: number): string {
  return `${prefix}-${index}`;
}

/** Scroll to a line of a LineGrid, and move the focus to its first control. */
export function scrollToLine(prefix: string, index: number): void {
  const el = document.getElementById(lineId(prefix, index));
  if (!el) return;
  el.scrollIntoView({ block: "center", behavior: "smooth" });
  el.querySelector<HTMLElement>("input, select, textarea, button")?.focus({ preventScroll: true });
}

/**
 * Editable lines of a document. From 768px it is a dense table (one row for each line).
 * Below 768px each line is a stacked block, with its labels above the controls and 44px targets.
 * The caller gives the columns. The grid has no business rules: it does not add, check, or limit.
 *
 * - `rowError(index)` shows a message under a line (an API refusal for that line).
 * - `onRemove` shows a remove button on each line; `onAdd` shows the add button.
 */
export function LineGrid<T>({
  label,
  rows,
  rowKey,
  columns,
  onAdd,
  addLabel = "Add line",
  onRemove,
  rowError,
  empty = "No lines yet.",
  idPrefix = "line",
}: {
  label: string;
  rows: T[];
  rowKey: (row: T, index: number) => string | number;
  columns: LineColumn<T>[];
  onAdd?: () => void;
  addLabel?: string;
  onRemove?: (index: number) => void;
  rowError?: (index: number) => string | undefined;
  empty?: string;
  idPrefix?: string;
}) {
  const tracks = columns.map((c) => c.width ?? "minmax(0, 1fr)").join(" ");
  const template = onRemove ? `${tracks} 44px` : tracks;
  return (
    <section
      aria-label={label}
      className="flex flex-col gap-2"
      style={{ "--line-cols": template } as CSSProperties}
    >
      <h3 className="label-mono text-muted">{label}</h3>
      <div
        className="hidden border-b border-ink md:grid md:grid-cols-[var(--line-cols)] md:gap-x-2"
        aria-hidden
      >
        {columns.map((c) => (
          <span key={c.key} className="label-mono h-8 text-muted">
            {c.label}
          </span>
        ))}
        {onRemove ? <span /> : null}
      </div>
      {rows.length === 0 ? <p className="py-3 text-sm text-muted">{empty}</p> : null}
      <ul className="flex flex-col">
        {rows.map((row, i) => {
          const error = rowError?.(i);
          return (
            <li
              key={rowKey(row, i)}
              id={lineId(idPrefix, i)}
              className="border-b border-rule-soft py-3 max-md:flex max-md:flex-col max-md:gap-3 md:grid md:grid-cols-[var(--line-cols)] md:items-start md:gap-x-2"
            >
              {columns.map((c) => {
                const content = c.cell(row, i);
                // A cell that returns null is empty: it keeps its place in the table and is hidden on a phone.
                if (content === null) return <div key={c.key} className="max-md:hidden" />;
                return (
                  <div key={c.key} className="flex min-w-0 flex-col gap-1">
                    <span className="label-mono text-muted md:sr-only">{c.label}</span>
                    {content}
                  </div>
                );
              })}
              {onRemove ? (
                <button
                  type="button"
                  onClick={() => onRemove(i)}
                  aria-label={`Remove line ${i + 1}`}
                  className="flex h-11 w-11 items-center justify-center self-end rounded-sm border border-transparent text-ink-2 hover:border-rule hover:text-critical md:h-10 md:self-start"
                >
                  <X className="size-4" aria-hidden />
                </button>
              ) : null}
              {error ? (
                <p role="alert" className="text-[13px] font-[550] text-critical md:col-span-full">
                  Line {i + 1}: {error}
                </p>
              ) : null}
            </li>
          );
        })}
      </ul>
      {onAdd ? (
        <Button onClick={onAdd} className="max-md:h-11 self-start">
          <Plus className="size-4" aria-hidden /> {addLabel}
        </Button>
      ) : null}
    </section>
  );
}
