import type { Metadata } from "next";
import { Suspense } from "react";

import { ClaimsScreen } from "@/features/purchasing/claims-screen";

export const metadata: Metadata = { title: "Claims · BricksPrime ERP" };

export default function ClaimsPage() {
  // The screen reads the URL (?id), so it sits in Suspense.
  return (
    <Suspense fallback={null}>
      <ClaimsScreen />
    </Suspense>
  );
}
