import { AlertTriangle, Inbox, RotateCw } from "lucide-react";
import type { ReactNode } from "react";

import { Button } from "@/components/ui/button";

export type Column<T> = { label: string; cell: (row: T) => ReactNode; className?: string };

/** A dense list (DESIGN.md: rows 52px, hairline rules, mono column labels). */
export function DataTable<T>({
  columns,
  rows,
  rowKey,
  state = "ready",
  onRetry,
  empty,
  emptyAction,
  emptyHint,
  onRowClick,
  activeKey,
  caption,
}: {
  columns: Column<T>[];
  rows: T[];
  rowKey: (row: T) => string | number;
  state?: "ready" | "loading" | "error";
  onRetry?: () => void;
  empty: string;
  /** A primary action below the empty message. Give it only when the list has no records at all. */
  emptyAction?: ReactNode;
  /** One sentence under the empty message that teaches a new user what the record is. */
  emptyHint?: string;
  onRowClick?: (row: T) => void;
  activeKey?: string | number | null;
  caption: string;
}) {
  if (state === "loading") {
    return (
      <div aria-busy="true" aria-label={`Loading ${caption}`} className="flex flex-col">
        {Array.from({ length: 6 }, (_, i) => (
          <div key={i} className="flex h-[52px] items-center gap-6 border-b border-rule-soft px-2.5">
            <span className="h-3 w-40 bg-rule-soft" />
            <span className="h-3 w-28 bg-rule-soft" />
            <span className="ml-auto h-3 w-20 bg-rule-soft" />
          </div>
        ))}
      </div>
    );
  }
  if (state === "error") {
    return (
      <div role="alert" className="flex flex-col items-center gap-3 py-16 text-center">
        <AlertTriangle className="size-6 text-critical" aria-hidden />
        <p className="font-[650]">The {caption} did not load.</p>
        {onRetry && (
          <Button onClick={onRetry}>
            <RotateCw className="size-4" aria-hidden /> Try again
          </Button>
        )}
      </div>
    );
  }
  if (rows.length === 0) {
    return (
      <div className="flex flex-col items-center gap-2 py-16 text-center">
        <Inbox className="size-6 text-muted" aria-hidden />
        <p className="font-[650]">{empty}</p>
        {emptyHint ? <p className="max-w-md text-sm text-muted">{emptyHint}</p> : null}
        {emptyAction ? <div className="mt-2">{emptyAction}</div> : null}
      </div>
    );
  }
  return (
    <table className="w-full border-collapse text-sm">
      <caption className="sr-only">{caption}</caption>
      <thead>
        <tr className="border-b border-ink">
          {columns.map((c) => (
            <th
              key={c.label}
              scope="col"
              className={`label-mono h-9 px-2.5 text-left font-[500] text-muted ${c.className ?? ""}`}
            >
              {c.label}
            </th>
          ))}
        </tr>
      </thead>
      <tbody>
        {rows.map((row) => {
          const key = rowKey(row);
          const active = activeKey === key;
          return (
            <tr
              key={key}
              onClick={onRowClick ? () => onRowClick(row) : undefined}
              className={`h-[52px] border-b border-rule-soft transition-colors ${
                onRowClick ? "cursor-pointer hover:bg-leaf" : ""
              } ${active ? "bg-leaf outline outline-1 -outline-offset-1 outline-ink" : ""}`}
            >
              {columns.map((c, i) => (
                <td key={c.label} className={`px-2.5 ${c.className ?? ""}`}>
                  {i === 0 && onRowClick ? (
                    <button
                      type="button"
                      onClick={(e) => {
                        e.stopPropagation();
                        onRowClick(row);
                      }}
                      className="text-left font-[650] hover:underline"
                    >
                      {c.cell(row)}
                    </button>
                  ) : (
                    c.cell(row)
                  )}
                </td>
              ))}
            </tr>
          );
        })}
      </tbody>
    </table>
  );
}
