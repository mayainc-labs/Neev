// Helpers for document lists. The list endpoints take one status and no search text, so a screen
// loads up to 500 rows (limit=500) and groups and searches on the client. This is for convenience
// only: the API decides what a user may see and do.

/** The three groups of a document list: Open (work to do), Done, and All. */
export type DocGroup = "open" | "done" | "all";

export const DOC_GROUP_TABS: { id: DocGroup; label: string }[] = [
  { id: "open", label: "Open" },
  { id: "done", label: "Done" },
  { id: "all", label: "All" },
];

const OPEN = new Set(["draft", "returned", "pending"]);
const DONE = new Set(["approved", "confirmed", "closed"]);

/** Open: draft, returned, pending. Done: approved, confirmed, closed. All: every status. */
export function inGroup(status: string, group: DocGroup): boolean {
  if (group === "all") return true;
  return group === "open" ? OPEN.has(status) : DONE.has(status);
}

/** True when every word of the query is in the text (case does not matter). An empty query matches. */
export function matchesSearch(query: string, ...texts: (string | number | null | undefined)[]): boolean {
  const words = query.toLowerCase().split(/\s+/).filter(Boolean);
  if (words.length === 0) return true;
  const hay = texts.join(" ").toLowerCase();
  return words.every((w) => hay.includes(w));
}

/** The number of rows in each group, for the tab counts. */
export function groupCounts<T extends { status: string }>(rows: T[]): Record<DocGroup, number> {
  return {
    open: rows.filter((r) => inGroup(r.status, "open")).length,
    done: rows.filter((r) => inGroup(r.status, "done")).length,
    all: rows.length,
  };
}
