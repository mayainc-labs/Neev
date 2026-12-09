"use client";

import { Fragment, useState, type FormEvent } from "react";

import { FactsSkeleton, ListSkeleton } from "@/components/erp/skeleton";
import { DataTable, type Column } from "@/components/erp/data-table";
import { Notice } from "@/components/erp/notice";
import { PageHeader, StateTabs } from "@/components/erp/page";
import { WordMark } from "@/components/erp/status-mark";
import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import { Field, SelectInput, TextInput } from "@/components/ui/field";
import { useMe } from "@/features/shell/use-me";
import { formatDate, formatDateTime } from "@/lib/format";
import { InviteTeam } from "@/features/welcome/invite-team";

import {
  useAudit,
  useCompany,
  useLocations,
  useUsers,
  useYears,
  type AuditRow,
  type ErpUser,
  type Location,
  type LocationIn,
  type Period,
} from "./use-settings";

type Tab = "company" | "periods" | "users" | "locations" | "audit";

/** Company setup and controls: the company, books periods, users and roles, locations, and the audit trail. */
export function SettingsScreen() {
  const { can, loaded, query } = useMe();
  const tabs: { id: Tab; label: string; show: boolean }[] = [
    { id: "company", label: "Company", show: true },
    { id: "periods", label: "Periods", show: true },
    { id: "users", label: "Users", show: can("platform.users.manage") },
    { id: "locations", label: "Locations", show: true },
    { id: "audit", label: "Audit trail", show: can("platform.audit.view") },
  ];
  const [tab, setTab] = useState<Tab>("company");
  const shown = tabs.filter((t) => t.show);
  return (
    <div className="min-h-dvh">
      <PageHeader title="Settings" context="Company, books periods, users, locations and the audit trail.">
        <StateTabs label="Settings section" tabs={shown} active={tab} onChange={setTab} />
      </PageHeader>
      <div className="px-5 py-5 md:px-7">
        {query.isError ? (
          <Notice tone="error">Your access did not load. Refresh the page to try again.</Notice>
        ) : !loaded ? (
          <FactsSkeleton label="Loading settings" />
        ) : tab === "company" ? (
          <CompanySection />
        ) : tab === "periods" ? (
          <PeriodsSection canClose={can("platform.period.close")} canReopen={can("platform.period.reopen")} />
        ) : tab === "users" ? (
          <UsersSection />
        ) : tab === "locations" ? (
          <LocationsSection canEdit={can("inventory.locations.edit")} />
        ) : (
          <AuditSection />
        )}
      </div>
    </div>
  );
}

function Item({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <div>
      <dt className="label-mono text-muted">{label}</dt>
      <dd className="mt-0.5 text-sm">{children || "—"}</dd>
    </div>
  );
}

function CompanySection() {
  const { company, gstins } = useCompany();
  if (company.isPending) return <FactsSkeleton label="Loading company" />;
  if (company.isError)
    return <Notice tone="error">The company is not set up yet. Run the setup command first.</Notice>;
  const c = company.data;
  return (
    <div className="flex max-w-3xl flex-col gap-8">
      <dl className="grid grid-cols-2 gap-x-6 gap-y-4 md:grid-cols-3">
        <Item label="Legal name">{c.legal_name}</Item>
        <Item label="Trade name">{c.trade_name}</Item>
        <Item label="PAN">{c.pan}</Item>
        <Item label="State code">{c.state_code}</Item>
        <Item label="Stock costing">
          {c.default_costing_pool === "per_location" ? "Each location" : "Company-wide"}
        </Item>
        <Item label="Address">{c.address}</Item>
      </dl>
      <section>
        <h2 className="label-mono mb-2 border-b border-ink pb-2 text-muted">GST registrations</h2>
        {(gstins.data ?? []).map((g) => (
          <div key={g.id} className="flex h-[52px] items-center gap-4 border-b border-rule-soft text-sm">
            <span className="font-mono font-[650]">{g.gstin}</span>
            <span className="text-muted">State {g.state_code}</span>
            <span className="ml-auto text-ink-2">
              From {formatDate(g.active_from)}
              {g.active_to ? ` to ${formatDate(g.active_to)}` : ""}
            </span>
          </div>
        ))}
      </section>
    </div>
  );
}

