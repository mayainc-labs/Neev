import type { Metadata } from "next";

import { ApprovalsScreen } from "@/features/approvals/approvals-screen";

export const metadata: Metadata = { title: "Approvals · BricksPrime ERP" };

export default function ApprovalsPage() {
  return <ApprovalsScreen />;
}
