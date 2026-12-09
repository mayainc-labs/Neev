"use client";

import Link from "next/link";
import { useState, type FormEvent, type ReactNode } from "react";

import { DetailSkeleton } from "@/components/erp/skeleton";
import { Amount } from "@/components/erp/amount";
import { DocStatusMark } from "@/components/erp/doc-status-mark";
import { DocumentActions } from "@/components/erp/document-actions";
import { Notice } from "@/components/erp/notice";
import { SidePanel } from "@/components/erp/page";
import { ReasonForm } from "@/components/erp/reason-form";
import { Button } from "@/components/ui/button";
import { Field, TextInput } from "@/components/ui/field";
import { useVariantNames } from "@/features/lookups/use-lookups";
import { formatDate, formatQty, todayIso } from "@/lib/format";

import { OrderForm } from "./order-form";
import { INCLUSION_LABEL, useOrder, useOrderMutations, type Order } from "./use-orders";

type Mode = "view" | "edit" | "confirm" | "close" | "cancel";

/** The panel of one purchase order: facts, lines with the received quantity, and the actions its status allows. */
export function OrderPanel({ id, canEdit, onClose }: { id: number; canEdit: boolean; onClose: () => void }) {
  const query = useOrder(id);
  const order = query.data;
  return (
    <SidePanel title={order?.number ?? "Purchase order"} onClose={onClose}>
      {query.isPending ? (
        <DetailSkeleton label="Loading purchase order" />
      ) : query.isError || !order ? (
        <Notice tone="error">The order did not load.</Notice>
      ) : (
        <OrderDetail key={order.id} order={order} canEdit={canEdit} />
      )}
    </SidePanel>
  );
}

function OrderDetail({ order, canEdit }: { order: Order; canEdit: boolean }) {
  const [mode, setMode] = useState<Mode>("view");
  const [error, setError] = useState("");
  const { submit, confirm, close, cancel } = useOrderMutations();
  const variants = useVariantNames();

  if (mode === "edit") {
    return <OrderForm order={order} onSaved={() => setMode("view")} onCancel={() => setMode("view")} />;
  }

  const done = {
    onSuccess: () => (setError(""), setMode("view")),
    onError: (e: Error) => setError(e.message),
  };
  const editable = order.status === "draft" || order.status === "returned";
  const destination = order.location_name
    ? order.location_name
    : order.customer_site_name
      ? `Direct to ${order.customer_site_name} (${order.customer_name})`
      : "—";

  return (
    <div className="flex flex-col gap-6">
      {error ? (
        <Notice tone="error" onClose={() => setError("")}>
          {error}
        </Notice>
      ) : null}
      {order.status === "returned" && order.return_reason ? (
        <p className="rounded-sm border border-caution bg-caution-tint px-3 py-2 text-sm text-caution">
          <b className="font-[700]">Returned:</b> {order.return_reason}
        </p>
      ) : null}
      {order.status === "pending" ? (
        <p className="text-sm">
          Waits for approval.{" "}
          <Link href="/approvals" className="font-[650] underline">
            Open the approval queue
          </Link>
        </p>
      ) : null}

      <dl className="grid grid-cols-2 gap-x-4 gap-y-3 text-sm">
        <Fact label="Status">
          <DocStatusMark status={order.status} />
        </Fact>
        <Fact label="Total">
          <Amount value={order.total_amount} />
        </Fact>
        <Fact label="Supplier" wide>
          {order.supplier_name}
        </Fact>
        <Fact label="Order date">{formatDate(order.order_date)}</Fact>
        <Fact label="Expected">{order.expected_date ? formatDate(order.expected_date) : "—"}</Fact>
        <Fact label="Destination" wide>
          {destination}
        </Fact>
        {order.supplier_confirmed_on ? (
          <Fact label="Supplier confirmed" wide>
            {order.supplier_confirmation_ref} · {formatDate(order.supplier_confirmed_on)}
          </Fact>
        ) : null}
        {order.notes ? (
          <Fact label="Notes" wide>
            {order.notes}
          </Fact>
        ) : null}
      </dl>

      <section className="flex flex-col gap-1">
        <h3 className="label-mono text-muted">Lines</h3>
        <ul>
          {order.lines.map((l) => (
            <li key={l.id} className="border-b border-rule-soft py-2.5 text-sm">
              <div className="flex items-baseline justify-between gap-3">
                <span className="font-[650]">
                  {variants.names.get(l.variant_id) ?? `Item ${l.variant_id}`}
                </span>
                <Amount value={l.amount} />
              </div>
              <p className="mt-0.5 text-[13px] text-ink-2">
                Ordered {formatQty(l.quantity)} · Received {formatQty(l.received_quantity)} · Rate{" "}
                {formatQty(l.rate)}
              </p>
              {l.freight_inclusion && l.unloading_inclusion && l.other_inclusion ? (
                <p className="text-[13px] text-muted">
                  Freight: {INCLUSION_LABEL[l.freight_inclusion]} · Unloading:{" "}
                  {INCLUSION_LABEL[l.unloading_inclusion]} · Other: {INCLUSION_LABEL[l.other_inclusion]}
                </p>
              ) : null}
            </li>
          ))}
        </ul>
      </section>

      {canEdit && mode === "confirm" ? (
        <ConfirmForm
          pending={confirm.isPending}
          onSubmit={(v) => confirm.mutate({ id: order.id, ...v }, done)}
          onCancel={() => setMode("view")}
        />
      ) : null}
      {canEdit && mode === "close" ? (
        <ReasonForm
          label="Why do you close the order?"
          submitLabel="Close the order"
          pending={close.isPending}
          onSubmit={(reason) => close.mutate({ id: order.id, reason }, done)}
          onCancel={() => setMode("view")}
        />
      ) : null}
      {canEdit && mode === "cancel" ? (
        <ReasonForm
          label="Why do you cancel the order?"
          submitLabel="Cancel the order"
          danger
          pending={cancel.isPending}
          onSubmit={(reason) => cancel.mutate({ id: order.id, reason }, done)}
          onCancel={() => setMode("view")}
        />
      ) : null}

      {canEdit && mode === "view" ? (
        <DocumentActions>
          {editable ? (
            <>
              <Button
                variant="primary"
                pending={submit.isPending}
                pendingLabel="Sending…"
                onClick={() => submit.mutate(order.id, done)}
              >
                Submit for approval
              </Button>
              <Button onClick={() => setMode("edit")}>Edit</Button>
              <Button variant="danger" onClick={() => setMode("cancel")}>
                Cancel order
              </Button>
            </>
          ) : null}
          {order.status === "approved" ? (
            <>
              <Button variant="primary" onClick={() => setMode("confirm")}>
                Confirm with supplier
              </Button>
              <Button onClick={() => setMode("close")}>Close</Button>
              <Button variant="danger" onClick={() => setMode("cancel")}>
                Cancel order
              </Button>
            </>
          ) : null}
          {order.status === "confirmed" ? (
            <>
              <Button onClick={() => setMode("close")}>Close</Button>
              <Button variant="danger" onClick={() => setMode("cancel")}>
                Cancel order
              </Button>
            </>
          ) : null}
        </DocumentActions>
      ) : null}
    </div>
  );
}

