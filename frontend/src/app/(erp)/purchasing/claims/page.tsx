import type { Metadata } from "next";
import { Suspense } from "react";

import { PageSkeleton } from "@/components/erp/skeleton";
import { ClaimsScreen } from "@/features/purchasing/claims-screen";

export const metadata: Metadata = { title: "Claims · Neev" };

export default function ClaimsPage() {
  // The screen reads the URL (?id), so it sits in Suspense.
  return (
    <Suspense fallback={<PageSkeleton />}>
      <ClaimsScreen />
    </Suspense>
  );
}
