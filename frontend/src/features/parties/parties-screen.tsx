"use client";

import { Plus, Search } from "lucide-react";
import { useState, type FormEvent } from "react";

import { DetailSkeleton } from "@/components/erp/skeleton";
import { Amount } from "@/components/erp/amount";
import { DataTable, type Column } from "@/components/erp/data-table";
import { Notice } from "@/components/erp/notice";
import { createActionSlots } from "@/components/erp/create-action";
import { PageHeader, SidePanel, StateTabs } from "@/components/erp/page";
import { PanelSlot } from "@/components/erp/panel-slot";
import { WordMark } from "@/components/erp/status-mark";
import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import { InlineForm } from "@/components/erp/inline-form";
import { Field, TextArea, TextInput } from "@/components/ui/field";
import { useMe } from "@/features/shell/use-me";

import {
  KIND_LABEL,
  useParties,
  useParty,
  usePartyMutations,
  type Party,
  type PartyKind,
} from "./use-parties";

type Tab = PartyKind | "all";
const KINDS = Object.keys(KIND_LABEL) as PartyKind[];
const TABS: { id: Tab; label: string }[] = [
  { id: "all", label: "All" },
  { id: "customer", label: "Customers" },
  { id: "supplier", label: "Suppliers" },
  { id: "transporter", label: "Transporters" },
  { id: "labour_contractor", label: "Labour" },
];

type Panel = { mode: "new" } | { mode: "view"; id: number } | null;

/** Parties: customers, suppliers, transporters and others. One party can have more than one kind. */
export function PartiesScreen() {
  const { can } = useMe();
  const [tab, setTab] = useState<Tab>("all");
  const [q, setQ] = useState("");
  const [panel, setPanel] = useState<Panel>(null);
  const list = useParties(tab, q.trim());
  const rows = list.data ?? [];

  const columns: Column<Party>[] = [
    {
      label: "Name",
      cell: (p) => (
        <span className="flex flex-col">
          <span>{p.legal_name}</span>
          {p.trade_name ? <span className="text-[13px] font-[450] text-muted">{p.trade_name}</span> : null}
        </span>
      ),
    },
    {
      label: "Kind",
      cell: (p) => (
        <span className="flex flex-wrap gap-1">
          {p.kinds.map((k) => (
            <WordMark key={k}>{KIND_LABEL[k]}</WordMark>
          ))}
          {!p.active && <WordMark muted>Inactive</WordMark>}
        </span>
      ),
    },
    {
      label: "PAN",
      cell: (p) => <span className="font-mono text-[13px]">{p.pan || "—"}</span>,
      className: "hidden md:table-cell",
    },
    { label: "Phone", cell: (p) => p.phone || "—", className: "hidden lg:table-cell" },
    {
      label: "Credit limit",
      cell: (p) => <Amount value={p.credit_limit} />,
      className: "text-right hidden sm:table-cell",
    },
  ];

  const create = createActionSlots({
    canCreate: can("parties.edit"),
    noRecords: list.isSuccess && rows.length === 0 && tab === "all" && !q.trim(),
    hint: "One record for each company or person that you buy from, sell to, or pay for transport or labour.",
    action: (
      <Button variant="primary" onClick={() => setPanel({ mode: "new" })}>
        <Plus className="size-4" aria-hidden /> New party
      </Button>
    ),
  });

  return (
    <div className="flex min-h-dvh flex-col xl:flex-row">
      <div className="min-w-0 flex-1">
        <PageHeader
          title="Parties"
          context="Customers, suppliers, transporters and labour contractors. One record for each legal entity."
          actions={create.header}
        >
          <StateTabs label="Party kind" tabs={TABS} active={tab} onChange={setTab} />
        </PageHeader>
        <div className="px-5 py-4 md:px-7">
          <label className="mb-3 flex h-10 max-w-sm items-center gap-2 rounded-sm border border-rule bg-leaf px-3">
            <Search className="size-4 text-muted" aria-hidden />
            <span className="sr-only">Search parties</span>
            <input
              value={q}
              onChange={(e) => setQ(e.target.value)}
              placeholder="Name, PAN or phone"
              className="w-full bg-transparent text-sm outline-none placeholder:text-faint"
            />
          </label>
          <DataTable
            emptyAction={create.empty}
            emptyHint={create.hint}
            caption="parties"
            columns={columns}
            rows={rows}
            rowKey={(p) => p.id}
            state={list.isPending ? "loading" : list.isError ? "error" : "ready"}
            onRetry={() => list.refetch()}
            empty={
              q
                ? "No party matches this search."
                : tab !== "all"
                  ? "No party of this kind."
                  : "No parties yet."
            }
            onRowClick={(p) => setPanel({ mode: "view", id: p.id })}
            activeKey={panel?.mode === "view" ? panel.id : null}
          />
        </div>
      </div>
      <PanelSlot open={panel !== null}>
        {panel === null ? null : panel.mode === "new" ? (
          <SidePanel title="New party" onClose={() => setPanel(null)}>
            <PartyForm onDone={(id) => setPanel({ mode: "view", id })} />
          </SidePanel>
        ) : (
          <PartyPanel id={panel.id} canEdit={can("parties.edit")} onClose={() => setPanel(null)} />
        )}
      </PanelSlot>
    </div>
  );
}

