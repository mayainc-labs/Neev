"use client";

import { Plus } from "lucide-react";
import { useState, type FormEvent } from "react";

import { DataTable, type Column } from "@/components/erp/data-table";
import { InlineForm } from "@/components/erp/inline-form";
import { Notice } from "@/components/erp/notice";
import { createActionSlots } from "@/components/erp/create-action";
import { PageHeader, SidePanel, StateTabs } from "@/components/erp/page";
import { PanelSlot } from "@/components/erp/panel-slot";
import { WordMark } from "@/components/erp/status-mark";
import { Button } from "@/components/ui/button";
import { Field, FilterSelect, SelectInput, TextInput } from "@/components/ui/field";
import { useMe } from "@/features/shell/use-me";
import { formatQty } from "@/lib/format";

import {
  KIND_LABEL,
  useCatalog,
  useCatalogMutations,
  type Product,
  type ProductKind,
  type Variant,
} from "./use-catalog";

type Tab = "items" | "products" | "names";
type Panel = "variant" | "product" | null;
const KINDS = Object.keys(KIND_LABEL) as ProductKind[];
const SIZE = [
  ["length_mm", "Length mm"],
  ["width_mm", "Width mm"],
  ["height_mm", "Height mm"],
] as const;

function spec(v: Variant): string {
  if (v.length_mm) return `${v.length_mm} × ${v.width_mm} × ${v.height_mm} mm`;
  if (v.kind === "bjm") return `${formatQty(v.kg_per_bag ?? "0")} kg bag`;
  return "";
}

