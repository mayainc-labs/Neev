import type { ReactNode } from "react";

import { PageHeader } from "@/components/erp/page";

/** A screen that is not built yet. It keeps the module tabs, so the other tabs work. */
export function ComingScreen({ title, context, tabs }: { title: string; context?: string; tabs: ReactNode }) {
  return (
    <div className="min-h-dvh">
      <PageHeader title={title} context={context}>
        {tabs}
      </PageHeader>
      <p className="px-5 py-10 text-sm text-muted md:px-7">This screen is being built.</p>
    </div>
  );
}
