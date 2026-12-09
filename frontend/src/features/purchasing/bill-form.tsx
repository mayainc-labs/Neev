"use client";

import { useState, type FormEvent } from "react";

import { ListSkeleton } from "@/components/erp/skeleton";
import { LineGrid, scrollToLine, type LineColumn } from "@/components/erp/line-grid";
import { MoneyInput, QtyInput } from "@/components/erp/money-input";
import { Notice } from "@/components/erp/notice";
import {
  ChoiceSelect,
  GstRegistrationPicker,
  PartyPicker,
  SupplierGstinPicker,
} from "@/components/erp/pickers";
import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import { Field, TextArea, TextInput } from "@/components/ui/field";
import { useVariantNames } from "@/features/lookups/use-lookups";
import type { ApiError } from "@/lib/api/client";
import { trimZeros } from "@/lib/decimal";
import { formatDate, formatMoney, formatQty, sumMoney, todayIso } from "@/lib/format";
import { errorLine } from "@/lib/line-errors";
import { useIdempotencyKey } from "@/lib/use-idempotency-key";

import {
  DOCUMENT_KIND_LABEL,
  useBillMutations,
  useBillable,
  type Bill,
  type BillIn,
  type BillLineIn,
  type Billable,
  type DocumentKind,
} from "./use-bills";

/** One bill line in the form. Goods lines use quantity and rate. Charge lines use the amount. */
type Line = {
  kind: "goods" | "charge";
  receipt_line_id: number | null;
  receipt_charge_id: number | null;
  label: string;
  quantity: string;
  rate: string;
  amount: string;
};

const DOCUMENT_CHOICES = (Object.keys(DOCUMENT_KIND_LABEL) as DocumentKind[]).map((value) => ({
  value,
  label: DOCUMENT_KIND_LABEL[value],
}));

// Which header input an API code points at, so the message shows next to the input.
const FIELD_OF_CODE: Record<string, string> = {
  not_a_supplier: "supplier",
  party_inactive: "supplier",
  supplier_gstin: "gstin",
  company_registration: "registration",
  duplicate_bill_number: "number",
  round_off_range: "roundOff",
  total_mismatch: "total",
};

const MONEY_SPACE = "grid grid-cols-2 gap-3";
const MONEY_CLASS = "w-full rounded-sm border border-ink-2 bg-leaf px-3 py-2 text-sm";

/** A money text that may be negative (the round-off). The value stays a string. */
function SignedMoneyInput({
  value,
  onChange,
  ...rest
}: {
  value: string;
  onChange: (v: string) => void;
  id?: string;
  className?: string;
}) {
  return (
    <input
      {...rest}
      type="text"
      inputMode="decimal"
      autoComplete="off"
      value={value}
      onChange={(e) => {
        const text = e.target.value;
        if (/^-?\d*\.?\d{0,2}$/.test(text)) onChange(text);
      }}
      onBlur={() => {
        if (value === "-" || value === "." || value === "-.") onChange("");
      }}
      className={`${rest.className ?? ""} text-right tabular-nums`}
    />
  );
}

const moneyOrZero = (v: string) => (v === "" || v === "-" || v === "." || v === "-." ? "0" : v);

