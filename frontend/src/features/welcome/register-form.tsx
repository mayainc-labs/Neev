"use client";

import { useState } from "react";

import { Notice } from "@/components/erp/notice";
import { Button } from "@/components/ui/button";
import { Field, SelectInput, TextInput } from "@/components/ui/field";
import type { ApiError } from "@/lib/api/client";

import { STATES } from "./states";
import { type OrganisationIn, useWelcomeActions } from "./use-welcome";

const EMPTY: OrganisationIn = {
  name: "",
  legal_name: "",
  address: "",
  city: "",
  pincode: "",
  state_code: "",
  gstin: "",
  pan: "",
};

/** "Register your business": the organisation profile. FastAPI checks the GSTIN, PAN, and state. */
export function RegisterForm({ onDone }: { onDone: (orgId: number) => void }) {
  const { register } = useWelcomeActions();
  const [form, setForm] = useState<OrganisationIn>(EMPTY);
  const [error, setError] = useState<ApiError | null>(null);
  const set = (key: keyof OrganisationIn) => (e: React.ChangeEvent<HTMLInputElement | HTMLSelectElement>) =>
    setForm((f) => ({ ...f, [key]: e.target.value }));
  const hasGstin = (form.gstin ?? "").trim().length > 0;
  const fieldError = (name: string) =>
    error?.field === name || error?.code === name ? error.message : undefined;

  const submit = (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    register.mutate(form, {
      onSuccess: (org) => onDone(org.id),
      onError: (err) => setError(err as ApiError),
    });
  };

  return (
    <form onSubmit={submit} className="flex flex-col gap-5" noValidate>
      {error && !["gstin", "pan", "state_code", "pincode"].includes(error.field || error.code) ? (
        <Notice tone="error" onClose={() => setError(null)}>
          {error.message}
        </Notice>
      ) : null}
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
        <Field label="Business name" hint="The name that people know, for example BricksPrime">
          {(p) => <TextInput {...p} required value={form.name} onChange={set("name")} maxLength={200} />}
        </Field>
        <Field label="Legal name" hint="As on the PAN or GST certificate">
          {(p) => (
            <TextInput {...p} required value={form.legal_name} onChange={set("legal_name")} maxLength={200} />
          )}
        </Field>
      </div>
      <Field label="Address">
        {(p) => <TextInput {...p} required value={form.address} onChange={set("address")} maxLength={500} />}
      </Field>
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
        <Field label="City">
          {(p) => <TextInput {...p} required value={form.city} onChange={set("city")} maxLength={100} />}
        </Field>
        <Field label="PIN code" error={fieldError("pincode")}>
          {(p) => (
            <TextInput
              {...p}
              required
              inputMode="numeric"
              value={form.pincode}
              onChange={set("pincode")}
              maxLength={6}
            />
          )}
        </Field>
        <Field label="State" error={fieldError("state_code")} hint={hasGstin ? "From the GSTIN" : undefined}>
          {(p) => (
            <SelectInput {...p} value={form.state_code} onChange={set("state_code")} disabled={hasGstin}>
              <option value="">Choose…</option>
              {STATES.map(([code, name]) => (
                <option key={code} value={code}>
                  {name}
                </option>
              ))}
            </SelectInput>
          )}
        </Field>
      </div>
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
        <Field
          label="GSTIN (optional)"
          error={fieldError("gstin")}
          hint="The state and the PAN come from the GSTIN"
        >
          {(p) => (
            <TextInput
              {...p}
              value={form.gstin}
              onChange={set("gstin")}
              maxLength={15}
              className={`${p.className} font-mono uppercase`}
            />
          )}
        </Field>
        <Field
          label="PAN"
          error={fieldError("pan")}
          hint={hasGstin ? "From the GSTIN" : "Needed without a GSTIN"}
        >
          {(p) => (
            <TextInput
              {...p}
              value={form.pan}
              onChange={set("pan")}
              maxLength={10}
              disabled={hasGstin}
              className={`${p.className} font-mono uppercase`}
            />
          )}
        </Field>
      </div>
      <p className="text-[13px] text-muted">
        Neev starts your business with bricks, AAC blocks, and block-joining mortar, and the standard roles.
        You become its director.
      </p>
      <div>
        <Button type="submit" variant="primary" pending={register.isPending} pendingLabel="Registering…">
          Register the business
        </Button>
      </div>
    </form>
  );
}
