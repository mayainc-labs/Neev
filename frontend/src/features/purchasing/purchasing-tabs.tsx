"use client";

import { ModuleTabs, type ModuleTab } from "@/components/erp/module-tabs";

// Bills need the bill permission: yard staff and others who only receive goods do not use them.
const TABS: ModuleTab[] = [
  { href: "/purchasing/orders", label: "Orders", permission: "purchasing.view" },
  { href: "/purchasing/receipts", label: "Receipts", permission: "purchasing.view" },
  { href: "/purchasing/bills", label: "Bills", permission: "purchasing.bills.edit" },
  { href: "/purchasing/claims", label: "Claims", permission: "purchasing.view" },
];

/** The section tabs of Purchasing. Every purchasing screen puts this in its PageHeader. `active` is the page path. */
export function PurchasingTabs({ active }: { active: string }) {
  return <ModuleTabs tabs={TABS} active={active} />;
}
