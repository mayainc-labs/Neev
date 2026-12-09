"use client";

import Link from "next/link";
import { useState } from "react";

import { DetailSkeleton } from "@/components/erp/skeleton";
import { DocStatusMark } from "@/components/erp/doc-status-mark";
import { DocumentActions } from "@/components/erp/document-actions";
import { Notice } from "@/components/erp/notice";
import { SidePanel } from "@/components/erp/page";
import { ReasonForm } from "@/components/erp/reason-form";
import { Button } from "@/components/ui/button";
import { useLocationNames, useVariantNames } from "@/features/lookups/use-lookups";
import { formatDate, formatQty } from "@/lib/format";

import { Fact, ReturnedNote } from "./doc-facts";
import { TransferForm } from "./transfer-form";
import { useTransfer, useTransferMutations, type Transfer } from "./use-transfers";

type Mode = "view" | "edit" | "cancel";

/** The panel of one transfer: facts, lines, and the actions its status allows. */
export function TransferPanel({
  id,
  canEdit,
  onClose,
}: {
  id: number;
  canEdit: boolean;
  onClose: () => void;
}) {
  const query = useTransfer(id);
  const transfer = query.data;
  return (
    <SidePanel title={transfer?.number ?? "Transfer"} onClose={onClose}>
      {query.isPending ? (
        <DetailSkeleton label="Loading transfer" />
      ) : query.isError || !transfer ? (
        <Notice tone="error">The transfer did not load.</Notice>
      ) : (
        <TransferDetail key={transfer.id} transfer={transfer} canEdit={canEdit} />
      )}
    </SidePanel>
  );
}

function TransferDetail({ transfer, canEdit }: { transfer: Transfer; canEdit: boolean }) {
  const [mode, setMode] = useState<Mode>("view");
  const [error, setError] = useState("");
  const { submit, cancel } = useTransferMutations();
  const variants = useVariantNames();
  const locations = useLocationNames();
  const place = (id: number) => locations.names.get(id) ?? `Location ${id}`;

  if (mode === "edit") {
    return (
      <TransferForm transfer={transfer} onSaved={() => setMode("view")} onCancel={() => setMode("view")} />
    );
  }

  const done = {
    onSuccess: () => (setError(""), setMode("view")),
    onError: (e: Error) => setError(e.message),
  };
  const editable = transfer.status === "draft" || transfer.status === "returned";

  return (
    <div className="flex flex-col gap-6">
      {error ? (
        <Notice tone="error" onClose={() => setError("")}>
          {error}
        </Notice>
      ) : null}
      {transfer.status === "returned" && transfer.return_reason ? (
        <ReturnedNote reason={transfer.return_reason} />
      ) : null}
      {transfer.status === "pending" ? (
        <p className="text-sm">
          Waits for approval.{" "}
          <Link href="/approvals" className="font-[650] underline">
            Open the approval queue
          </Link>
        </p>
      ) : null}

      <dl className="grid grid-cols-2 gap-x-4 gap-y-3 text-sm">
        <Fact label="Status">
          <DocStatusMark status={transfer.status} />
        </Fact>
        <Fact label="Date">{formatDate(transfer.transfer_date)}</Fact>
        <Fact label="From">{place(transfer.from_location_id)}</Fact>
        <Fact label="To">{place(transfer.to_location_id)}</Fact>
        {transfer.trip_id ? (
          <Fact label="Return trip">
            <Link href={`/logistics/trips?id=${transfer.trip_id}`} className="font-mono font-[650] underline">
              Open the trip
            </Link>
          </Fact>
        ) : null}
        {transfer.reason ? (
          <Fact label="Reason" wide>
            {transfer.reason}
          </Fact>
        ) : null}
      </dl>

      <section className="flex flex-col gap-1">
        <h3 className="label-mono text-muted">Lines</h3>
        <ul>
          {transfer.lines.map((l) => (
            <li
              key={l.line_no}
              className="flex items-baseline justify-between gap-3 border-b border-rule-soft py-2.5 text-sm"
            >
              <span className="font-[650]">{variants.names.get(l.variant_id) ?? `Item ${l.variant_id}`}</span>
              <span className="tabular-nums">{formatQty(l.quantity)}</span>
            </li>
          ))}
        </ul>
      </section>

      {canEdit && mode === "cancel" ? (
        <ReasonForm
          label="Why do you cancel the transfer?"
          submitLabel="Cancel the transfer"
          danger
          pending={cancel.isPending}
          onSubmit={(reason) => cancel.mutate({ id: transfer.id, reason }, done)}
          onCancel={() => setMode("view")}
        />
      ) : null}

      {canEdit && mode === "view" && editable ? (
        <DocumentActions>
          <Button
            variant="primary"
            pending={submit.isPending}
            pendingLabel="Sending…"
            onClick={() => submit.mutate(transfer.id, done)}
          >
            Submit for approval
          </Button>
          <Button onClick={() => setMode("edit")}>Edit</Button>
          <Button variant="danger" onClick={() => setMode("cancel")}>
            Cancel transfer
          </Button>
        </DocumentActions>
      ) : null}
    </div>
  );
}
