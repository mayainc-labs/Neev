"use client";

import Link from "next/link";
import { useState, type ReactNode } from "react";

import { DetailSkeleton } from "@/components/erp/skeleton";
import { Amount } from "@/components/erp/amount";
import { DocStatusMark } from "@/components/erp/doc-status-mark";
import { DocumentActions } from "@/components/erp/document-actions";
import { Notice } from "@/components/erp/notice";
import { SidePanel } from "@/components/erp/page";
import { ReasonForm } from "@/components/erp/reason-form";
import { Button } from "@/components/ui/button";
import { formatDate, formatMoney, formatQty } from "@/lib/format";

import { BillForm } from "./bill-form";
import {
  DOCUMENT_KIND_LABEL,
  FLAG_LABEL,
  useBill,
  useBillMutations,
  type Bill,
  type BillLine,
} from "./use-bills";

type Mode = "view" | "edit" | "cancel";

const isZero = (v: string | null | undefined) => !v || Number(v) === 0;

/** The panel of one supplier bill: facts, lines with differences and claim information, flags, and actions. */
export function BillPanel({ id, canEdit, onClose }: { id: number; canEdit: boolean; onClose: () => void }) {
  const query = useBill(id);
  const bill = query.data;
  return (
    <SidePanel title={bill?.number ?? "Supplier bill"} onClose={onClose}>
      {query.isPending ? (
        <DetailSkeleton label="Loading bill" />
      ) : query.isError || !bill ? (
        <Notice tone="error">The bill did not load.</Notice>
      ) : (
        <BillDetail key={bill.id} bill={bill} canEdit={canEdit} />
      )}
    </SidePanel>
  );
}

function BillDetail({ bill, canEdit }: { bill: Bill; canEdit: boolean }) {
  const [mode, setMode] = useState<Mode>("view");
  const [error, setError] = useState("");
  const { submit, cancel } = useBillMutations();

  if (mode === "edit") {
    return <BillForm bill={bill} onSaved={() => setMode("view")} onCancel={() => setMode("view")} />;
  }

  const done = {
    onSuccess: () => (setError(""), setMode("view")),
    onError: (e: Error) => setError(e.message),
  };
  const editable = bill.status === "draft" || bill.status === "returned";
  const flags = bill.flag ? bill.flag.split(",").filter(Boolean) : [];
  const taxes: [string, string][] = [
    ["CGST", bill.cgst],
    ["SGST", bill.sgst],
    ["IGST", bill.igst],
    ["Cess", bill.cess],
    ["Round-off", bill.round_off],
  ];

  return (
    <div className="flex flex-col gap-6">
      {error ? (
        <Notice tone="error" onClose={() => setError("")}>
          {error}
        </Notice>
      ) : null}
      {bill.status === "returned" && bill.return_reason ? (
        <p className="rounded-sm border border-caution bg-caution-tint px-3 py-2 text-sm text-caution">
          <b className="font-[700]">Returned:</b> {bill.return_reason}
        </p>
      ) : null}
      {bill.status === "pending" ? (
        <p className="text-sm">
          Waits for approval.{" "}
          <Link href="/approvals" className="font-[650] underline">
            Open the approval queue
          </Link>
        </p>
      ) : null}
      {flags.length > 0 ? (
        <div
          className="flex flex-col gap-1.5 rounded-sm border border-caution bg-caution-tint px-3 py-2 text-sm text-caution"
          role="note"
        >
          <b className="font-[700]">Check before you approve</b>
          <ul className="list-disc pl-4">
            {flags.map((f) => (
              <li key={f}>{FLAG_LABEL[f] ?? f}</li>
            ))}
          </ul>
        </div>
      ) : null}

      <dl className="grid grid-cols-2 gap-x-4 gap-y-3 text-sm">
        <Fact label="Status">
          <DocStatusMark status={bill.status} />
        </Fact>
        <Fact label="Bill total">
          <Amount value={bill.bill_total} />
        </Fact>
        <Fact label="Supplier" wide>
          {bill.supplier_name}
        </Fact>
        <Fact label="Supplier bill">
          <span className="font-mono text-[13px]">{bill.supplier_bill_number}</span>
        </Fact>
        <Fact label="Supplier bill date">{formatDate(bill.supplier_bill_date)}</Fact>
        <Fact label="Our bill date">{formatDate(bill.bill_date)}</Fact>
        <Fact label="Document">{DOCUMENT_KIND_LABEL[bill.supplier_document_kind]}</Fact>
        {bill.reverse_charge ? <Fact label="Reverse charge">Yes</Fact> : null}
        {bill.place_of_supply_state ? (
          <Fact label="Place of supply">{bill.place_of_supply_state}</Fact>
        ) : null}
        {bill.supplier_irn ? (
          <Fact label="IRN" wide>
            <span className="break-all font-mono text-[13px]">{bill.supplier_irn}</span>
          </Fact>
        ) : null}
        {bill.notes ? (
          <Fact label="Notes" wide>
            {bill.notes}
          </Fact>
        ) : null}
      </dl>

      <section className="flex flex-col gap-1">
        <h3 className="label-mono text-muted">Lines</h3>
        <ul>
          {bill.lines.map((l) => (
            <LineItem key={l.id} line={l} />
          ))}
        </ul>
      </section>

      <section className="flex flex-col gap-1 text-sm">
        <h3 className="label-mono text-muted">Totals</h3>
        <TotalRow label="Taxable value" value={bill.taxable_value} />
        {taxes.map(([label, value]) =>
          isZero(value) ? null : <TotalRow key={label} label={label} value={value} />,
        )}
        <TotalRow label="Bill total" value={bill.bill_total} strong />
      </section>

      {canEdit && mode === "cancel" ? (
        <ReasonForm
          label="Why do you cancel the bill?"
          submitLabel="Cancel the bill"
          danger
          pending={cancel.isPending}
          onSubmit={(reason) => cancel.mutate({ id: bill.id, reason }, done)}
          onCancel={() => setMode("view")}
        />
      ) : null}

      {canEdit && mode === "view" && editable ? (
        <DocumentActions>
          <Button
            variant="primary"
            pending={submit.isPending}
            pendingLabel="Sending…"
            onClick={() => submit.mutate(bill.id, done)}
          >
            Submit for approval
          </Button>
          <Button onClick={() => setMode("edit")}>Edit</Button>
          <Button variant="danger" onClick={() => setMode("cancel")}>
            Cancel bill
          </Button>
        </DocumentActions>
      ) : null}
    </div>
  );
}

