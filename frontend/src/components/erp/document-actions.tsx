import type { ReactNode } from "react";

/**
 * The action row at the bottom of a detail panel. On a phone it sticks to the bottom of the panel,
 * so Submit and Cancel are always in reach of the thumb. From 768px it is a plain row.
 * Put one primary button in it (DESIGN.md: one primary button in each action group).
 */
export function DocumentActions({ children }: { children: ReactNode }) {
  return (
    <div className="-mx-5 -mb-5 mt-6 flex flex-wrap items-center gap-2 border-t border-rule bg-leaf px-5 py-3 max-md:sticky max-md:bottom-0 max-md:z-10 md:mx-0 md:mb-0 md:px-0">
      {children}
    </div>
  );
}