function PartyForm({ onDone }: { onDone: (id: number) => void }) {
  const { create } = usePartyMutations();
  const [kinds, setKinds] = useState<PartyKind[]>(["customer"]);
  const [error, setError] = useState("");

  const submit = (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    const f = new FormData(e.currentTarget);
    const text = (k: string) => String(f.get(k) ?? "").trim();
    if (kinds.length === 0) return setError("Select one kind or more.");
    setError("");
    create.mutate(
      {
        legal_name: text("legal_name"),
        trade_name: text("trade_name"),
        kinds,
        pan: text("pan").toUpperCase(),
        phone: text("phone"),
        email: text("email"),
        address: text("address"),
        credit_limit: text("credit_limit") || "0",
        payment_term_days: Number(text("payment_term_days") || 0),
      },
      { onSuccess: (p) => onDone(p.id), onError: (err) => setError(err.message) },
    );
  };

  return (
    <form onSubmit={submit} className="flex flex-col gap-4">
      {error && <Notice tone="error">{error}</Notice>}
      <Field label="Legal name">{(p) => <TextInput {...p} name="legal_name" required minLength={2} />}</Field>
      <Field label="Trade name" hint="The name on the shop board, if different">
        {(p) => <TextInput {...p} name="trade_name" />}
      </Field>
      <fieldset className="flex flex-col gap-2">
        <legend className="label-mono mb-1.5 text-muted">Kind</legend>
        <div className="grid grid-cols-2 gap-2">
          {KINDS.map((k) => (
            <label key={k} className="flex items-center gap-2 text-sm">
              <Checkbox
                checked={kinds.includes(k)}
                onChange={(e) => setKinds(e.target.checked ? [...kinds, k] : kinds.filter((x) => x !== k))}
              />
              {KIND_LABEL[k]}
            </label>
          ))}
        </div>
      </fieldset>
      <div className="grid grid-cols-2 gap-3">
        <Field label="PAN">
          {(p) => <TextInput {...p} name="pan" maxLength={10} className={`${p.className} uppercase`} />}
        </Field>
        <Field label="Phone">{(p) => <TextInput {...p} name="phone" inputMode="tel" />}</Field>
      </div>
      <Field label="Email">{(p) => <TextInput {...p} name="email" type="email" />}</Field>
      <Field label="Address">{(p) => <TextArea {...p} name="address" />}</Field>
      <div className="grid grid-cols-2 gap-3">
        <Field label="Credit limit ₹">
          {(p) => (
            <TextInput
              {...p}
              name="credit_limit"
              inputMode="decimal"
              pattern="\d+(\.\d{1,2})?"
              placeholder="0"
            />
          )}
        </Field>
        <Field label="Payment days">
          {(p) => (
            <TextInput {...p} name="payment_term_days" type="number" min={0} max={365} placeholder="0" />
          )}
        </Field>
      </div>
      <Button type="submit" variant="primary" pending={create.isPending} pendingLabel="Saving…">
        Save party
      </Button>
    </form>
  );
}

