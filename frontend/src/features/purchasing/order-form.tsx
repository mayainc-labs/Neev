"use client";

import { useState, type FormEvent } from "react";

import { Notice } from "@/components/erp/notice";
import { LineGrid, scrollToLine, type LineColumn } from "@/components/erp/line-grid";
import { QtyInput } from "@/components/erp/money-input";
import {
  ChoiceSelect,
  CustomerSitePicker,
  LocationPicker,
  PartyPicker,
  VariantPicker,
} from "@/components/erp/pickers";
import { Button } from "@/components/ui/button";
import { Field, TextArea, TextInput } from "@/components/ui/field";
import { useActiveVariants } from "@/features/lookups/use-lookups";
import type { ApiError } from "@/lib/api/client";
import { trimZeros } from "@/lib/decimal";
import { todayIso } from "@/lib/format";
import { errorLine } from "@/lib/line-errors";
import { useIdempotencyKey } from "@/lib/use-idempotency-key";

import { INCLUSION_LABEL, useOrderMutations, type Inclusion, type Order, type OrderIn } from "./use-orders";

type Line = {
  variant_id: number | null;
  quantity: string;
  rate: string;
  freight: Inclusion;
  unloading: Inclusion;
  other: Inclusion;
};
type Destination = "yard" | "direct_delivery";

// The start values of an AAC line. The user can change all three.
const newLine = (): Line => ({
  variant_id: null,
  quantity: "",
  rate: "",
  freight: "separate",
  unloading: "separate",
  other: "not_applicable",
});

const INCLUSION_CHOICES = (Object.keys(INCLUSION_LABEL) as Inclusion[]).map((value) => ({
  value,
  label: INCLUSION_LABEL[value],
}));

// Which header input an API code points at, so the message shows next to the input.
const FIELD_OF_CODE: Record<string, string> = {
  not_a_supplier: "supplier",
  party_inactive: "supplier",
  expected_date: "expected",
  location_required: "location",
  not_a_yard: "location",
  bad_site: "site",
  site_not_allowed: "site",
};

