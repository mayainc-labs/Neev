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
import { useLocationList, useVariantNames } from "@/features/lookups/use-lookups";
import { useParties } from "@/features/parties/use-parties";
import { formatDate, formatQty } from "@/lib/format";

import { TripForm } from "./trip-form";
import {
  ALLOCATION_LABEL,
  BASIS_LABEL,
  CHARGE_LABEL,
  KIND_LABEL,
  useTrip,
  useTripMutations,
  useTripReceipt,
  useTrips,
  type Trip,
} from "./use-trips";

type Mode = "view" | "edit" | "cancel";

/** The panel of one trip: facts, lines, charges, and Edit or Cancel while the trip is open. */
export function TripPanel({ id, canEdit, onClose }: { id: number; canEdit: boolean; onClose: () => void }) {
  const query = useTrip(id);
  const trip = query.data;
  return (
    <SidePanel title={trip?.number ?? "Trip"} onClose={onClose}>
      {query.isPending ? (
        <DetailSkeleton label="Loading trip" />
      ) : query.isError || !trip ? (
        <Notice tone="error">The trip did not load.</Notice>
      ) : (
        <TripDetail key={trip.id} trip={trip} canEdit={canEdit} />
      )}
    </SidePanel>
  );
}

function TripDetail({ trip, canEdit }: { trip: Trip; canEdit: boolean }) {
  const [mode, setMode] = useState<Mode>("view");
  const [error, setError] = useState("");
  const { cancel } = useTripMutations();
  const variants = useVariantNames();
  const parties = useParties("all", "");
  const isReturn = trip.kind === "return";
  const receipt = useTripReceipt(trip.id, trip.status === "locked" && !isReturn);
  const trips = useTrips();
  const yards = useLocationList("yard");
  const tripNumber = (id: number) => (trips.data ?? []).find((t) => t.id === id)?.number ?? `Trip ${id}`;
  const partyName = (id: number | null) =>
    (parties.data ?? []).find((p) => p.id === id)?.legal_name ?? (id ? `Party ${id}` : "—");

  if (mode === "edit") {
    return <TripForm trip={trip} onSaved={() => setMode("view")} onCancel={() => setMode("view")} />;
  }

  return (
    <div className="flex flex-col gap-6">
      {error ? (
        <Notice tone="error" onClose={() => setError("")}>
          {error}
        </Notice>
      ) : null}
      {trip.status === "locked" && isReturn ? (
        <p className="rounded-sm border border-rule bg-paper px-3 py-2 text-sm">
          Locked by{" "}
          <Link
            href={`/inventory/transfers?id=${trip.locked_by_id}`}
            className="font-mono font-[650] underline"
          >
            the stock transfer
          </Link>{" "}
          that brings the load into the yard.
        </p>
      ) : trip.status === "locked" ? (
        <p className="rounded-sm border border-rule bg-paper px-3 py-2 text-sm">
          {receipt.data ? (
            <>
              Locked by{" "}
              <Link
                href={`/purchasing/receipts?id=${receipt.data.id}`}
                className="font-mono font-[650] underline"
              >
                {receipt.data.number}
              </Link>
              . Change or cancel the receipt first.
            </>
          ) : (
            "Locked by a goods receipt. Change or cancel the receipt first."
          )}
        </p>
      ) : null}
      {trip.status === "cancelled" && trip.cancel_reason ? (
        <p className="text-sm text-muted">
          <b className="font-[650] text-ink">Cancelled:</b> {trip.cancel_reason}
        </p>
      ) : null}

      <dl className="grid grid-cols-2 gap-x-4 gap-y-3 text-sm">
        <Fact label="Status">
          <DocStatusMark status={trip.status} />
        </Fact>
        <Fact label="Kind">{KIND_LABEL[trip.kind]}</Fact>
        <Fact label={isReturn ? "Return date" : "Dispatch date"}>{formatDate(trip.dispatch_date)}</Fact>
        {isReturn && trip.return_of_trip_id ? (
          <>
            <Fact label="Trip that took the load">
              <Link
                href={`/logistics/trips?id=${trip.return_of_trip_id}`}
                className="font-mono font-[650] underline"
              >
                {tripNumber(trip.return_of_trip_id)}
              </Link>
            </Fact>
            <Fact label="Return to yard">
              {(yards.data ?? []).find((l) => l.id === trip.return_location_id)?.name ??
                `Location ${trip.return_location_id}`}
            </Fact>
            <Fact label="Why it came back" wide>
              {trip.return_reason}
            </Fact>
          </>
        ) : null}
        <Fact label="Transporter">{partyName(trip.transporter_party_id)}</Fact>
        <Fact label="Vehicle">{trip.vehicle_number || "—"}</Fact>
        <Fact label="Driver">{trip.driver_name || "—"}</Fact>
        <Fact label="E-way bill">{trip.eway_bill_number || "—"}</Fact>
        <Fact label="E-way valid until">
          {trip.eway_bill_valid_until ? formatDate(trip.eway_bill_valid_until) : "—"}
        </Fact>
        <Fact label="Total quantity">{formatQty(trip.total_quantity)}</Fact>
        <Fact label="Total weight">{formatQty(trip.total_weight_kg)} kg</Fact>
        <Fact label="Total charges">
          <Amount value={trip.total_charges} />
        </Fact>
        {trip.return_trips.length > 0 ? (
          <Fact label="Came back on" wide>
            {trip.return_trips.map((r, i) => (
              <span key={r.id}>
                {i > 0 ? ", " : null}
                <Link href={`/logistics/trips?id=${r.id}`} className="font-mono font-[650] underline">
                  {r.number}
                </Link>
                {r.status === "cancelled" ? " (cancelled)" : null}
              </span>
            ))}
          </Fact>
        ) : null}
        {trip.notes ? (
          <Fact label="Notes" wide>
            {trip.notes}
          </Fact>
        ) : null}
      </dl>

      <section className="flex flex-col gap-1">
        <h3 className="label-mono text-muted">Lines</h3>
        <ul>
          {trip.lines.map((l) => (
            <li
              key={l.id}
              className="flex items-baseline justify-between gap-3 border-b border-rule-soft py-2.5 text-sm"
            >
              <span className="font-[650]">{variants.names.get(l.variant_id) ?? `Item ${l.variant_id}`}</span>
              <span className="tabular-nums">{formatQty(l.dispatched_quantity)}</span>
            </li>
          ))}
        </ul>
      </section>

      <section className="flex flex-col gap-1">
        <h3 className="label-mono text-muted">Charges</h3>
        {trip.charges.length === 0 ? (
          <p className="text-sm text-muted">No charges.</p>
        ) : (
          <ul>
            {trip.charges.map((c) => (
              <li key={c.id} className="border-b border-rule-soft py-2.5 text-sm">
                <div className="flex items-baseline justify-between gap-3">
                  <span className="font-[650]">
                    {CHARGE_LABEL[c.charge_kind]} · {partyName(c.payee_party_id)}
                  </span>
                  <Amount value={c.amount} />
                </div>
                <p className="mt-0.5 text-[13px] text-ink-2">
                  {BASIS_LABEL[c.basis]} at {formatQty(c.rate)} · shared{" "}
                  {ALLOCATION_LABEL[c.allocation_method ?? "weight"].toLowerCase()}
                  {c.allocation_reason ? ` (${c.allocation_reason})` : ""}
                </p>
              </li>
            ))}
          </ul>
        )}
      </section>

      {canEdit && mode === "cancel" ? (
        <ReasonForm
          label="Why do you cancel the trip?"
          submitLabel="Cancel the trip"
          danger
          pending={cancel.isPending}
          onSubmit={(reason) =>
            cancel.mutate(
              { id: trip.id, reason },
              {
                onSuccess: () => (setError(""), setMode("view")),
                onError: (e) => (setError(e.message), setMode("view")),
              },
            )
          }
          onCancel={() => setMode("view")}
        />
      ) : null}

      {canEdit && trip.status === "open" && mode === "view" ? (
        <DocumentActions>
          <Button variant="primary" onClick={() => setMode("edit")}>
            Edit trip
          </Button>
          <Button variant="danger" onClick={() => setMode("cancel")}>
            Cancel trip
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
