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

import { OrderForm } from "./order-form";
import { OrderPanel } from "./order-panel";
import { PurchasingTabs } from "./purchasing-tabs";
import { useOrders, type OrderSummary } from "./use-orders";

const destinationOf = (o: OrderSummary) =>
  o.location_name || (o.customer_site_name ? `Direct: ${o.customer_site_name}` : "—");

/** Purchase orders. The panel state is in the URL (?id=12, ?new=1). Render this inside <Suspense>. */
export function OrdersScreen() {
  const { can } = useMe();
  const panel = useDocPanel();
  const [group, setGroup] = useState<DocGroup>("open");
  const [q, setQ] = useState("");
  const list = useOrders();
  // The list endpoint takes one status and no search text: load up to 500 and filter here.
  const all = list.data ?? [];
  const counts = groupCounts(all);
  const rows = all.filter(
    (o) => inGroup(o.status, group) && matchesSearch(q, o.number, o.supplier_name, o.notes),
  );
  const canEdit = can("purchasing.orders.edit");

  const columns: Column<OrderSummary>[] = [
    { label: "Order", cell: (o) => <span className="font-mono text-[13px]">{o.number}</span> },
    { label: "Supplier", cell: (o) => o.supplier_name },
    { label: "Date", cell: (o) => formatDate(o.order_date), className: "hidden sm:table-cell" },
    { label: "Destination", cell: destinationOf, className: "hidden lg:table-cell" },
    { label: "Total", cell: (o) => <Amount value={o.total_amount} />, className: "text-right" },
    { label: "Status", cell: (o) => <DocStatusMark status={o.status} /> },
  ];

  const create = createActionSlots({
    canCreate: canEdit,
    noRecords: list.isSuccess && all.length === 0 && !q,
    hint: "An order fixes the item, the quantity, and the rate with a supplier before the truck comes.",
    action: (
      <Button variant="primary" onClick={panel.openNew}>
        <Plus className="size-4" aria-hidden /> New order
      </Button>
    ),
  });

  return (
    <div className="flex min-h-dvh flex-col xl:flex-row">
      <div className="min-w-0 flex-1">
        <PageHeader
          title="Purchase orders"
          context="What we ordered from suppliers, and how much has come."
          actions={create.header}
        >
          <PurchasingTabs active="/purchasing/orders" />
        </PageHeader>
        <div className="px-5 py-4 md:px-7">
          <div className="mb-3 border-b border-rule-soft">
            <StateTabs
              label="Order group"
              tabs={DOC_GROUP_TABS.map((t) => ({ ...t, count: counts[t.id] }))}
              active={group}
              onChange={setGroup}
            />
          </div>
          <SearchBox value={q} onChange={setQ} label="Search orders" placeholder="Number or supplier" />
          <DataTable
            emptyAction={create.empty}
            emptyHint={create.hint}
            caption="purchase orders"
            columns={columns}
            rows={rows}
            rowKey={(o) => o.id}
            state={list.isPending ? "loading" : list.isError ? "error" : "ready"}
            onRetry={() => list.refetch()}
            empty={
              q ? "No order matches this search." : group === "open" ? "No open orders." : "No orders here."
            }
            onRowClick={(o) => panel.openDoc(o.id)}
            activeKey={panel.id}
          />
        </div>
      </div>
      <PanelSlot open={panel.open} width={480}>
        {panel.isNew ? (
          <SidePanel title="New purchase order" onClose={panel.close}>
            <OrderForm onSaved={panel.openDoc} onCancel={panel.close} />
          </SidePanel>
        ) : panel.id !== null ? (
          <OrderPanel id={panel.id} canEdit={canEdit} onClose={panel.close} />
        ) : null}
      </PanelSlot>
    </div>
  );
}
