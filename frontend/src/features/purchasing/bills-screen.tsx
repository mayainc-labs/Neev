"use client";

import { Plus } from "lucide-react";
import { useState } from "react";

import { Amount } from "@/components/erp/amount";
import { DataTable, type Column } from "@/components/erp/data-table";
import { DocStatusMark } from "@/components/erp/doc-status-mark";
import { createActionSlots } from "@/components/erp/create-action";
import { PageHeader, SidePanel, StateTabs } from "@/components/erp/page";
import { PanelSlot } from "@/components/erp/panel-slot";
import { SearchBox } from "@/components/erp/search-box";
import { Button } from "@/components/ui/button";
import { useMe } from "@/features/shell/use-me";
import { DOC_GROUP_TABS, groupCounts, inGroup, matchesSearch, type DocGroup } from "@/lib/doc-lists";
import { formatDate } from "@/lib/format";
import { useDocPanel } from "@/lib/use-doc-panel";

import { BillForm } from "./bill-form";
import { BillPanel } from "./bill-panel";
import { PurchasingTabs } from "./purchasing-tabs";
import { useBills, type BillSummary } from "./use-bills";

/** Supplier bills. The panel state is in the URL (?id=12, ?new=1). Render this inside <Suspense>. */
export function BillsScreen() {
  const { can } = useMe();
  const panel = useDocPanel();
  const [group, setGroup] = useState<DocGroup>("open");
  const [q, setQ] = useState("");
  const list = useBills();
  // The list endpoint takes one status and no search text: load up to 500 and filter here.
  const all = list.data ?? [];
  const counts = groupCounts(all);
  const rows = all.filter(
    (b) => inGroup(b.status, group) && matchesSearch(q, b.number, b.supplier_name, b.supplier_bill_number),
  );
  const canEdit = can("purchasing.bills.edit");

  const columns: Column<BillSummary>[] = [
    { label: "Bill", cell: (b) => <span className="font-mono text-[13px]">{b.number}</span> },
    { label: "Supplier", cell: (b) => b.supplier_name },
    {
      label: "Supplier bill",
      cell: (b) => <span className="font-mono text-[13px]">{b.supplier_bill_number}</span>,
      className: "hidden md:table-cell",
    },
    { label: "Bill date", cell: (b) => formatDate(b.supplier_bill_date), className: "hidden sm:table-cell" },
    { label: "Total", cell: (b) => <Amount value={b.bill_total} />, className: "text-right" },
    { label: "Status", cell: (b) => <DocStatusMark status={b.status} /> },
  ];

  const create = createActionSlots({
    canCreate: canEdit,
    noRecords: list.isSuccess && all.length === 0 && !q,
    hint: "A bill records the supplier's invoice and matches it with the goods receipts.",
    action: (
      <Button variant="primary" onClick={panel.openNew}>
        <Plus className="size-4" aria-hidden /> New bill
      </Button>
    ),
  });

  return (
    <div className="flex min-h-dvh flex-col xl:flex-row">
      <div className="min-w-0 flex-1">
        <PageHeader
          title="Supplier bills"
          context="What suppliers charge us, checked against what we received."
          actions={create.header}
        >
          <PurchasingTabs active="/purchasing/bills" />
        </PageHeader>
        <div className="px-5 py-4 md:px-7">
          <div className="mb-3 border-b border-rule-soft">
            <StateTabs
              label="Bill group"
              tabs={DOC_GROUP_TABS.map((t) => ({ ...t, count: counts[t.id] }))}
              active={group}
              onChange={setGroup}
            />
          </div>
          <SearchBox
            value={q}
            onChange={setQ}
            label="Search bills"
            placeholder="Number, supplier, or supplier bill"
          />
          <DataTable
            emptyAction={create.empty}
            emptyHint={create.hint}
            caption="supplier bills"
            columns={columns}
            rows={rows}
            rowKey={(b) => b.id}
            state={list.isPending ? "loading" : list.isError ? "error" : "ready"}
            onRetry={() => list.refetch()}
            empty={
              q ? "No bill matches this search." : group === "open" ? "No open bills." : "No bills here."
            }
            onRowClick={(b) => panel.openDoc(b.id)}
            activeKey={panel.id}
          />
        </div>
      </div>
      <PanelSlot open={panel.open} width={480}>
        {panel.isNew ? (
          <SidePanel title="New supplier bill" onClose={panel.close}>
            <BillForm onSaved={panel.openDoc} onCancel={panel.close} />
          </SidePanel>
        ) : panel.id !== null ? (
          <BillPanel id={panel.id} canEdit={canEdit} onClose={panel.close} />
        ) : null}
      </PanelSlot>
    </div>
  );
}
