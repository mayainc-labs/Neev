import type { Metadata } from "next";
import { Suspense } from "react";

import { OrdersScreen } from "@/features/purchasing/orders-screen";

export const metadata: Metadata = { title: "Purchase orders · BricksPrime ERP" };

export default function OrdersPage() {
  // The screen reads the URL (?id, ?new), so it sits in Suspense.
  return (
    <Suspense fallback={null}>
      <OrdersScreen />
    </Suspense>
  );
}