/** The catalog: what the business buys and sells. An item (variant) is one sellable form of a product. */
export function CatalogScreen() {
  const { can } = useMe();
  const editor = can("catalog.edit");
  const data = useCatalog();
  const [tab, setTab] = useState<Tab>("items");
  const [kind, setKind] = useState<ProductKind | "all">("all");
  const [panel, setPanel] = useState<Panel>(null);

  const variants = (data.variants.data ?? []).filter((v) => kind === "all" || v.kind === kind);
  const products = (data.products.data ?? []).filter((p) => kind === "all" || p.kind === kind);
  const unitCode = (id: number) => data.units.data?.find((u) => u.id === id)?.code ?? "";

  const variantColumns: Column<Variant>[] = [
    { label: "Item", cell: (v) => v.name },
    {
      label: "Kind",
      cell: (v) => (
        <span className="flex gap-1">
          <WordMark>{KIND_LABEL[v.kind]}</WordMark>
          {!v.active && <WordMark muted>Inactive</WordMark>}
        </span>
      ),
    },
    { label: "Size", cell: (v) => spec(v) || "—", className: "hidden md:table-cell" },
    {
      label: "CBM / piece",
      cell: (v) => (v.cbm_per_piece ? <span className="tabular-nums">{v.cbm_per_piece}</span> : "—"),
      className: "hidden lg:table-cell text-right",
    },
    {
      label: "Weight kg",
      cell: (v) => <span className="tabular-nums">{formatQty(v.standard_weight_kg)}</span>,
      className: "text-right",
    },
    {
      label: "Loss %",
      cell: (v) => <span className="tabular-nums">{formatQty(v.loss_tolerance_pct)}</span>,
      className: "hidden md:table-cell text-right",
    },
  ];
  const productColumns: Column<Product>[] = [
    { label: "Product", cell: (p) => p.name },
    { label: "Kind", cell: (p) => <WordMark>{KIND_LABEL[p.kind]}</WordMark> },
    { label: "HSN", cell: (p) => <span className="font-mono text-[13px]">{p.hsn_code}</span> },
    { label: "Base unit", cell: (p) => unitCode(p.base_unit_id) },
  ];

  const q = tab === "items" ? data.variants : data.products;
  const state = q.isPending ? "loading" : q.isError ? "error" : "ready";

  const create = createActionSlots({
    canCreate: editor && tab !== "names",
    noRecords: q.isSuccess && (q.data ?? []).length === 0,
    hint:
      tab === "items"
        ? "An item is one product of one size, brand, or mark that you buy and sell."
        : "A product groups the items of one kind, for example red bricks or AAC blocks.",
    action: (
      <Button variant="primary" onClick={() => setPanel(tab === "items" ? "variant" : "product")}>
        <Plus className="size-4" aria-hidden /> {tab === "items" ? "New item" : "New product"}
      </Button>
    ),
  });

  return (
    <div className="flex min-h-dvh flex-col xl:flex-row">
      <div className="min-w-0 flex-1">
        <PageHeader
          title="Catalog"
          context="Bricks by mark and quality, AAC blocks by brand and size, BJM by brand and bag."
          actions={create.header}
        >
          <StateTabs
            label="Catalog section"
            active={tab}
            onChange={setTab}
            tabs={[
              { id: "items", label: "Items", count: data.variants.data?.length },
              { id: "products", label: "Products", count: data.products.data?.length },
              { id: "names", label: "Marks and brands" },
            ]}
          />
        </PageHeader>
        <div className="px-5 py-4 md:px-7">
          {tab === "names" ? (
            <Names editor={editor} />
          ) : (
            <>
              <div className="mb-3">
                <FilterSelect
                  label="Kind"
                  value={kind}
                  onChange={(e) => setKind(e.target.value as ProductKind | "all")}
                >
                  <option value="all">All kinds</option>
                  {KINDS.map((k) => (
                    <option key={k} value={k}>
                      {KIND_LABEL[k]}
                    </option>
                  ))}
                </FilterSelect>
              </div>
              {tab === "items" ? (
                <DataTable
                  caption="items"
                  columns={variantColumns}
                  rows={variants}
                  emptyAction={create.empty}
                  emptyHint={create.hint}
                  rowKey={(v) => v.id}
                  state={state}
                  onRetry={() => q.refetch()}
                  empty={
                    create.empty || !q.data?.length
                      ? "No items yet. Make a product first, then its items."
                      : "No item of this kind."
                  }
                />
              ) : (
                <DataTable
                  caption="products"
                  columns={productColumns}
                  rows={products}
                  emptyAction={create.empty}
                  emptyHint={create.hint}
                  rowKey={(p) => p.id}
                  state={state}
                  onRetry={() => q.refetch()}
                  empty={create.empty || !q.data?.length ? "No products yet." : "No product of this kind."}
                />
              )}
            </>
          )}
        </div>
      </div>
      <PanelSlot open={panel !== null}>
        {panel && (
          <SidePanel title={panel === "variant" ? "New item" : "New product"} onClose={() => setPanel(null)}>
            {panel === "variant" ? (
              <VariantForm onDone={() => setPanel(null)} />
            ) : (
              <ProductForm onDone={() => setPanel(null)} />
            )}
          </SidePanel>
        )}
      </PanelSlot>
    </div>
  );
}

function ProductForm({ onDone }: { onDone: () => void }) {
  const { units } = useCatalog();
  const { createProduct } = useCatalogMutations();
  const [error, setError] = useState("");
  const submit = (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    const f = new FormData(e.currentTarget);
    createProduct.mutate(
      {
        kind: f.get("kind") as ProductKind,
        name: String(f.get("name")).trim(),
        hsn_code: String(f.get("hsn_code")).trim(),
        base_unit: String(f.get("base_unit")),
      },
      { onSuccess: onDone, onError: (err) => setError(err.message) },
    );
  };
  return (
    <form onSubmit={submit} className="flex flex-col gap-4">
      {error && <Notice tone="error">{error}</Notice>}
      <Field label="Kind">
        {(p) => (
          <SelectInput {...p} name="kind">
            {KINDS.map((k) => (
              <option key={k} value={k}>
                {KIND_LABEL[k]}
              </option>
            ))}
          </SelectInput>
        )}
      </Field>
      <Field label="Name">{(p) => <TextInput {...p} name="name" required minLength={2} />}</Field>
      <Field label="HSN code" hint="4, 6 or 8 digits">
        {(p) => <TextInput {...p} name="hsn_code" required pattern="\d{4}|\d{6}|\d{8}" inputMode="numeric" />}
      </Field>
      <Field label="Base unit" hint="The unit of stock">
        {(p) => (
          <SelectInput {...p} name="base_unit">
            {(units.data ?? []).map((u) => (
              <option key={u.id} value={u.code}>
                {u.name}
              </option>
            ))}
          </SelectInput>
        )}
      </Field>
      <Button type="submit" variant="primary" pending={createProduct.isPending} pendingLabel="Saving…">
        Save product
      </Button>
    </form>
  );
}

