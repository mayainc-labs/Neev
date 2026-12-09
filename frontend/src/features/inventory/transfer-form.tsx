"use client";

import { useState, type FormEvent } from "react";

import { LineGrid, scrollToLine, type LineColumn } from "@/components/erp/line-grid";
import { QtyInput } from "@/components/erp/money-input";
import { Notice } from "@/components/erp/notice";
import { ChoiceSelect, LocationPicker, VariantPicker } from "@/components/erp/pickers";
import { Button } from "@/components/ui/button";
import { Field, TextInput } from "@/components/ui/field";
import type { ApiError } from "@/lib/api/client";
import { trimZeros } from "@/lib/decimal";
import { todayIso } from "@/lib/format";
import { errorLine } from "@/lib/line-errors";
import { useIdempotencyKey } from "@/lib/use-idempotency-key";
import { useLocationList } from "@/features/lookups/use-lookups";
import { useTrip, useTrips } from "@/features/logistics/use-trips";
import { TRANSFER_TOUR } from "@/features/onboarding/tours";
import { TourButton } from "@/features/onboarding/tour-button";
import { useTour } from "@/features/onboarding/use-tour";

import { useTransitStock } from "./use-stock";

import { useTransferMutations, type Transfer, type TransferIn } from "./use-transfers";

type Line = { variant_id: number | null; quantity: string; lot_id: number | null };
const newLine = (): Line => ({ variant_id: null, quantity: "", lot_id: null });
const NONE = "";

// Which header input an API code points at, so the message shows next to the input.
const FIELD_OF_CODE: Record<string, string> = {
  same_location: "to",
  not_a_yard: "to",
  location_scope: "from",
  transfer_trip_kind: "trip",
  transfer_trip_cancelled: "trip",
  transfer_trip_used: "trip",
  transfer_trip_source: "from",
  transfer_trip_target: "to",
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
      ? transfer.lines.map((l) => ({
          variant_id: l.variant_id,
          quantity: trimZeros(l.quantity),
          lot_id: l.lot_id,
        }))
      : [newLine()],
  );
  const [tripId, setTripId] = useState<string>(transfer?.trip_id ? String(transfer.trip_id) : NONE);
  const fromTrip = tripId !== NONE;
  const trips = useTrips();
  const trip = useTrip(fromTrip ? Number(tripId) : null);
  const transitPlaces = useLocationList("in_transit");
  const transit = useTransitStock();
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
      else if (fromTrip && l.lot_id === null) rowChecks[i] = "Choose the lot in transit.";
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
      trip_id: fromTrip ? Number(tripId) : null,
      lines: lines.map((l) => ({
        variant_id: l.variant_id!,
        quantity: l.quantity,
        lot_id: fromTrip ? l.lot_id : null,
      })),
    };
    const done = { onSuccess: (saved: Transfer) => onSaved(saved.id), onError: fail };
    if (transfer) update.mutate({ id: transfer.id, body }, done);
    else create.mutate({ body, key: idem.key }, done);
  };

  // An open return trip fills the transfer: from in transit, to the trip's yard, with the trip's load.
  const tripChoices = [
    { value: NONE, label: "None: a move between yards" },
    ...(trips.data ?? [])
      .filter((t) => (t.kind === "return" && t.status === "open") || String(t.id) === tripId)
      .map((t) => ({ value: String(t.id), label: `${t.number} · ${t.vehicle_number || "no vehicle"}` })),
  ];
  const lotsOf = (variantId: number | null) => (transit.data ?? []).filter((r) => r.variant_id === variantId);
  const fillFromTrip = () => {
    const t = trip.data;
    if (!t) return;
    const lots = transit.data ?? [];
    const place =
      lots.find((r) => r.variant_id === t.lines[0]?.variant_id)?.location_id ??
      transitPlaces.data?.[0]?.id ??
      null;
    setFrom(place);
    setTo(t.return_location_id ?? null);
    setLines(
      t.lines.map((l) => {
        const candidates = lots.filter((r) => r.variant_id === l.variant_id);
        return {
          variant_id: l.variant_id,
          quantity: trimZeros(l.dispatched_quantity),
          lot_id: candidates.length === 1 ? candidates[0].lot_id : null,
        };
      }),
    );
    if (!reason) setReason(`Load came back on ${t.number}`);
    setLineMessages({});
    setFieldErrors({});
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
  if (fromTrip) {
    columns.push({
      key: "lot",
      label: "Lot in transit",
      width: "minmax(0, 1.4fr)",
      cell: (l, i) => (
        <ChoiceSelect<string>
          bare
          ariaLabel={`Lot in transit, line ${i + 1}`}
          value={l.lot_id === null ? NONE : String(l.lot_id)}
          onChange={(v) => setLine(i, { lot_id: v === NONE ? null : Number(v) })}
          choices={[
            { value: NONE, label: "Choose the lot" },
            ...lotsOf(l.variant_id).map((r) => ({
              value: String(r.lot_id),
              label: `Lot ${r.lot_id} · ${trimZeros(r.quantity)} left`,
            })),
            ...(l.lot_id !== null && !lotsOf(l.variant_id).some((r) => r.lot_id === l.lot_id)
              ? [{ value: String(l.lot_id), label: `Lot ${l.lot_id}` }]
              : []),
          ]}
        />
      ),
    });
  }

  const tour = useTour("tour.transfer", TRANSFER_TOUR, !transfer);

  return (
    <form onSubmit={submit} className="flex flex-col gap-5" noValidate>
      {error ? <Notice tone="error">{error.message}</Notice> : null}
      {transfer?.status === "returned" && transfer.return_reason ? (
        <p className="rounded-sm border border-caution bg-caution-tint px-3 py-2 text-sm text-caution">
          <b className="font-[700]">Returned:</b> {transfer.return_reason}
        </p>
      ) : null}
      {!transfer ? (
        <div className="-mb-3 flex justify-end">
          <TourButton onClick={() => void tour.start()} />
        </div>
      ) : null}
      <Field label="Transfer date">
        {(p) => (
          <TextInput {...p} type="date" value={date} onChange={(e) => setDate(e.target.value)} required />
        )}
      </Field>
      <div data-tour="transfer-trip" className="flex flex-col gap-2">
        <ChoiceSelect<string>
          label="From trip (a load that came back)"
          value={tripId}
          onChange={setTripId}
          choices={tripChoices}
          error={fieldErrors.trip}
        />
        {fromTrip ? (
          <div className="flex items-center justify-between gap-3">
            <p className="text-[13px] text-muted">
              Fill the places and items from the return trip, then check the counts.
            </p>
            <Button variant="quiet" onClick={fillFromTrip} disabled={!trip.data || transit.isPending}>
              Fill from trip
            </Button>
          </div>
        ) : null}
      </div>
      <div data-tour="transfer-places" className="grid grid-cols-2 gap-3">
        <LocationPicker
          mode={fromTrip ? "in_transit" : "yard"}
          label="From"
          value={from}
          onChange={setFrom}
          error={fieldErrors.from}
        />
        <LocationPicker mode="yard" anyYard label="To" value={to} onChange={setTo} error={fieldErrors.to} />
      </div>
      <div data-tour="transfer-lines">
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
      </div>
      <Field label="Reason (optional)">
        {(p) => (
          <TextInput {...p} value={reason} onChange={(e) => setReason(e.target.value)} maxLength={500} />
        )}
      </Field>
      <div data-tour="transfer-save" className="flex gap-2">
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
