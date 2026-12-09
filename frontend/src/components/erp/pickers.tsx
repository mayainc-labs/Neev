"use client";

import type { ReactNode } from "react";

import { FieldSkeleton } from "@/components/erp/skeleton";
import { Field, SelectInput } from "@/components/ui/field";
import {
  useActiveVariants,
  useGstRegistrations,
  useLocationList,
  useMyLocations,
} from "@/features/lookups/use-lookups";
import { useParties, useParty, type PartyKind } from "@/features/parties/use-parties";

/**
 * Pickers. Each one is a select with a label (or `bare`, for a cell of a LineGrid: then give `ariaLabel`).
 * The value is the id, or null for "nothing chosen". A picker lists only what is active.
 * It is a convenience: the API still checks every id.
 */
type PickerProps = {
  value: number | null;
  onChange: (id: number | null) => void;
  label?: string;
  /** For a grid cell: no visible label, only this accessible name. */
  bare?: boolean;
  ariaLabel?: string;
  /** The text of the empty choice. Default "Select…". */
  placeholder?: string;
  /** Without an empty choice, the first item shows when the value is null. Default: the empty choice shows. */
  required?: boolean;
  error?: string;
  hint?: string;
  disabled?: boolean;
  loading?: boolean;
};

type Option = { id: number; label: string };

function OptionSelect({
  options,
  value,
  onChange,
  label = "",
  bare,
  ariaLabel,
  placeholder = "Select…",
  required,
  error,
  hint,
  disabled,
  loading,
}: PickerProps & { options: Option[] }) {
  if (loading) return <FieldSkeleton label={bare ? (ariaLabel ?? label) : label} bare={bare} />;
  const render = (p: {
    id?: string;
    className: string;
    "aria-invalid"?: boolean;
    "aria-describedby"?: string;
  }) => (
    <SelectInput
      {...p}
      aria-label={bare ? (ariaLabel ?? label) : undefined}
      value={value ?? ""}
      required={required}
      disabled={disabled}
      onChange={(e) => onChange(e.target.value === "" ? null : Number(e.target.value))}
    >
      <option value="">{placeholder}</option>
      {options.map((o) => (
        <option key={o.id} value={o.id}>
          {o.label}
        </option>
      ))}
    </SelectInput>
  );
  if (bare) {
    return render({
      className: `w-full rounded-sm border bg-leaf px-3 py-2 text-sm text-ink max-md:h-11 ${error ? "border-critical" : "border-ink-2"}`,
      "aria-invalid": error ? true : undefined,
    });
  }
  return (
    <Field label={label} error={error} hint={hint}>
      {render}
    </Field>
  );
}

/** A party of one kind (supplier, customer, transporter, labour_contractor …). Inactive parties are left out. */
export function PartyPicker({ kind, ...props }: PickerProps & { kind?: PartyKind | "all" }) {
  const list = useParties(kind ?? "all", "");
  const options = (list.data ?? []).filter((p) => p.active).map((p) => ({ id: p.id, label: p.legal_name }));
  return <OptionSelect {...props} options={options} loading={list.isPending} />;
}

/** An active item (variant) of the catalog. Narrow it with `kind` ("brick", "aac", "bjm"). */
export function VariantPicker({ kind, ...props }: PickerProps & { kind?: "brick" | "aac" | "bjm" }) {
  const list = useActiveVariants();
  const options = (list.data ?? [])
    .filter((v) => !kind || v.kind === kind)
    .map((v) => ({ id: v.id, label: v.name }));
  return <OptionSelect {...props} options={options} loading={list.isPending} />;
}

/**
 * A location. `mode="yard"` lists yards; for a user who is scoped to some yards, only those yards.
 * `mode="in_transit"` lists the in-transit locations (a direct delivery receipt goes there).
 */
/**
 * A location of one kind. Yards are limited to the user's own yards, unless `anyYard` is set
 * (for example the destination of a transfer: a yard user can send stock to any yard).
 */
export function LocationPicker({
  mode = "yard",
  anyYard = false,
  ...props
}: PickerProps & { mode?: "yard" | "in_transit"; anyYard?: boolean }) {
  const list = useLocationList(mode);
  const mine = useMyLocations();
  const scope =
    mode === "yard" && !anyYard && mine.data && !mine.data.all_locations
      ? new Set(mine.data.location_ids)
      : null;
  const options = (list.data ?? [])
    .filter((l) => !scope || scope.has(l.id))
    .map((l) => ({ id: l.id, label: l.name }));
  return <OptionSelect {...props} options={options} loading={list.isPending || mine.isPending} />;
}

/** One of our GST registrations (a GSTIN of the company). */
export function GstRegistrationPicker(props: PickerProps) {
  const list = useGstRegistrations();
  const options = (list.data ?? []).map((g) => ({ id: g.id, label: `${g.gstin} · ${g.address}` }));
  return <OptionSelect {...props} options={options} loading={list.isPending} />;
}

/** A GSTIN of a supplier (from the party record). Empty until a supplier is chosen. */
export function SupplierGstinPicker({ partyId, ...props }: PickerProps & { partyId: number | null }) {
  const party = useParty(partyId);
  const options = (party.data?.gstins ?? [])
    .filter((g) => g.active)
    .map((g) => ({ id: g.id, label: g.gstin }));
  return (
    <OptionSelect
      {...props}
      options={options}
      loading={partyId !== null && party.isPending}
      disabled={props.disabled || partyId === null}
    />
  );
}

/** A delivery site of a customer (from the party record). Empty until a customer is chosen. */
export function CustomerSitePicker({ partyId, ...props }: PickerProps & { partyId: number | null }) {
  const party = useParty(partyId);
  const options = (party.data?.sites ?? []).filter((s) => s.active).map((s) => ({ id: s.id, label: s.name }));
  return (
    <OptionSelect
      {...props}
      options={options}
      loading={partyId !== null && party.isPending}
      disabled={props.disabled || partyId === null}
    />
  );
}

/** A simple select over fixed text choices (for example "kind"). Use it so every select looks the same. */
export function ChoiceSelect<T extends string>({
  label,
  value,
  onChange,
  choices,
  error,
  hint,
  disabled,
  bare,
  ariaLabel,
}: {
  label?: string;
  value: T;
  onChange: (value: T) => void;
  choices: { value: T; label: string }[];
  error?: string;
  hint?: string;
  disabled?: boolean;
  bare?: boolean;
  ariaLabel?: string;
}): ReactNode {
  const render = (p: {
    id?: string;
    className: string;
    "aria-invalid"?: boolean;
    "aria-describedby"?: string;
  }) => (
    <SelectInput
      {...p}
      aria-label={bare ? (ariaLabel ?? label) : undefined}
      value={value}
      disabled={disabled}
      onChange={(e) => onChange(e.target.value as T)}
    >
      {choices.map((c) => (
        <option key={c.value} value={c.value}>
          {c.label}
        </option>
      ))}
    </SelectInput>
  );
  if (bare) {
    return render({
      className: `w-full rounded-sm border bg-leaf px-3 py-2 text-sm text-ink max-md:h-11 ${error ? "border-critical" : "border-ink-2"}`,
      "aria-invalid": error ? true : undefined,
    });
  }
  return (
    <Field label={label ?? ""} error={error} hint={hint}>
      {render}
    </Field>
  );
}