function VariantForm({ onDone }: { onDone: () => void }) {
  const { products, marks, qualities, brands } = useCatalog();
  const { createVariant } = useCatalogMutations();
  const [productId, setProductId] = useState<number | null>(null);
  const [error, setError] = useState("");
  const product = products.data?.find((p) => p.id === productId) ?? products.data?.[0];
  const kind = product?.kind;

  const submit = (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    if (!product) return;
    const f = new FormData(e.currentTarget);
    const num = (k: string) => (f.get(k) ? Number(f.get(k)) : null);
    const text = (k: string) => (f.get(k) ? String(f.get(k)) : null);
    const filled = SIZE.filter(([k]) => f.get(k)).length;
    if (kind === "brick" && filled > 0 && filled < 3)
      return setError("Give all three size numbers, or none.");
    const sized = kind === "aac" || (kind === "brick" && filled === 3);
    createVariant.mutate(
      {
        product_id: product.id,
        brick_mark_id: kind === "brick" ? num("brick_mark_id") : null,
        brick_quality_id: kind === "brick" ? num("brick_quality_id") : null,
        brand_id: kind !== "brick" ? num("brand_id") : null,
        length_mm: sized ? num("length_mm") : null,
        width_mm: sized ? num("width_mm") : null,
        height_mm: sized ? num("height_mm") : null,
        kg_per_bag: kind === "bjm" ? text("kg_per_bag") : null,
        standard_weight_kg: String(f.get("standard_weight_kg")),
        loss_tolerance_pct: text("loss_tolerance_pct") ?? "0",
      },
      { onSuccess: onDone, onError: (err) => setError(err.message) },
    );
  };

  if (products.data?.length === 0) return <p className="text-sm text-muted">Make a product first.</p>;
  const decimal = { inputMode: "decimal" as const, pattern: "\\d+(\\.\\d{1,4})?", required: true };
  return (
    <form onSubmit={submit} className="flex flex-col gap-4">
      {error && <Notice tone="error">{error}</Notice>}
      <Field label="Product">
        {(p) => (
          <SelectInput
            {...p}
            value={product?.id ?? ""}
            onChange={(e) => setProductId(Number(e.target.value))}
          >
            {(products.data ?? []).map((x) => (
              <option key={x.id} value={x.id}>
                {x.name}
              </option>
            ))}
          </SelectInput>
        )}
      </Field>
      {kind === "brick" && (
        <div className="grid grid-cols-2 gap-3">
          <Field label="Mark" hint="The bhatta's brand">
            {(p) => (
              <SelectInput {...p} name="brick_mark_id" required>
                {(marks.data ?? []).map((m) => (
                  <option key={m.id} value={m.id}>
                    {m.name}
                  </option>
                ))}
              </SelectInput>
            )}
          </Field>
          <Field label="Quality">
            {(p) => (
              <SelectInput {...p} name="brick_quality_id" required>
                {(qualities.data ?? []).map((q) => (
                  <option key={q.id} value={q.id}>
                    {q.code}
                  </option>
                ))}
              </SelectInput>
            )}
          </Field>
        </div>
      )}
      {kind && kind !== "brick" && (
        <Field label="Brand">
          {(p) => (
            <SelectInput {...p} name="brand_id" required>
              {(brands.data ?? []).map((b) => (
                <option key={b.id} value={b.id}>
                  {b.name}
                </option>
              ))}
            </SelectInput>
          )}
        </Field>
      )}
      {(kind === "aac" || kind === "brick") && (
        <fieldset className="flex flex-col gap-1.5">
          <div className="grid grid-cols-3 gap-3">
            {SIZE.map(([k, label]) => (
              <Field key={k} label={label}>
                {(p) => (
                  <TextInput {...p} name={k} type="number" min={1} max={5000} required={kind === "aac"} />
                )}
              </Field>
            ))}
          </div>
          {kind === "brick" && (
            <p className="text-[13px] text-muted">
              Size is optional for bricks. Give all three, or leave all empty.
            </p>
          )}
        </fieldset>
      )}
      {kind === "bjm" && (
        <Field label="Kg per bag">{(p) => <TextInput {...p} name="kg_per_bag" {...decimal} />}</Field>
      )}
      <div className="grid grid-cols-2 gap-3">
        <Field label="Weight of one unit, kg" hint="Used for truck loads and freight">
          {(p) => <TextInput {...p} name="standard_weight_kg" {...decimal} />}
        </Field>
        <Field
          label="Normal loss %"
          hint="Loss up to this share of the declared quantity stays in cost. Above it, a claim is made."
        >
          {(p) => (
            <TextInput {...p} name="loss_tolerance_pct" {...decimal} required={false} placeholder="0" />
          )}
        </Field>
      </div>
      <Button type="submit" variant="primary" pending={createVariant.isPending} pendingLabel="Saving…">
        Save item
      </Button>
    </form>
  );
}

