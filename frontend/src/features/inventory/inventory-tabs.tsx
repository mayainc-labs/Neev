"use client";

import { ModuleTabs, type ModuleTab } from "@/components/erp/module-tabs";

// Adjustments change stock without a trade document behind them: managers and accountants only.
const TABS: ModuleTab[] = [
  { href: "/inventory/stock", label: "Stock on hand", permission: "inventory.view" },
  { href: "/inventory/transfers", label: "Transfers", permission: "inventory.view" },
  { href: "/inventory/adjustments", label: "Adjustments", permission: "inventory.adjustments.edit" },
];

/** The context line of every Inventory screen. */
export const INVENTORY_CONTEXT = "Stock at yards and in transit.";

/** The section tabs of Inventory. Every inventory screen puts this in its PageHeader. `active` is the page path. */
export function InventoryTabs({ active }: { active: string }) {
  return <ModuleTabs tabs={TABS} active={active} />;
}
