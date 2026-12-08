"use client";

import { Button } from "@/components/ui/button";
import { Field, TextInput } from "@/components/ui/field";

type InlineField = { name: string; label: string; maxLength?: number; upper?: boolean };

/** A small add form under a list in a side panel. */
export function InlineForm({
  fields,
  submitLabel,
  pending,
  onSubmit,
}: {
  fields: InlineField[];
  submitLabel: string;
  pending: boolean;
  onSubmit: (values: Record<string, string>, reset: () => void) => void;
}) {
  return (
    <form
      className="mt-1 flex flex-col gap-2 border border-rule-soft p-3"
      onSubmit={(e) => {
        e.preventDefault();
        const form = e.currentTarget;
        const data = new FormData(form);
        const values = Object.fromEntries(fields.map((f) => [f.name, String(data.get(f.name) ?? "").trim()]));
        onSubmit(values, () => form.reset());
      }}
    >
      {fields.map((f) => (
        <Field key={f.name} label={f.label}>
          {(p) => (
            <TextInput
              {...p}
              name={f.name}
              maxLength={f.maxLength}
              required={f === fields[0]}
              className={`${p.className} ${f.upper ? "uppercase" : ""}`}
            />
          )}
        </Field>
      ))}
      <Button type="submit" size="sm" pending={pending} className="self-start">
        {submitLabel}
      </Button>
    </form>
  );
}