function ConfirmForm({
  pending,
  onSubmit,
  onCancel,
}: {
  pending: boolean;
  onSubmit: (v: { reference: string; confirmed_on: string }) => void;
  onCancel: () => void;
}) {
  const [reference, setReference] = useState("");
  const [day, setDay] = useState(() => todayIso());
  const submit = (e: FormEvent) => {
    e.preventDefault();
    if (reference.trim()) onSubmit({ reference: reference.trim(), confirmed_on: day });
  };
  return (
    <form onSubmit={submit} className="flex flex-col gap-3 border border-rule-soft bg-paper p-3">
      <Field label="Supplier reference" hint="The number or text the supplier sent to confirm the order.">
        {(p) => (
          <TextInput
            {...p}
            value={reference}
            onChange={(e) => setReference(e.target.value)}
            maxLength={100}
            required
          />
        )}
      </Field>
      <Field label="Confirmed on">
        {(p) => (
          <TextInput {...p} type="date" value={day} onChange={(e) => setDay(e.target.value)} required />
        )}
      </Field>
      <div className="flex gap-2">
        <Button
          type="submit"
          variant="primary"
          pending={pending}
          pendingLabel="Saving…"
          disabled={!reference.trim()}
        >
          Save confirmation
        </Button>
        <Button variant="quiet" onClick={onCancel}>
          Not now
        </Button>
      </div>
    </form>
  );
}

function Fact({ label, wide, children }: { label: string; wide?: boolean; children: ReactNode }) {
  return (
    <div className={wide ? "col-span-2" : ""}>
      <dt className="label-mono text-muted">{label}</dt>
      <dd className="mt-0.5">{children}</dd>
    </div>
  );
}
