"use client";

import { useState } from "react";

import { DataTable, type Column } from "@/components/erp/data-table";
import { PageHeader, StateTabs } from "@/components/erp/page";
import { SearchBox } from "@/components/erp/search-box";
import { useLocationNames, useVariantNames } from "@/features/lookups/use-lookups";
import { formatQty } from "@/lib/format";

import { INVENTORY_CONTEXT, InventoryTabs } from "./inventory-tabs";
import { useTransitStock, useYardStock, type TransitStock, type YardStock } from "./use-stock";

type View = "yards" | "transit";

export function StockScreen() {
  const [view, setView] = useState<View>("yards");
  const [search, setSearch] = useState("");
  const yards = useYardStock();
  const transit = useTransitStock();
  const variants = useVariantNames();
  const locations = useLocationNames();
  const item = (id: number) => variants.names.get(id) ?? `Item ${id}`;
  const place = (id: number) => locations.names.get(id) ?? `Location ${id}`;
  const match = (variantId: number, locationId: number) =>
    `${item(variantId)} ${place(locationId)}`.toLocaleLowerCase().includes(search.trim().toLocaleLowerCase());

  const yardRows = (yards.data ?? []).filter((row) => match(row.variant_id, row.location_id));
  const transitRows = (transit.data ?? []).filter((row) => match(row.variant_id, row.location_id));
  const yardColumns: Column<YardStock>[] = [
    { label: "Item", cell: (row) => <span className="font-[650]">{item(row.variant_id)}</span> },
    { label: "Yard", cell: (row) => place(row.location_id) },
    { label: "On hand", cell: (row) => <span className="tabular-nums">{formatQty(row.quantity)}</span> },
  ];
  const transitColumns: Column<TransitStock>[] = [
    { label: "Item", cell: (row) => <span className="font-[650]">{item(row.variant_id)}</span> },
    { label: "Location", cell: (row) => place(row.location_id) },
    { label: "Lot", cell: (row) => <span className="font-mono text-xs">#{row.lot_id}</span> },
    { label: "On hand", cell: (row) => <span className="tabular-nums">{formatQty(row.quantity)}</span> },
    {
      label: "Unit cost",
      cell: (row) => <span className="tabular-nums">{formatQty(row.landed_unit_cost)}</span>,
    },
  ];

  return (
    <div className="min-h-dvh">
      <PageHeader title="Stock on hand" context={INVENTORY_CONTEXT}>
        <InventoryTabs active="/inventory/stock" />
      </PageHeader>
      <div className="px-5 py-4 md:px-7">
        <div className="mb-3 border-b border-rule-soft">
          <StateTabs
            label="Stock location"
            tabs={[
              { id: "yards", label: "Yards", count: yards.data?.length },
              { id: "transit", label: "In transit", count: transit.data?.length },
            ]}
            active={view}
            onChange={setView}
          />
        </div>
        <SearchBox value={search} onChange={setSearch} label="Search stock" placeholder="Item or location" />
        <div className="overflow-x-auto">
          {view === "yards" ? (
            <DataTable
              caption="yard stock"
              columns={yardColumns}
              rows={yardRows}
              rowKey={(row) => `${row.variant_id}-${row.location_id}`}
              state={yards.isPending ? "loading" : yards.isError ? "error" : "ready"}
              onRetry={() => yards.refetch()}
              empty={search ? "No stock matches this search." : "No stock is at a yard."}
            />
          ) : (
            <DataTable
              caption="in-transit stock"
              columns={transitColumns}
              rows={transitRows}
              rowKey={(row) => `${row.lot_id}-${row.location_id}`}
              state={transit.isPending ? "loading" : transit.isError ? "error" : "ready"}
              onRetry={() => transit.refetch()}
              empty={search ? "No load matches this search." : "No load is in transit."}
            />
          )}
        </div>
      </div>
    </div>
  );
}
