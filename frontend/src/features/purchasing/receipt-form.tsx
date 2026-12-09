"use client";

import { useEffect, useState } from "react";

import { DocumentActions } from "@/components/erp/document-actions";
import { lineId, scrollToLine } from "@/components/erp/line-grid";
import { MoneyInput, QtyInput } from "@/components/erp/money-input";
import { Notice } from "@/components/erp/notice";
import { ChoiceSelect, LocationPicker } from "@/components/erp/pickers";
import { ReasonForm } from "@/components/erp/reason-form";
import { FieldSkeleton } from "@/components/erp/skeleton";
import { Button } from "@/components/ui/button";
import { Field, SelectInput, TextArea, TextInput } from "@/components/ui/field";
import { useVariantNames } from "@/features/lookups/use-lookups";
import type { ApiError } from "@/lib/api/client";
import { trimZeros } from "@/lib/decimal";
import { formatDate, formatMoney, formatQty, todayIso } from "@/lib/format";
import { errorLine } from "@/lib/line-errors";
import { useIdempotencyKey } from "@/lib/use-idempotency-key";
import { RECEIPT_TOUR } from "@/features/onboarding/tours";
import { TourButton } from "@/features/onboarding/tour-button";
import { useTour } from "@/features/onboarding/use-tour";

import { isPositive, LandedCostPanel } from "./landed-cost-view";
import {
  CLAIM_PARTY_LABEL,
  useLandedCost,
  DOCUMENT_KIND_CHOICES,
  useOpenOrderLines,
  useReceiptMutations,
  type ClaimParty,
  type DocumentKind,
  type LineCostIn,
  type OpenOrderLine,
  type Receipt,
  type ReceiptIn,
  type Trip,
} from "./use-receipts";

const LINE_PREFIX = "rcpt-line";
const DRAFT_KEY = "bp.receipt.draft";

type LineState = {
  tripLineId: number;
  variantId: number;
  dispatched: string;
  orderLineId: number | null;
  declared: string;
  accepted: string;
  damaged: string;
  claim: "" | ClaimParty;
  tax: string;
  costs: LineCostIn[];
};

export type FormState = {
  date: string;
  locationId: number | null;
  docKind: DocumentKind;
  docNumber: string;
  docDate: string;
  notes: string;
  lines: LineState[];
  /** Manual charge shares: "chargeId:tripLineId" to an amount text. */
  shares: Record<string, string>;
};

type Draft = { tripId: number; state: FormState };

/** The half-filled new form is kept in sessionStorage until the first save, so a dropped phone signal loses nothing. */
export function readDraft(): Draft | null {
  try {
    const raw = window.sessionStorage.getItem(DRAFT_KEY);
    return raw ? (JSON.parse(raw) as Draft) : null;
  } catch {
    return null;
  }
}
export function clearDraft() {
  try {
    window.sessionStorage.removeItem(DRAFT_KEY);
  } catch {
    // The browser may block storage. The form still works without it.
  }
}
function writeDraft(draft: Draft) {
  try {
    window.sessionStorage.setItem(DRAFT_KEY, JSON.stringify(draft));
  } catch {
    // The browser may block storage. The form still works without it.
  }
}

function initialState(trip: Trip, receipt?: Receipt, draft?: FormState | null): FormState {
  const sameLines = (s: FormState) =>
    s.lines.length === trip.lines.length && s.lines.every((l, i) => l.tripLineId === trip.lines[i].id);
  if (!receipt && draft && sameLines(draft)) return draft;
  const byTripLine = new Map((receipt?.lines ?? []).map((l) => [l.trip_line_id, l]));
  return {
    date: receipt?.receipt_date ?? todayIso(),
    locationId: receipt && trip.kind === "direct" ? receipt.location_id : null,
    docKind: receipt?.supplier_document_kind ?? "gst_invoice",
    docNumber: receipt?.supplier_document_number ?? "",
    docDate: receipt?.supplier_document_date ?? "",
    notes: receipt?.notes ?? "",
    lines: trip.lines.map((tl) => {
      const r = byTripLine.get(tl.id);
      return {
        tripLineId: tl.id,
        variantId: tl.variant_id,
        dispatched: tl.dispatched_quantity,
        orderLineId: r?.order_line_id ?? null,
        declared: trimZeros(r?.qty_declared ?? tl.dispatched_quantity),
        accepted: r ? trimZeros(r.qty_accepted) : "",
        damaged: r ? trimZeros(r.qty_damaged) : "0",
        claim: r?.claim_party ?? "",
        tax: r?.non_creditable_tax ?? "0",
        costs: (r?.costs ?? []).map((c) => ({
          kind: c.kind,
          payee_party_id: c.payee_party_id,
          amount: c.amount,
          description: c.description,
        })),
      };
    }),
    shares: Object.fromEntries(
      (receipt?.manual_shares ?? []).map((s) => [`${s.trip_charge_id}:${s.trip_line_id}`, s.amount]),
    ),
  };
}

