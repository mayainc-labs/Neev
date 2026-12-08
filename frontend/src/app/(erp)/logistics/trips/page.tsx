import type { Metadata } from "next";
import { Suspense } from "react";

import { TripsScreen } from "@/features/logistics/trips-screen";

export const metadata: Metadata = { title: "Trips · BricksPrime ERP" };

export default function TripsPage() {
  // The screen reads the URL (?id, ?new), so it sits in Suspense.
  return (
    <Suspense fallback={null}>
      <TripsScreen />
    </Suspense>
  );
}
