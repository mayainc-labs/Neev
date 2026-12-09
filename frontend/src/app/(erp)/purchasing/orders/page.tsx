import type { Metadata } from "next";
import { Suspense } from "react";

import { PageSkeleton } from "@/components/erp/skeleton";
import { OrdersScreen } from "@/features/purchasing/orders-screen";

export const metadata: Metadata = { title: "Purchase orders · Neev" };

export default function OrdersPage() {
  // The screen reads the URL (?id, ?new), so it sits in Suspense.
  return (
    <Suspense fallback={<PageSkeleton />}>
      <OrdersScreen />
    </Suspense>
  );
}
