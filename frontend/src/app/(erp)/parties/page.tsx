import type { Metadata } from "next";

import { PartiesScreen } from "@/features/parties/parties-screen";

export const metadata: Metadata = { title: "Parties · Neev" };

export default function PartiesPage() {
  return <PartiesScreen />;
}
