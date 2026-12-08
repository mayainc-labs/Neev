"use client";

import { ModuleTabs, type ModuleTab } from "@/components/erp/module-tabs";

const TABS: ModuleTab[] = [{ href: "/logistics/trips", label: "Trips", permission: "logistics.view" }];

/** The section tabs of Logistics. Trips are the only section in this phase. `active` is the page path. */
export function LogisticsTabs({ active }: { active: string }) {
  return <ModuleTabs tabs={TABS} active={active} />;
}
