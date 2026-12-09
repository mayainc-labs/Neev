"use client";

import { useState, type FormEvent } from "react";

import { Notice } from "@/components/erp/notice";
import { LineGrid, scrollToLine, type LineColumn } from "@/components/erp/line-grid";
import { QtyInput } from "@/components/erp/money-input";
import { ChoiceSelect, LocationPicker, PartyPicker, VariantPicker } from "@/components/erp/pickers";
import { Button } from "@/components/ui/button";
import { Field, TextArea, TextInput } from "@/components/ui/field";
import { useDrivers, useVehicles } from "@/features/lookups/use-lookups";
import type { ApiError } from "@/lib/api/client";
import { trimZeros } from "@/lib/decimal";
import { todayIso } from "@/lib/format";
import { errorLine } from "@/lib/line-errors";
import { useIdempotencyKey } from "@/lib/use-idempotency-key";
import { TRIP_TOUR } from "@/features/onboarding/tours";
import { TourButton } from "@/features/onboarding/tour-button";
import { useTour } from "@/features/onboarding/use-tour";

import {
  ALLOCATION_LABEL,
  BASIS_LABEL,
  CHARGE_LABEL,
  useTrip,
  useTripMutations,
  useTrips,
  type AllocationMethod,
  type ChargeKind,
  type RateBasis,
  type Trip,
  type TripIn,
  type TripKind,
} from "./use-trips";

type Line = { line_no?: number; variant_id: number | null; quantity: string };
type Charge = {
  id?: number;
  kind: ChargeKind;
  payee: number | null;
  basis: RateBasis;
  rate: string;
  method: AllocationMethod;
  reason: string;
  /** Kept from the saved charge; this form has no input for it. */
  description: string;
};

const NONE = "";
const OTHER = "other";
const newLine = (): Line => ({ variant_id: null, quantity: "" });
const newCharge = (): Charge => ({
  kind: "freight",
  payee: null,
  basis: "per_trip",
  rate: "",
  method: "weight",
  reason: "",
  description: "",
});

const KIND_CHOICES: { value: TripKind; label: string }[] = [
  { value: "purchase", label: "Purchase: goods to our yard" },
  { value: "direct", label: "Direct delivery to a site" },
  { value: "transfer", label: "Transfer between yards" },
  { value: "return", label: "Return to yard: a load the customer refused" },
];
const toChoices = <T extends string>(labels: Record<T, string>) =>
  (Object.keys(labels) as T[]).map((value) => ({ value, label: labels[value] }));

// Which header input an API code points at, so the message shows next to the input.
const FIELD_OF_CODE: Record<string, string> = {
  transporter_kind: "transporter",
  party_inactive: "transporter",
  vehicle_number: "vehicle",
  vehicle_inactive: "vehicle",
  vehicle_transporter: "vehicle",
  driver_inactive: "driver",
  eway_dates: "eway",
  return_of_trip: "returnOf",
  return_of_trip_kind: "returnOf",
  return_of_trip_cancelled: "returnOf",
  return_date: "dispatch",
  return_location: "returnLocation",
  return_location_kind: "returnLocation",
  location_inactive: "returnLocation",
  return_reason: "returnReason",
};

const inputClass = "w-full rounded-sm border border-ink-2 bg-leaf px-3 py-2 text-sm max-md:h-11";

