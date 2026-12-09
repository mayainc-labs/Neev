"use client";

import { Copy, X } from "lucide-react";
import { useState } from "react";

import { Notice } from "@/components/erp/notice";
import { Button } from "@/components/ui/button";
import { Field, SelectInput, TextInput } from "@/components/ui/field";

import { EmailState } from "./email-state";
import { useRoles, useTeamInvitations } from "./use-welcome";

/** What each standard role can do, in one line (the invitation form shows it). */
export const ROLE_HINT: Record<string, string> = {
  director: "Everything, including approvals and roles",
  accountant: "Purchase, bills, stock, parties, and accounts",
  manager: "Purchase, receipts, trips, stock, and parties",
  yard_staff: "Receive goods, record trips and transfers",
  driver: "See trips, vehicles, and parties",
  labour: "See stock and items",
  viewer: "Read only",
};
const ORDER = ["director", "accountant", "manager", "yard_staff", "driver", "labour", "viewer"];

/** Invite people by email with a role, and see the invitations that wait. */
export function InviteTeam({ compact = false }: { compact?: boolean }) {
  const roles = useRoles();
  const { list, invite, resend, revoke } = useTeamInvitations();
  const [email, setEmail] = useState("");
  const [role, setRole] = useState("manager");
  const [error, setError] = useState("");
  const [copied, setCopied] = useState(false);
  const rank = (code: string) => (ORDER.includes(code) ? ORDER.indexOf(code) : ORDER.length);
  const sorted = [...(roles.data ?? [])].sort((a, b) => rank(a.code) - rank(b.code));

  const submit = (e: React.FormEvent) => {
    e.preventDefault();
    setError("");
    invite.mutate(
      { email, roles: [role] },
      { onSuccess: () => setEmail(""), onError: (err) => setError(err.message) },
    );
  };
  const copyLink = async (link: string) => {
    await navigator.clipboard?.writeText(link);
    setCopied(true);
    window.setTimeout(() => setCopied(false), 2000);
  };

  return (
    <div className="flex flex-col gap-4">
      {error ? (
        <Notice tone="error" onClose={() => setError("")}>
          {error}
        </Notice>
      ) : null}
      <form onSubmit={submit} className="grid grid-cols-1 items-end gap-3 sm:grid-cols-[1fr_14rem_auto]">
        <Field label="Email">
          {(p) => (
            <TextInput
              {...p}
              type="email"
              required
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              placeholder="name@company.com"
              autoComplete="off"
            />
          )}
        </Field>
        <Field label="Role">
          {(p) => (
            <SelectInput {...p} value={role} onChange={(e) => setRole(e.target.value)}>
              {sorted.map((r) => (
                <option key={r.code} value={r.code}>
                  {r.name}
                </option>
              ))}
            </SelectInput>
          )}
        </Field>
        <Button type="submit" variant="primary" pending={invite.isPending} className="max-md:h-11">
          Invite
        </Button>
      </form>
      {ROLE_HINT[role] ? <p className="-mt-2 text-[13px] text-muted">{ROLE_HINT[role]}.</p> : null}

      {list.data && list.data.length > 0 ? (
        <section aria-label="Invitations that wait" className="flex flex-col gap-2">
          <h3 className="label-mono text-muted">Waiting to accept</h3>
          <ul className="divide-y divide-rule-soft rounded-sm border border-rule bg-leaf">
            {list.data.map((i) => (
              <li key={i.id} className="flex flex-wrap items-center gap-3 px-3 py-2.5 text-sm">
                <span className="min-w-0 flex-1 truncate font-[650]">{i.email}</span>
                <span className="text-muted">
                  {i.roles.map((c) => roles.data?.find((r) => r.code === c)?.name ?? c).join(", ")}
                </span>
                <EmailState
                  status={i.email_status ?? "not_sent"}
                  error={i.email_error ?? ""}
                  pending={resend.isPending && resend.variables === i.id}
                  onSend={() => resend.mutate(i.id, { onError: (err) => setError(err.message) })}
                />
                <Button size="sm" variant="quiet" onClick={() => void copyLink(i.link)}>
                  <Copy className="size-3.5" aria-hidden /> {copied ? "Copied" : "Copy link"}
                </Button>
                <Button
                  size="sm"
                  variant="quiet"
                  onClick={() => revoke.mutate(i.id)}
                  aria-label={`Revoke the invitation of ${i.email}`}
                >
                  <X className="size-3.5" aria-hidden /> Revoke
                </Button>
              </li>
            ))}
          </ul>
          {!compact ? (
            <p className="text-[13px] text-muted">
              The person signs in with this email and accepts. If the email does not arrive, copy the link and
              send it by WhatsApp.
            </p>
          ) : null}
        </section>
      ) : null}
    </div>
  );
}