function PeriodsSection({ canClose, canReopen }: { canClose: boolean; canReopen: boolean }) {
  const { years, close, reopen } = useYears();
  const [error, setError] = useState("");
  const [reopening, setReopening] = useState<number | null>(null);
  const onError = (err: Error) => setError(err.message);
  if (years.isPending) return <ListSkeleton label="Loading periods" rows={6} />;
  if (years.isError) return <Notice tone="error">The financial years did not load.</Notice>;
  const month = (p: Period) =>
    new Date(`${p.start_date}T00:00:00`).toLocaleString("en-IN", { month: "long", year: "numeric" });

  return (
    <div className="flex max-w-3xl flex-col gap-8">
      {error && (
        <Notice tone="error" onClose={() => setError("")}>
          {error}
        </Notice>
      )}
      <p className="text-sm text-ink-2">
        A closed month takes no new entries. Only a director can open a closed month again, and must give a
        reason.
      </p>
      {[...years.data].reverse().map((y) => (
        <section key={y.id}>
          <h2 className="mb-2 flex items-baseline gap-3 border-b border-ink pb-2">
            <span className="text-lg font-[750]">FY {y.code}</span>
            <span className="text-[13px] text-muted">
              {formatDate(y.start_date)} to {formatDate(y.end_date)}
            </span>
          </h2>
          <ul>
            {y.periods.map((p) => (
              <Fragment key={p.id}>
                <li className="flex h-[52px] items-center gap-3 border-b border-rule-soft text-sm">
                  <span className="w-40 font-[650]">{month(p)}</span>
                  {p.status === "open" ? <WordMark>Open</WordMark> : <WordMark muted>Closed</WordMark>}
                  {p.reopen_reason ? (
                    <span className="hidden truncate text-[13px] text-muted md:inline">
                      Opened again: {p.reopen_reason}
                    </span>
                  ) : null}
                  <span className="ml-auto">
                    {p.status === "open" && canClose && (
                      <Button
                        size="sm"
                        pending={close.isPending && close.variables === p.id}
                        onClick={() => close.mutate(p.id, { onError })}
                      >
                        Close month
                      </Button>
                    )}
                    {p.status === "closed" && canReopen && reopening !== p.id && (
                      <Button size="sm" variant="quiet" onClick={() => setReopening(p.id)}>
                        Open again
                      </Button>
                    )}
                  </span>
                </li>
                {reopening === p.id && (
                  <li className="border-b border-rule-soft py-3">
                    <form
                      className="flex flex-wrap items-end gap-2"
                      onSubmit={(e: FormEvent<HTMLFormElement>) => {
                        e.preventDefault();
                        const reason = String(new FormData(e.currentTarget).get("reason") ?? "").trim();
                        reopen.mutate(
                          { periodId: p.id, reason },
                          { onSuccess: () => setReopening(null), onError },
                        );
                      }}
                    >
                      <Field label="Reason" className="min-w-64 flex-1">
                        {(f) => <TextInput {...f} name="reason" required minLength={5} autoFocus />}
                      </Field>
                      <Button type="submit" variant="primary" pending={reopen.isPending}>
                        Open {month(p)}
                      </Button>
                      <Button variant="quiet" onClick={() => setReopening(null)}>
                        Cancel
                      </Button>
                    </form>
                  </li>
                )}
              </Fragment>
            ))}
          </ul>
        </section>
      ))}
    </div>
  );
}

