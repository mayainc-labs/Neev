import type { Metadata } from "next";
import { Suspense } from "react";

import { PageSkeleton } from "@/components/erp/skeleton";
import { BillsScreen } from "@/features/purchasing/bills-screen";

export const metadata: Metadata = { title: "Supplier bills · Neev" };

export default function BillsPage() {
  // The screen reads the URL (?id, ?new), so it sits in Suspense.
  return (
    <Suspense fallback={<PageSkeleton />}>
      <BillsScreen />
    </Suspense>
  );
}
