import type { Metadata } from "next";
import { Suspense } from "react";

import { ReceiptsScreen } from "@/features/purchasing/receipts-screen";

export const metadata: Metadata = { title: "Goods receipts · BricksPrime ERP" };

export default function ReceiptsPage() {
  // The screen reads the URL (?id, ?new), so it sits in Suspense.
  return (
    <Suspense fallback={null}>
      <ReceiptsScreen />
    </Suspense>
  );
}
