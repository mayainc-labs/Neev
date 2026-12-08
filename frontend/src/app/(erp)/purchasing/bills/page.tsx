import type { Metadata } from "next";

import { ComingScreen } from "@/components/erp/coming-screen";
import { PurchasingTabs } from "@/features/purchasing/purchasing-tabs";

export const metadata: Metadata = { title: "Supplier bills · BricksPrime ERP" };

// A placeholder. The screen is built in WP16 and replaces this page.
export default function Page() {
  return <ComingScreen title="Supplier bills" tabs={<PurchasingTabs active="/purchasing/bills" />} />;
}
