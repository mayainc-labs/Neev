import type { Metadata } from "next";
import { Suspense } from "react";

import { PageSkeleton } from "@/components/erp/skeleton";
import { TripsScreen } from "@/features/logistics/trips-screen";

export const metadata: Metadata = { title: "Trips · Neev" };

export default function TripsPage() {
  // The screen reads the URL (?id, ?new), so it sits in Suspense.
  return (
    <Suspense fallback={<PageSkeleton />}>
      <TripsScreen />
    </Suspense>
  );
}
