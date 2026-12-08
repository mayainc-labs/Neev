"use client";

import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { useCallback } from "react";

/**
 * The open document of a screen lives in the URL: `?id=12` for a document, `?new=1` for a new form.
 * So a link (from "Locked by GRN-…", "Waits for approval", or the approval queue) opens the panel.
 * This hook reads the URL, so the screen that uses it must be inside <Suspense>.
 */
export function useDocPanel() {
  const router = useRouter();
  const pathname = usePathname();
  const params = useSearchParams();
  const rawId = params.get("id");
  const id = rawId && /^\d+$/.test(rawId) ? Number(rawId) : null;
  const isNew = params.get("new") === "1";

  const go = useCallback(
    (query: string) => router.replace(query ? `${pathname}?${query}` : pathname, { scroll: false }),
    [router, pathname],
  );
  return {
    id,
    isNew,
    /** True when a panel (document or new form) is open. */
    open: id !== null || isNew,
    openDoc: useCallback((docId: number) => go(`id=${docId}`), [go]),
    openNew: useCallback(() => go("new=1"), [go]),
    close: useCallback(() => go(""), [go]),
  };
}