/** The form of a supplier bill: new, or an edit of a draft or returned bill. */
export function BillForm({
  bill,
  onSaved,
  onCancel,
}: {
  bill?: Bill;
  onSaved: (id: number) => void;
  onCancel: () => void;
}) {
  const { create, update } = useBillMutations();
  const idem = useIdempotencyKey();
  const variants = useVariantNames();

  const [supplier, setSupplier] = useState<number | null>(bill?.supplier_party_id ?? null);
  const [kind, setKind] = useState<DocumentKind>(bill?.supplier_document_kind ?? "gst_invoice");
  const [registration, setRegistration] = useState<number | null>(bill?.company_gst_registration_id ?? null);
  const [gstin, setGstin] = useState<number | null>(bill?.supplier_gstin_id ?? null);
  const [number, setNumber] = useState(bill?.supplier_bill_number ?? "");
  const [billDate, setBillDate] = useState(bill?.supplier_bill_date ?? "");
  const [ourDate, setOurDate] = useState(() => bill?.bill_date ?? todayIso());
  const [reverse, setReverse] = useState(bill?.reverse_charge ?? false);
  const [place, setPlace] = useState(bill?.place_of_supply_state ?? "");
  const [irn, setIrn] = useState(bill?.supplier_irn ?? "");
  const [cgst, setCgst] = useState(bill ? trimZeros(bill.cgst) : "");
  const [sgst, setSgst] = useState(bill ? trimZeros(bill.sgst) : "");
  const [igst, setIgst] = useState(bill ? trimZeros(bill.igst) : "");
  const [cess, setCess] = useState(bill ? trimZeros(bill.cess) : "");
  const [roundOff, setRoundOff] = useState(bill ? trimZeros(bill.round_off) : "");
  const [total, setTotal] = useState(bill?.bill_total ?? "");
  const [notes, setNotes] = useState(bill?.notes ?? "");
  const [lines, setLines] = useState<Line[]>(
    bill
      ? bill.lines.map((l) => ({
          kind: l.kind,
          receipt_line_id: l.receipt_line_id,
          receipt_charge_id: l.receipt_charge_id,
          label: `${l.receipt_number || "GRN"} · ${l.kind === "goods" ? "Goods" : "Charge"}`,
          quantity: l.quantity ? trimZeros(l.quantity) : "",
          rate: l.bill_rate ? trimZeros(l.bill_rate) : "",
          amount: l.kind === "charge" ? l.amount : "",
        }))
      : [],
  );
  const [adding, setAdding] = useState(false);
  const [error, setError] = useState<ApiError | Error | null>(null);
  const [lineMessages, setLineMessages] = useState<Record<number, string>>({});
  const [fieldErrors, setFieldErrors] = useState<Record<string, string>>({});

  const billable = useBillable(supplier, adding);
  const setLine = (i: number, patch: Partial<Line>) =>
    setLines((rows) => rows.map((r, k) => (k === i ? { ...r, ...patch } : r)));
  const pending = create.isPending || update.isPending;

  // A plain sum of what the user typed. The API works out the line amounts, the taxable value, and the check.
  const taxesAndRoundOff = sumMoney([cgst, sgst, igst, cess, roundOff].map(moneyOrZero));

  const changeSupplier = (id: number | null) => {
    setSupplier(id);
    setGstin(null);
    // Lines belong to one supplier's GRNs.
    setLines([]);
    setAdding(false);
  };

  const fail = (err: Error) => {
    const code = "code" in err ? String((err as ApiError).code) : "";
    const { index, message } = errorLine(err);
    setLineMessages({});
    setFieldErrors({});
    setError(null);
    if (index !== null && index < lines.length) {
      setLineMessages({ [index]: message });
      scrollToLine("bill-line", index);
    } else if (FIELD_OF_CODE[code]) {
      setFieldErrors({ [FIELD_OF_CODE[code]]: err.message });
    } else {
      setError(err);
    }
  };

  const submit = (e: FormEvent) => {
    e.preventDefault();
    const checks: Record<string, string> = {};
    if (supplier === null) checks.supplier = "Choose a supplier.";
    if (!number.trim()) checks.number = "Enter the supplier's bill number.";
    if (!billDate) checks.billDate = "Enter the date on the supplier's bill.";
    if (!total) checks.total = "Enter the bill total.";
    const rowChecks: Record<number, string> = {};
    lines.forEach((l, i) => {
      if (l.kind === "goods" && (!l.quantity || !l.rate)) rowChecks[i] = "Enter the quantity and the rate.";
      if (l.kind === "charge" && !l.amount) rowChecks[i] = "Enter the amount.";
    });
    if (lines.length === 0) checks.lines = "Add at least one line.";
    setFieldErrors(checks);
    setLineMessages(rowChecks);
    setError(null);
    const firstBad = Object.keys(rowChecks)[0];
    if (Object.keys(checks).length > 0 || firstBad !== undefined) {
      if (firstBad !== undefined) scrollToLine("bill-line", Number(firstBad));
      return;
    }
    const body: BillIn = {
      supplier_party_id: supplier!,
      supplier_gstin_id: gstin,
      company_gst_registration_id: registration,
      supplier_document_kind: kind,
      supplier_bill_number: number.trim(),
      supplier_bill_date: billDate,
      bill_date: ourDate || null,
      reverse_charge: reverse,
      place_of_supply_state: place.trim() || null,
      supplier_irn: irn.trim(),
      cgst: moneyOrZero(cgst),
      sgst: moneyOrZero(sgst),
      igst: moneyOrZero(igst),
      cess: moneyOrZero(cess),
      round_off: moneyOrZero(roundOff),
      bill_total: total,
      notes,
      lines: lines.map((l): BillLineIn =>
        l.kind === "goods"
          ? { kind: "goods", receipt_line_id: l.receipt_line_id, quantity: l.quantity, bill_rate: l.rate }
          : { kind: "charge", receipt_charge_id: l.receipt_charge_id, amount: l.amount },
      ),
    };
    const done = { onSuccess: (saved: Bill) => onSaved(saved.id), onError: fail };
    if (bill) update.mutate({ id: bill.id, body }, done);
    else create.mutate({ body, key: idem.key }, done);
  };

  const addPicked = (picked: Line[]) => {
    setLines((rows) => [...rows, ...picked]);
    setAdding(false);
  };

  const columns: LineColumn<Line>[] = [
    {
      key: "source",
      label: "Line",
      width: "minmax(0, 2fr)",
      cell: (l) => <span className="py-2 text-sm font-[550]">{l.label}</span>,
    },
    {
      key: "qty",
      label: "Quantity",
      width: "6.5rem",
      cell: (l, i) =>
        l.kind === "goods" ? (
          <QtyInput
            aria-label={`Quantity, line ${i + 1}`}
            value={l.quantity}
            onChange={(v) => setLine(i, { quantity: v })}
            className={`${MONEY_CLASS} max-md:h-11`}
          />
        ) : null,
    },
    {
      key: "rate",
      label: "Rate or amount ₹",
      width: "7rem",
      cell: (l, i) =>
        l.kind === "goods" ? (
          <QtyInput
            aria-label={`Rate, line ${i + 1}`}
            value={l.rate}
            onChange={(v) => setLine(i, { rate: v })}
            className={`${MONEY_CLASS} max-md:h-11`}
          />
        ) : (
          <MoneyInput
            aria-label={`Amount, line ${i + 1}`}
            value={l.amount}
            onChange={(v) => setLine(i, { amount: v })}
            className={`${MONEY_CLASS} max-md:h-11`}
          />
        ),
    },
  ];

  return (
    <form onSubmit={submit} className="flex flex-col gap-5" noValidate>
      {error ? <Notice tone="error">{error.message}</Notice> : null}
      {bill?.status === "returned" && bill.return_reason ? (
        <p className="rounded-sm border border-caution bg-caution-tint px-3 py-2 text-sm text-caution">
          <b className="font-[700]">Returned:</b> {bill.return_reason}
        </p>
      ) : null}

      <PartyPicker
        kind="supplier"
        label="Supplier"
        value={supplier}
        onChange={changeSupplier}
        error={fieldErrors.supplier}
      />
      <ChoiceSelect<DocumentKind>
        label="Document kind"
        value={kind}
        onChange={setKind}
        choices={DOCUMENT_CHOICES}
      />
      <GstRegistrationPicker
        label="Our GST registration"
        value={registration}
        onChange={setRegistration}
        error={fieldErrors.registration}
        hint={kind === "gst_invoice" ? "A GST invoice needs it." : undefined}
      />
      <SupplierGstinPicker
        partyId={supplier}
        label="Supplier GSTIN"
        value={gstin}
        onChange={setGstin}
        error={fieldErrors.gstin}
        placeholder={supplier === null ? "Choose a supplier first" : "None"}
      />
      <div className="grid grid-cols-2 gap-3">
        <Field label="Supplier bill number" error={fieldErrors.number}>
          {(p) => (
            <TextInput {...p} value={number} onChange={(e) => setNumber(e.target.value)} maxLength={50} />
          )}
        </Field>
        <Field label="Supplier bill date" error={fieldErrors.billDate}>
          {(p) => (
            <TextInput {...p} type="date" value={billDate} onChange={(e) => setBillDate(e.target.value)} />
          )}
        </Field>
      </div>
      <div className="grid grid-cols-2 gap-3">
        <Field label="Our bill date">
          {(p) => (
            <TextInput {...p} type="date" value={ourDate} onChange={(e) => setOurDate(e.target.value)} />
          )}
        </Field>
        <Field label="Place of supply" hint="State code, 2 digits.">
          {(p) => (
            <TextInput
              {...p}
              value={place}
              onChange={(e) => setPlace(e.target.value.replace(/\D/g, ""))}
              maxLength={2}
              inputMode="numeric"
            />
          )}
        </Field>
      </div>
      <Field label="IRN (if the bill has one)">
        {(p) => <TextInput {...p} value={irn} onChange={(e) => setIrn(e.target.value)} maxLength={64} />}
      </Field>
      <label className="flex min-h-11 items-center gap-2 text-sm">
        <Checkbox checked={reverse} onChange={(e) => setReverse(e.target.checked)} />
        Reverse charge
      </label>

      <div className="flex flex-col gap-2">
        <LineGrid
          label="Lines"
          idPrefix="bill-line"
          rows={lines}
          rowKey={(l, i) => `${l.kind}-${l.receipt_line_id ?? l.receipt_charge_id ?? i}`}
          columns={columns}
          onRemove={(i) => setLines((rows) => rows.filter((_, k) => k !== i))}
          rowError={(i) => lineMessages[i]}
          empty={supplier === null ? "Choose a supplier, then add lines from its receipts." : "No lines yet."}
        />
        {fieldErrors.lines ? (
          <p role="alert" className="text-[13px] font-[550] text-critical">
            {fieldErrors.lines}
          </p>
        ) : null}
        {supplier !== null && !adding ? (
          <Button onClick={() => setAdding(true)} className="self-start max-md:h-11">
            Add lines
          </Button>
        ) : null}
        {adding ? (
          <BillablePicker
            data={billable.data}
            pending={billable.isPending}
            failed={billable.isError}
            taken={lines}
            variantName={(id) => variants.names.get(id) ?? `Item ${id}`}
            onAdd={addPicked}
            onCancel={() => setAdding(false)}
          />
        ) : null}
      </div>
      <p className="text-[13px] text-muted">
        Line amounts, the taxable value, and the check of the total come from the server when you save.
      </p>

      <fieldset className="flex flex-col gap-3">
        <legend className="label-mono mb-2 text-muted">Tax and total</legend>
        <div className={MONEY_SPACE}>
          <Field label="CGST ₹">{(p) => <MoneyInput {...p} value={cgst} onChange={setCgst} />}</Field>
          <Field label="SGST ₹">{(p) => <MoneyInput {...p} value={sgst} onChange={setSgst} />}</Field>
          <Field label="IGST ₹">{(p) => <MoneyInput {...p} value={igst} onChange={setIgst} />}</Field>
          <Field label="Cess ₹">{(p) => <MoneyInput {...p} value={cess} onChange={setCess} />}</Field>
          <Field label="Round-off ₹" hint="From -1.00 to 1.00." error={fieldErrors.roundOff}>
            {(p) => (
              <SignedMoneyInput id={p.id} className={p.className} value={roundOff} onChange={setRoundOff} />
            )}
          </Field>
          <Field label="Bill total ₹" error={fieldErrors.total}>
            {(p) => <MoneyInput {...p} value={total} onChange={setTotal} />}
          </Field>
        </div>
        <p className="text-[13px] text-ink-2">
          Taxes + round-off: <span className="font-[650] tabular-nums">{formatMoney(taxesAndRoundOff)}</span>
        </p>
      </fieldset>

      <Field label="Notes">
        {(p) => <TextArea {...p} value={notes} onChange={(e) => setNotes(e.target.value)} maxLength={2000} />}
      </Field>
      <div className="flex gap-2">
        <Button type="submit" variant="primary" pending={pending} pendingLabel="Saving…">
          {bill ? "Save changes" : "Save draft"}
        </Button>
        <Button variant="quiet" onClick={onCancel}>
          Not now
        </Button>
      </div>
    </form>
  );
}