/** The form of a trip: new, or an edit of an open trip. The server works out each charge amount. */
export function TripForm({
  trip,
  onSaved,
  onCancel,
}: {
  trip?: Trip;
  onSaved: (id: number) => void;
  onCancel: () => void;
}) {
  const { create, update } = useTripMutations();
  const idem = useIdempotencyKey();
  const vehicles = useVehicles();
  const drivers = useDrivers();

  const [kind, setKind] = useState<TripKind>(trip?.kind ?? "purchase");
  const [transporter, setTransporter] = useState<number | null>(trip?.transporter_party_id ?? null);
  const [vehicle, setVehicle] = useState(
    trip ? (trip.vehicle_id ? String(trip.vehicle_id) : trip.vehicle_number ? OTHER : NONE) : NONE,
  );
  const [vehicleText, setVehicleText] = useState(trip && !trip.vehicle_id ? trip.vehicle_number : "");
  const [driver, setDriver] = useState(
    trip ? (trip.driver_id ? String(trip.driver_id) : trip.driver_name ? OTHER : NONE) : NONE,
  );
  const [driverText, setDriverText] = useState(trip && !trip.driver_id ? trip.driver_name : "");
  const [dispatch, setDispatch] = useState(() => trip?.dispatch_date ?? todayIso());
  const [ewayNumber, setEwayNumber] = useState(trip?.eway_bill_number ?? "");
  const [ewayUntil, setEwayUntil] = useState(trip?.eway_bill_valid_until ?? "");
  const [notes, setNotes] = useState(trip?.notes ?? "");
  const [returnOf, setReturnOf] = useState<string>(
    trip?.return_of_trip_id ? String(trip.return_of_trip_id) : NONE,
  );
  const [returnLocation, setReturnLocation] = useState<number | null>(trip?.return_location_id ?? null);
  const [returnReason, setReturnReason] = useState(trip?.return_reason ?? "");
  const isReturn = kind === "return";
  const trips = useTrips();
  const firstTrip = useTrip(isReturn && returnOf !== NONE ? Number(returnOf) : null);
  const [lines, setLines] = useState<Line[]>(
    trip
      ? trip.lines.map((l) => ({
          line_no: l.line_no,
          variant_id: l.variant_id,
          quantity: trimZeros(l.dispatched_quantity),
        }))
      : [newLine()],
  );
  const [charges, setCharges] = useState<Charge[]>(
    trip
      ? trip.charges.map((c) => ({
          id: c.id,
          kind: c.charge_kind,
          payee: c.payee_party_id,
          basis: c.basis,
          rate: trimZeros(c.rate),
          method: c.allocation_method ?? "weight",
          reason: c.allocation_reason,
          description: c.description,
        }))
      : [],
  );
  const [error, setError] = useState<Error | null>(null);
  const [lineMessages, setLineMessages] = useState<Record<number, string>>({});
  const [chargeMessages, setChargeMessages] = useState<Record<number, string>>({});
  const [fieldErrors, setFieldErrors] = useState<Record<string, string>>({});

  const setLine = (i: number, patch: Partial<Line>) =>
    setLines((rows) => rows.map((r, k) => (k === i ? { ...r, ...patch } : r)));
  const setCharge = (i: number, patch: Partial<Charge>) =>
    setCharges((rows) => rows.map((r, k) => (k === i ? { ...r, ...patch } : r)));
  const pending = create.isPending || update.isPending;

  const fail = (err: Error) => {
    const code = "code" in err ? String((err as ApiError).code) : "";
    const asLine = errorLine(err, "lines");
    const asCharge = errorLine(err, "charges");
    setLineMessages({});
    setChargeMessages({});
    setFieldErrors({});
    setError(null);
    if (asLine.index !== null && asLine.index < lines.length) {
      setLineMessages({ [asLine.index]: asLine.message });
      scrollToLine("trip-line", asLine.index);
    } else if (asCharge.index !== null && asCharge.index < charges.length) {
      setChargeMessages({ [asCharge.index]: asCharge.message });
      scrollToLine("trip-charge", asCharge.index);
    } else if (FIELD_OF_CODE[code]) {
      setFieldErrors({ [FIELD_OF_CODE[code]]: err.message });
    } else {
      setError(err);
    }
  };

  const submit = (e: FormEvent) => {
    e.preventDefault();
    const rowChecks: Record<number, string> = {};
    lines.forEach((l, i) => {
      if (l.variant_id === null) rowChecks[i] = "Choose an item.";
      else if (!l.quantity) rowChecks[i] = "Enter the quantity.";
    });
    const chargeChecks: Record<number, string> = {};
    charges.forEach((c, i) => {
      if (c.payee === null) chargeChecks[i] = "Choose who gets the money.";
      else if (!c.rate) chargeChecks[i] = "Enter the rate.";
    });
    setLineMessages(rowChecks);
    setChargeMessages(chargeChecks);
    setFieldErrors({});
    setError(null);
    const badLine = Object.keys(rowChecks)[0];
    const badCharge = Object.keys(chargeChecks)[0];
    if (badLine !== undefined) return scrollToLine("trip-line", Number(badLine));
    if (badCharge !== undefined) return scrollToLine("trip-charge", Number(badCharge));
    const body: TripIn = {
      kind,
      transporter_party_id: transporter,
      vehicle_id: vehicle !== NONE && vehicle !== OTHER ? Number(vehicle) : null,
      vehicle_number: vehicle === OTHER ? vehicleText.trim() : "",
      driver_id: driver !== NONE && driver !== OTHER ? Number(driver) : null,
      driver_name: driver === OTHER ? driverText.trim() : "",
      dispatch_date: dispatch,
      eway_bill_number: ewayNumber.trim(),
      eway_bill_valid_until: ewayUntil || null,
      notes,
      return_of_trip_id: isReturn && returnOf !== NONE ? Number(returnOf) : null,
      return_location_id: isReturn ? returnLocation : null,
      return_reason: isReturn ? returnReason.trim() : "",
      lines: lines.map((l) => ({
        line_no: l.line_no,
        variant_id: l.variant_id!,
        dispatched_quantity: l.quantity,
      })),
      charges: charges.map((c) => ({
        id: c.id,
        charge_kind: c.kind,
        payee_party_id: c.payee!,
        basis: c.basis,
        rate: c.rate,
        allocation_method: c.method,
        allocation_reason: c.method === "manual" ? c.reason.trim() : "",
        description: c.description,
      })),
    };
    const done = { onSuccess: (saved: Trip) => onSaved(saved.id), onError: fail };
    if (trip) update.mutate({ id: trip.id, body }, done);
    else create.mutate({ body, key: idem.key }, done);
  };

  const vehicleChoices = [
    { value: NONE, label: "Not set" },
    ...(vehicles.data ?? [])
      .filter((v) => transporter === null || v.owner_party_id === transporter)
      .map((v) => ({ value: String(v.id), label: v.registration_number })),
    { value: OTHER, label: "Another vehicle (type the number)" },
  ];
  const driverChoices = [
    { value: NONE, label: "Not set" },
    ...(drivers.data ?? []).map((d) => ({ value: String(d.id), label: d.name })),
    { value: OTHER, label: "Another driver (type the name)" },
  ];

  // A return trip brings back a load of a direct delivery that is not cancelled.
  const returnChoices = [
    { value: NONE, label: "Choose the trip" },
    ...(trips.data ?? [])
      .filter((t) => (t.kind === "direct" && t.status !== "cancelled") || String(t.id) === returnOf)
      .map((t) => ({ value: String(t.id), label: `${t.number} · ${t.vehicle_number || "no vehicle"}` })),
  ];
  const copyLoad = () => {
    const first = firstTrip.data;
    if (!first) return;
    setLines(
      first.lines.map((l) => ({ variant_id: l.variant_id, quantity: trimZeros(l.dispatched_quantity) })),
    );
    setLineMessages({});
  };

  const lineColumns: LineColumn<Line>[] = [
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
      label: "Dispatched",
      width: "7rem",
      cell: (l, i) => (
        <QtyInput
          aria-label={`Dispatched quantity, line ${i + 1}`}
          value={l.quantity}
          onChange={(v) => setLine(i, { quantity: v })}
          className={inputClass}
        />
      ),
    },
  ];

  const chargeColumns: LineColumn<Charge>[] = [
    {
      key: "kind",
      label: "Charge",
      width: "minmax(0, 1.2fr)",
      cell: (c, i) => (
        <ChoiceSelect<ChargeKind>
          bare
          ariaLabel={`Charge kind, charge ${i + 1}`}
          value={c.kind}
          onChange={(v) => setCharge(i, { kind: v })}
          choices={toChoices(CHARGE_LABEL)}
        />
      ),
    },
    {
      key: "payee",
      label: "Paid to",
      width: "minmax(0, 1.6fr)",
      cell: (c, i) => (
        <PartyPicker
          bare
          ariaLabel={`Paid to, charge ${i + 1}`}
          value={c.payee}
          onChange={(id) => setCharge(i, { payee: id })}
        />
      ),
    },
    {
      key: "basis",
      label: "Basis",
      width: "minmax(0, 1fr)",
      cell: (c, i) => (
        <ChoiceSelect<RateBasis>
          bare
          ariaLabel={`Basis, charge ${i + 1}`}
          value={c.basis}
          onChange={(v) => setCharge(i, { basis: v })}
          choices={toChoices(BASIS_LABEL)}
        />
      ),
    },
    {
      key: "rate",
      label: "Rate ₹",
      width: "6rem",
      cell: (c, i) => (
        <QtyInput
          aria-label={`Rate, charge ${i + 1}`}
          value={c.rate}
          onChange={(v) => setCharge(i, { rate: v })}
          className={inputClass}
        />
      ),
    },
    {
      key: "method",
      label: "Share by",
      width: "minmax(0, 1.2fr)",
      cell: (c, i) => (
        <div className="flex flex-col gap-1.5">
          <ChoiceSelect<AllocationMethod>
            bare
            ariaLabel={`Share by, charge ${i + 1}`}
            value={c.method}
            onChange={(v) => setCharge(i, { method: v })}
            choices={toChoices(ALLOCATION_LABEL)}
          />
          {c.method === "manual" ? (
            <input
              aria-label={`Reason for the manual share, charge ${i + 1}`}
              placeholder="Why manual?"
              value={c.reason}
              onChange={(e) => setCharge(i, { reason: e.target.value })}
              maxLength={500}
              className={inputClass}
            />
          ) : null}
        </div>
      ),
    },
  ];

  const tour = useTour("tour.trip", TRIP_TOUR, !trip);

  return (
    <form onSubmit={submit} className="flex flex-col gap-5" noValidate>
      {error ? <Notice tone="error">{error.message}</Notice> : null}
      {!trip ? (
        <div className="-mb-3 flex justify-end">
          <TourButton onClick={() => void tour.start()} />
        </div>
      ) : null}
      {/* A saved return trip keeps its kind, and a saved trip of another kind cannot become a return. */}
      <div data-tour="trip-kind">
        <ChoiceSelect<TripKind>
          label="Kind"
          value={kind}
          onChange={setKind}
          choices={
            trip
              ? KIND_CHOICES.filter((c) => (c.value === "return") === (trip.kind === "return"))
              : KIND_CHOICES
          }
        />
      </div>
      {isReturn ? (
        <>
          <ChoiceSelect<string>
            label="Trip that took the load"
            value={returnOf}
            onChange={setReturnOf}
            choices={returnChoices}
            error={fieldErrors.returnOf}
          />
          <LocationPicker
            label="Return to yard"
            value={returnLocation}
            onChange={setReturnLocation}
            error={fieldErrors.returnLocation}
          />
          <Field label="Why did the load come back?" error={fieldErrors.returnReason}>
            {(p) => (
              <TextInput
                {...p}
                placeholder="Customer refused: broken bricks"
                value={returnReason}
                onChange={(e) => setReturnReason(e.target.value)}
                maxLength={500}
              />
            )}
          </Field>
        </>
      ) : null}
      <div data-tour="trip-vehicle" className="flex flex-col gap-5">
        <PartyPicker
          kind="transporter"
          label="Transporter"
          placeholder="None (the supplier's own truck)"
          value={transporter}
          onChange={setTransporter}
          error={fieldErrors.transporter}
        />
        <div className="grid grid-cols-2 gap-3">
          <div className="flex flex-col gap-2">
            <ChoiceSelect<string>
              label="Vehicle"
              value={vehicle}
              onChange={setVehicle}
              choices={vehicleChoices}
              error={fieldErrors.vehicle}
            />
            {vehicle === OTHER ? (
              <TextInput
                aria-label="Vehicle number"
                placeholder="MH14 CK 8820"
                value={vehicleText}
                onChange={(e) => setVehicleText(e.target.value)}
                maxLength={20}
                className={`${inputClass} uppercase`}
              />
            ) : null}
          </div>
          <div className="flex flex-col gap-2">
            <ChoiceSelect<string>
              label="Driver"
              value={driver}
              onChange={setDriver}
              choices={driverChoices}
              error={fieldErrors.driver}
            />
            {driver === OTHER ? (
              <TextInput
                aria-label="Driver name"
                placeholder="Name"
                value={driverText}
                onChange={(e) => setDriverText(e.target.value)}
                maxLength={200}
                className={inputClass}
              />
            ) : null}
          </div>
        </div>
      </div>
      <Field label={isReturn ? "Return date" : "Dispatch date"} error={fieldErrors.dispatch}>
        {(p) => (
          <TextInput
            {...p}
            type="date"
            value={dispatch}
            onChange={(e) => setDispatch(e.target.value)}
            required
          />
        )}
      </Field>
      <div className="grid grid-cols-2 gap-3">
        <Field label="E-way bill number">
          {(p) => (
            <TextInput
              {...p}
              value={ewayNumber}
              onChange={(e) => setEwayNumber(e.target.value)}
              maxLength={20}
              inputMode="numeric"
            />
          )}
        </Field>
        <Field label="E-way bill valid until" error={fieldErrors.eway}>
          {(p) => (
            <TextInput {...p} type="date" value={ewayUntil} onChange={(e) => setEwayUntil(e.target.value)} />
          )}
        </Field>
      </div>

      {isReturn ? (
        <div className="flex items-center justify-between gap-3">
          <p className="text-[13px] text-muted">Enter what came back. It can be less than the trip took.</p>
          <Button variant="quiet" onClick={copyLoad} disabled={!firstTrip.data}>
            Same load
          </Button>
        </div>
      ) : null}
      <div data-tour="trip-lines">
        <LineGrid
          label="Lines"
          idPrefix="trip-line"
          rows={lines}
          rowKey={(l, i) => l.line_no ?? `new-${i}`}
          columns={lineColumns}
          onAdd={() => setLines((rows) => [...rows, newLine()])}
          onRemove={lines.length > 1 ? (i) => setLines((rows) => rows.filter((_, k) => k !== i)) : undefined}
          rowError={(i) => lineMessages[i]}
        />
      </div>
      <div data-tour="trip-charges">
        <LineGrid
          label="Charges"
          idPrefix="trip-charge"
          rows={charges}
          rowKey={(c, i) => c.id ?? `new-${i}`}
          columns={chargeColumns}
          empty="No charges. Add freight or unloading if there is a cost."
          addLabel="Add charge"
          onAdd={() => setCharges((rows) => [...rows, newCharge()])}
          onRemove={(i) => setCharges((rows) => rows.filter((_, k) => k !== i))}
          rowError={(i) => chargeMessages[i]}
        />
      </div>
      <p className="text-[13px] text-muted">
        The server works out each charge amount from the basis and the rate.
      </p>

      <Field label="Notes">
        {(p) => <TextArea {...p} value={notes} onChange={(e) => setNotes(e.target.value)} />}
      </Field>
      <div data-tour="trip-save" className="flex gap-2">
        <Button type="submit" variant="primary" pending={pending} pendingLabel="Saving…">
          {trip ? "Save changes" : "Save trip"}
        </Button>
        <Button variant="quiet" onClick={onCancel}>
          Not now
        </Button>
      </div>
    </form>
  );
}
