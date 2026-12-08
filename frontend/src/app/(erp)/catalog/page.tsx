import type { Metadata } from "next";

import { CatalogScreen } from "@/features/catalog/catalog-screen";

export const metadata: Metadata = { title: "Catalog · BricksPrime ERP" };

export default function CatalogPage() {
  return <CatalogScreen />;
}