function Names({ editor }: { editor: boolean }) {
  const { marks, brands, qualities } = useCatalog();
  const { createMark, createBrand } = useCatalogMutations();
  const [error, setError] = useState("");
  const onError = (err: Error) => setError(err.message);
  return (
    <div className="flex flex-col gap-4">
      {error && (
        <Notice tone="error" onClose={() => setError("")}>
          {error}
        </Notice>
      )}
      <div className="grid gap-8 md:grid-cols-3">
        <NameList
          title="Brick marks"
          names={(marks.data ?? []).map((m) => ({ id: m.id, name: m.name, active: m.active }))}
        >
          {editor && (
            <InlineForm
              fields={[{ name: "name", label: "Mark name" }]}
              submitLabel="Add mark"
              pending={createMark.isPending}
              onSubmit={(v, reset) => createMark.mutate(v.name, { onSuccess: reset, onError })}
            />
          )}
        </NameList>
        <NameList
          title="Brands (AAC and BJM)"
          names={(brands.data ?? []).map((b) => ({ id: b.id, name: b.name, active: b.active }))}
        >
          {editor && (
            <InlineForm
              fields={[{ name: "name", label: "Brand name" }]}
              submitLabel="Add brand"
              pending={createBrand.isPending}
              onSubmit={(v, reset) => createBrand.mutate(v.name, { onSuccess: reset, onError })}
            />
          )}
        </NameList>
        <NameList
          title="Brick qualities"
          names={(qualities.data ?? []).map((q) => ({ id: q.id, name: q.code, active: true }))}
        />
      </div>
    </div>
  );
}

function NameList({
  title,
  names,
  children,
}: {
  title: string;
  names: { id: number; name: string; active: boolean }[];
  children?: React.ReactNode;
}) {
  return (
    <section className="flex flex-col gap-2">
      <h2 className="label-mono border-b border-ink pb-2 text-muted">{title}</h2>
      {names.length === 0 ? (
        <p className="text-sm text-muted">None yet.</p>
      ) : (
        <ul>
          {names.map((n) => (
            <li
              key={n.id}
              className="flex h-10 items-center justify-between border-b border-rule-soft text-sm"
            >
              {n.name}
              {!n.active && <WordMark muted>Inactive</WordMark>}
            </li>
          ))}
        </ul>
      )}
      {children}
    </section>
  );
}
