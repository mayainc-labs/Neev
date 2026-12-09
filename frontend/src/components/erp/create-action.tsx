import type { ReactNode } from "react";

/**
 * Where to show the create button of a list screen.
 * When the list has no records, the button goes in the centre with the empty message.
 * When the list has records, or a search or filter is active, the button goes in the page header.
 * A user who cannot create gets no button.
 */
export function createActionSlots({
  canCreate,
  noRecords,
  action,
}: {
  canCreate: boolean;
  /** True only when the list loaded, it is empty, and no search or filter is active. */
  noRecords: boolean;
  action: ReactNode;
}): { header: ReactNode; empty: ReactNode } {
  if (!canCreate) return { header: null, empty: null };
  return noRecords ? { header: null, empty: action } : { header: action, empty: null };
}