function PartyPanel({ id, canEdit, onClose }: { id: number; canEdit: boolean; onClose: () => void }) {
  const party = useParty(id);
  const { addGstin, addSite, setActive } = usePartyMutations();
  const [error, setError] = useState("");
  const p = party.data;
  const onError = (err: Error) => setError(err.message);

  return (
    <SidePanel title={p?.legal_name ?? "Party"} onClose={onClose}>
      {party.isPending ? (
        <DetailSkeleton label="Loading party" />
      ) : party.isError || !p ? (
        <Notice tone="error">The party did not load.</Notice>
      ) : (
        <div className="flex flex-col gap-6">
          {error && (
            <Notice tone="error" onClose={() => setError("")}>
              {error}
            </Notice>
          )}
          <dl className="grid grid-cols-2 gap-x-4 gap-y-3 text-sm">
            <Item label="Kind">{p.kinds.map((k) => KIND_LABEL[k]).join(", ")}</Item>
            <Item label="Status">{p.active ? "Active" : "Inactive"}</Item>
            <Item label="PAN">{p.pan || "—"}</Item>
            <Item label="Phone">{p.phone || "—"}</Item>
            <Item label="Credit limit">
              <Amount value={p.credit_limit} />
            </Item>
            <Item label="Payment days">{p.payment_term_days}</Item>
            {p.address ? (
              <Item label="Address" wide>
                {p.address}
              </Item>
            ) : null}
          </dl>

          <section className="flex flex-col gap-2">
            <h3 className="label-mono text-muted">GST registrations</h3>
            {p.gstins.length === 0 ? (
              <p className="text-sm text-muted">None. An unregistered party gets a B2C invoice.</p>
            ) : (
              <ul className="flex flex-col">
                {p.gstins.map((g) => (
                  <li key={g.id} className="border-b border-rule-soft py-2 text-sm">
                    <span className="font-mono font-[650]">{g.gstin}</span>
                    <span className="ml-2 text-muted">State {g.state_code}</span>
                    {g.billing_address ? <p className="text-[13px] text-ink-2">{g.billing_address}</p> : null}
                  </li>
                ))}
              </ul>
            )}
            {canEdit && (
              <InlineForm
                fields={[
                  { name: "gstin", label: "GSTIN", maxLength: 15, upper: true },
                  { name: "billing_address", label: "Billing address" },
                ]}
                submitLabel="Add GSTIN"
                pending={addGstin.isPending}
                onSubmit={(v, reset) =>
                  addGstin.mutate(
                    { partyId: id, gstin: v.gstin.toUpperCase(), billing_address: v.billing_address },
                    { onSuccess: () => (setError(""), reset()), onError },
                  )
                }
              />
            )}
          </section>

          {p.kinds.includes("customer") && (
            <section className="flex flex-col gap-2">
              <h3 className="label-mono text-muted">Delivery sites</h3>
              {p.sites.length === 0 ? (
                <p className="text-sm text-muted">No sites yet.</p>
              ) : (
                <ul className="flex flex-col">
                  {p.sites.map((s) => (
                    <li key={s.id} className="border-b border-rule-soft py-2 text-sm">
                      <span className="font-[650]">{s.name}</span>
                      {s.address ? <p className="text-[13px] text-ink-2">{s.address}</p> : null}
                    </li>
                  ))}
                </ul>
              )}
              {canEdit && (
                <InlineForm
                  fields={[
                    { name: "name", label: "Site name" },
                    { name: "address", label: "Address" },
                  ]}
                  submitLabel="Add site"
                  pending={addSite.isPending}
                  onSubmit={(v, reset) =>
                    addSite.mutate(
                      { partyId: id, name: v.name, address: v.address },
                      { onSuccess: () => (setError(""), reset()), onError },
                    )
                  }
                />
              )}
            </section>
          )}

          {canEdit && (
            <Button
              variant={p.active ? "danger" : "secondary"}
              pending={setActive.isPending}
              onClick={() => setActive.mutate({ partyId: id, active: !p.active }, { onError })}
            >
              {p.active ? "Make inactive" : "Make active"}
            </Button>
          )}
        </div>
      )}
    </SidePanel>
  );
}

function Item({ label, wide, children }: { label: string; wide?: boolean; children: React.ReactNode }) {
  return (
    <div className={wide ? "col-span-2" : ""}>
      <dt className="label-mono text-muted">{label}</dt>
      <dd className="mt-0.5">{children}</dd>
    </div>
  );
}