/** The form of a purchase order: new, or an edit of a draft or returned order. */
export function OrderForm({
  order,
  onSaved,
  onCancel,
}: {
  order?: Order;
  onSaved: (id: number) => void;
  onCancel: () => void;
}) {
  const { create, update } = useOrderMutations();
  const idem = useIdempotencyKey();
  const variants = useActiveVariants();
  const kindOf = new Map((variants.data ?? []).map((v) => [v.id, v.kind]));

  const [supplier, setSupplier] = useState<number | null>(order?.supplier_party_id ?? null);
  const [orderDate, setOrderDate] = useState(() => order?.order_date ?? todayIso());
  const [expected, setExpected] = useState(order?.expected_date ?? "");
  const [destination, setDestination] = useState<Destination>(order?.destination_kind ?? "yard");
  const [location, setLocation] = useState<number | null>(order?.location_id ?? null);
  const [customer, setCustomer] = useState<number | null>(order?.customer_party_id ?? null);
  const [site, setSite] = useState<number | null>(order?.customer_site_id ?? null);
  const [notes, setNotes] = useState(order?.notes ?? "");
  const [lines, setLines] = useState<Line[]>(
    order
      ? order.lines.map((l) => ({
          variant_id: l.variant_id,
          quantity: trimZeros(l.quantity),
          rate: trimZeros(l.rate),
          freight: l.freight_inclusion ?? "separate",
          unloading: l.unloading_inclusion ?? "separate",
          other: l.other_inclusion ?? "not_applicable",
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
      scrollToLine("order-line", index);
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
    if (destination === "yard" && location === null) checks.location = "Choose a yard.";
    if (destination === "direct_delivery" && site === null) checks.site = "Choose the customer and the site.";
    const rowChecks: Record<number, string> = {};
    lines.forEach((l, i) => {
      if (l.variant_id === null) rowChecks[i] = "Choose an item.";
      else if (!l.quantity) rowChecks[i] = "Enter the quantity.";
      else if (!l.rate) rowChecks[i] = "Enter the rate.";
    });
    setFieldErrors(checks);
    setLineMessages(rowChecks);
    setError(null);
    const firstBad = Object.keys(rowChecks)[0];
    if (Object.keys(checks).length > 0 || firstBad !== undefined) {
      if (firstBad !== undefined) scrollToLine("order-line", Number(firstBad));
      return;
    }
    const body: OrderIn = {
      supplier_party_id: supplier!,
      order_date: orderDate,
      expected_date: expected || null,
      destination_kind: destination,
      location_id: destination === "yard" ? location : null,
      customer_site_id: destination === "direct_delivery" ? site : null,
      notes,
      lines: lines.map((l) => {
        const base = { variant_id: l.variant_id!, quantity: l.quantity, rate: l.rate };
        return kindOf.get(l.variant_id!) === "aac"
          ? {
              ...base,
              freight_inclusion: l.freight,
              unloading_inclusion: l.unloading,
              other_inclusion: l.other,
            }
          : base;
      }),
    };
    const done = { onSuccess: (saved: Order) => onSaved(saved.id), onError: fail };
    if (order) update.mutate({ id: order.id, body }, done);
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
      width: "6.5rem",
      cell: (l, i) => (
        <QtyInput
          aria-label={`Quantity, line ${i + 1}`}
          value={l.quantity}
          onChange={(v) => setLine(i, { quantity: v })}
          className="w-full rounded-sm border border-ink-2 bg-leaf px-3 py-2 text-sm max-md:h-11"
        />
      ),
    },
    {
      key: "rate",
      label: "Rate ₹",
      width: "6.5rem",
      cell: (l, i) => (
        <QtyInput
          aria-label={`Rate, line ${i + 1}`}
          value={l.rate}
          onChange={(v) => setLine(i, { rate: v })}
          className="w-full rounded-sm border border-ink-2 bg-leaf px-3 py-2 text-sm max-md:h-11"
        />
      ),
    },
  ];

  return (
    <form onSubmit={submit} className="flex flex-col gap-5" noValidate>
      {error ? <Notice tone="error">{error.message}</Notice> : null}
      {order?.status === "returned" && order.return_reason ? (
        <p className="rounded-sm border border-caution bg-caution-tint px-3 py-2 text-sm text-caution">
          <b className="font-[700]">Returned:</b> {order.return_reason}
        </p>
      ) : null}
      <PartyPicker
        kind="supplier"
        label="Supplier"
        value={supplier}
        onChange={setSupplier}
        error={fieldErrors.supplier}
      />
      <div className="grid grid-cols-2 gap-3">
        <Field label="Order date">
          {(p) => (
            <TextInput
              {...p}
              type="date"
              value={orderDate}
              onChange={(e) => setOrderDate(e.target.value)}
              required
            />
          )}
        </Field>
        <Field label="Expected date" error={fieldErrors.expected}>
          {(p) => (
            <TextInput {...p} type="date" value={expected} onChange={(e) => setExpected(e.target.value)} />
          )}
        </Field>
      </div>
      <ChoiceSelect<Destination>
        label="Destination"
        value={destination}
        onChange={setDestination}
        choices={[
          { value: "yard", label: "Yard" },
          { value: "direct_delivery", label: "Direct delivery to a site" },
        ]}
      />
      {destination === "yard" ? (
        <LocationPicker
          mode="yard"
          label="Yard"
          value={location}
          onChange={setLocation}
          error={fieldErrors.location}
        />
      ) : (
        <div className="grid grid-cols-2 gap-3">
          <PartyPicker
            kind="customer"
            label="Customer"
            value={customer}
            onChange={(id) => (setCustomer(id), setSite(null))}
          />
          <CustomerSitePicker
            label="Site"
            partyId={customer}
            value={site}
            onChange={setSite}
            error={fieldErrors.site}
          />
        </div>
      )}

      <LineGrid
        label="Lines"
        idPrefix="order-line"
        rows={lines}
        rowKey={(_, i) => i}
        columns={[
          ...columns,
          {
            key: "inclusions",
            label: "Freight · Unloading · Other",
            width: "minmax(0, 2fr)",
            cell: (l, i) =>
              l.variant_id !== null && kindOf.get(l.variant_id) === "aac" ? (
                <div className="grid grid-cols-3 gap-1.5">
                  <ChoiceSelect<Inclusion>
                    bare
                    ariaLabel={`Freight, line ${i + 1}`}
                    value={l.freight}
                    onChange={(v) => setLine(i, { freight: v })}
                    choices={INCLUSION_CHOICES}
                  />
                  <ChoiceSelect<Inclusion>
                    bare
                    ariaLabel={`Unloading, line ${i + 1}`}
                    value={l.unloading}
                    onChange={(v) => setLine(i, { unloading: v })}
                    choices={INCLUSION_CHOICES}
                  />
                  <ChoiceSelect<Inclusion>
                    bare
                    ariaLabel={`Other, line ${i + 1}`}
                    value={l.other}
                    onChange={(v) => setLine(i, { other: v })}
                    choices={INCLUSION_CHOICES}
                  />
                </div>
              ) : null,
          },
        ]}
        onAdd={() => setLines((rows) => [...rows, newLine()])}
        onRemove={lines.length > 1 ? (i) => setLines((rows) => rows.filter((_, k) => k !== i)) : undefined}
        rowError={(i) => lineMessages[i]}
      />
      <p className="text-[13px] text-muted">
        Line amounts and the order total come from the server when you save.
      </p>

      <Field label="Notes">
        {(p) => <TextArea {...p} value={notes} onChange={(e) => setNotes(e.target.value)} maxLength={2000} />}
      </Field>
      <div className="flex gap-2">
        <Button type="submit" variant="primary" pending={pending} pendingLabel="Saving…">
          {order ? "Save changes" : "Save draft"}
        </Button>
        <Button variant="quiet" onClick={onCancel}>
          Not now
        </Button>
      </div>
    </form>
  );
}
