"use client";

import { FyLabel } from "@/components/erp/fy-label";
import {
  AlertTriangle,
  ArrowLeft,
  ArrowDownWideNarrow,
  Check,
  CornerUpLeft,
  Inbox,
  RotateCw,
  X,
} from "lucide-react";
import { useMemo, useState, useSyncExternalStore } from "react";

import { Amount } from "@/components/erp/amount";
import { PanelSlot } from "@/components/erp/panel-slot";
import { StatusMark } from "@/components/erp/status-mark";
import { WaitBar } from "@/components/erp/wait-bar";
import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import { compareMoney, formatMoney, sumMoney } from "@/lib/format";
import { weightForAmount } from "@/lib/weight";
import { APPROVALS_TOUR } from "@/features/onboarding/tours";
import { TourButton } from "@/features/onboarding/tour-button";
import { useTour } from "@/features/onboarding/use-tour";

import { DocumentDetail } from "./document-detail";
import {
  TYPE_LABEL,
  type ApproveResult,
  type DocumentStatus,
  type DocumentType,
  type PendingDocument,
  type QueueActions,
} from "./types";

type Tab = "all" | DocumentType;
type Sort = "amount" | "waiting";
type Notice = { tone: "done" | "partial"; text: string } | null;

// The detail panel sits beside the list from 1280 px. On a wide screen the first document opens at load.
const WIDE = "(min-width: 1280px)";
const isWide = () => window.matchMedia(WIDE).matches;
function subscribeWide(onChange: () => void) {
  const mq = window.matchMedia(WIDE);
  mq.addEventListener("change", onChange);
  return () => mq.removeEventListener("change", onChange);
}

// Columns drop by the width of the list, not the window: the detail panel takes 400px when open.
const COLUMNS = [
  { label: "Document", className: "" },
  { label: "Party · site", className: "" },
  { label: "Amount", className: "text-right" },
  { label: "Waiting", className: "hidden @2xl:table-cell" },
  { label: "By", className: "hidden @5xl:table-cell" },
  { label: "Status", className: "hidden @4xl:table-cell" },
];

