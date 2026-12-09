import Link from "next/link";
import type { ReactNode } from "react";

/** The header of a work page: a title, one line of context, and the page actions. */
export function PageHeader({
  title,
  context,
  actions,
  children,
}: {
  title: string;
  context?: ReactNode;
  actions?: ReactNode;
  children?: ReactNode;
}) {
  return (
    <header className="border-b border-rule bg-paper px-5 pt-5 md:px-7 md:pt-6">
      <div className="flex flex-wrap items-end justify-between gap-3 pb-4">
        <div className="min-w-0">
          <h1 className="text-2xl font-[750] tracking-[-0.01em] md:text-[28px]">{title}</h1>
          {context ? <p className="mt-1 text-sm text-muted">{context}</p> : null}
        </div>
        {actions ? <div className="flex shrink-0 flex-wrap items-center gap-2">{actions}</div> : null}
      </div>
      {children}
    </header>
  );
}

/** Tabs that are links (DESIGN.md: Tabs). */
export function LinkTabs({ tabs, active }: { tabs: { href: string; label: string }[]; active: string }) {
  return (
    <nav aria-label="Sections" className="-mb-px flex gap-1 overflow-x-auto">
      {tabs.map((t) => (
        <Link
          key={t.href}
          href={t.href}
          aria-current={active === t.href ? "page" : undefined}
          className={`flex h-10 shrink-0 items-center border-b-2 px-3 text-sm transition-colors ${
            active === t.href
              ? "border-accent font-[750] text-ink"
              : "border-transparent font-[450] text-ink-2 hover:text-ink"
          }`}
        >
          {t.label}
        </Link>
      ))}
    </nav>
  );
}

/** Tabs that switch state on the same page. */
export function StateTabs<T extends string>({
  tabs,
  active,
  onChange,
  label,
}: {
  tabs: { id: T; label: string; count?: number }[];
  active: T;
  onChange: (id: T) => void;
  label: string;
}) {
  return (
    <div role="tablist" aria-label={label} className="-mb-px flex gap-1 overflow-x-auto">
      {tabs.map((t) => (
        <button
          key={t.id}
          role="tab"
          aria-selected={active === t.id}
          onClick={() => onChange(t.id)}
          className={`flex h-10 shrink-0 items-center gap-2 border-b-2 px-3 text-sm transition-colors ${
            active === t.id
              ? "border-accent font-[750] text-ink"
              : "border-transparent font-[450] text-ink-2 hover:text-ink"
          }`}
        >
          {t.label}
          {t.count !== undefined ? <span className="font-[450] text-muted">{t.count}</span> : null}
        </button>
      ))}
    </div>
  );
}

/** A side panel for a form or a detail, beside the list from 1280px, over the list below. */
export function SidePanel({
  title,
  onClose,
  children,
}: {
  title: string;
  onClose: () => void;
  children: ReactNode;
}) {
  return (
    <aside
      aria-label={title}
      className="fixed inset-0 top-12 z-40 overflow-auto border-rule bg-leaf lg:top-0 lg:left-[232px] xl:static xl:border-l"
    >
      <div className="sticky top-0 z-10 flex h-12 items-center justify-between border-b border-rule bg-leaf px-5">
        <h2 className="text-sm font-[750]">{title}</h2>
        <button onClick={onClose} className="text-[13px] text-ink-2 hover:text-ink">
          Close
        </button>
      </div>
      <div className="px-5 py-5">{children}</div>
    </aside>
  );
}
