"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowLeft, Copy, X } from "lucide-react";
import Link from "next/link";
import { useState } from "react";

import { type Column, DataTable } from "@/components/erp/data-table";
import { Notice } from "@/components/erp/notice";
import { Button } from "@/components/ui/button";
import { Field, TextInput } from "@/components/ui/field";
import { DevUserPicker } from "@/features/welcome/dev-user-picker";
import { EmailState } from "@/features/welcome/email-state";
import { apiError, useApi } from "@/lib/api/client";
import type { components } from "@/lib/api/generated/schema";
import { formatDate } from "@/lib/format";

type Org = components["schemas"]["AdminOrganizationOut"];
type Invitation = components["schemas"]["InvitationOut"];

function useAdmin() {
  const api = useApi();
  const client = useQueryClient();
  const orgs = useQuery({
    queryKey: ["admin", "organizations"],
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/admin/organizations");
      if (error) throw apiError(error);
      return data;
    },
  });
  const invitations = useQuery({
    queryKey: ["admin", "invitations"],
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/admin/invitations");
      if (error) throw apiError(error);
      return data;
    },
  });
  const refresh = () => client.invalidateQueries({ queryKey: ["admin"] });
  const invite = useMutation({
    mutationFn: async (email: string) => {
      const { data, error } = await api.POST("/api/v1/admin/invitations", { body: { email } });
      if (error) throw apiError(error);
      return data;
    },
    onSuccess: refresh,
  });
  const resend = useMutation({
    mutationFn: async (id: number) => {
      const { data, error } = await api.POST("/api/v1/admin/invitations/{invitation_id}/send", {
        params: { path: { invitation_id: id } },
      });
      if (error) throw apiError(error);
      return data;
    },
    onSuccess: refresh,
  });
  const revoke = useMutation({
    mutationFn: async (id: number) => {
      const { error } = await api.DELETE("/api/v1/admin/invitations/{invitation_id}", {
        params: { path: { invitation_id: id } },
      });
      if (error) throw apiError(error);
    },
    onSuccess: refresh,
  });
  return { orgs, invitations, invite, resend, revoke };
}

const STATUS: Record<string, string> = {
  pending: "Waiting",
  accepted: "Registered",
  revoked: "Revoked",
  expired: "Expired",
};

/** The super admin's screen: invite directors and see the businesses. No business data is shown. */
export function AdminScreen() {
  const { orgs, invitations, invite, resend, revoke } = useAdmin();
  const [email, setEmail] = useState("");
  const [error, setError] = useState("");
  const forbidden = orgs.error?.message.includes("platform administrator");

  const orgColumns: Column<Org>[] = [
    { label: "Business", cell: (o) => <span className="font-[650]">{o.name}</span> },
    { label: "Registered by", cell: (o) => o.registered_by || "—" },
    {
      label: "Members",
      className: "text-right",
      cell: (o) => <span className="font-mono">{o.members}</span>,
    },
    { label: "Since", cell: (o) => formatDate(o.created_at.slice(0, 10)) },
    { label: "Status", cell: (o) => (o.status === "active" ? "Active" : o.status) },
  ];
  const invitationColumns: Column<Invitation>[] = [
    { label: "Director email", cell: (i) => <span className="font-[650]">{i.email}</span> },
    { label: "Status", cell: (i) => STATUS[i.status] ?? i.status },
    { label: "Sent", cell: (i) => formatDate(i.created_at.slice(0, 10)) },
    {
      label: "",
      className: "text-right",
      cell: (i) =>
        i.status === "pending" ? (
          <span className="inline-flex flex-wrap items-center justify-end gap-1">
            <EmailState
              status={i.email_status ?? "not_sent"}
              error={i.email_error ?? ""}
              pending={resend.isPending && resend.variables === i.id}
              onSend={() => resend.mutate(i.id, { onError: (err) => setError(err.message) })}
            />
            <Button size="sm" variant="quiet" onClick={() => void navigator.clipboard?.writeText(i.link)}>
              <Copy className="size-3.5" aria-hidden /> Copy link
            </Button>
            <Button size="sm" variant="quiet" onClick={() => revoke.mutate(i.id)}>
              <X className="size-3.5" aria-hidden /> Revoke
            </Button>
          </span>
        ) : null,
    },
  ];

  return (
    <main className="mx-auto flex min-h-dvh max-w-5xl flex-col gap-8 px-5 py-10">
      <header className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <Link href="/welcome" className="inline-flex items-center gap-1 text-sm text-ink-2 hover:text-ink">
            <ArrowLeft className="size-4" aria-hidden /> Back
          </Link>
          <h1 className="mt-2 text-3xl font-[800] tracking-[-0.02em]">Platform administration</h1>
          <p className="mt-1 text-ink-2">
            Invite the director of a new business. You do not see their business data.
          </p>
        </div>
        <DevUserPicker className="text-muted" />
      </header>

      {forbidden ? (
        <Notice tone="error">Only a platform administrator can open this screen.</Notice>
      ) : (
        <>
          <section className="flex flex-col gap-3">
            <h2 className="text-lg font-[800]">Invite a director</h2>
            {error ? (
              <Notice tone="error" onClose={() => setError("")}>
                {error}
              </Notice>
            ) : null}
            <form
              className="grid grid-cols-1 items-end gap-3 sm:grid-cols-[1fr_auto]"
              onSubmit={(e) => {
                e.preventDefault();
                setError("");
                invite.mutate(email, {
                  onSuccess: () => setEmail(""),
                  onError: (err) => setError(err.message),
                });
              }}
            >
              <Field
                label="Email of the director"
                hint="The person signs in with this email and registers the business"
              >
                {(p) => (
                  <TextInput
                    {...p}
                    type="email"
                    required
                    value={email}
                    onChange={(e) => setEmail(e.target.value)}
                    placeholder="director@company.com"
                  />
                )}
              </Field>
              <Button type="submit" variant="primary" pending={invite.isPending} className="sm:mb-6">
                Invite
              </Button>
            </form>
          </section>

          <section className="flex flex-col gap-3">
            <h2 className="text-lg font-[800]">Director invitations</h2>
            <DataTable
              caption="director invitations"
              columns={invitationColumns}
              rows={invitations.data ?? []}
              rowKey={(i) => i.id}
              state={invitations.isPending ? "loading" : invitations.isError ? "error" : "ready"}
              onRetry={() => invitations.refetch()}
              empty="No invitations yet."
            />
          </section>

          <section className="flex flex-col gap-3">
            <h2 className="text-lg font-[800]">Businesses</h2>
            <DataTable
              caption="businesses"
              columns={orgColumns}
              rows={orgs.data ?? []}
              rowKey={(o) => o.id}
              state={orgs.isPending ? "loading" : orgs.isError ? "error" : "ready"}
              onRetry={() => orgs.refetch()}
              empty="No businesses yet."
            />
          </section>
        </>
      )}
    </main>
  );
}
