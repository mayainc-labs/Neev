"use client";

import { Check } from "lucide-react";
import Link from "next/link";

import { Button } from "@/components/ui/button";

import { STEP_TEXT } from "./steps";
import { useGuideMutations, useOnboarding } from "./use-onboarding";

/** The "Getting started" checklist on the dashboard. It goes away when every step is done. */
export function GettingStarted() {
  const query = useOnboarding();
  const { markSeen, forget } = useGuideMutations();
  const data = query.data;
  if (!data || data.steps.length === 0) return null;

  const done = data.steps.filter((s) => s.done).length;
  const total = data.steps.length;
  if (done === total) return null;

  if (data.hidden) {
    return (
      <Button
        variant="quiet"
        size="sm"
        onClick={() => forget.mutate("checklist.hidden")}
        className="mt-4 -ml-2"
      >
        Show the setup checklist ({done} of {total} done)
      </Button>
    );
  }

  const next = data.steps.find((s) => !s.done);
  return (
    <section
      aria-labelledby="getting-started"
      className="mt-6 max-w-2xl rounded-sm border border-rule bg-leaf"
    >
      <header className="flex items-start justify-between gap-4 border-b border-rule-soft px-5 py-4">
        <div>
          <h2 id="getting-started" className="text-lg font-[800]">
            Getting started
          </h2>
          <p className="mt-1 text-sm text-muted">
            Set up Neev in this order. Each step gets a tick when its data is in the system.
          </p>
        </div>
        <Button
          variant="quiet"
          size="sm"
          onClick={() => markSeen.mutate("checklist.hidden")}
          pending={markSeen.isPending}
        >
          Hide for now
        </Button>
      </header>
      <div className="px-5 pt-4">
        <p className="label-mono text-muted">
          {done} of {total} done
        </p>
        <div
          className="mt-2 h-1.5 overflow-hidden rounded-full bg-rule-soft"
          role="progressbar"
          aria-label="Setup progress"
          aria-valuemin={0}
          aria-valuemax={total}
          aria-valuenow={done}
        >
          <div
            className="h-full bg-accent transition-[width] duration-300"
            style={{ width: `${(done / total) * 100}%` }}
          />
        </div>
      </div>
      <ol className="px-2 py-3">
        {data.steps.map((step) => {
          const text = STEP_TEXT[step.key];
          if (!text) return null;
          const isNext = step.key === next?.key;
          return (
            <li key={step.key}>
              <Link
                href={text.href}
                className={`flex items-start gap-3 rounded-sm px-3 py-2.5 hover:bg-paper ${isNext ? "bg-accent-tint" : ""}`}
              >
                <span
                  aria-hidden
                  className={`mt-0.5 flex size-5 shrink-0 items-center justify-center rounded-full border ${
                    step.done ? "border-done bg-done text-white" : isNext ? "border-accent" : "border-rule"
                  }`}
                >
                  {step.done ? <Check className="size-3.5" /> : null}
                </span>
                <span className="min-w-0 flex-1">
                  <span className={`block text-sm font-[650] ${step.done ? "text-muted line-through" : ""}`}>
                    {text.title}
                    <span className="sr-only">{step.done ? " (done)" : " (not done)"}</span>
                  </span>
                  {!step.done ? <span className="block text-[13px] text-muted">{text.detail}</span> : null}
                </span>
                {isNext ? <span className="self-center text-sm font-[650] text-accent">Start →</span> : null}
              </Link>
            </li>
          );
        })}
      </ol>
    </section>
  );
}
