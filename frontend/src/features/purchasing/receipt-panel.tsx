"use client";

import Link from "next/link";
import { useState, type ReactNode } from "react";

import { DetailSkeleton, FormSkeleton, ListSkeleton } from "@/components/erp/skeleton";
import { Amount } from "@/components/erp/amount";
import { DocStatusMark } from "@/components/erp/doc-status-mark";
import { Notice } from "@/components/erp/notice";
import { SidePanel } from "@/components/erp/page";
import { Button } from "@/components/ui/button";
import { useVariantNames } from "@/features/lookups/use-lookups";
import { formatDate, formatQty } from "@/lib/format";

import { LandedCostPanel } from "./landed-cost-view";
import { clearDraft, readDraft, ReceiptForm } from "./receipt-form";
import {
  CLAIM_PARTY_LABEL,
  DOCUMENT_KIND_CHOICES,
  useReceipt,
  useReceivableTrips,
  useTrip,
  type Receipt,
} from "./use-receipts";

const BILL_LABEL = { unbilled: "Not billed", part_billed: "Partly billed", billed: "Billed" } as const;

/** The panel of one receipt: the form for a draft or returned receipt, the stored values for the others. */
export function ReceiptPanel({
  id,
  canEdit,
  onClose,
}: {
  id: number;
  canEdit: boolean;
  onClose: () => void;
}) {
  const query = useReceipt(id);
  const receipt = query.data;
  return (
    <SidePanel title={receipt?.number ?? "Goods receipt"} onClose={onClose}>
      {query.isPending ? (
        <DetailSkeleton label="Loading goods receipt" />
      ) : query.isError || !receipt ? (
        <Notice tone="error">The receipt did not load.</Notice>
      ) : (
        <ReceiptDetail key={receipt.id} receipt={receipt} canEdit={canEdit} onClose={onClose} />
      )}
    </SidePanel>
  );
}

function ReceiptDetail({
  receipt,
  canEdit,
  onClose,
}: {
  receipt: Receipt;
  canEdit: boolean;
  onClose: () => void;
}) {
  const editable = receipt.status === "draft" || receipt.status === "returned";
  const trip = useTrip(editable && canEdit ? receipt.trip_id : null);
  if (editable && canEdit) {
    if (trip.isPending) return <FormSkeleton label="Loading receipt form" />;
    if (trip.isError || !trip.data)
      return <Notice tone="error">The trip of this receipt did not load.</Notice>;
    return <ReceiptForm trip={trip.data} receipt={receipt} onSaved={() => undefined} onCancelled={onClose} />;
  }
  return <ReceiptView receipt={receipt} />;
}

function ReceiptView({ receipt }: { receipt: Receipt }) {
  const variants = useVariantNames();
  const kind = DOCUMENT_KIND_CHOICES.find((c) => c.value === receipt.supplier_document_kind)?.label ?? "";
  return (
    <div className="flex flex-col gap-6">
      {receipt.status === "returned" && receipt.return_reason ? (
        <p className="rounded-sm border border-caution bg-caution-tint px-3 py-2 text-sm text-caution">
          <b className="font-[700]">Returned:</b> {receipt.return_reason}
        </p>
      ) : null}
      {receipt.status === "pending" ? (
        <p className="text-sm">
          Waits for approval.{" "}
          <Link href="/approvals" className="font-[650] underline">
            Open the approval queue
          </Link>
        </p>
      ) : null}
      <dl className="grid grid-cols-2 gap-x-4 gap-y-3 text-sm">
        <Fact label="Status">
          <DocStatusMark status={receipt.status} />
        </Fact>
        {receipt.status === "approved" ? <Fact label="Bill">{BILL_LABEL[receipt.bill_status]}</Fact> : null}
        <Fact label="Supplier" wide>
          {receipt.supplier_name}
        </Fact>
        <Fact label="Receipt date">{formatDate(receipt.receipt_date)}</Fact>
        <Fact label="Landed value">
          {receipt.total_landed_value ? <Amount value={receipt.total_landed_value} /> : "—"}
        </Fact>
        <Fact label="Supplier document" wide>
          {kind}
          {receipt.supplier_document_number ? ` · ${receipt.supplier_document_number}` : ""}
          {receipt.supplier_document_date ? ` · ${formatDate(receipt.supplier_document_date)}` : ""}
        </Fact>
        {receipt.notes ? (
          <Fact label="Notes" wide>
            {receipt.notes}
          </Fact>
        ) : null}
      </dl>

      <section className="flex flex-col gap-1">
        <h3 className="label-mono text-muted">Items</h3>
        <ul>
          {receipt.lines.map((l) => (
            <li key={l.id} className="border-b border-rule-soft py-2.5 text-sm">
              <div className="flex items-baseline justify-between gap-3">
                <span className="font-[650]">
                  {l.line_no}. {variants.names.get(l.variant_id) ?? `Item ${l.variant_id}`}
                </span>
                {l.landed_value ? <Amount value={l.landed_value} /> : null}
              </div>
              <p className="mt-0.5 text-[13px] text-ink-2">
                Declared {formatQty(l.qty_declared)} · Accepted {formatQty(l.qty_accepted)} · Damaged{" "}
                {formatQty(l.qty_damaged)}
              </p>
              {receipt.status === "approved" ? (
                <p className="text-[13px] text-muted">Billed {formatQty(l.billed_quantity)}</p>
              ) : null}
              {l.claim_party ? (
                <p className="text-[13px] text-muted">
                  Claim on the {CLAIM_PARTY_LABEL[l.claim_party].toLowerCase()}
                </p>
              ) : null}
            </li>
          ))}
        </ul>
      </section>

      {receipt.status !== "cancelled" && receipt.status !== "rejected" ? (
        <LandedCostPanel receiptId={receipt.id} />
      ) : null}
    </div>
  );
}

