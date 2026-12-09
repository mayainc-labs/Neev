"use client";

import { Suspense } from "react";

import { SkeletonBlock } from "@/components/erp/skeleton";
import { financialYear } from "@/lib/format";

function Fy() {
  return <>FY {financialYear()}</>;
}

/** "FY 2026-27" for today. It reads the clock, so it renders per visit, inside Suspense (Next.js 16 prerender). */
export function FyLabel() {
  return (
    <Suspense fallback={<SkeletonBlock className="h-3 w-20" />}>
      <Fy />
    </Suspense>
  );
}
