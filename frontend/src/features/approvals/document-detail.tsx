"use client";

import { AlertTriangle, Ban, Check, CornerUpLeft, ShieldCheck } from "lucide-react";
import Link from "next/link";
import { useState } from "react";

import { Amount } from "@/components/erp/amount";
import { StatusMark } from "@/components/erp/status-mark";
import { WaitBar } from "@/components/erp/wait-bar";
import { Button } from "@/components/ui/button";
import { documentHref } from "@/lib/document-links";
import { weightForAmount } from "@/lib/weight";

import type { PendingDocument } from "./types";

type Mode = "view" | "return" | "reject" | "override";

const PROMPT: Record<Exclude<Mode, "view">, string> = {
  return: "Why do you return it? The submitter must correct this.",
  reject: "Why do you reject it? It will never post.",
  override: "Why do you approve it with this problem? The reason stays on the record.",
};

const SUBMIT: Record<Exclude<Mode, "view">, string> = {
  return: "Return with reason",
  reject: "Reject with reason",
  override: "Approve with override",
};

export function DocumentDetail({
  doc,
  onApprove,
  onReturn,
  onReject,
}: {
  doc: PendingDocument;
  /** `overrideReason` is set when the director approves a flagged document. The API checks the permission. */
  onApprove: (overrideReason?: string) => void;
  onReturn: (reason: string) => void;
  onReject: (reason: string) => void;
}) {
  const [mode, setMode] = useState<Mode>("view");
  const [reason, setReason] = useState("");
  const [error, setError] = useState("");
  const pending = doc.status === "pending_approval";
  const href = doc.documentId !== undefined ? documentHref(doc.type, doc.documentId) : null;

  function submitReason() {
    if (reason.trim().length < 5) {
      setError("Write a reason of at least 5 characters. The submitter reads it.");
      return;
    }
    if (mode === "return") onReturn(reason.trim());
    else if (mode === "reject") onReject(reason.trim());
    else onApprove(reason.trim());
    setMode("view");
  }

  return (
    <article className="flex flex-col gap-5 p-5 md:p-6">
      <header className="flex flex-col gap-2">
        <div className="flex items-center justify-between gap-3">
          <StatusMark status={doc.status} flag={doc.flag} />
          <WaitBar hours={doc.waitingHours} />
        </div>
        <h2 className="font-mono text-lg font-medium">{doc.number}</h2>
        <p className="text-sm text-muted">
          {doc.typeNote} · submitted by {doc.submittedBy}
        </p>
        {href ? (
          <Link href={href} className="w-fit text-sm font-[650] underline">
            Open the document
          </Link>
        ) : null}
      </header>

      {doc.flag && pending && (
        <p
          id="flag-note"
          className="flex gap-2 rounded-sm border border-critical bg-critical-tint px-3 py-2 text-sm text-critical"
        >
          <AlertTriangle className="mt-0.5 size-4 shrink-0" aria-hidden />
          <span>
            <b className="font-[700]">{doc.flag}.</b> Approve needs an override reason. Or return the document
            so the submitter opens a claim.
          </span>
        </p>
      )}
      {doc.returnReason && doc.status === "returned" && (
        <p className="rounded-sm border border-caution bg-caution-tint px-3 py-2 text-sm text-caution">
          <b className="font-[700]">Returned:</b> {doc.returnReason}
        </p>
      )}

      <dl className="grid grid-cols-[112px_1fr] gap-x-3 gap-y-1.5 text-sm">
        <dt className="text-muted">Party</dt>
        <dd>
          {doc.party} <span className="text-muted">· {doc.partyNote}</span>
        </dd>
        {doc.facts.map((f) => (
          <div key={f.label} className="contents">
            <dt className="text-muted">{f.label}</dt>
            <dd>{f.value}</dd>
          </div>
        ))}
      </dl>

      {doc.unitCost && (
        <div>
          <p className="text-sm text-muted">{doc.unitCost.label}</p>
          <p className="text-[44px] leading-none font-[850] tracking-[-0.02em] [font-stretch:80%] tabular-nums">
            {doc.unitCost.value}
          </p>
        </div>
      )}

      <table className="w-full border-collapse text-sm">
        <caption className="label-mono mb-1 text-left text-muted">Lines</caption>
        <tbody>
          {doc.lines.map((l) => (
            <tr key={l.label} className="border-b border-rule-soft">
              <td className="py-2 pr-3">{l.label}</td>
              <td className="py-2 text-right whitespace-nowrap">
                <Amount value={l.amount} />
              </td>
            </tr>
          ))}
          <tr className="border-t border-ink">
            <th scope="row" className="py-2.5 pr-3 text-left font-[700]">
              Total
            </th>
            <td className="py-2.5 text-right text-lg whitespace-nowrap">
              <Amount value={doc.amount} />
              <span className="label-mono block text-faint" aria-hidden>
                wght {weightForAmount(doc.amount)}
              </span>
            </td>
          </tr>
        </tbody>
      </table>

      {pending && mode === "view" && (
        <div className="sticky bottom-0 -mx-5 -mb-5 flex flex-wrap gap-2 border-t border-rule bg-leaf px-5 py-3 md:-mx-6 md:-mb-6 md:px-6">
          {doc.flag ? (
            <Button variant="primary" onClick={() => setMode("override")} aria-describedby="flag-note">
              <ShieldCheck className="size-4" aria-hidden /> Approve with override
            </Button>
          ) : (
            <Button variant="primary" onClick={() => onApprove()}>
              <Check className="size-4" aria-hidden /> Approve
            </Button>
          )}
          <Button onClick={() => setMode("return")}>
            <CornerUpLeft className="size-4" aria-hidden /> Return
          </Button>
          <Button variant="danger" onClick={() => setMode("reject")}>
            <Ban className="size-4" aria-hidden /> Reject
          </Button>
        </div>
      )}

      {pending && mode !== "view" && (
        <form
          className="flex flex-col gap-2 border-t border-rule pt-4"
          onSubmit={(e) => {
            e.preventDefault();
            submitReason();
          }}
        >
          <label htmlFor="reason" className="text-sm font-[650]">
            {PROMPT[mode]}
          </label>
          <textarea
            id="reason"
            rows={3}
            value={reason}
            onChange={(e) => {
              setReason(e.target.value);
              setError("");
            }}
            aria-invalid={Boolean(error)}
            aria-describedby={error ? "reason-error" : undefined}
            className="rounded-sm border border-ink-2 bg-leaf px-3 py-2 text-sm aria-invalid:border-critical"
          />
          {error && (
            <p id="reason-error" className="text-sm text-critical">
              {error}
            </p>
          )}
          <div className="flex gap-2">
            <Button
              type="submit"
              variant={mode === "reject" ? "danger" : mode === "override" ? "primary" : "secondary"}
            >
              {SUBMIT[mode]}
            </Button>
            <Button variant="quiet" onClick={() => setMode("view")}>
              Cancel
            </Button>
          </div>
        </form>
      )}
    </article>
  );
}
