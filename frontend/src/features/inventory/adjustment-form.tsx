"use client";

import { useState, type FormEvent } from "react";

import { LineGrid, scrollToLine, type LineColumn } from "@/components/erp/line-grid";
import { QtyInput } from "@/components/erp/money-input";
import { Notice } from "@/components/erp/notice";
import { ChoiceSelect, LocationPicker, VariantPicker } from "@/components/erp/pickers";
import { Button } from "@/components/ui/button";
import { Field, TextArea, TextInput } from "@/components/ui/field";
import type { ApiError } from "@/lib/api/client";
import { trimZeros } from "@/lib/decimal";
import { todayIso } from "@/lib/format";
import { errorLine } from "@/lib/line-errors";
import { useIdempotencyKey } from "@/lib/use-idempotency-key";

import { useAdjustmentMutations, type Adjustment, type AdjustmentIn } from "./use-adjustments";

type ReasonKind = AdjustmentIn["reason_kind"];

export const REASON_KIND_LABEL: Record<ReasonKind, string> = {
  damage: "Damage",
  breakage: "Breakage",
  shortage: "Shortage",
  excess: "Excess",
  count_correction: "Count correction",
};

const KIND_CHOICES = (Object.keys(REASON_KIND_LABEL) as ReasonKind[]).map((value) => ({
  value,
  label: REASON_KIND_LABEL[value],
}));

type Line = { variant_id: number | null; quantity: string; unit_cost: string };
const newLine = (): Line => ({ variant_id: null, quantity: "", unit_cost: "" });

// Which header input an API code points at, so the message shows next to the input.
const FIELD_OF_CODE: Record<string, string> = {
  not_a_yard: "location",
  location_scope: "location",
  reason_required: "reason",
};

/** A signed quantity: a minus sign, digits, and up to 4 places. The value stays a string. */
function SignedQtyInput({
  value,
  onChange,
  ...rest
}: {
  value: string;
  onChange: (v: string) => void;
  className?: string;
  "aria-label"?: string;
}) {
  return (
    <input
      {...rest}
      type="text"
      inputMode="decimal"
      autoComplete="off"
      value={value}
      onChange={(e) => {
        const text = e.target.value.replace(/−/g, "-");
        if (/^-?\d*\.?\d{0,4}$/.test(text)) onChange(text);
      }}
      onBlur={() => {
        if (value === "-" || value === "." || value === "-.") onChange("");
      }}
      className={`${rest.className ?? ""} text-right tabular-nums`}
    />
  );
}

