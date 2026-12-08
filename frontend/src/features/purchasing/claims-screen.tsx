"use client";

import { useState } from "react";

import { Amount } from "@/components/erp/amount";
import { DataTable, type Column } from "@/components/erp/data-table";
import { DocStatusMark } from "@/components/erp/doc-status-mark";
import { PageHeader, SidePanel, StateTabs } from "@/components/erp/page";
import { PanelSlot } from "@/components/erp/panel-slot";
import { SearchBox } from "@/components/erp/search-box";
import { useMe } from "@/features/shell/use-me";
import { matchesSearch } from "@/lib/doc-lists";
import { formatQty } from "@/lib/format";
import { useDocPanel } from "@/lib/use-doc-panel";

import { ClaimDetail } from "./claim-panel";
import { PurchasingTabs } from "./purchasing-tabs";
import { useClaims, type Claim } from "./use-claims";

type Group = "open" | "done" | "all";

const TABS: { id: Group; label: string }[] = [
  { id: "open", label: "Open" },
  { id: "done", label: "Done" },
  { id: "all", label: "All" },
];

// A claim with an open balance is work to do. A written-off or settled claim is done.
const inGroup = (c: Claim, g: Group) =>
  g === "all" ||
  (g === "open"
    ? c.status === "open" || c.status === "partly_written_off"
    : c.status === "written_off" || c.status === "settled");

/** Claims for abnormal loss. The open claim is in the URL (?id=12). Render this inside <Suspense>. */
export function ClaimsScreen() {
  const { can } = useMe();
  const panel = useDocPanel();
  const [group, setGroup] = useState<Group>("open");
  const [q, setQ] = useState("");
  const list = useClaims();
  // The list endpoint takes one status and no search text: load up to 500 and filter here.
  const all = list.data ?? [];
  const counts: Record<Group, number> = {
    open: all.filter((c) => inGroup(c, "open")).length,
    done: all.filter((c) => inGroup(c, "done")).length,
    all: all.length,
  };
  const rows = all.filter(
    (c) => inGroup(c, group) && matchesSearch(q, c.party_name, c.receipt_number, c.variant_name),
  );

  const columns: Column<Claim>[] = [
    { label: "Claim on", cell: (c) => c.party_name },
    { label: "GRN", cell: (c) => <span className="font-mono text-[13px]">{c.receipt_number}</span> },
    { label: "Item", cell: (c) => c.variant_name, className: "hidden md:table-cell" },
    { label: "Qty", cell: (c) => formatQty(c.quantity), className: "hidden text-right lg:table-cell" },
    {
      label: "Amount",
      cell: (c) => <Amount value={c.amount} />,
      className: "hidden text-right lg:table-cell",
    },
    {
      label: "Written off",
      cell: (c) => <Amount value={c.written_off_amount} />,
      className: "hidden text-right xl:table-cell",
    },
    { label: "Open balance", cell: (c) => <Amount value={c.open_balance} />, className: "text-right" },
    { label: "Status", cell: (c) => <DocStatusMark status={c.status} /> },
  ];

  return (
    <div className="flex min-h-dvh flex-col xl:flex-row">
      <div className="min-w-0 flex-1">
        <PageHeader
          title="Claims"
          context="Money we ask a supplier or transporter to pay for goods lost on the way."
        >
          <PurchasingTabs active="/purchasing/claims" />
        </PageHeader>
        <div className="px-5 py-4 md:px-7">
          <div className="mb-3 border-b border-rule-soft">
            <StateTabs
              label="Claim group"
              tabs={TABS.map((t) => ({ ...t, count: counts[t.id] }))}
              active={group}
              onChange={setGroup}
            />
          </div>
          <SearchBox value={q} onChange={setQ} label="Search claims" placeholder="Party, GRN, or item" />
          <DataTable
            caption="claims"
            columns={columns}
            rows={rows}
            rowKey={(c) => c.id}
            state={list.isPending ? "loading" : list.isError ? "error" : "ready"}
            onRetry={() => list.refetch()}
            empty={
              q ? "No claim matches this search." : group === "open" ? "No open claims." : "No claims here."
            }
            onRowClick={(c) => panel.openDoc(c.id)}
            activeKey={panel.id}
          />
        </div>
      </div>
      <PanelSlot open={panel.open} width={480}>
        {panel.id !== null ? (
          <SidePanel title="Claim" onClose={panel.close}>
            <ClaimDetail id={panel.id} canEdit={can("purchasing.receipts.edit")} />
          </SidePanel>
        ) : null}
      </PanelSlot>
    </div>
  );
}
