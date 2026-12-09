import type { Metadata } from "next";
import { Suspense } from "react";

import { PageSkeleton } from "@/components/erp/skeleton";
import { ReceiptsScreen } from "@/features/purchasing/receipts-screen";

export const metadata: Metadata = { title: "Goods receipts · Neev" };

export default function ReceiptsPage() {
  // The screen reads the URL (?id, ?new), so it sits in Suspense.
  return (
    <Suspense fallback={<PageSkeleton />}>
      <ReceiptsScreen />
    </Suspense>
  );
}
