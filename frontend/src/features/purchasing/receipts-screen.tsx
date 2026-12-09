"use client";

import { Plus } from "lucide-react";
import { useState } from "react";

import { Amount } from "@/components/erp/amount";
import { DataTable, type Column } from "@/components/erp/data-table";
import { DocStatusMark } from "@/components/erp/doc-status-mark";
import { createActionSlots } from "@/components/erp/create-action";
import { PageHeader, StateTabs } from "@/components/erp/page";
import { PanelSlot } from "@/components/erp/panel-slot";
import { SearchBox } from "@/components/erp/search-box";
import { Button } from "@/components/ui/button";
import { useLocationNames } from "@/features/lookups/use-lookups";
import { useMe } from "@/features/shell/use-me";
import { DOC_GROUP_TABS, groupCounts, inGroup, matchesSearch, type DocGroup } from "@/lib/doc-lists";
import { formatDate } from "@/lib/format";
import { useDocPanel } from "@/lib/use-doc-panel";

import { NewReceiptPanel, ReceiptPanel } from "./receipt-panel";
import { PurchasingTabs } from "./purchasing-tabs";
import { useReceipts, type ReceiptSummary } from "./use-receipts";

/** Goods receipts (GRN). The panel state is in the URL (?id=12, ?new=1). Render this inside <Suspense>. */
export function ReceiptsScreen() {
  const { can } = useMe();
  const panel = useDocPanel();
  const [group, setGroup] = useState<DocGroup>("open");
  const [q, setQ] = useState("");
  const list = useReceipts();
  const locations = useLocationNames();
  // The list endpoint takes one status and no search text: load up to 500 and filter here.
  const all = list.data ?? [];
  const counts = groupCounts(all);
  const rows = all.filter((r) => inGroup(r.status, group) && matchesSearch(q, r.number, r.supplier_name));
  const canEdit = can("purchasing.receipts.edit");

  const columns: Column<ReceiptSummary>[] = [
    { label: "GRN", cell: (r) => <span className="font-mono text-[13px]">{r.number}</span> },
    { label: "Supplier", cell: (r) => r.supplier_name },
    { label: "Date", cell: (r) => formatDate(r.receipt_date), className: "hidden sm:table-cell" },
    {
      label: "Location",
      cell: (r) => locations.names.get(r.location_id) ?? "—",
      className: "hidden lg:table-cell",
    },
    {
      label: "Landed value",
      cell: (r) => (r.total_landed_value ? <Amount value={r.total_landed_value} /> : "—"),
      className: "hidden text-right md:table-cell",
    },
    { label: "Status", cell: (r) => <DocStatusMark status={r.status} /> },
  ];

  const create = createActionSlots({
    canCreate: canEdit,
    noRecords: list.isSuccess && all.length === 0 && !q,
    hint: "A goods receipt records what the truck brought: the counts, the breakage, and the supplier's challan.",
    action: (
      <Button variant="primary" onClick={panel.openNew} className="max-md:h-11">
        <Plus className="size-4" aria-hidden /> New receipt
      </Button>
    ),
  });

  return (
    <div className="flex min-h-dvh flex-col xl:flex-row">
      <div className="min-w-0 flex-1">
        <PageHeader
          title="Goods receipts"
          context="What came in on each trip, and what it cost to land."
          actions={create.header}
        >
          <PurchasingTabs active="/purchasing/receipts" />
        </PageHeader>
        <div className="px-5 py-4 md:px-7">
          <div className="mb-3 border-b border-rule-soft">
            <StateTabs
              label="Receipt group"
              tabs={DOC_GROUP_TABS.map((t) => ({ ...t, count: counts[t.id] }))}
              active={group}
              onChange={setGroup}
            />
          </div>
          <SearchBox value={q} onChange={setQ} label="Search receipts" placeholder="Number or supplier" />
          <DataTable
            emptyAction={create.empty}
            emptyHint={create.hint}
            caption="goods receipts"
            columns={columns}
            rows={rows}
            rowKey={(r) => r.id}
            state={list.isPending ? "loading" : list.isError ? "error" : "ready"}
            onRetry={() => list.refetch()}
            empty={
              q
                ? "No receipt matches this search."
                : group === "open"
                  ? "No open receipts."
                  : "No receipts here."
            }
            onRowClick={(r) => panel.openDoc(r.id)}
            activeKey={panel.id}
          />
        </div>
      </div>
      <PanelSlot open={panel.open} width={480}>
        {panel.isNew && canEdit ? (
          <NewReceiptPanel onSaved={panel.openDoc} onClose={panel.close} />
        ) : panel.id !== null ? (
          <ReceiptPanel id={panel.id} canEdit={canEdit} onClose={panel.close} />
        ) : null}
      </PanelSlot>
    </div>
  );
}
