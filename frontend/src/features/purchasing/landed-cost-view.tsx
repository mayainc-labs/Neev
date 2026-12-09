"use client";

import { Amount } from "@/components/erp/amount";
import { Notice } from "@/components/erp/notice";
import { ListSkeleton } from "@/components/erp/skeleton";
import { useVariantNames } from "@/features/lookups/use-lookups";
import { formatQty } from "@/lib/format";

import { useLandedCost, type LandedCost } from "./use-receipts";

const FLAG_LABEL: Record<string, string> = {
  abnormal_loss: "Abnormal loss",
  excess: "More than ordered or sent",
  back_dated: "Back-dated",
  over_order: "Over the order quantity",
};

const METHOD_LABEL: Record<string, string> = {
  weight: "by weight",
  quantity: "by quantity",
  value: "by value",
  manual: "by hand",
};

/** True when a decimal string is above zero. It reads the text, so there is no float. */
export const isPositive = (value: string) => !value.startsWith("-") && /[1-9]/.test(value);

/**
 * The landed cost of a receipt, as the API works it out (live for a draft, stored after approval).
 * The screen only shows these values. `stale` tells the user that the form has changes that are not saved.
 */
export function LandedCostPanel({ receiptId, stale = false }: { receiptId: number; stale?: boolean }) {
  const query = useLandedCost(receiptId);
  return (
    <section aria-label="Landed cost" className="flex flex-col gap-3">
      <h3 className="label-mono text-muted">Landed cost</h3>
      {query.isPending ? (
        <ListSkeleton label="Loading landed cost" rows={3} />
      ) : query.isError || !query.data ? (
        <Notice tone="error">{query.error?.message || "The landed cost did not load."}</Notice>
      ) : (
        <LandedCostView cost={query.data} stale={stale} />
      )}
    </section>
  );
}

export function LandedCostView({ cost, stale }: { cost: LandedCost; stale: boolean }) {
  const variants = useVariantNames();
  const flags = cost.flag.split(",").filter(Boolean);
  const lineNo = new Map(cost.lines.map((l) => [l.receipt_line_id, l.line_no]));
  return (
    <div className="flex flex-col gap-4">
      {stale ? (
        <p className="text-[13px] text-caution">You changed the form. Save to work out the cost again.</p>
      ) : null}
      {cost.source === "live" ? (
        <p className="text-[13px] text-muted">
          This is a preview. The cost is final when the receipt is approved.
        </p>
      ) : null}
      {flags.length > 0 ? (
        <p className="rounded-sm border border-caution bg-caution-tint px-3 py-2 text-sm text-caution">
          <b className="font-[700]">Check:</b> {flags.map((f) => FLAG_LABEL[f] ?? f).join(", ")}
        </p>
      ) : null}

      <ul>
        {cost.lines.map((l) => (
          <li key={l.receipt_line_id} className="border-b border-rule-soft py-3 text-sm">
            <div className="flex items-baseline justify-between gap-3">
              <span className="font-[650]">
                {l.line_no}. {variants.names.get(l.variant_id) ?? `Item ${l.variant_id}`}
              </span>
              <Amount value={l.landed_value} />
            </div>
            <dl className="mt-1.5 grid grid-cols-2 gap-x-4 gap-y-1 text-[13px] text-ink-2">
              <Row label="Goods value" value={<Amount value={l.goods_value} />} />
              <Row label="Charge share" value={<Amount value={l.charge_share} />} />
              <Row label="Normal loss" value={formatQty(l.normal_loss_qty)} />
              <Row
                label="Abnormal loss"
                value={
                  <span className={isPositive(l.abnormal_loss_qty) ? "font-[650] text-caution" : ""}>
                    {formatQty(l.abnormal_loss_qty)}
                  </span>
                }
              />
              {isPositive(l.abnormal_value) ? (
                <Row label="Abnormal value" value={<Amount value={l.abnormal_value} />} />
              ) : null}
              <Row
                label="Unit cost"
                value={l.landed_unit_cost ? <Amount value={l.landed_unit_cost} /> : "—"}
              />
            </dl>
            {l.excess ? <p className="mt-1 text-[13px] text-caution">More arrived than was sent.</p> : null}
          </li>
        ))}
      </ul>

      {cost.charges.length > 0 ? (
        <div className="flex flex-col gap-1">
          <h4 className="label-mono text-muted">Trip charges</h4>
          <ul>
            {cost.charges.map((c) => (
              <li key={c.trip_charge_id} className="border-b border-rule-soft py-2 text-sm">
                <div className="flex items-baseline justify-between gap-3">
                  <span className="capitalize">
                    {c.kind.replace(/_/g, " ")}{" "}
                    <span className="text-muted">{METHOD_LABEL[c.method] ?? c.method}</span>
                  </span>
                  <Amount value={c.amount} />
                </div>
                {c.removed_receipt_line_ids.length > 0 ? (
                  <p className="text-[13px] text-muted">
                    Not shared to line{c.removed_receipt_line_ids.length > 1 ? "s" : ""}{" "}
                    {c.removed_receipt_line_ids.map((id) => lineNo.get(id) ?? id).join(", ")} (cost is in the
                    rate).
                  </p>
                ) : null}
              </li>
            ))}
          </ul>
        </div>
      ) : null}

      <dl className="grid grid-cols-2 gap-x-4 gap-y-1 border-t border-ink pt-2 text-sm">
        <Row label="Goods value" value={<Amount value={cost.totals.goods_value} />} />
        <Row label="Charges" value={<Amount value={cost.totals.charge_share} />} />
        <Row label="Abnormal value" value={<Amount value={cost.totals.abnormal_value} />} />
        <Row
          label="Landed value"
          value={<Amount value={cost.totals.landed_value} className="font-[700]" />}
        />
      </dl>
    </div>
  );
}

function Row({ label, value }: { label: string; value: React.ReactNode }) {
  return (
    <div className="flex items-baseline justify-between gap-2">
      <dt>{label}</dt>
      <dd className="tabular-nums">{value}</dd>
    </div>
  );
}