function UsersSection() {
  const { users, roles, setRoles, setStatus } = useUsers(true);
  const [error, setError] = useState("");
  const onError = (err: Error) => setError(err.message);
  const roleName = (code: string) => roles.data?.find((r) => r.code === code)?.name ?? code;
  const toggle = (u: ErpUser, code: string, on: boolean) =>
    setRoles.mutate(
      { userId: u.id, roles: on ? [...u.roles, code] : u.roles.filter((r) => r !== code) },
      { onError },
    );
  const columns: Column<ErpUser>[] = [
    {
      label: "User",
      cell: (u) => (
        <span className="flex flex-col">
          <span className="font-[650]">{u.full_name || u.email}</span>
          <span className="text-[13px] text-muted">{u.email}</span>
        </span>
      ),
    },
    {
      label: "Roles",
      cell: (u) => (
        <span className="flex flex-wrap gap-x-4 gap-y-1 py-2">
          {(roles.data ?? []).map((r) => (
            <label key={r.code} className="flex items-center gap-1.5 text-[13px]">
              <Checkbox
                checked={u.roles.includes(r.code)}
                disabled={setRoles.isPending}
                onChange={(e) => toggle(u, r.code, e.target.checked)}
              />
              {roleName(r.code)}
            </label>
          ))}
        </span>
      ),
    },
    {
      label: "Status",
      className: "text-right",
      cell: (u) => (
        <Button
          size="sm"
          variant={u.status === "active" ? "quiet" : "secondary"}
          onClick={() =>
            setStatus.mutate(
              { userId: u.id, status: u.status === "active" ? "disabled" : "active" },
              { onError },
            )
          }
        >
          {u.status === "active" ? "Disable" : "Enable"}
        </Button>
      ),
    },
  ];
  return (
    <div className="flex flex-col gap-4">
      {error && (
        <Notice tone="error" onClose={() => setError("")}>
          {error}
        </Notice>
      )}
      <section
        aria-labelledby="invite-people"
        className="flex flex-col gap-3 rounded-sm border border-rule bg-leaf p-4"
      >
        <h2 id="invite-people" className="text-base font-[800]">
          Invite people
        </h2>
        <InviteTeam compact />
      </section>
      <p className="text-sm text-ink-2">
        The members of this business. A person sees only what the roles allow. Only a director can give the
        director role.
      </p>
      <DataTable
        caption="users"
        columns={columns}
        rows={users.data ?? []}
        rowKey={(u) => u.id}
        state={users.isPending ? "loading" : users.isError ? "error" : "ready"}
        onRetry={() => users.refetch()}
        empty="No users yet."
      />
    </div>
  );
}

const LOCATION_KIND: Record<Location["kind"], string> = {
  yard: "Yard",
  in_transit: "In transit",
  site: "Site",
};

