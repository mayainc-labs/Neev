import type { Metadata } from "next";
import { Suspense } from "react";

import { PageSkeleton } from "@/components/erp/skeleton";
import { AdjustmentsScreen } from "@/features/inventory/adjustments-screen";

export const metadata: Metadata = { title: "Adjustments · Neev" };

export default function AdjustmentsPage() {
  // The screen reads the URL (?id, ?new), so it sits in Suspense.
  return (
    <Suspense fallback={<PageSkeleton />}>
      <AdjustmentsScreen />
    </Suspense>
  );
}