/** The skeleton and the error are for the API: `state` comes from the query when it exists. */
export function ApprovalQueue({
  initial,
  state = "ready",
  onRetry,
  actions,
}: {
  initial: PendingDocument[];
  state?: "ready" | "loading" | "error";
  onRetry?: () => void;
  /** API calls. Without them, decisions change only the local list (design preview). */
  actions?: QueueActions;
}) {
  const [docs, setDocs] = useState(initial);
  const [busy, setBusy] = useState(false);
  // New data from the API replaces the local list (React: "storing information from previous renders").
  const [shown, setShown] = useState(initial);
  if (shown !== initial) {
    setShown(initial);
    setDocs(initial);
  }
  const [tab, setTab] = useState<Tab>("all");
  const [sort, setSort] = useState<Sort>("amount");
  const [checked, setChecked] = useState<Set<string>>(new Set());
  // `undefined` means the user has not picked: a wide screen then shows the first document.
  const [openId, setOpenId] = useState<string | null | undefined>(undefined);
  const wide = useSyncExternalStore(subscribeWide, isWide, () => false);
  const [notice, setNotice] = useState<Notice>(null);

  const waiting = docs.filter((d) => d.status === "pending_approval");
  const total = sumMoney(waiting.map((d) => d.amount));

  const tabs = (() => {
    const counts = new Map<DocumentType, number>();
    const labels = new Map<DocumentType, string>();
    for (const d of waiting) {
      counts.set(d.type, (counts.get(d.type) ?? 0) + 1);
      labels.set(d.type, d.typeLabel ?? TYPE_LABEL[d.type] ?? d.type);
    }
    return [
      { id: "all" as Tab, label: "All", count: waiting.length },
      ...[...counts.entries()].map(([id, count]) => ({ id: id as Tab, label: labels.get(id) ?? id, count })),
    ];
  })();

  // Only documents that wait for a decision. Returned, rejected, and approved ones leave the queue.
  const rows = useMemo(() => {
    const list = docs.filter((d) => d.status === "pending_approval" && (tab === "all" || d.type === tab));
    return [...list].sort((a, b) =>
      sort === "amount" ? compareMoney(b.amount, a.amount) : b.waitingHours - a.waitingHours,
    );
  }, [docs, tab, sort]);

  const selectable = rows.filter((d) => d.status === "pending_approval");
  const selected = docs.filter((d) => checked.has(d.id));
  const allChecked = selectable.length > 0 && selectable.every((d) => checked.has(d.id));
  const someChecked = selectable.some((d) => checked.has(d.id));
  const openKey = openId === undefined ? (wide ? (rows[0]?.id ?? null) : null) : openId;
  const open = rows.find((d) => d.id === openKey) ?? null;

  // After a decision, the next document in the list opens (wide screens) or the panel closes.
  function nextAfter(ids: string[]) {
    const rest = rows.filter((d) => !ids.includes(d.id));
    setOpenId(wide ? (rest[0]?.id ?? null) : null);
  }

  function setStatus(ids: string[], status: DocumentStatus, reason?: string) {
    setDocs((prev) =>
      prev.map((d) => (ids.includes(d.id) ? { ...d, status, returnReason: reason ?? d.returnReason } : d)),
    );
    setChecked((prev) => new Set([...prev].filter((id) => !ids.includes(id))));
  }

  async function approve(ids: string[], overrideReason?: string) {
    const targets = docs.filter((d) => ids.includes(d.id));
    let ok = overrideReason ? targets : targets.filter((d) => !d.flag);
    const blocked = overrideReason ? [] : targets.filter((d) => d.flag);
    let failed: ApproveResult["failed"] = [];
    if (actions && ok.length > 0) {
      setBusy(true);
      try {
        const result = await actions.approve(
          ok.map((d) => d.id),
          overrideReason,
        );
        ok = ok.filter((d) => result.posted.includes(d.id));
        failed = result.failed;
      } catch (error) {
        setNotice({ tone: "partial", text: `Nothing was approved: ${messageOf(error)}` });
        return;
      } finally {
        setBusy(false);
      }
    }
    if (ids.length === 1 && openKey === ids[0] && blocked.length === 0 && failed.length === 0) nextAfter(ids);
    setStatus(
      ok.map((d) => d.id),
      "approved",
    );
    if (failed.length > 0) {
      const numberOf = (f: ApproveResult["failed"][number]) =>
        docs.find((d) => d.id === f.id)?.number ?? f.number;
      const names = failed.map((f) => `${numberOf(f)} (${f.message})`).join("; ");
      setNotice({
        tone: "partial",
        text: `${ok.length} approved. ${failed.length} not approved: ${names}. They stay in the queue.`,
      });
    } else if (overrideReason) {
      setNotice({ tone: "done", text: `${targets[0]?.number} approved with override: ${overrideReason}` });
    } else if (blocked.length === 0) {
      setNotice({
        tone: "done",
        text: `${ok.length} approved.`,
      });
    } else {
      const names = blocked.map((d) => `${d.number} (${d.flag?.toLowerCase()})`).join(", ");
      setNotice({
        tone: "partial",
        text: `${ok.length} approved. ${blocked.length} not approved: ${names}. Open each one and approve with an override reason, or return it.`,
      });
    }
  }

  async function decide(doc: PendingDocument, decision: "return" | "reject", reason: string, done: string) {
    if (actions) {
      setBusy(true);
      try {
        await actions.decide(doc.id, decision, reason);
      } catch (error) {
        setNotice({ tone: "partial", text: `${doc.number} did not change: ${messageOf(error)}` });
        return;
      } finally {
        setBusy(false);
      }
    }
    nextAfter([doc.id]);
    setStatus([doc.id], decision === "return" ? "returned" : "rejected", reason);
    setNotice({ tone: "done", text: done });
  }

  function toggleAll() {
    setChecked((prev) => {
      const next = new Set(prev);
      if (allChecked) for (const d of selectable) next.delete(d.id);
      else for (const d of selectable) next.add(d.id);
      return next;
    });
  }

  function toggle(id: string) {
    setChecked((prev) => {
      const next = new Set(prev);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });
  }

  const tour = useTour("tour.approvals", APPROVALS_TOUR, state === "ready" && waiting.length > 0);

  return (
    <div className="grid min-h-[calc(100dvh-3rem)] grid-cols-[minmax(0,1fr)] grid-rows-[auto_1fr_auto] lg:h-dvh lg:min-h-0">
      <header className="border-b border-rule bg-paper px-5 pt-5 md:px-7 md:pt-6">
        <h1 data-tour="approvals-queue" className="flex flex-wrap items-baseline gap-x-3 gap-y-1">
          <span className="sr-only">Approval queue: </span>
          <span
            className="text-[40px] leading-none tracking-[-0.02em] [font-stretch:80%] [font-variation-settings:'opsz'_144] md:text-[64px]"
            style={{ fontWeight: weightForAmount(total) }}
          >
            {formatMoney(total)}
          </span>
          <span className="text-lg font-[450] text-muted md:text-2xl">
            waits in {waiting.length} {waiting.length === 1 ? "document" : "documents"}
          </span>
        </h1>
        <p className="mt-2 flex items-center gap-2 text-sm text-muted">
          <span>
            <FyLabel /> · Nothing goes through until you approve it.
          </span>
          <TourButton onClick={() => void tour.start()} />
        </p>
        <div className="mt-4 flex items-end justify-between gap-4">
          <div
            role="tablist"
            aria-label="Document type"
            data-tour="approvals-tabs"
            className="-mb-px flex min-w-0 gap-1 overflow-x-auto"
          >
            {tabs.map((t) => (
              <button
                key={t.id}
                role="tab"
                aria-selected={tab === t.id}
                onClick={() => setTab(t.id)}
                className={`flex h-10 shrink-0 items-center gap-2 border-b-2 px-3 text-sm transition-colors ${
                  tab === t.id
                    ? "border-accent font-[750] text-ink"
                    : "border-transparent font-[450] text-ink-2 hover:text-ink"
                }`}
              >
                {t.label}
                <span className="font-[450] text-muted">{t.count}</span>
              </button>
            ))}
          </div>
          <label className="mb-2 hidden shrink-0 items-center gap-2 text-[13px] text-ink-2 md:flex">
            <ArrowDownWideNarrow className="size-4" aria-hidden />
            <span className="sr-only">Sort by</span>
            <select
              value={sort}
              onChange={(e) => setSort(e.target.value as Sort)}
              className="h-8 rounded-sm border border-rule bg-leaf px-2 text-[13px]"
            >
              <option value="amount">Largest amount first</option>
              <option value="waiting">Longest waiting first</option>
            </select>
          </label>
        </div>
      </header>

      <div className="flex min-h-0">
        <section
          aria-label="Documents"
          className="@container min-h-0 min-w-0 flex-1 overflow-auto px-3 py-4 md:px-7"
        >
          {notice && (
            <div
              role="status"
              className={`mb-3 flex items-start justify-between gap-3 rounded-sm border px-4 py-3 text-sm ${
                notice.tone === "done"
                  ? "border-done text-done"
                  : "border-caution bg-caution-tint text-caution"
              }`}
            >
              <span className="font-[550]">{notice.text}</span>
              <button aria-label="Close message" onClick={() => setNotice(null)} className="shrink-0">
                <X className="size-4" />
              </button>
            </div>
          )}

          {state === "loading" ? (
            <div aria-busy="true" aria-label="Loading documents" className="flex flex-col">
              {Array.from({ length: 8 }, (_, i) => (
                <div key={i} className="flex h-[52px] items-center gap-6 border-b border-rule-soft px-2.5">
                  <span className="h-3 w-28 bg-rule-soft" />
                  <span className="h-3 w-40 bg-rule-soft" />
                  <span className="ml-auto h-3 w-24 bg-rule-soft" />
                </div>
              ))}
            </div>
          ) : state === "error" ? (
            <div role="alert" className="flex flex-col items-center gap-3 py-20 text-center">
              <AlertTriangle className="size-6 text-critical" aria-hidden />
              <p className="font-[650]">The queue did not load.</p>
              <p className="text-sm text-muted">No decision was lost. Load it again.</p>
              {onRetry && (
                <Button onClick={onRetry}>
                  <RotateCw className="size-4" aria-hidden /> Try again
                </Button>
              )}
            </div>
          ) : rows.length === 0 ? (
            <div className="flex flex-col items-center gap-2 py-20 text-center">
              <Inbox className="size-6 text-muted" aria-hidden />
              <p className="font-[650]">
                {tab === "all" ? "Nothing waits for your approval." : "Nothing of this type waits."}
              </p>
              <p className="text-sm text-muted">New documents appear here when someone submits them.</p>
            </div>
          ) : (
            <>
              <table className="hidden w-full border-collapse md:table">
                <thead>
                  <tr className="border-b border-ink text-left">
                    <th data-tour="approvals-select" className="w-10 px-2.5 py-2">
                      <Checkbox
                        aria-label="Select all pending documents"
                        checked={allChecked}
                        ref={(el) => {
                          if (el) el.indeterminate = someChecked && !allChecked;
                        }}
                        onChange={toggleAll}
                      />
                    </th>
                    {COLUMNS.map((c) => (
                      <th
                        key={c.label}
                        scope="col"
                        className={`label-mono px-2.5 py-2 text-muted ${c.className}`}
                      >
                        {c.label}
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody data-tour="approvals-detail">
                  {rows.map((d) => {
                    const isOpen = d.id === openKey;
                    return (
                      <tr
                        key={d.id}
                        onClick={() => setOpenId(d.id)}
                        className={`h-[52px] cursor-pointer border-b border-rule-soft transition-[opacity,background-color] duration-200 ${
                          isOpen ? "bg-leaf outline outline-1 -outline-offset-1 outline-ink" : "hover:bg-leaf"
                        } ${open && !isOpen ? "opacity-70" : ""}`}
                      >
                        <td className="px-2.5" onClick={(e) => e.stopPropagation()}>
                          <Checkbox
                            aria-label={`Select ${d.number}`}
                            checked={checked.has(d.id)}
                            disabled={d.status !== "pending_approval"}
                            onChange={() => toggle(d.id)}
                          />
                        </td>
                        <td className="px-2.5 whitespace-nowrap">
                          <button
                            onClick={(e) => {
                              e.stopPropagation();
                              setOpenId(d.id);
                            }}
                            className="font-mono text-[13px] font-medium hover:underline"
                          >
                            {d.number}
                          </button>
                          <span className="block max-w-36 truncate text-xs text-muted">{d.typeNote}</span>
                          {(d.flag || d.status !== "pending_approval") && (
                            <span className="mt-1 block @4xl:hidden">
                              <StatusMark status={d.status} flag={d.flag} />
                            </span>
                          )}
                        </td>
                        <td className="max-w-48 px-2.5">
                          <span className="block truncate">{d.party}</span>
                          <span className="block truncate text-xs text-muted">{d.partyNote}</span>
                        </td>
                        <td className="px-2.5 text-right text-[17px] whitespace-nowrap [font-stretch:90%]">
                          <Amount value={d.amount} />
                        </td>
                        <td className={`px-2.5 whitespace-nowrap ${COLUMNS[3].className}`}>
                          <WaitBar hours={d.waitingHours} />
                        </td>
                        <td className={`px-2.5 text-sm whitespace-nowrap text-ink-2 ${COLUMNS[4].className}`}>
                          {d.submittedBy}
                        </td>
                        <td className={`px-2.5 ${COLUMNS[5].className}`}>
                          {d.flag && <StatusMark status={d.status} flag={d.flag} />}
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>

              <label className="flex h-11 items-center gap-3 px-2.5 text-sm text-ink-2 md:hidden">
                <Checkbox
                  checked={allChecked}
                  ref={(el) => {
                    if (el) el.indeterminate = someChecked && !allChecked;
                  }}
                  onChange={toggleAll}
                />
                Select all {selectable.length}
              </label>
              <ul className="divide-y divide-rule-soft border-y border-rule md:hidden">
                {rows.map((d) => (
                  <li key={d.id} className="flex items-start gap-1 py-1.5">
                    <label className="grid size-11 shrink-0 cursor-pointer place-items-center">
                      <Checkbox
                        aria-label={`Select ${d.number}`}
                        checked={checked.has(d.id)}
                        onChange={() => toggle(d.id)}
                      />
                    </label>
                    <button
                      onClick={() => setOpenId(d.id)}
                      className="flex min-w-0 flex-1 flex-col gap-1 py-1.5 pr-2.5 text-left"
                    >
                      <span className="flex items-baseline justify-between gap-2">
                        <span className="truncate font-[600]">{d.party}</span>
                        <Amount value={d.amount} className="shrink-0 text-[17px]" />
                      </span>
                      <span className="font-mono text-xs text-muted">{d.number}</span>
                      <span className="flex items-center justify-between gap-2">
                        <WaitBar hours={d.waitingHours} />
                        {d.flag && <StatusMark status={d.status} flag={d.flag} />}
                      </span>
                    </button>
                  </li>
                ))}
              </ul>
            </>
          )}
        </section>

        <PanelSlot open={open !== null} width={400}>
          {open && (
            <aside
              aria-label="Document detail"
              className="fixed inset-0 top-12 z-40 min-h-0 overflow-auto border-rule bg-leaf lg:top-0 lg:left-[232px] xl:static xl:border-l"
            >
              <div className="sticky top-0 z-10 flex h-12 items-center justify-between border-b border-rule bg-leaf px-3 xl:px-5">
                <Button variant="quiet" size="sm" className="xl:hidden" onClick={() => setOpenId(null)}>
                  <ArrowLeft className="size-4" aria-hidden /> Back to queue
                </Button>
                <h2 className="hidden font-mono text-sm font-medium xl:block">{open.number}</h2>
                <button
                  onClick={() => setOpenId(null)}
                  className="hidden text-[13px] text-ink-2 transition-colors hover:text-ink xl:block"
                >
                  Close
                </button>
              </div>
              <DocumentDetail
                key={open.id}
                doc={open}
                onApprove={(overrideReason) => approve([open.id], overrideReason)}
                onReturn={(reason) =>
                  decide(open, "return", reason, `${open.number} returned to ${open.submittedBy}.`)
                }
                onReject={(reason) =>
                  decide(open, "reject", reason, `${open.number} rejected. It will never post.`)
                }
              />
            </aside>
          )}
        </PanelSlot>
      </div>

      <footer className="sticky bottom-0 z-30 flex min-h-14 flex-wrap items-center gap-3 border-t border-ink bg-paper px-5 py-2 md:px-7">
        {selected.length > 0 ? (
          <>
            <span className="text-sm font-[750]">
              {selected.length} selected · <Amount value={sumMoney(selected.map((d) => d.amount))} />
            </span>
            <Button
              variant="primary"
              size="sm"
              disabled={busy}
              onClick={() => approve(selected.map((d) => d.id))}
            >
              <Check className="size-4" aria-hidden /> Approve {selected.length}
            </Button>
            <Button variant="quiet" size="sm" onClick={() => setChecked(new Set())}>
              <CornerUpLeft className="size-4" aria-hidden /> Clear selection
            </Button>
          </>
        ) : (
          <span className="text-sm text-muted">Select documents to approve them together.</span>
        )}
        {actions ? null : <span className="label-mono ml-auto text-muted">Sample data</span>}
      </footer>
    </div>
  );
}

function messageOf(error: unknown): string {
  if (error instanceof Error) return error.message;
  return "the server did not answer. Try again.";
}
