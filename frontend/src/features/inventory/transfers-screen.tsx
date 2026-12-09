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

import { INVENTORY_CONTEXT, InventoryTabs } from "./inventory-tabs";
import { TransferForm } from "./transfer-form";
import { TransferPanel } from "./transfer-panel";
import { useTransfers, type Transfer } from "./use-transfers";

/** Stock transfers. The panel state is in the URL (?id=12, ?new=1). Render this inside <Suspense>. */
export function TransfersScreen() {
  const { can } = useMe();
  const panel = useDocPanel();
  const [group, setGroup] = useState<DocGroup>("open");
  const [q, setQ] = useState("");
  const list = useTransfers();
  const locations = useLocationNames();
  const place = (id: number) => locations.names.get(id) ?? `Location ${id}`;
  // The list endpoint has no status group and no search text: group and search here.
  const all = list.data ?? [];
  const counts = groupCounts(all);
  const rows = all.filter(
    (t) =>
      inGroup(t.status, group) &&
      matchesSearch(q, t.number, place(t.from_location_id), place(t.to_location_id), t.reason),
  );
  const canEdit = can("inventory.transfers.edit");

  const columns: Column<Transfer>[] = [
    { label: "Transfer", cell: (t) => <span className="font-mono text-[13px]">{t.number}</span> },
    { label: "From", cell: (t) => place(t.from_location_id) },
    { label: "To", cell: (t) => place(t.to_location_id) },
    { label: "Date", cell: (t) => formatDate(t.transfer_date), className: "hidden sm:table-cell" },
    { label: "Status", cell: (t) => <DocStatusMark status={t.status} /> },
  ];

  const create = createActionSlots({
    canCreate: canEdit,
    noRecords: list.isSuccess && all.length === 0 && !q,
    hint: "A transfer moves stock between yards, or brings a load that came back into a yard.",
    action: (
      <Button variant="primary" onClick={panel.openNew}>
        <Plus className="size-4" aria-hidden /> New transfer
      </Button>
    ),
  });

  return (
    <div className="flex min-h-dvh flex-col xl:flex-row">
      <div className="min-w-0 flex-1">
        <PageHeader title="Transfers" context={INVENTORY_CONTEXT} actions={create.header}>
          <InventoryTabs active="/inventory/transfers" />
        </PageHeader>
        <div className="px-5 py-4 md:px-7">
          <div className="mb-3 border-b border-rule-soft">
            <StateTabs
              label="Transfer group"
              tabs={DOC_GROUP_TABS.map((t) => ({ ...t, count: counts[t.id] }))}
              active={group}
              onChange={setGroup}
            />
          </div>
          <SearchBox value={q} onChange={setQ} label="Search transfers" placeholder="Number or yard" />
          <DataTable
            emptyAction={create.empty}
            emptyHint={create.hint}
            caption="transfers"
            columns={columns}
            rows={rows}
            rowKey={(t) => t.id}
            state={list.isPending ? "loading" : list.isError ? "error" : "ready"}
            onRetry={() => list.refetch()}
            empty={
              q
                ? "No transfer matches this search."
                : group === "open"
                  ? "No open transfers."
                  : "No transfers here."
            }
            onRowClick={(t) => panel.openDoc(t.id)}
            activeKey={panel.id}
          />
        </div>
      </div>
      <PanelSlot open={panel.open} width={480}>
        {panel.isNew ? (
          <SidePanel title="New transfer" onClose={panel.close}>
            <TransferForm onSaved={panel.openDoc} onCancel={panel.close} />
          </SidePanel>
        ) : panel.id !== null ? (
          <TransferPanel id={panel.id} canEdit={canEdit} onClose={panel.close} />
        ) : null}
      </PanelSlot>
    </div>
  );
}