/** The first step of a new receipt: choose a trip that can take a receipt, then fill the form. */
export function NewReceiptPanel({
  onSaved,
  onClose,
}: {
  onSaved: (id: number) => void;
  onClose: () => void;
}) {
  return (
    <SidePanel title="New goods receipt" onClose={onClose}>
      <NewReceipt onSaved={onSaved} />
    </SidePanel>
  );
}

function NewReceipt({ onSaved }: { onSaved: (id: number) => void }) {
  // The saved half-filled form lives in sessionStorage, which only the browser has: read it in a state initialiser.
  const [tripId, setTripId] = useState<number | null>(() =>
    typeof window === "undefined" ? null : (readDraft()?.tripId ?? null),
  );
  const trip = useTrip(tripId);
  if (tripId === null) {
    return (
      <TripChooser
        onPick={(id) => {
          clearDraft();
          setTripId(id);
        }}
      />
    );
  }
  if (trip.isPending) return <FormSkeleton label="Loading receipt form" />;
  if (trip.isError || !trip.data) {
    return (
      <div className="flex flex-col gap-3">
        <Notice tone="error">The trip did not load.</Notice>
        <Button
          onClick={() => {
            clearDraft();
            setTripId(null);
          }}
        >
          Choose another trip
        </Button>
      </div>
    );
  }
  return (
    <ReceiptForm
      trip={trip.data}
      onSaved={onSaved}
      onChangeTrip={() => {
        clearDraft();
        setTripId(null);
      }}
    />
  );
}

function TripChooser({ onPick }: { onPick: (id: number) => void }) {
  const trips = useReceivableTrips();
  return (
    <section className="flex flex-col gap-3">
      <h3 className="label-mono text-muted">Which trip came in?</h3>
      {trips.isPending ? (
        <ListSkeleton label="Loading trips" />
      ) : trips.isError ? (
        <Notice tone="error">The trips did not load.</Notice>
      ) : trips.data.length === 0 ? (
        <p className="text-sm text-muted">No trip is waiting for a receipt. A manager makes a trip first.</p>
      ) : (
        <ul className="flex flex-col gap-2">
          {trips.data.map((t) => (
            <li key={t.id}>
              <button
                type="button"
                onClick={() => onPick(t.id)}
                className="flex min-h-14 w-full flex-col gap-0.5 border border-rule bg-leaf px-3 py-2.5 text-left hover:border-ink"
              >
                <span className="flex items-baseline justify-between gap-3">
                  <span className="font-mono text-[13px] font-[700]">{t.number}</span>
                  <span className="text-[13px] text-muted">{formatDate(t.dispatch_date)}</span>
                </span>
                <span className="text-sm text-ink-2">
                  {t.vehicle_number || "No vehicle"} · {t.driver_name || "No driver"} · {t.line_count}{" "}
                  {t.line_count === 1 ? "item" : "items"}
                  {t.kind === "direct" ? " · Direct" : ""}
                </span>
              </button>
            </li>
          ))}
        </ul>
      )}
    </section>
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
