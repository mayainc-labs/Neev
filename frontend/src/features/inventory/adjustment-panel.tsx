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
import { AdjustmentForm, REASON_KIND_LABEL } from "./adjustment-form";
import { useAdjustment, useAdjustmentMutations, type Adjustment } from "./use-adjustments";

type Mode = "view" | "edit" | "cancel";

/** The panel of one adjustment: facts, lines, and the actions its status allows. */
export function AdjustmentPanel({
  id,
  canEdit,
  onClose,
}: {
  id: number;
  canEdit: boolean;
  onClose: () => void;
}) {
  const query = useAdjustment(id);
  const adjustment = query.data;
  return (
    <SidePanel title={adjustment?.number ?? "Adjustment"} onClose={onClose}>
      {query.isPending ? (
        <DetailSkeleton label="Loading adjustment" />
      ) : query.isError || !adjustment ? (
        <Notice tone="error">The adjustment did not load.</Notice>
      ) : (
        <AdjustmentDetail key={adjustment.id} adjustment={adjustment} canEdit={canEdit} />
      )}
    </SidePanel>
  );
}

function AdjustmentDetail({ adjustment, canEdit }: { adjustment: Adjustment; canEdit: boolean }) {
  const [mode, setMode] = useState<Mode>("view");
  const [error, setError] = useState("");
  const { submit, cancel } = useAdjustmentMutations();
  const variants = useVariantNames();
  const locations = useLocationNames();
  const place = (id: number) => locations.names.get(id) ?? `Location ${id}`;

  if (mode === "edit") {
    return (
      <AdjustmentForm
        adjustment={adjustment}
        onSaved={() => setMode("view")}
        onCancel={() => setMode("view")}
      />
    );
  }

  const done = {
    onSuccess: () => (setError(""), setMode("view")),
    onError: (e: Error) => setError(e.message),
  };
  const editable = adjustment.status === "draft" || adjustment.status === "returned";

  return (
    <div className="flex flex-col gap-6">
      {error ? (
        <Notice tone="error" onClose={() => setError("")}>
          {error}
        </Notice>
      ) : null}
      {adjustment.status === "returned" && adjustment.return_reason ? (
        <ReturnedNote reason={adjustment.return_reason} />
      ) : null}
      {adjustment.status === "pending" ? (
        <p className="text-sm">
          Waits for approval.{" "}
          <Link href="/approvals" className="font-[650] underline">
            Open the approval queue
          </Link>
        </p>
      ) : null}

      <dl className="grid grid-cols-2 gap-x-4 gap-y-3 text-sm">
        <Fact label="Status">
          <DocStatusMark status={adjustment.status} />
        </Fact>
        <Fact label="Date">{formatDate(adjustment.adjustment_date)}</Fact>
        <Fact label="Yard">{place(adjustment.location_id)}</Fact>
        <Fact label="Reason kind">{REASON_KIND_LABEL[adjustment.reason_kind]}</Fact>
        <Fact label="Reason" wide>
          {adjustment.reason}
        </Fact>
      </dl>

      <section className="flex flex-col gap-1">
        <h3 className="label-mono text-muted">Lines</h3>
        <ul>
          {adjustment.lines.map((l) => (
            <li
              key={l.line_no}
              className="flex items-baseline justify-between gap-3 border-b border-rule-soft py-2.5 text-sm"
            >
              <span className="font-[650]">{variants.names.get(l.variant_id) ?? `Item ${l.variant_id}`}</span>
              <span className="tabular-nums">
                {l.quantity.startsWith("-") ? "−" : "+"}
                {formatQty(l.quantity.replace("-", ""))}
                {l.unit_cost !== null ? (
                  <span className="ml-2 text-muted">at {formatQty(l.unit_cost)} each</span>
                ) : null}
              </span>
            </li>
          ))}
        </ul>
      </section>

      {canEdit && mode === "cancel" ? (
        <ReasonForm
          label="Why do you cancel the adjustment?"
          submitLabel="Cancel the adjustment"
          danger
          pending={cancel.isPending}
          onSubmit={(reason) => cancel.mutate({ id: adjustment.id, reason }, done)}
          onCancel={() => setMode("view")}
        />
      ) : null}

      {canEdit && mode === "view" && editable ? (
        <DocumentActions>
          <Button
            variant="primary"
            pending={submit.isPending}
            pendingLabel="Sending…"
            onClick={() => submit.mutate(adjustment.id, done)}
          >
            Submit for approval
          </Button>
          <Button onClick={() => setMode("edit")}>Edit</Button>
          <Button variant="danger" onClick={() => setMode("cancel")}>
            Cancel adjustment
          </Button>
        </DocumentActions>
      ) : null}
    </div>
  );
}
