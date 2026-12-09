"use client";

import { ArrowRight, Building2, MailOpen, ShieldCheck } from "lucide-react";
import Link from "next/link";
import { useState } from "react";

import { Notice } from "@/components/erp/notice";
import { Button } from "@/components/ui/button";
import { setActiveOrg } from "@/lib/active-org";

import { DevUserPicker } from "./dev-user-picker";
import { InviteTeam } from "./invite-team";
import { RegisterForm } from "./register-form";
import { useWelcome, useWelcomeActions } from "./use-welcome";

function openOrg(id: number) {
  setActiveOrg(id);
  // A full load, so that no cached data of another organisation stays.
  // eslint-disable-next-line @next/next/no-location-assign-relative-destination
  window.location.assign("/dashboard");
}

const ROLE_NAME: Record<string, string> = {
  director: "Director",
  accountant: "Accountant",
  manager: "Manager",
  yard_staff: "Yard staff",
  driver: "Driver",
  labour: "Labour",
  viewer: "Viewer",
};

type Step = { kind: "start" } | { kind: "register" } | { kind: "team"; orgId: number };

/**
 * The first screen after sign-in. It shows the person's businesses and invitations, and lets an
 * invited director register a business and then invite the team.
 */
export function WelcomeScreen() {
  const welcome = useWelcome();
  const { accept } = useWelcomeActions();
  const [step, setStep] = useState<Step>({ kind: "start" });
  const [error, setError] = useState("");
  const data = welcome.data;

  return (
    <main className="mx-auto flex min-h-dvh max-w-3xl flex-col gap-8 px-5 py-10 md:py-16">
      <header className="flex flex-wrap items-center justify-between gap-4">
        <p className="text-xl font-[800] tracking-[-0.01em]">Neev</p>
        <DevUserPicker className="text-muted" />
      </header>

      {welcome.isPending ? (
        <p className="text-muted">Loading…</p>
      ) : welcome.isError || !data ? (
        <Notice tone="error">Your account did not load. Refresh the page.</Notice>
      ) : step.kind === "register" ? (
        <section className="flex flex-col gap-6">
          <div>
            <p className="label-mono text-muted">Step 1 of 2</p>
            <h1 className="mt-1 text-3xl font-[800] tracking-[-0.02em]">Register your business</h1>
            <p className="mt-2 text-ink-2">
              The details go on your documents. You can change them later in Settings.
            </p>
          </div>
          <RegisterForm
            onDone={(orgId) => {
              setActiveOrg(orgId);
              setStep({ kind: "team", orgId });
            }}
          />
          <div>
            <Button variant="quiet" onClick={() => setStep({ kind: "start" })}>
              Back
            </Button>
          </div>
        </section>
      ) : step.kind === "team" ? (
        <section className="flex flex-col gap-6">
          <div>
            <p className="label-mono text-muted">Step 2 of 2</p>
            <h1 className="mt-1 text-3xl font-[800] tracking-[-0.02em]">Invite your team</h1>
            <p className="mt-2 text-ink-2">
              Add each person with their email and role. Each person sees only what the role allows. You can
              do this later in Settings → Users.
            </p>
          </div>
          <InviteTeam />
          <div className="flex gap-2">
            <Button variant="primary" onClick={() => openOrg(step.orgId)}>
              Open the business <ArrowRight className="size-4" aria-hidden />
            </Button>
            <Button variant="quiet" onClick={() => openOrg(step.orgId)}>
              Skip for now
            </Button>
          </div>
        </section>
      ) : (
        <section className="flex flex-col gap-8">
          <div>
            <h1 className="text-3xl font-[800] tracking-[-0.02em]">
              Welcome{data.full_name ? `, ${data.full_name}` : ""}
            </h1>
            <p className="mt-2 text-ink-2">Signed in as {data.email}.</p>
          </div>
          {error ? (
            <Notice tone="error" onClose={() => setError("")}>
              {error}
            </Notice>
          ) : null}

          {data.invitations.filter((i) => i.kind === "join").length > 0 ? (
            <div className="flex flex-col gap-3">
              <h2 className="label-mono text-muted">Invitations</h2>
              {data.invitations
                .filter((i) => i.kind === "join")
                .map((i) => (
                  <div
                    key={i.id}
                    className="flex flex-wrap items-center gap-4 rounded-sm border border-ink bg-leaf p-4"
                  >
                    <MailOpen className="size-5 text-accent" aria-hidden />
                    <div className="min-w-0 flex-1">
                      <p className="font-[700]">Join {i.organization_name}</p>
                      <p className="text-sm text-muted">
                        As {i.roles.map((r) => ROLE_NAME[r] ?? r).join(", ")}
                        {i.invited_by ? ` · invited by ${i.invited_by}` : ""}
                      </p>
                    </div>
                    <Button
                      variant="primary"
                      pending={accept.isPending && accept.variables === i.id}
                      onClick={() =>
                        accept.mutate(i.id, {
                          onSuccess: (org) => openOrg(org.id),
                          onError: (err) => setError(err.message),
                        })
                      }
                    >
                      Accept
                    </Button>
                  </div>
                ))}
            </div>
          ) : null}

          {data.organizations.length > 0 ? (
            <div className="flex flex-col gap-3">
              <h2 className="label-mono text-muted">Your businesses</h2>
              <ul className="divide-y divide-rule-soft rounded-sm border border-rule bg-leaf">
                {data.organizations.map((o) => (
                  <li key={o.id}>
                    <button
                      type="button"
                      onClick={() => openOrg(o.id)}
                      className="flex w-full items-center gap-3 px-4 py-3.5 text-left hover:bg-paper"
                    >
                      <Building2 className="size-5 text-ink-2" aria-hidden />
                      <span className="flex-1 font-[650]">{o.name}</span>
                      <span className="text-sm font-[650] text-accent">Open →</span>
                    </button>
                  </li>
                ))}
              </ul>
            </div>
          ) : null}

          {data.can_register ? (
            <div className="flex flex-col gap-3 rounded-sm border border-rule bg-leaf p-5">
              <h2 className="text-lg font-[800]">
                {data.organizations.length > 0 ? "Register another business" : "Register your business"}
              </h2>
              <p className="text-sm text-ink-2">
                You are invited to register a business on Neev. You become its director, and then you invite
                your team.
              </p>
              <div>
                <Button variant="primary" onClick={() => setStep({ kind: "register" })}>
                  Start <ArrowRight className="size-4" aria-hidden />
                </Button>
              </div>
            </div>
          ) : null}

          {data.is_platform_admin ? (
            <Link
              href="/admin"
              className="flex items-center gap-3 rounded-sm border border-rule px-4 py-3.5 hover:bg-leaf"
            >
              <ShieldCheck className="size-5 text-ink-2" aria-hidden />
              <span className="flex-1">
                <span className="block font-[650]">Platform administration</span>
                <span className="block text-sm text-muted">Invite directors and see the businesses</span>
              </span>
              <span className="text-sm font-[650] text-accent">Open →</span>
            </Link>
          ) : null}

          {data.organizations.length === 0 && data.invitations.length === 0 && !data.can_register ? (
            <div className="rounded-sm border border-rule bg-leaf p-5">
              <h2 className="text-lg font-[800]">You have no access yet</h2>
              <p className="mt-1 text-sm text-ink-2">
                Ask your director to invite {data.email}. A new business needs an invitation from the platform
                administrator. Then refresh this page.
              </p>
            </div>
          ) : null}
        </section>
      )}
    </main>
  );
}