/** The form of a stock adjustment: new, or an edit of a draft or returned adjustment. */
export function AdjustmentForm({
  adjustment,
  onSaved,
  onCancel,
}: {
  adjustment?: Adjustment;
  onSaved: (id: number) => void;
  onCancel: () => void;
}) {
  const { create, update } = useAdjustmentMutations();
  const idem = useIdempotencyKey();

  const [date, setDate] = useState(() => adjustment?.adjustment_date ?? todayIso());
  const [location, setLocation] = useState<number | null>(adjustment?.location_id ?? null);
  const [kind, setKind] = useState<ReasonKind>(adjustment?.reason_kind ?? "count_correction");
  const [reason, setReason] = useState(adjustment?.reason ?? "");
  const [lines, setLines] = useState<Line[]>(
    adjustment
      ? adjustment.lines.map((l) => ({
          variant_id: l.variant_id,
          quantity: trimZeros(l.quantity),
          unit_cost: l.unit_cost === null ? "" : trimZeros(l.unit_cost),
        }))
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
      scrollToLine("adjustment-line", index);
    } else if (FIELD_OF_CODE[code]) {
      setFieldErrors({ [FIELD_OF_CODE[code]]: err.message });
    } else {
      setError(err);
    }
  };

  const submit = (e: FormEvent) => {
    e.preventDefault();
    const checks: Record<string, string> = {};
    if (location === null) checks.location = "Choose a yard.";
    if (!reason.trim()) checks.reason = "Say why stock changes.";
    const rowChecks: Record<number, string> = {};
    lines.forEach((l, i) => {
      if (l.variant_id === null) rowChecks[i] = "Choose an item.";
      else if (!l.quantity || l.quantity === "-")
        rowChecks[i] = "Enter the quantity. Use a minus sign to take stock out.";
      else if (!l.quantity.startsWith("-") && !l.unit_cost)
        rowChecks[i] = "Enter the documented unit cost for stock that goes in.";
    });
    setFieldErrors(checks);
    setLineMessages(rowChecks);
    setError(null);
    const firstBad = Object.keys(rowChecks)[0];
    if (Object.keys(checks).length > 0 || firstBad !== undefined) {
      if (firstBad !== undefined) scrollToLine("adjustment-line", Number(firstBad));
      return;
    }
    const body: AdjustmentIn = {
      adjustment_date: date,
      location_id: location!,
      reason_kind: kind,
      reason: reason.trim(),
      lines: lines.map((l) => ({
        variant_id: l.variant_id!,
        quantity: l.quantity,
        unit_cost: l.quantity.startsWith("-") ? null : l.unit_cost,
      })),
    };
    const done = { onSuccess: (saved: Adjustment) => onSaved(saved.id), onError: fail };
    if (adjustment) update.mutate({ id: adjustment.id, body }, done);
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
      label: "Quantity (− out, + in)",
      width: "8rem",
      cell: (l, i) => (
        <SignedQtyInput
          aria-label={`Quantity, line ${i + 1}`}
          value={l.quantity}
          onChange={(v) => setLine(i, { quantity: v, ...(v.startsWith("-") ? { unit_cost: "" } : {}) })}
          className="w-full rounded-sm border border-ink-2 bg-leaf px-3 py-2 text-sm max-md:h-11"
        />
      ),
    },
    {
      key: "unit_cost",
      label: "Unit cost (in)",
      width: "8rem",
      cell: (l, i) =>
        l.quantity.startsWith("-") ? (
          <span className="text-xs text-muted">Pool cost</span>
        ) : (
          <QtyInput
            aria-label={`Unit cost, line ${i + 1}`}
            value={l.unit_cost}
            onChange={(v) => setLine(i, { unit_cost: v })}
            className="w-full rounded-sm border border-ink-2 bg-leaf px-3 py-2 text-sm max-md:h-11"
          />
        ),
    },
  ];

  return (
    <form onSubmit={submit} className="flex flex-col gap-5" noValidate>
      {error ? <Notice tone="error">{error.message}</Notice> : null}
      {adjustment?.status === "returned" && adjustment.return_reason ? (
        <p className="rounded-sm border border-caution bg-caution-tint px-3 py-2 text-sm text-caution">
          <b className="font-[700]">Returned:</b> {adjustment.return_reason}
        </p>
      ) : null}
      <div className="grid grid-cols-2 gap-3">
        <Field label="Adjustment date">
          {(p) => (
            <TextInput {...p} type="date" value={date} onChange={(e) => setDate(e.target.value)} required />
          )}
        </Field>
        <ChoiceSelect<ReasonKind>
          label="Reason kind"
          value={kind}
          onChange={setKind}
          choices={KIND_CHOICES}
        />
      </div>
      <LocationPicker
        mode="yard"
        label="Yard"
        value={location}
        onChange={setLocation}
        error={fieldErrors.location}
      />
      <Field label="Reason" error={fieldErrors.reason}>
        {(p) => (
          <TextArea {...p} value={reason} onChange={(e) => setReason(e.target.value)} maxLength={500} />
        )}
      </Field>
      <LineGrid
        label="Lines"
        idPrefix="adjustment-line"
        rows={lines}
        rowKey={(_, i) => i}
        columns={columns}
        onAdd={() => setLines((rows) => [...rows, newLine()])}
        onRemove={lines.length > 1 ? (i) => setLines((rows) => rows.filter((_, k) => k !== i)) : undefined}
        rowError={(i) => lineMessages[i]}
      />
      <div className="flex gap-2">
        <Button type="submit" variant="primary" pending={pending} pendingLabel="Saving…">
          {adjustment ? "Save changes" : "Save draft"}
        </Button>
        <Button variant="quiet" onClick={onCancel}>
          Not now
        </Button>
      </div>
    </form>
  );
}
