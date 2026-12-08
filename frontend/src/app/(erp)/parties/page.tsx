import type { Metadata } from "next";

import { PartiesScreen } from "@/features/parties/parties-screen";

export const metadata: Metadata = { title: "Parties · BricksPrime ERP" };

export default function PartiesPage() {
  return <PartiesScreen />;
}
