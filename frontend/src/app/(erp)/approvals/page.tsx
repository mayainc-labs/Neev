import type { Metadata } from "next";

import { ApprovalQueue } from "@/features/approvals/approval-queue";
import { SAMPLE_PENDING } from "@/features/approvals/sample-data";

export const metadata: Metadata = { title: "Approvals · BricksPrime ERP" };

export default function ApprovalsPage() {
  return <ApprovalQueue initial={SAMPLE_PENDING} />;
}