/** The line number in an API message such as "Line 2 has an abnormal loss". `errorLine` reads "Line 2:" only. */
function lineOfError(err: ApiError): number | null {
  const found = errorLine(err, "lines");
  if (found.index !== null) return found.index;
  const m = /^Line (\d+)\b/.exec(err.message);
  return m ? Number(m[1]) - 1 : null;
}

/**
 * The goods receipt form for one trip. It is a stack of cards (one for each trip line) that works at 375px.
 * New: "Save" makes a draft. Draft or returned: "Save", and "Save and submit". The API checks everything;
 * the form only checks that the fields it must send are filled.
 */
export function ReceiptForm({
  trip,
  receipt,
  onSaved,
  onCancelled,
  onChangeTrip,
}: {
  trip: Trip;
  receipt?: Receipt;
  onSaved: (id: number) => void;
  onCancelled?: () => void;
  onChangeTrip?: () => void;
}) {
  const { create, update, submit, cancel } = useReceiptMutations();
  const idem = useIdempotencyKey();
  const variants = useVariantNames();
  const orderLines = useOpenOrderLines();
  const landed = useLandedCost(receipt?.id ?? null);
  const [state, setState] = useState<FormState>(() => {
    const draft = readDraft();
    return initialState(trip, receipt, draft?.tripId === trip.id ? draft.state : null);
  });
  const [dirty, setDirty] = useState(false);
  const [error, setError] = useState<ApiError | Error | null>(null);
  const [badLine, setBadLine] = useState<number | null>(null);
  const [busy, setBusy] = useState(false);
  const [cancelling, setCancelling] = useState(false);
  const [cancelError, setCancelError] = useState("");

  // Keep the half-filled new form in sessionStorage until the first save.
  useEffect(() => {
    if (!receipt) writeDraft({ tripId: trip.id, state });
  }, [receipt, trip.id, state]);

  const change = (next: Partial<FormState>) => {
    setState((s) => ({ ...s, ...next }));
    setDirty(true);
  };
  const changeLine = (i: number, next: Partial<LineState>) => {
    setState((s) => ({ ...s, lines: s.lines.map((l, j) => (j === i ? { ...l, ...next } : l)) }));
    setDirty(true);
  };

  const direct = trip.kind === "direct";
  const wantedKind = direct ? "direct_delivery" : "yard";
  // Only a convenience: the order lines that fit an item. The API checks the order, the supplier, and the yard again.
  const candidates = (variantId: number): OpenOrderLine[] =>
    (orderLines.data ?? []).filter((o) => o.variant_id === variantId && o.destination_kind === wantedKind);
  const orderLineOf = (l: LineState): number | null => {
    if (l.orderLineId !== null) return l.orderLineId;
    const c = candidates(l.variantId);
    return c.length === 1 ? c[0].id : null;
  };

  const abnormal = new Map(
    (landed.data?.lines ?? []).map((l) => [l.trip_line_id, isPositive(l.abnormal_loss_qty)]),
  );
  const manualCharges = trip.charges.filter((c) => c.allocation_method === "manual");

  const missing: string[] = [];
  if (direct && state.locationId === null) missing.push("the in-transit location");
  if (state.lines.some((l) => orderLineOf(l) === null)) missing.push("the order line of each item");
  if (state.lines.some((l) => l.accepted === "")) missing.push("the accepted quantity of each item");
  const ready = missing.length === 0 && state.date !== "";

  const toBody = (): ReceiptIn => ({
    trip_id: trip.id,
    receipt_date: state.date,
    location_id: direct ? state.locationId : null,
    supplier_document_kind: state.docKind,
    supplier_document_number: state.docNumber.trim(),
    supplier_document_date: state.docDate || null,
    notes: state.notes.trim(),
    lines: state.lines.map((l) => ({
      trip_line_id: l.tripLineId,
      order_line_id: orderLineOf(l)!,
      qty_declared: l.declared === "" ? null : l.declared,
      qty_accepted: l.accepted,
      qty_damaged: l.damaged === "" ? "0" : l.damaged,
      non_creditable_tax: l.tax,
      claim_party: l.claim === "" ? null : l.claim,
      costs: l.costs,
    })),
    manual_shares: manualCharges.flatMap((c) =>
      state.lines
        .map((l) => ({
          trip_charge_id: c.id,
          trip_line_id: l.tripLineId,
          amount: state.shares[`${c.id}:${l.tripLineId}`] ?? "",
        }))
        .filter((s) => s.amount !== ""),
    ),
  });

  const fail = (e: unknown) => {
    const err = e as ApiError;
    setError(err);
    const index = lineOfError(err);
    if (index !== null && index >= 0 && index < state.lines.length) {
      setBadLine(index);
      // Wait one frame so the line error is on the page, then move to the line.
      requestAnimationFrame(() => scrollToLine(LINE_PREFIX, index));
    } else {
      setBadLine(null);
    }
  };

  const save = async (andSubmit: boolean) => {
    setError(null);
    setBadLine(null);
    setBusy(true);
    try {
      if (!receipt) {
        const made = await create.mutateAsync({ body: toBody(), key: idem.key });
        clearDraft();
        onSaved(made.id);
        return;
      }
      await update.mutateAsync({ id: receipt.id, body: toBody() });
      setDirty(false);
      if (andSubmit) await submit.mutateAsync(receipt.id);
    } catch (e) {
      fail(e);
    } finally {
      setBusy(false);
    }
  };

  const lineMessage = (i: number) => {
    if (badLine !== i || !error) return undefined;
    if ((error as ApiError).code === "claim_party_required")
      return "Say who pays the claim: the supplier or the transporter.";
    return errorLine(error as ApiError, "lines").message;
  };

  const orderLabel = (o: OpenOrderLine) =>
    `${o.order_number} · ${o.supplier_name} · received ${formatQty(o.received_quantity)} of ${formatQty(o.quantity)} · ${formatMoney(o.rate)}`;

  const tour = useTour("tour.receipt", RECEIPT_TOUR);

  return (
    <form
      className="flex flex-col gap-6"
      onSubmit={(e) => {
        e.preventDefault();
        if (ready && !busy) void save(false);
      }}
    >
      {receipt?.status === "returned" && receipt.return_reason ? (
        <p className="rounded-sm border border-caution bg-caution-tint px-3 py-2 text-sm text-caution">
          <b className="font-[700]">Returned:</b> {receipt.return_reason}
        </p>
      ) : null}
      {error && badLine === null ? (
        <Notice tone="error" onClose={() => setError(null)}>
          {error.message}
        </Notice>
      ) : null}

      <section data-tour="receipt-trip" className="flex flex-col gap-1 text-sm">
        <div className="flex items-baseline justify-between gap-3">
          <span className="font-mono text-[13px] font-[650]">{trip.number}</span>
          <TourButton onClick={() => void tour.start()} />
          <span className="text-muted">{formatDate(trip.dispatch_date)}</span>
        </div>
        <p className="text-ink-2">
          {trip.vehicle_number || "No vehicle"} · {trip.driver_name || "No driver"}
          {direct ? " · Direct delivery" : ""}
        </p>
        {onChangeTrip ? (
          <button
            type="button"
            onClick={onChangeTrip}
            className="self-start text-[13px] text-ink-2 underline"
          >
            Choose another trip
          </button>
        ) : null}
      </section>

      <div data-tour="receipt-document" className="grid grid-cols-1 gap-4 sm:grid-cols-2">
        <Field label="Receipt date">
          {(p) => (
            <TextInput
              {...p}
              type="date"
              value={state.date}
              onChange={(e) => change({ date: e.target.value })}
              required
              className={`${p.className} max-md:h-11`}
            />
          )}
        </Field>
        {direct ? (
          <LocationPicker
            mode="in_transit"
            label="In-transit location"
            value={state.locationId}
            onChange={(id) => change({ locationId: id })}
            required
          />
        ) : null}
        <ChoiceSelect<DocumentKind>
          label="Supplier document"
          value={state.docKind}
          onChange={(v) => change({ docKind: v })}
          choices={DOCUMENT_KIND_CHOICES}
        />
        <Field label="Document number">
          {(p) => (
            <TextInput
              {...p}
              value={state.docNumber}
              onChange={(e) => change({ docNumber: e.target.value })}
              maxLength={100}
              className={`${p.className} max-md:h-11`}
            />
          )}
        </Field>
        <Field label="Document date (optional)">
          {(p) => (
            <TextInput
              {...p}
              type="date"
              value={state.docDate}
              onChange={(e) => change({ docDate: e.target.value })}
              className={`${p.className} max-md:h-11`}
            />
          )}
        </Field>
      </div>

      <section data-tour="receipt-items" aria-label="Items received" className="flex flex-col gap-3">
        <div className="flex items-center justify-between gap-3">
          <h3 className="label-mono text-muted">Items received</h3>
          <Button
            onClick={() =>
              change({ lines: state.lines.map((l) => ({ ...l, accepted: trimZeros(l.dispatched) })) })
            }
            className="max-md:h-11"
          >
            All received
          </Button>
        </div>
        <ul className="flex flex-col gap-3">
          {state.lines.map((l, i) => {
            const cands = candidates(l.variantId);
            const chosen = orderLineOf(l);
            const msg = lineMessage(i);
            const needsClaim = abnormal.get(l.tripLineId) === true;
            return (
              <li
                key={l.tripLineId}
                id={lineId(LINE_PREFIX, i)}
                className={`flex flex-col gap-3 border bg-leaf p-3 ${msg ? "border-critical" : "border-rule"}`}
              >
                <div className="flex items-baseline justify-between gap-3">
                  <span className="text-sm font-[700]">
                    {i + 1}. {variants.names.get(l.variantId) ?? `Item ${l.variantId}`}
                  </span>
                  <span className="shrink-0 text-[13px] text-muted">Sent {formatQty(l.dispatched)}</span>
                </div>
                {orderLines.isPending ? (
                  <FieldSkeleton label="Order line" />
                ) : (
                  <Field
                    label="Order line"
                    hint={cands.length === 0 ? "No open order has this item." : undefined}
                  >
                    {(p) => (
                      <SelectInput
                        {...p}
                        className={`${p.className} max-md:h-11`}
                        value={chosen ?? ""}
                        onChange={(e) =>
                          changeLine(i, {
                            orderLineId: e.target.value === "" ? null : Number(e.target.value),
                          })
                        }
                      >
                        <option value="">Select…</option>
                        {chosen !== null && !cands.some((c) => c.id === chosen) ? (
                          <option value={chosen}>Order line {chosen}</option>
                        ) : null}
                        {cands.map((o) => (
                          <option key={o.id} value={o.id}>
                            {orderLabel(o)}
                          </option>
                        ))}
                      </SelectInput>
                    )}
                  </Field>
                )}
                <div data-tour="receipt-counts" className="grid grid-cols-3 gap-2">
                  <Field label="Declared">
                    {(p) => (
                      <QtyInput
                        {...p}
                        className={`${p.className} max-md:h-11`}
                        value={l.declared}
                        onChange={(v) => changeLine(i, { declared: v })}
                      />
                    )}
                  </Field>
                  <Field label="Accepted">
                    {(p) => (
                      <QtyInput
                        {...p}
                        className={`${p.className} max-md:h-11`}
                        value={l.accepted}
                        onChange={(v) => changeLine(i, { accepted: v })}
                        placeholder="0"
                      />
                    )}
                  </Field>
                  <Field label="Damaged">
                    {(p) => (
                      <QtyInput
                        {...p}
                        className={`${p.className} max-md:h-11`}
                        value={l.damaged}
                        onChange={(v) => changeLine(i, { damaged: v })}
                      />
                    )}
                  </Field>
                </div>
                {needsClaim ? (
                  <div className="flex flex-col gap-1 rounded-sm border border-caution bg-caution-tint p-3">
                    <p className="text-[13px] font-[650] text-caution">
                      Abnormal loss on this item. Who pays the claim?
                    </p>
                    <Field label="Claim on">
                      {(p) => (
                        <SelectInput
                          {...p}
                          className={`${p.className} max-md:h-11`}
                          value={l.claim}
                          onChange={(e) => changeLine(i, { claim: e.target.value as "" | ClaimParty })}
                        >
                          <option value="">Select…</option>
                          {(Object.keys(CLAIM_PARTY_LABEL) as ClaimParty[]).map((k) => (
                            <option key={k} value={k}>
                              {CLAIM_PARTY_LABEL[k]}
                            </option>
                          ))}
                        </SelectInput>
                      )}
                    </Field>
                  </div>
                ) : null}
                {msg ? (
                  <p role="alert" className="text-[13px] font-[550] text-critical">
                    {msg}
                  </p>
                ) : null}
              </li>
            );
          })}
        </ul>
      </section>

      {manualCharges.map((c) => (
        <section
          key={c.id}
          aria-label={`Share of the ${c.charge_kind} charge`}
          className="flex flex-col gap-2"
        >
          <h3 className="label-mono text-muted">Split by hand: {c.charge_kind.replace(/_/g, " ")}</h3>
          <p className="text-[13px] text-muted">
            Charge {formatMoney(c.amount)}. Give the share of each item. The API checks that the shares add
            up.
          </p>
          <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
            {state.lines.map((l, i) => (
              <Field key={l.tripLineId} label={`${i + 1}. ${variants.names.get(l.variantId) ?? "Item"}`}>
                {(p) => (
                  <MoneyInput
                    {...p}
                    className={`${p.className} max-md:h-11`}
                    value={state.shares[`${c.id}:${l.tripLineId}`] ?? ""}
                    onChange={(v) => change({ shares: { ...state.shares, [`${c.id}:${l.tripLineId}`]: v } })}
                    placeholder="0.00"
                  />
                )}
              </Field>
            ))}
          </div>
        </section>
      ))}

      <Field label="Notes (optional)">
        {(p) => (
          <TextArea
            {...p}
            value={state.notes}
            onChange={(e) => change({ notes: e.target.value })}
            maxLength={500}
          />
        )}
      </Field>

      {receipt ? (
        <LandedCostPanel receiptId={receipt.id} stale={dirty} />
      ) : (
        <p className="text-[13px] text-muted">
          Save the receipt to see the landed cost. Then submit it for approval.
        </p>
      )}

      {cancelling && receipt ? (
        <ReasonForm
          label="Why do you cancel the receipt?"
          submitLabel="Cancel the receipt"
          danger
          pending={cancel.isPending}
          error={cancelError}
          onSubmit={(reason) =>
            cancel.mutate(
              { id: receipt.id, reason },
              { onSuccess: () => onCancelled?.(), onError: (e) => setCancelError(e.message) },
            )
          }
          onCancel={() => setCancelling(false)}
        />
      ) : null}

      {!ready ? <p className="text-[13px] text-muted">Fill {missing.join(", ")}.</p> : null}
      <div data-tour="receipt-actions">
        <DocumentActions>
          {receipt ? (
            <>
              <Button
                variant="primary"
                disabled={!ready}
                pending={busy}
                pendingLabel="Saving…"
                onClick={() => void save(true)}
                className="max-md:h-11"
              >
                Save and submit
              </Button>
              <Button disabled={!ready || busy} onClick={() => void save(false)} className="max-md:h-11">
                Save
              </Button>
              <Button
                variant="danger"
                disabled={busy}
                onClick={() => setCancelling(true)}
                className="max-md:h-11"
              >
                Cancel receipt
              </Button>
            </>
          ) : (
            <Button
              variant="primary"
              disabled={!ready}
              pending={busy}
              pendingLabel="Saving…"
              onClick={() => void save(false)}
              className="max-md:h-11"
            >
              Save
            </Button>
          )}
        </DocumentActions>
      </div>
    </form>
  );
}
