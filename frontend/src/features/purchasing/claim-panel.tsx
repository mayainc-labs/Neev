"use client";

import Link from "next/link";
import { useState, type ReactNode } from "react";

import { DetailSkeleton } from "@/components/erp/skeleton";
import { Amount } from "@/components/erp/amount";
import { DocStatusMark } from "@/components/erp/doc-status-mark";
import { DocumentActions } from "@/components/erp/document-actions";
import { MoneyInput } from "@/components/erp/money-input";
import { Notice } from "@/components/erp/notice";
import { ReasonForm } from "@/components/erp/reason-form";
import { Button } from "@/components/ui/button";
import { Field } from "@/components/ui/field";
import { compareMoney, formatDateTime, formatMoney, formatQty } from "@/lib/format";

import { useClaim, useWriteOff, type Claim } from "./use-claims";

/** The detail of one claim: facts, the write-off history, and "Ask to write off". */
export function ClaimDetail({ id, canEdit }: { id: number; canEdit: boolean }) {
  const query = useClaim(id);
  if (query.isPending) return <DetailSkeleton label="Loading claim" />;
  if (query.isError || !query.data) return <Notice tone="error">The claim did not load.</Notice>;
  return <ClaimBody key={query.data.id} claim={query.data} canEdit={canEdit} />;
}

function ClaimBody({ claim, canEdit }: { claim: Claim; canEdit: boolean }) {
  const [asking, setAsking] = useState(false);
  const [amount, setAmount] = useState("");
  const [error, setError] = useState("");
  const [sent, setSent] = useState(false);
  const writeOff = useWriteOff();
  // Only a convenience: the API refuses a write-off above the open balance or on a closed claim.
  const hasBalance = compareMoney(claim.open_balance, "0.00") > 0;
  const canAsk = canEdit && hasBalance && (claim.status === "open" || claim.status === "partly_written_off");
  const amountOk = amount !== "" && compareMoney(amount, "0.00") > 0;

  return (
    <div className="flex flex-col gap-6">
      {sent ? (
        <Notice tone="done" onClose={() => setSent(false)}>
          The request went to the director for approval.
        </Notice>
      ) : null}
      <dl className="grid grid-cols-2 gap-x-4 gap-y-3 text-sm">
        <Fact label="Status">
          <DocStatusMark status={claim.status} />
        </Fact>
        <Fact label="Open balance">
          <Amount value={claim.open_balance} />
        </Fact>
        <Fact label={claim.party_kind === "supplier" ? "Claim on supplier" : "Claim on transporter"} wide>
          {claim.party_name}
        </Fact>
        <Fact label="GRN">
          <Link
            href={`/purchasing/receipts?id=${claim.receipt_id}`}
            className="font-mono text-[13px] font-[650] underline"
          >
            {claim.receipt_number}
          </Link>{" "}
          <span className="text-muted">line {claim.receipt_line_no}</span>
        </Fact>
        <Fact label="Item">{claim.variant_name}</Fact>
        <Fact label="Quantity lost">{formatQty(claim.quantity)}</Fact>
        <Fact label="Claim amount">
          <Amount value={claim.amount} />
        </Fact>
        <Fact label="Written off">
          <Amount value={claim.written_off_amount} />
        </Fact>
      </dl>

      <section className="flex flex-col gap-1">
        <h3 className="label-mono text-muted">Write-offs</h3>
        {claim.write_offs.length === 0 ? (
          <p className="py-2 text-sm text-muted">No write-off yet.</p>
        ) : (
          <ul>
            {claim.write_offs.map((w) => (
              <li key={w.id} className="border-b border-rule-soft py-2.5 text-sm">
                <div className="flex items-baseline justify-between gap-3">
                  <span className="font-mono text-[13px]">{w.number}</span>
                  <Amount value={w.amount} />
                </div>
                <div className="mt-1 flex flex-wrap items-center gap-2">
                  <DocStatusMark status={w.status} />
                  <span className="text-[13px] text-muted">
                    Asked {formatDateTime(w.created_at)}
                    {w.decided_at ? ` · Decided ${formatDateTime(w.decided_at)}` : ""}
                  </span>
                </div>
                <p className="mt-1 text-[13px] text-ink-2">{w.reason}</p>
              </li>
            ))}
          </ul>
        )}
        {claim.write_offs.some((w) => w.status === "pending") ? (
          <p className="pt-2 text-sm">
            A write-off waits for approval.{" "}
            <Link href="/approvals" className="font-[650] underline">
              Open the approval queue
            </Link>
          </p>
        ) : null}
      </section>

      {canAsk && asking ? (
        <ReasonForm
          label="Why do you write off this amount?"
          submitLabel="Send for approval"
          pending={writeOff.isPending}
          error={error}
          canSubmit={amountOk}
          extra={
            <Field
              label="Amount to write off"
              hint={`Open balance: ${formatMoney(claim.open_balance)}. The director decides.`}
            >
              {(p) => <MoneyInput {...p} value={amount} onChange={setAmount} placeholder="0.00" />}
            </Field>
          }
          onSubmit={(reason) =>
            writeOff.mutate(
              { id: claim.id, amount, reason },
              {
                onSuccess: () => {
                  setError("");
                  setAsking(false);
                  setAmount("");
                  setSent(true);
                },
                onError: (e) => setError(e.message),
              },
            )
          }
          onCancel={() => {
            setAsking(false);
            setError("");
          }}
        />
      ) : null}

      {canAsk && !asking ? (
        <DocumentActions>
          <Button variant="primary" onClick={() => setAsking(true)}>
            Ask to write off
          </Button>
        </DocumentActions>
      ) : null}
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
