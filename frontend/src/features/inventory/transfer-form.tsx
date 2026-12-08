"use client";

import { useState, type FormEvent } from "react";

import { LineGrid, scrollToLine, type LineColumn } from "@/components/erp/line-grid";
import { QtyInput } from "@/components/erp/money-input";
import { Notice } from "@/components/erp/notice";
import { LocationPicker, VariantPicker } from "@/components/erp/pickers";
import { Button } from "@/components/ui/button";
import { Field, TextInput } from "@/components/ui/field";
import type { ApiError } from "@/lib/api/client";
import { trimZeros } from "@/lib/decimal";
import { todayIso } from "@/lib/format";
import { errorLine } from "@/lib/line-errors";
import { useIdempotencyKey } from "@/lib/use-idempotency-key";

import { useTransferMutations, type Transfer, type TransferIn } from "./use-transfers";

type Line = { variant_id: number | null; quantity: string };
const newLine = (): Line => ({ variant_id: null, quantity: "" });

// Which header input an API code points at, so the message shows next to the input.
const FIELD_OF_CODE: Record<string, string> = {
  same_location: "to",
  not_a_yard: "to",
  location_scope: "from",
};

/** The form of a stock transfer: new, or an edit of a draft or returned transfer. */
export function TransferForm({
  transfer,
  onSaved,
  onCancel,
}: {
  transfer?: Transfer;
  onSaved: (id: number) => void;
  onCancel: () => void;
}) {
  const { create, update } = useTransferMutations();
  const idem = useIdempotencyKey();

  const [date, setDate] = useState(() => transfer?.transfer_date ?? todayIso());
  const [from, setFrom] = useState<number | null>(transfer?.from_location_id ?? null);
  const [to, setTo] = useState<number | null>(transfer?.to_location_id ?? null);
  const [reason, setReason] = useState(transfer?.reason ?? "");
  const [lines, setLines] = useState<Line[]>(
    transfer
      ? transfer.lines.map((l) => ({ variant_id: l.variant_id, quantity: trimZeros(l.quantity) }))
      : [newLine()],
  );
  const [error, setError] = useState<ApiError | Error | null>(null);
  const [lineMessages, setLineMessages] = useState<Record<number, string>>({});
  const [fieldErrors, setFieldErrors] = useState<Record<string, string>>({});

  const setLine = (i: number, patch: Partial<Line>) =>
    setLines((rows) => rows.map((r, k) => (k === i ? { ...r, ...patch } : r)));
  const pending = create.isPending || update.isPending;

  const fail = (err: Error) => {
    const code = "code" in err ? String((err as ApiError).code) : "";
    const { index, message } = errorLine(err);
    setLineMessages({});
    setFieldErrors({});
    setError(null);
    if (index !== null && index < lines.length) {
      setLineMessages({ [index]: message });
      scrollToLine("transfer-line", index);
    } else if (FIELD_OF_CODE[code]) {
      setFieldErrors({ [FIELD_OF_CODE[code]]: err.message });
    } else {
      setError(err);
    }
  };

  const submit = (e: FormEvent) => {
    e.preventDefault();
    const checks: Record<string, string> = {};
    if (from === null) checks.from = "Choose where the stock leaves.";
    if (to === null) checks.to = "Choose where the stock goes.";
    const rowChecks: Record<number, string> = {};
    lines.forEach((l, i) => {
      if (l.variant_id === null) rowChecks[i] = "Choose an item.";
      else if (!l.quantity) rowChecks[i] = "Enter the quantity.";
    });
    setFieldErrors(checks);
    setLineMessages(rowChecks);
    setError(null);
    const firstBad = Object.keys(rowChecks)[0];
    if (Object.keys(checks).length > 0 || firstBad !== undefined) {
      if (firstBad !== undefined) scrollToLine("transfer-line", Number(firstBad));
      return;
    }
    const body: TransferIn = {
      transfer_date: date,
      from_location_id: from!,
      to_location_id: to!,
      reason,
      lines: lines.map((l) => ({ variant_id: l.variant_id!, quantity: l.quantity })),
    };
    const done = { onSuccess: (saved: Transfer) => onSaved(saved.id), onError: fail };
    if (transfer) update.mutate({ id: transfer.id, body }, done);
    else create.mutate({ body, key: idem.key }, done);
  };

  const columns: LineColumn<Line>[] = [
    {
      key: "item",
      label: "Item",
      width: "minmax(0, 2fr)",
      cell: (l, i) => (
        <VariantPicker
          bare
          ariaLabel={`Item, line ${i + 1}`}
          value={l.variant_id}
          onChange={(id) => setLine(i, { variant_id: id })}
        />
      ),
    },
    {
      key: "qty",
      label: "Quantity",
      width: "7rem",
      cell: (l, i) => (
        <QtyInput
          aria-label={`Quantity, line ${i + 1}`}
          value={l.quantity}
          onChange={(v) => setLine(i, { quantity: v })}
          className="w-full rounded-sm border border-ink-2 bg-leaf px-3 py-2 text-sm max-md:h-11"
        />
      ),
    },
  ];

  return (
    <form onSubmit={submit} className="flex flex-col gap-5" noValidate>
      {error ? <Notice tone="error">{error.message}</Notice> : null}
      {transfer?.status === "returned" && transfer.return_reason ? (
        <p className="rounded-sm border border-caution bg-caution-tint px-3 py-2 text-sm text-caution">
          <b className="font-[700]">Returned:</b> {transfer.return_reason}
        </p>
      ) : null}
      <Field label="Transfer date">
        {(p) => (
          <TextInput {...p} type="date" value={date} onChange={(e) => setDate(e.target.value)} required />
        )}
      </Field>
      <div className="grid grid-cols-2 gap-3">
        <LocationPicker mode="yard" label="From" value={from} onChange={setFrom} error={fieldErrors.from} />
        <LocationPicker mode="yard" anyYard label="To" value={to} onChange={setTo} error={fieldErrors.to} />
      </div>
      <LineGrid
        label="Lines"
        idPrefix="transfer-line"
        rows={lines}
        rowKey={(_, i) => i}
        columns={columns}
        onAdd={() => setLines((rows) => [...rows, newLine()])}
        onRemove={lines.length > 1 ? (i) => setLines((rows) => rows.filter((_, k) => k !== i)) : undefined}
        rowError={(i) => lineMessages[i]}
      />
      <Field label="Reason (optional)">
        {(p) => (
          <TextInput {...p} value={reason} onChange={(e) => setReason(e.target.value)} maxLength={500} />
        )}
      </Field>
      <div className="flex gap-2">
        <Button type="submit" variant="primary" pending={pending} pendingLabel="Saving…">
          {transfer ? "Save changes" : "Save draft"}
        </Button>
        <Button variant="quiet" onClick={onCancel}>
          Not now
        </Button>
      </div>
    </form>
  );
}
