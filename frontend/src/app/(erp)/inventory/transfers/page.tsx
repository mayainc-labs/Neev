import type { Metadata } from "next";
import { Suspense } from "react";

import { TransfersScreen } from "@/features/inventory/transfers-screen";

export const metadata: Metadata = { title: "Transfers · BricksPrime ERP" };

export default function TransfersPage() {
  // The screen reads the URL (?id, ?new), so it sits in Suspense.
  return (
    <Suspense fallback={null}>
      <TransfersScreen />
    </Suspense>
  );
}
