import type { Metadata } from "next";

import { ComingScreen } from "@/components/erp/coming-screen";
import { InventoryTabs, INVENTORY_CONTEXT } from "@/features/inventory/inventory-tabs";

export const metadata: Metadata = { title: "Adjustments · BricksPrime ERP" };

// A placeholder. The screen is built in WP16 and replaces this page.
export default function Page() {
  return <ComingScreen title="Adjustments" context={INVENTORY_CONTEXT} tabs={<InventoryTabs active="/inventory/adjustments" />} />;
}