function LineItem({ line }: { line: BillLine }) {
  const differs = !isZero(line.difference);
  const short = !isZero(line.quantity_short);
  const claim = !isZero(line.open_claim_quantity) || !isZero(line.open_claim_value);
  return (
    <li className="border-b border-rule-soft py-2.5 text-sm">
      <div className="flex items-baseline justify-between gap-3">
        <span className="font-[650]">
          {line.receipt_id ? (
            <Link href={`/purchasing/receipts?id=${line.receipt_id}`} className="underline">
              {line.receipt_number}
            </Link>
          ) : (
            line.receipt_number || "GRN"
          )}
          {" · "}
          {line.kind === "goods" ? "Goods" : "Charge"}
        </span>
        <Amount value={line.amount} />
      </div>
      {line.kind === "goods" ? (
        <p className="mt-0.5 text-[13px] text-ink-2">
          Billed {line.quantity ? formatQty(line.quantity) : "—"} at{" "}
          {line.bill_rate ? formatQty(line.bill_rate) : "—"}
          {line.grn_rate ? ` · GRN rate ${formatQty(line.grn_rate)}` : ""}
          {line.billable_quantity ? ` · Could bill ${formatQty(line.billable_quantity)}` : ""}
        </p>
      ) : null}
      {differs ? (
        <p className="text-[13px] font-[550] text-caution">
          Difference from the GRN: {formatMoney(line.difference)}
        </p>
      ) : null}
      {short ? (
        <p className="text-[13px] text-ink-2">Quantity short: {formatQty(line.quantity_short!)}</p>
      ) : null}
      {claim ? (
        <p className="text-[13px] text-ink-2">
          Open claim: {line.open_claim_quantity ? formatQty(line.open_claim_quantity) : "0"} units
          {line.open_claim_value ? `, ${formatMoney(line.open_claim_value)}` : ""}
        </p>
      ) : null}
    </li>
  );
}

function TotalRow({ label, value, strong }: { label: string; value: string; strong?: boolean }) {
  return (
    <div className={`flex justify-between border-b border-rule-soft py-1.5 ${strong ? "font-[700]" : ""}`}>
      <span>{label}</span>
      <Amount value={value} />
    </div>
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
