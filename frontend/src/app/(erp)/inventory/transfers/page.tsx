import type { Metadata } from "next";
import { Suspense } from "react";

import { PageSkeleton } from "@/components/erp/skeleton";
import { TransfersScreen } from "@/features/inventory/transfers-screen";

export const metadata: Metadata = { title: "Transfers · Neev" };

export default function TransfersPage() {
  // The screen reads the URL (?id, ?new), so it sits in Suspense.
  return (
    <Suspense fallback={<PageSkeleton />}>
      <TransfersScreen />
    </Suspense>
  );
}
