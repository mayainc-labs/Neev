import type { ReactNode } from "react";

function LoadState({
  label,
  children,
  className = "",
}: {
  label: string;
  children: ReactNode;
  className?: string;
}) {
  return (
    <div role="status" aria-label={label} aria-busy="true" className={className}>
      <span className="sr-only">{label}</span>
      <div aria-hidden="true">{children}</div>
    </div>
  );
}

/** A flat placeholder that uses the same surface color as the table skeleton. */
export function SkeletonBlock({ className = "" }: { className?: string }) {
  return <span className={`block bg-rule-soft ${className}`} />;
}

/** A field placeholder that keeps its label and control height. */
export function FieldSkeleton({ label, bare = false }: { label: string; bare?: boolean }) {
  return (
    <LoadState label={`Loading ${label}`} className={bare ? "w-full" : "flex flex-col gap-1.5"}>
      {!bare ? <span className="label-mono text-muted">{label}</span> : null}
      <SkeletonBlock className={bare ? "h-11 w-full" : "h-10 w-full border border-rule"} />
    </LoadState>
  );
}

/** Menu rows while the ERP permission list loads. */
export function RailSkeleton() {
  return (
    <LoadState label="Loading menu" className="px-5 py-2">
      {Array.from({ length: 5 }, (_, i) => (
        <div key={i} className="flex h-10 items-center gap-3">
          <span className="size-4 bg-rail-hover" />
          <span className={`h-3 bg-rail-hover ${i % 2 ? "w-24" : "w-32"}`} />
        </div>
      ))}
    </LoadState>
  );
}

/** A detail panel with fact pairs, a section title, and document lines. */
export function DetailSkeleton({ label = "Loading document" }: { label?: string }) {
  return (
    <LoadState label={label} className="flex flex-col gap-6">
      <div className="grid grid-cols-2 gap-x-4 gap-y-4">
        {Array.from({ length: 6 }, (_, i) => (
          <div key={i} className="flex flex-col gap-2">
            <SkeletonBlock className="h-2.5 w-16" />
            <SkeletonBlock className={`h-4 ${i % 3 === 0 ? "w-28" : "w-36 max-w-full"}`} />
          </div>
        ))}
      </div>
      <div className="flex flex-col gap-3">
        <SkeletonBlock className="h-2.5 w-14" />
        {Array.from({ length: 3 }, (_, i) => (
          <div key={i} className="flex h-[52px] items-center justify-between border-b border-rule-soft">
            <SkeletonBlock className="h-4 w-32" />
            <SkeletonBlock className="h-4 w-16" />
          </div>
        ))}
      </div>
    </LoadState>
  );
}

/** Company facts and registration rows. */
export function FactsSkeleton({ label = "Loading company" }: { label?: string }) {
  return (
    <LoadState label={label} className="max-w-3xl">
      <div className="grid grid-cols-2 gap-x-6 gap-y-4 md:grid-cols-3">
        {Array.from({ length: 6 }, (_, i) => (
          <div key={i} className="flex flex-col gap-2">
            <SkeletonBlock className="h-2.5 w-20" />
            <SkeletonBlock className={`h-4 max-w-full ${i % 2 ? "w-28" : "w-36"}`} />
          </div>
        ))}
      </div>
      <SkeletonBlock className="mt-8 h-3 w-40" />
      <div className="mt-2 border-t border-ink">
        {Array.from({ length: 2 }, (_, i) => (
          <div key={i} className="flex h-[52px] items-center gap-4 border-b border-rule-soft">
            <SkeletonBlock className="h-4 w-40" />
            <SkeletonBlock className="h-4 w-20" />
          </div>
        ))}
      </div>
    </LoadState>
  );
}

/** Fields and controls for a form or a settings section. */
export function FormSkeleton({ label = "Loading form" }: { label?: string }) {
  return (
    <LoadState label={label} className="max-w-3xl">
      <div className="grid grid-cols-1 gap-5 sm:grid-cols-2">
        {Array.from({ length: 6 }, (_, i) => (
          <div key={i} className="flex flex-col gap-2">
            <SkeletonBlock className="h-2.5 w-20" />
            <SkeletonBlock className="h-10 w-full border border-rule" />
          </div>
        ))}
      </div>
      <SkeletonBlock className="mt-8 h-10 w-28" />
    </LoadState>
  );
}

/** A compact list for local choices and nested sections. */
export function ListSkeleton({ label = "Loading list", rows = 4 }: { label?: string; rows?: number }) {
  return (
    <LoadState label={label}>
      {Array.from({ length: rows }, (_, i) => (
        <div key={i} className="flex h-[52px] items-center gap-6 border-b border-rule-soft px-2.5">
          <SkeletonBlock className="h-3 w-40 max-w-[45%]" />
          <SkeletonBlock className="h-3 w-28 max-w-[30%]" />
          <SkeletonBlock className="ml-auto h-3 w-16" />
        </div>
      ))}
    </LoadState>
  );
}

/** A route fallback with the same header and list structure as ERP screens. */
export function PageSkeleton({ label = "Loading page" }: { label?: string }) {
  return (
    <LoadState label={label} className="min-h-dvh">
      <div className="border-b border-rule px-5 pt-5 md:px-7 md:pt-6">
        <SkeletonBlock className="h-7 w-52" />
        <SkeletonBlock className="mt-3 h-3 w-72 max-w-full" />
        <div className="mt-6 flex gap-4 pb-3">
          <SkeletonBlock className="h-4 w-12" />
          <SkeletonBlock className="h-4 w-20" />
          <SkeletonBlock className="h-4 w-16" />
        </div>
      </div>
      <div className="px-5 pt-4 md:px-7">
        {Array.from({ length: 6 }, (_, i) => (
          <div key={i} className="flex h-[52px] items-center gap-6 border-b border-rule-soft">
            <SkeletonBlock className="h-3 w-40 max-w-[45%]" />
            <SkeletonBlock className="h-3 w-28 max-w-[30%]" />
            <SkeletonBlock className="ml-auto h-3 w-20" />
          </div>
        ))}
      </div>
    </LoadState>
  );
}

/** The sign-in form while Clerk reads the route. */
export function SignInSkeleton() {
  return (
    <LoadState label="Loading sign-in form" className="w-full max-w-sm border border-rule bg-leaf p-6">
      <SkeletonBlock className="h-6 w-32" />
      <SkeletonBlock className="mt-3 h-3 w-52 max-w-full" />
      <SkeletonBlock className="mt-8 h-3 w-20" />
      <SkeletonBlock className="mt-2 h-10 w-full" />
      <SkeletonBlock className="mt-6 h-10 w-full" />
    </LoadState>
  );
}
