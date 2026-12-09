"use client";

import { useState, type ReactNode } from "react";

import { Notice } from "@/components/erp/notice";
import { Button } from "@/components/ui/button";
import { Field, TextArea } from "@/components/ui/field";

export const MIN_REASON = 5;

/**
 * An inline form for an action that needs a reason (cancel, close, return). It shows the minimum
 * length of 5 characters. The API checks the reason again and its answer is final.
 * `extra` adds fields above the reason (for example an amount); `canSubmit` can block the button.
 */
export function ReasonForm({
  label = "Reason",
  submitLabel,
  pending,
  error,
  onSubmit,
  onCancel,
  danger = false,
  extra,
  canSubmit = true,
}: {
  label?: string;
  submitLabel: string;
  pending: boolean;
  error?: string;
  onSubmit: (reason: string) => void;
  onCancel: () => void;
  danger?: boolean;
  extra?: ReactNode;
  canSubmit?: boolean;
}) {
  const [reason, setReason] = useState("");
  const length = reason.trim().length;
  const short = length < MIN_REASON;
  return (
    <form
      className="flex flex-col gap-3 border border-rule-soft bg-paper p-3"
      onSubmit={(e) => {
        e.preventDefault();
        if (!short && canSubmit) onSubmit(reason.trim());
      }}
    >
      {error ? <Notice tone="error">{error}</Notice> : null}
      {extra}
      <Field label={label} hint={short ? `At least ${MIN_REASON} characters (${length} so far).` : undefined}>
        {(p) => (
          <TextArea {...p} value={reason} onChange={(e) => setReason(e.target.value)} maxLength={500} />
        )}
      </Field>
      <div className="flex gap-2">
        <Button
          type="submit"
          variant={danger ? "danger" : "primary"}
          disabled={short || !canSubmit}
          pending={pending}
          pendingLabel="Saving…"
        >
          {submitLabel}
        </Button>
        <Button variant="quiet" onClick={onCancel}>
          Not now
        </Button>
      </div>
    </form>
  );
}
