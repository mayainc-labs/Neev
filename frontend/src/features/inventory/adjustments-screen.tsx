"use client";

import { Plus } from "lucide-react";
import { useState } from "react";

import { DataTable, type Column } from "@/components/erp/data-table";
import { DocStatusMark } from "@/components/erp/doc-status-mark";
import { createActionSlots } from "@/components/erp/create-action";
import { PageHeader, SidePanel, StateTabs } from "@/components/erp/page";
import { PanelSlot } from "@/components/erp/panel-slot";
import { SearchBox } from "@/components/erp/search-box";
import { Button } from "@/components/ui/button";
import { useLocationNames } from "@/features/lookups/use-lookups";
import { useMe } from "@/features/shell/use-me";
import { DOC_GROUP_TABS, groupCounts, inGroup, matchesSearch, type DocGroup } from "@/lib/doc-lists";
import { formatDate } from "@/lib/format";
import { useDocPanel } from "@/lib/use-doc-panel";

import { AdjustmentForm, REASON_KIND_LABEL } from "./adjustment-form";
import { AdjustmentPanel } from "./adjustment-panel";
import { INVENTORY_CONTEXT, InventoryTabs } from "./inventory-tabs";
import { useAdjustments, type Adjustment } from "./use-adjustments";

/** Stock adjustments. The panel state is in the URL (?id=12, ?new=1). Render this inside <Suspense>. */
export function AdjustmentsScreen() {
  const { can } = useMe();
  const panel = useDocPanel();
  const [group, setGroup] = useState<DocGroup>("open");
  const [q, setQ] = useState("");
  const list = useAdjustments();
  const locations = useLocationNames();
  const place = (id: number) => locations.names.get(id) ?? `Location ${id}`;
  // The list endpoint has no status group and no search text: group and search here.
  const all = list.data ?? [];
  const counts = groupCounts(all);
  const rows = all.filter(
    (a) =>
      inGroup(a.status, group) &&
      matchesSearch(q, a.number, place(a.location_id), a.reason, REASON_KIND_LABEL[a.reason_kind]),
  );
  const canEdit = can("inventory.adjustments.edit");

  const columns: Column<Adjustment>[] = [
    { label: "Adjustment", cell: (a) => <span className="font-mono text-[13px]">{a.number}</span> },
    { label: "Location", cell: (a) => place(a.location_id) },
    { label: "Reason", cell: (a) => REASON_KIND_LABEL[a.reason_kind], className: "hidden md:table-cell" },
    { label: "Date", cell: (a) => formatDate(a.adjustment_date), className: "hidden sm:table-cell" },
    { label: "Status", cell: (a) => <DocStatusMark status={a.status} /> },
  ];

  const create = createActionSlots({
    canCreate: canEdit,
    noRecords: list.isSuccess && all.length === 0 && !q,
    hint: "An adjustment corrects the stock for breakage, shortage, or a physical count.",
    action: (
      <Button variant="primary" onClick={panel.openNew}>
        <Plus className="size-4" aria-hidden /> New adjustment
      </Button>
    ),
  });

  return (
    <div className="flex min-h-dvh flex-col xl:flex-row">
      <div className="min-w-0 flex-1">
        <PageHeader title="Adjustments" context={INVENTORY_CONTEXT} actions={create.header}>
          <InventoryTabs active="/inventory/adjustments" />
        </PageHeader>
        <div className="px-5 py-4 md:px-7">
          <div className="mb-3 border-b border-rule-soft">
            <StateTabs
              label="Adjustment group"
              tabs={DOC_GROUP_TABS.map((t) => ({ ...t, count: counts[t.id] }))}
              active={group}
              onChange={setGroup}
            />
          </div>
          <SearchBox
            value={q}
            onChange={setQ}
            label="Search adjustments"
            placeholder="Number, yard, or reason"
          />
          <DataTable
            emptyAction={create.empty}
            emptyHint={create.hint}
            caption="adjustments"
            columns={columns}
            rows={rows}
            rowKey={(a) => a.id}
            state={list.isPending ? "loading" : list.isError ? "error" : "ready"}
            onRetry={() => list.refetch()}
            empty={
              q
                ? "No adjustment matches this search."
                : group === "open"
                  ? "No open adjustments."
                  : "No adjustments here."
            }
            onRowClick={(a) => panel.openDoc(a.id)}
            activeKey={panel.id}
          />
        </div>
      </div>
      <PanelSlot open={panel.open} width={480}>
        {panel.isNew ? (
          <SidePanel title="New adjustment" onClose={panel.close}>
            <AdjustmentForm onSaved={panel.openDoc} onCancel={panel.close} />
          </SidePanel>
        ) : panel.id !== null ? (
          <AdjustmentPanel id={panel.id} canEdit={canEdit} onClose={panel.close} />
        ) : null}
      </PanelSlot>
    </div>
  );
}
