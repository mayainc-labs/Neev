"use client";

import { Plus } from "lucide-react";
import { useState } from "react";

import { DataTable, type Column } from "@/components/erp/data-table";
import { DocStatusMark } from "@/components/erp/doc-status-mark";
import { createActionSlots } from "@/components/erp/create-action";
import { PageHeader, SidePanel, StateTabs } from "@/components/erp/page";
import { PanelSlot } from "@/components/erp/panel-slot";
import { SearchBox } from "@/components/erp/search-box";
import { WordMark } from "@/components/erp/status-mark";
import { Button } from "@/components/ui/button";
import { useMe } from "@/features/shell/use-me";
import { matchesSearch } from "@/lib/doc-lists";
import { formatDate } from "@/lib/format";
import { useDocPanel } from "@/lib/use-doc-panel";

import { LogisticsTabs } from "./logistics-tabs";
import { TripForm } from "./trip-form";
import { TripPanel } from "./trip-panel";
import { KIND_LABEL, useTrips, type TripSummary } from "./use-trips";

type Tab = "open" | "locked" | "cancelled" | "all";
const TABS: { id: Tab; label: string }[] = [
  { id: "open", label: "Open" },
  { id: "locked", label: "Locked" },
  { id: "cancelled", label: "Cancelled" },
  { id: "all", label: "All" },
];

/** Trips. A trip is not an approval document, so its tabs follow its own status. Render inside <Suspense>. */
export function TripsScreen() {
  const { can } = useMe();
  const panel = useDocPanel();
  const [tab, setTab] = useState<Tab>("open");
  const [q, setQ] = useState("");
  const list = useTrips();
  // The list endpoint has one status filter and no search text: load up to 500 and filter here.
  const all = list.data ?? [];
  const count = (t: Tab) => (t === "all" ? all.length : all.filter((r) => r.status === t).length);
  const rows = all.filter(
    (t) => (tab === "all" || t.status === tab) && matchesSearch(q, t.number, t.vehicle_number, t.driver_name),
  );
  const canEdit = can("logistics.trips.edit");

  const columns: Column<TripSummary>[] = [
    { label: "Trip", cell: (t) => <span className="font-mono text-[13px]">{t.number}</span> },
    {
      label: "Kind",
      cell: (t) => <WordMark>{KIND_LABEL[t.kind]}</WordMark>,
      className: "hidden sm:table-cell",
    },
    {
      label: "Vehicle",
      cell: (t) => <span className="font-mono text-[13px]">{t.vehicle_number || "—"}</span>,
    },
    { label: "Driver", cell: (t) => t.driver_name || "—", className: "hidden md:table-cell" },
    { label: "Dispatched", cell: (t) => formatDate(t.dispatch_date), className: "hidden sm:table-cell" },
    { label: "Status", cell: (t) => <DocStatusMark status={t.status} /> },
  ];

  const create = createActionSlots({
    canCreate: canEdit,
    noRecords: list.isSuccess && all.length === 0 && !q,
    hint: "A trip is one truck run. Make it before the goods receipt, so that its freight goes into the cost.",
    action: (
      <Button variant="primary" onClick={panel.openNew}>
        <Plus className="size-4" aria-hidden /> New trip
      </Button>
    ),
  });

  return (
    <div className="flex min-h-dvh flex-col xl:flex-row">
      <div className="min-w-0 flex-1">
        <PageHeader
          title="Trips"
          context="One record for each truck run, with its lines and its charges."
          actions={create.header}
        >
          <LogisticsTabs active="/logistics/trips" />
        </PageHeader>
        <div className="px-5 py-4 md:px-7">
          <div className="mb-3 border-b border-rule-soft">
            <StateTabs
              label="Trip status"
              tabs={TABS.map((t) => ({ ...t, count: count(t.id) }))}
              active={tab}
              onChange={setTab}
            />
          </div>
          <SearchBox
            value={q}
            onChange={setQ}
            label="Search trips"
            placeholder="Number, vehicle, or driver"
          />
          <DataTable
            emptyAction={create.empty}
            emptyHint={create.hint}
            caption="trips"
            columns={columns}
            rows={rows}
            rowKey={(t) => t.id}
            state={list.isPending ? "loading" : list.isError ? "error" : "ready"}
            onRetry={() => list.refetch()}
            empty={q ? "No trip matches this search." : tab === "open" ? "No open trips." : "No trips here."}
            onRowClick={(t) => panel.openDoc(t.id)}
            activeKey={panel.id}
          />
        </div>
      </div>
      <PanelSlot open={panel.open} width={480}>
        {panel.isNew ? (
          <SidePanel title="New trip" onClose={panel.close}>
            <TripForm onSaved={panel.openDoc} onCancel={panel.close} />
          </SidePanel>
        ) : panel.id !== null ? (
          <TripPanel id={panel.id} canEdit={canEdit} onClose={panel.close} />
        ) : null}
      </PanelSlot>
    </div>
  );
}