/** The GRN lines and charges of the supplier that a bill can still cover. The user ticks some and adds them. */
function BillablePicker({
  data,
  pending,
  failed,
  taken,
  variantName,
  onAdd,
  onCancel,
}: {
  data: Billable | undefined;
  pending: boolean;
  failed: boolean;
  taken: Line[];
  variantName: (id: number) => string;
  onAdd: (lines: Line[]) => void;
  onCancel: () => void;
}) {
  const [ticked, setTicked] = useState<Set<string>>(new Set());
  const usedLines = new Set(taken.map((l) => l.receipt_line_id));
  const usedCharges = new Set(taken.map((l) => l.receipt_charge_id));
  const goods = (data?.lines ?? []).filter((l) => !usedLines.has(l.receipt_line_id));
  const charges = (data?.charges ?? []).filter((c) => !usedCharges.has(c.receipt_charge_id));

  const toggle = (key: string) =>
    setTicked((s) => {
      const next = new Set(s);
      if (next.has(key)) next.delete(key);
      else next.add(key);
      return next;
    });

  const add = () => {
    const picked: Line[] = [
      ...goods
        .filter((l) => ticked.has(`l${l.receipt_line_id}`))
        .map((l): Line => ({
          kind: "goods",
          receipt_line_id: l.receipt_line_id,
          receipt_charge_id: null,
          label: `${l.receipt_number} · ${variantName(l.variant_id)}`,
          quantity: trimZeros(l.billable_quantity),
          rate: trimZeros(l.grn_rate),
          amount: "",
        })),
      ...charges
        .filter((c) => ticked.has(`c${c.receipt_charge_id}`))
        .map((c): Line => ({
          kind: "charge",
          receipt_line_id: null,
          receipt_charge_id: c.receipt_charge_id,
          label: `${c.receipt_number} · ${c.kind}`,
          quantity: "",
          rate: "",
          amount: c.unbilled_amount,
        })),
    ];
    onAdd(picked);
  };

  return (
    <div className="flex flex-col gap-3 border border-rule-soft bg-paper p-3">
      <h4 className="label-mono text-muted">Not yet billed</h4>
      {pending ? <ListSkeleton label="Loading billable items" /> : null}
      {failed ? <Notice tone="error">The billable list did not load.</Notice> : null}
      {data && goods.length === 0 && charges.length === 0 ? (
        <p className="text-sm text-muted">Nothing is left to bill for this supplier.</p>
      ) : null}
      <ul className="flex flex-col">
        {goods.map((l) => (
          <li key={`l${l.receipt_line_id}`} className="border-b border-rule-soft last:border-b-0">
            <label className="flex min-h-11 cursor-pointer items-center gap-3 py-2 text-sm">
              <Checkbox
                checked={ticked.has(`l${l.receipt_line_id}`)}
                onChange={() => toggle(`l${l.receipt_line_id}`)}
              />
              <span className="min-w-0 flex-1">
                <span className="block font-[650]">
                  {l.receipt_number} · {variantName(l.variant_id)}
                </span>
                <span className="block text-[13px] text-ink-2">
                  {formatDate(l.receipt_date)} · To bill {formatQty(l.billable_quantity)} of{" "}
                  {formatQty(l.base_quantity)} · GRN rate {formatQty(l.grn_rate)}
                </span>
              </span>
            </label>
          </li>
        ))}
        {charges.map((c) => (
          <li key={`c${c.receipt_charge_id}`} className="border-b border-rule-soft last:border-b-0">
            <label className="flex min-h-11 cursor-pointer items-center gap-3 py-2 text-sm">
              <Checkbox
                checked={ticked.has(`c${c.receipt_charge_id}`)}
                onChange={() => toggle(`c${c.receipt_charge_id}`)}
              />
              <span className="min-w-0 flex-1">
                <span className="block font-[650]">
                  {c.receipt_number} · {c.kind}
                </span>
                <span className="block text-[13px] text-ink-2">
                  {formatDate(c.receipt_date)} · To bill {formatMoney(c.unbilled_amount)} of{" "}
                  {formatMoney(c.amount)}
                </span>
              </span>
            </label>
          </li>
        ))}
      </ul>
      <div className="flex gap-2">
        <Button variant="primary" disabled={ticked.size === 0} onClick={add}>
          Add selected
        </Button>
        <Button variant="quiet" onClick={onCancel}>
          Not now
        </Button>
      </div>
    </div>
  );
}