function LocationsSection({ canEdit }: { canEdit: boolean }) {
  const { locations, create } = useLocations();
  const { gstins } = useCompany();
  const [error, setError] = useState("");
  const [kind, setKind] = useState<Location["kind"]>("yard");
  const columns: Column<Location>[] = [
    { label: "Code", cell: (l) => <span className="font-mono font-[650]">{l.code}</span> },
    { label: "Name", cell: (l) => l.name },
    {
      label: "Kind",
      cell: (l) => (
        <span className="flex gap-1">
          <WordMark>{LOCATION_KIND[l.kind]}</WordMark>
          {!l.active && <WordMark muted>Inactive</WordMark>}
        </span>
      ),
    },
    {
      label: "GSTIN",
      className: "hidden md:table-cell",
      cell: (l) => (
        <span className="font-mono text-[13px]">
          {gstins.data?.find((g) => g.id === l.gst_registration_id)?.gstin ?? "—"}
        </span>
      ),
    },
  ];
  const submit = (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    const form = e.currentTarget;
    const f = new FormData(form);
    const gst = f.get("gst_registration_id");
    const body: LocationIn = {
      code: String(f.get("code")).trim().toUpperCase(),
      name: String(f.get("name")).trim(),
      kind,
      address: String(f.get("address") ?? "").trim(),
      gst_registration_id: kind === "yard" && gst ? Number(gst) : null,
    };
    create.mutate(body, {
      onSuccess: () => (form.reset(), setError("")),
      onError: (err) => setError(err.message),
    });
  };
  return (
    <div className="flex flex-col gap-6">
      {error && (
        <Notice tone="error" onClose={() => setError("")}>
          {error}
        </Notice>
      )}
      <DataTable
        caption="locations"
        columns={columns}
        rows={locations.data ?? []}
        rowKey={(l) => l.id}
        state={locations.isPending ? "loading" : locations.isError ? "error" : "ready"}
        onRetry={() => locations.refetch()}
        empty="No locations yet."
      />
      {canEdit && (
        <form
          onSubmit={submit}
          className="grid max-w-3xl grid-cols-2 gap-3 border border-rule-soft p-4 md:grid-cols-4"
        >
          <h2 className="label-mono col-span-full text-muted">New location</h2>
          <Field label="Code">
            {(p) => (
              <TextInput {...p} name="code" required maxLength={16} className={`${p.className} uppercase`} />
            )}
          </Field>
          <Field label="Name">{(p) => <TextInput {...p} name="name" required />}</Field>
          <Field label="Kind">
            {(p) => (
              <SelectInput {...p} value={kind} onChange={(e) => setKind(e.target.value as Location["kind"])}>
                {Object.entries(LOCATION_KIND).map(([k, v]) => (
                  <option key={k} value={k}>
                    {v}
                  </option>
                ))}
              </SelectInput>
            )}
          </Field>
          <Field label="GSTIN" hint={kind === "yard" ? undefined : "Only a yard has one"}>
            {(p) => (
              <SelectInput {...p} name="gst_registration_id" disabled={kind !== "yard"}>
                <option value="">None</option>
                {(gstins.data ?? []).map((g) => (
                  <option key={g.id} value={g.id}>
                    {g.gstin}
                  </option>
                ))}
              </SelectInput>
            )}
          </Field>
          <Field label="Address" className="col-span-full">
            {(p) => <TextInput {...p} name="address" />}
          </Field>
          <Button
            type="submit"
            variant="primary"
            pending={create.isPending}
            className="col-span-full justify-self-start"
          >
            Add location
          </Button>
        </form>
      )}
    </div>
  );
}

function change(row: AuditRow): string {
  const after = row.after ?? {};
  const before = row.before ?? {};
  const keys = Object.keys(after).filter((k) => JSON.stringify(after[k]) !== JSON.stringify(before[k]));
  return keys.slice(0, 4).join(", ") + (keys.length > 4 ? ` and ${keys.length - 4} more` : "");
}

function AuditSection() {
  const audit = useAudit(true);
  const rows = audit.data?.pages.flat() ?? [];
  const columns: Column<AuditRow>[] = [
    {
      label: "When",
      cell: (r) => <span className="tabular-nums whitespace-nowrap">{formatDateTime(r.at)}</span>,
    },
    { label: "Who", cell: (r) => r.actor_label },
    {
      label: "What",
      cell: (r) => (
        <span className="flex flex-col py-1.5">
          <span>
            <span className="font-[650]">{r.action}</span> <span className="text-muted">{r.entity_type}</span>{" "}
            <span className="font-mono text-[13px]">{r.entity_id}</span>
          </span>
          {change(r) ? <span className="text-[13px] text-ink-2">Changed: {change(r)}</span> : null}
          {r.reason ? <span className="text-[13px] text-ink-2">Reason: {r.reason}</span> : null}
        </span>
      ),
    },
  ];
  return (
    <div className="flex flex-col gap-4">
      <p className="text-sm text-ink-2">Every change, newest first. Nobody can edit or delete these rows.</p>
      <DataTable
        caption="audit trail"
        columns={columns}
        rows={rows}
        rowKey={(r) => r.id}
        state={audit.isPending ? "loading" : audit.isError ? "error" : "ready"}
        onRetry={() => audit.refetch()}
        empty="No changes recorded yet."
      />
      {audit.hasNextPage && (
        <Button
          className="self-start"
          pending={audit.isFetchingNextPage}
          onClick={() => audit.fetchNextPage()}
        >
          Show older changes
        </Button>
      )}
    </div>
  );
}
